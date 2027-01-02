"""TEWOBA Stage 2. Fit the two Imperial projects on the saved Stage 1 body."""
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
import zipfile

import numpy as np
from assets import ROOT, fixture, osd_records, project, weights
from bodyslide import read_choices, resolve_zaps, slider_groups
from geometry import edges, lengths
from imperial import calibration, dense, export, fit, seams, skin_surface
from stage1 import files, audit

# Positive and signed regional controls. Exclude vore, Giant belly, WGBelly and seam controls.
VOLUME = {'BigTorso','SSBBW2 body','SSBBW3 body','SSBBW UltKir body'}
UPPER = VOLUME | {'Breasts','BreastsNewSH','DoubleMelon','BreastGravity2','BreastHeight',
                  'BreastsTogether','BreastPerkiness','ChestDepth','ChestWidth','Arms',
                  'ShoulderWidth','7B Upper','PushUp','BreastsSmall2'}
LOWER = VOLUME | {'Butt','BigButt','ChubbyButt','AppleCheeks','BubbleButt','ChubbyLegs',
                  'Belly','BigBelly','HipForward','Waist','ChubbyWaist','Hips','Thighs','7B Lower'}

def drivers(name):
    return LOWER if name in ('B1-belt','B1-crotch','Skirt','Abs') else UPPER

def layer(m,w,posed,goal):
    if m.name == 'Gorget':
        # The rest gorget sits above the front cloak. As that panel rotates
        # forwards the separation must move upwards, fading out near the neck.
        front = np.clip((m.vertices[:,1]-1.)/3.,0,1)
        travel = np.maximum(0,goal[:,1]-m.vertices[:,1])
        lift = front * np.minimum(.85,.16*travel)
        goal[:,2] += lift
    return goal


def repair(cfg,body,cloth):
    poses = calibration(cfg)
    surfaces = [skin_surface(body,w) for w in poses]
    extra = [weights(case,actor,1) for case in cfg['cases']
             if case['priority']=='experimental' for actor in (0,1)]
    extended = surfaces + [skin_surface(body,w) for w in extra]
    result = {}
    for name,m in sorted(cloth.items(),key=lambda pair:pair[0]=='T1-strap'):
        updated = replace(m,morphs=m.morphs.copy())
        updated.active = m.active.copy()
        if m.active.any() or name!='Abs':
            wide = name in ('Cloak-main','Skirt')
            fit(updated,poses+extra if wide else poses,extended if wide else surfaces,
                body,result.get('T1-nips'),drivers=drivers(name),adjust=layer,
                ridge=.4 if name=='Skirt' else .10)
        result[name] = updated
    return result


PREFIX = 'DV Stage 2 - '
GROUP = 'DV Stage 2 - Imperial'


def selections(choices, item):
    name = item['source']['slider_set']
    return {**resolve_zaps(choices,name,'Rewrite - '+name),
            **choices.get(item['output']['slider_set'],{}),**choices.get(PREFIX+name,{})}


def check_records(source, dest, item, saved, before, after):
    old = files(source/'mod',item['output'])[1]
    node,nif = files(dest,saved)
    if old.read_bytes()!=nif.read_bytes():
        raise ValueError('NIF does not match Stage 1')
    a,b = [osd_records(p.with_suffix('.osd')) for p in (old,nif)]
    assert a.keys()==b.keys()
    allowed = {d.text.rsplit(chr(92),1)[1] for s in node.findall('Slider') for d in s.findall('Data')
               if d.get('target') in before and s.get('name') in drivers(d.get('target'))}
    changed = {k for k in a if a[k].tobytes()!=b[k].tobytes()}
    assert changed <= allowed,changed-allowed
    per_piece = {}
    for k,m in before.items():
        per_piece[k] = {}
        for key in sorted(m.morphs.keys() & drivers(k)):
            delta = dense(after[k],key)-dense(m,key)
            peak = float(np.linalg.norm(delta,axis=1).max())
            if peak:
                per_piece[k][key] = peak
    return dict(changed_records=len(changed),total_records=len(a),peak_delta=per_piece)


def pose_checks(cfg, before, after):
    poses = [(i,a,t,weights(c,a,t)) for i,c in enumerate(cfg['cases']) for a in (0,.5,1)
             for t in [j/10 for j in range(11)]+([-1,-.5] if i<2 else [])]
    singles = [(k,0,s,{k:s}) for k in sorted(UPPER|LOWER) for s in (-1,1)]
    result = {}
    for k,m in after.items():
        pairs = edges(m.faces)
        rest = lengths(m.vertices,pairs)
        split = np.array([(g[0],i) for g in seams(m.vertices) for i in g[1:]],int).reshape(-1,2)
        rows = []
        for case,a,t,w in poses+singles:
            v = before[k].pose(w)
            y = m.pose(w)
            gap = lengths(y,split).max(initial=0.)
            if not np.isfinite(y).all() or gap>=.001:
                raise ValueError((k,case,a,t,gap))
            ext = lengths(y,pairs)-2*rest
            rows.append(dict(case=case,actor=a,gain=t,seam_gap=float(gap),
                    baseline=float((lengths(v,pairs)-2*rest).max()),stage2=float(ext.max()),
                    edge=pairs[ext.argmax()].tolist(),max_edit=float(np.linalg.norm(y-v,axis=1).max())))
        result[k] = dict(visible_faces=int(m.active.sum()),max_gap=max(r['seam_gap'] for r in rows),
                         peak=max(rows[:len(poses)],key=lambda r:r['stage2']),
                         isolated_peak=max(rows[len(poses):],key=lambda r:r['stage2']))
    return dict(poses=len(poses),isolated=len(singles),pieces=result)


def build(source,out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes = {}
    choices = read_choices(mods,hashes)
    entries = json.loads((source/'build.json').read_text())['projects']
    dest = out/'mod'
    projects = {}
    for label in ('Light','Medium'):
        print(label,flush=True)
        item = entries[label]
        zaps = selections(choices,item)
        body,cloth = project(item['output'],source/'mod',hashes,choices=zaps)
        before = {m.name:m for m in cloth}
        result = repair(cfg,body,before)
        meshes = [body,*[result[m.name] for m in cloth]]
        saved,repairs = export(item['source'],mods,dest,meshes,prefix=PREFIX,
                               zap_defaults=zaps,defaults=item['defaults'])
        _,garments = audit(mods,item['source'],dest,saved,zaps,meshes)
        after = {m.name:m for m in garments}
        stats = check_records(source,dest,item,saved,before,after)
        projects[label] = dict(output=saved,zaps=zaps,discarded=repairs,
                              records=stats,checks=pose_checks(cfg,before,after))
    tree = slider_groups(GROUP,[v['output']['slider_set'] for v in projects.values()],cfg['preset_compat_groups'])
    folder = dest/'CalienteTools/BodySlide/SliderGroups'
    folder.mkdir()
    tree.write(folder/(GROUP+'.xml'),encoding='utf-8',xml_declaration=True)
    report = dict(source=source.name,inputs=hashes,projects=projects)
    (out/'build.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    archive = shutil.make_archive(str(out/GROUP),'zip',dest)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for f in dest.rglob('*'):
            if f.is_file():
                assert z.read(f.relative_to(dest).as_posix())==f.read_bytes()


if __name__=='__main__':
    out = ROOT/'reports'/('stage2_imperial_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(Path(sys.argv[1]),out)
