"""Small, optional Devourment pass on the three serialized Stage 2 projects."""
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
import zipfile

import numpy as np
from assets import ROOT, fixture, osd_records, project, weights
from bodyslide import read_choices, slider_groups
from geometry import edges, lengths
from imperial import correction, dense, encode, export, neighborhoods, seams, skin_surface, strap_path
from stage1 import files, audit
from stage2_imperial import selections

GROUP = 'DV Stage 3 - Devourment'
PREFIX = 'DV Stage 3 - '
GIANT, PREY = 'Giant belly (coldsteelj)', 'Vore prey belly'
SIDES = ('BVoreL','BVoreR')
ALLOWED = {'Skirt':(GIANT,PREY), 'Robe':('Belly',GIANT,PREY,*SIDES), 'T1-strap':SIDES}


def limit_edges(field,pairs,limit,splits):
    """Share excess relative motion between both corners, including split UVs."""
    for _ in range(8):
        span = lengths(field,pairs)
        high = span > limit
        a,b = pairs[high].T
        push = (field[b]-field[a])*(1-limit/span[high,None])*.5
        shift = np.zeros_like(field)
        np.add.at(shift,a,push)
        np.add.at(shift,b,-push)
        count = np.bincount(np.r_[a,b],minlength=len(field))
        field += shift/np.maximum(1,count)[:,None]
        for g in splits:
            field[g] = field[g].mean(0)
    return field


def band(body,strap,fittings,poses,key):
    # Use the difference between two paths so the Stage 2 fit isn't applied twice.
    def path(w):
        return strap_path(strap,strap.pose(w),body,skin_surface(body,w),fittings.pose(w))
    field = np.mean([path({**w,key:1.})-path({**w,key:0.}) for w in poses],axis=0)
    # The topology check in strap_path protects these ring indices. Give the
    # bridge a little extra reach on asymmetric poses and tuck the ends under the caps.
    field[[14,15,22,23,62,63,70,72],1] *= 1.18
    field[[12,13,21,24,60,61,69,71],1] *= .92
    return field


def lower_clearance(body,m,plus):
    x,y,z = m.vertices.T
    front = np.clip(y/3,0,1)*np.clip((z-64)/5,0,1)*np.clip((86-z)/5,0,1)
    push = correction(skin_surface(body,plus),m.pose(plus),1.)
    return .76*(neighborhoods(m.vertices,1.05) @ (push*front[:,None]))


def repair(cfg,body,cloth):
    poses = [weights(cfg['cases'][i],1,1) for i in (0,3)]
    result = cloth.copy()
    for name,m in cloth.items():
        if name not in ALLOWED:
            continue
        updated = replace(m,morphs=m.morphs.copy())
        updated.active = m.active.copy()
        pairs,splits = edges(m.faces),seams(m.vertices)
        radius,ease = (.72,1.12) if name=='Skirt' else (.48,1.085)
        smooth = neighborhoods(m.vertices,radius)
        for key in ALLOWED[name]:
            if key not in m.morphs:
                raise ValueError((name,key))
            d = dense(m,key)
            if name=='T1-strap':
                field = band(body,m,cloth['T1-nips'],poses,key)
            elif key=='Belly':
                field = d+lower_clearance(body,m,poses[1])
            else:
                field = limit_edges((smooth@d)*ease,pairs,.90*lengths(d,pairs).max(),splits)
            for group in splits:
                field[group] = field[group].mean(0)
            updated.morphs[key] = encode(field)
        result[name] = updated
    return result


def verify(before,after):
    checks = {}
    for m,n in zip(before,after,strict=True):
        if m.name not in ALLOWED:
            continue
        pairs = edges(m.faces)
        split = np.array([(g[0],i) for g in seams(m.vertices) for i in g[1:]],int).reshape(-1,2)
        for key in ALLOWED[m.name]:
            a,b = dense(m,key),dense(n,key)
            peak,new = (float(lengths(d,pairs).max()) for d in (a,b))
            delta = float(np.linalg.norm(a-b,axis=1).max())
            if lengths(b,split).max(initial=0)>.0001 or (delta>1 if key=='Belly' else new>peak):
                raise ValueError((m.name,key,peak,new,delta))
            checks[m.name+'/'+key] = dict(edge_before=peak,edge_after=new,edit=delta)
    return checks


def build(cassandra,imperial,out):
    cfg = fixture('inputs.json')
    mods,dest = Path(cfg['mods_root']),out/'mod'
    hashes,projects = {},{}
    choices = read_choices(mods,hashes)
    for label,source in [('Cassandra',cassandra),('Light',imperial),('Medium',imperial)]:
        report = json.loads((source/'build.json').read_text())
        base = json.loads((source.parent/report['source']/'build.json').read_text())['projects'][label]
        previous = report if label=='Cassandra' else report['projects'][label]
        zaps = {**previous.get('zaps',base['zaps']),**selections(choices,base),
                **choices.get(PREFIX+base['source']['slider_set'],{})}
        projects[label] = save_project(cfg,mods,dest,source,previous['output'],base,zaps,hashes,
                                       PREFIX,ALLOWED,repair,verify)
    package(out,GROUP,cfg,projects,hashes)


def save_project(cfg,mods,dest,source,entry,base,zaps,hashes,prefix,controls,edit,check):
    root = source/'mod'
    body,cloth = project(entry,root,hashes,choices=zaps)
    result = edit(cfg,body,{m.name:m for m in cloth})
    meshes = [body,*result.values()]
    saved,_ = export(base['source'],mods,dest,meshes,prefix=prefix,
                     zap_defaults=zaps,defaults=base['defaults'])
    _,garments = audit(mods,base['source'],dest,saved,zaps,meshes)
    node,nif = files(dest,saved)
    old = files(root,entry)[1]
    assert old.read_bytes()==nif.read_bytes()
    a,b = [osd_records(p.with_suffix('.osd')) for p in (old,nif)]
    allowed = {d.text.rsplit(chr(92),1)[1] for s in node.findall('Slider')
               for d in s.findall('Data') if s.get('name') in controls.get(d.get('target'),())}
    assert list(a)==list(b)
    changed = {k for k in a if a[k].tobytes()!=b[k].tobytes()}
    assert changed==allowed
    checks = check(cloth,garments)
    item = dict(output=saved,source=source.name,baseline=entry,zaps=zaps,checks=checks)
    print(saved['slider_set'],len(changed),'changed records',flush=True)
    return item


def package(out,name,cfg,projects,hashes):
    dest = out/'mod'
    group = slider_groups(name,[p['output']['slider_set'] for p in projects.values()],
                          cfg['preset_compat_groups'])
    folder = dest/'CalienteTools/BodySlide/SliderGroups'
    folder.mkdir()
    group.write(folder/(name+'.xml'),encoding='utf-8',xml_declaration=True)
    (out/'build.json').write_text(json.dumps(dict(projects=projects,inputs=hashes),indent=2,allow_nan=False))
    archive = shutil.make_archive(str(out/name),'zip',dest)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for f in dest.rglob('*'):
            if f.is_file():
                assert z.read(f.relative_to(dest).as_posix())==f.read_bytes()


if __name__=='__main__':
    out = ROOT/'reports'/('stage3_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(Path(sys.argv[1]),Path(sys.argv[2]),out)
