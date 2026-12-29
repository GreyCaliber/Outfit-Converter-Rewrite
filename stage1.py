"""Conversion only. No fitted corrections, collision projection or posed training."""
from datetime import datetime
import json
from pathlib import Path
import shutil
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import replace
import numpy as np

from assets import ROOT, fixture, project, weights, osd_records, NifFile
from bodyslide import read_choices, resolve_zaps, slider_groups
from imperial import dense, encode, export, seams, local_records
from surface_map import bind

PREFIX = 'DV Stage 1 - '
GROUP = 'DV Stage 1 - Transfer only'


def targets(cfg):
    for label, token in [('Cassandra','DX Cassandra Frost Witch'),('Light','Imperial Light Armor'),
                         ('Medium','Imperial Medium Armor')]:
        entry, = [e for e in cfg['outfits'] if token in e['slider_set']]
        yield label, entry


def stats(arr):
    return dict(zip(('median','p95','p99','max'),map(float,np.percentile(arr,[50,95,99,100]))))


def error(a, b):
    return np.linalg.norm(a-b,axis=1)


def convert_body(ref,body):
    """Use the same body projection for fitted garments and standalone previews."""
    to_body = bind(ref, body.vertices, snap=.001)
    target = replace(body,morphs=body.morphs.copy())
    target.active = body.active.copy()
    for k in ref.morphs:
        target.morphs[k] = encode(to_body@dense(ref,k))
    return target


def hand_support(points,anchors):
    """Suppress added body motion on free fingers when the body ends at the wrist."""
    x,y,z = points.T
    hand = (abs(x)>22)&(abs(x)<39)&(z>52)&(z<71)
    # An arm accessory can span both wrists, but a skirt or cape also spans the torso.
    if (not hand.any() or z.min()<50 or z.max()>101 or abs(x).min()<12
            or not np.any(hand & (abs(anchors[:,0])<18))):
        return None
    return np.maximum(np.clip((z-68)/7,0,1),np.clip((22-abs(x))/3,0,1))


def convert(ref, body, cloth, *, standalone=False):
    to_body = bind(ref, body.vertices, snap=.001)
    report = dict(body_rest_distance=stats(error(to_body@ref.vertices,body.vertices)),
                  added=sorted(ref.morphs.keys()-body.morphs.keys()),
                  shared=sorted(ref.morphs.keys() & body.morphs.keys()), pieces={})
    # Reuse one neutral binding for every slider. Split UV vertices share an
    # anchor, while the original authored per-vertex displacement stays intact.
    points = np.vstack([m.vertices for m in cloth])
    offsets = np.cumsum([0]+[len(m.vertices) for m in cloth])
    for m, start in zip(cloth, offsets):
        for indices in seams(m.vertices):
            points[start+indices] = m.vertices[indices].mean(axis=0)
    anchors = bind(body,points)
    bound = anchors@body.vertices
    rest_dist = error(bound,points)
    support = np.ones(len(points))
    result = [replace(m,morphs=m.morphs.copy()) for m in [body,*cloth]]
    for m, other in zip([body,*cloth],result):
        other.active = m.active.copy()
    for i, m in enumerate(cloth):
        report['pieces'][m.name] = dict(anchor_distance=stats(rest_dist[offsets[i]:offsets[i+1]]),
                                      active_faces=int(m.active.sum()))
        if standalone:
            span = slice(offsets[i],offsets[i+1])
            mask = hand_support(points[span],bound[span])
            if mask is not None:
                support[span] = mask
                report['pieces'][m.name]['free_hand'] = int((mask<1).sum())
    for k in ref.morphs:
        target = to_body @ dense(ref,k)
        change = target - dense(body,k)
        result[0].morphs[k] = encode(target)
        delta = anchors @ change
        if standalone:
            delta *= support[:,None]
        for i,m in enumerate(cloth):
            field = delta[offsets[i]:offsets[i+1]]
            if np.any(np.abs(field)>1e-7):
                result[i+1].morphs[k] = encode(dense(m,k)+field)
    return result, report, to_body, anchors


def files(root, entry):
    path = root/entry['osp']
    node, = [s for s in ET.parse(path).getroot() if s.get('name')==entry['slider_set']]
    nif = path.parents[1]/'ShapeData'/node.findtext('DataFolder')/node.findtext('SourceFile')
    return node, nif


def audit(mods, entry, dest, saved, zaps, result, *, external=None):
    old, original = files(mods,entry)
    node, nif = files(dest,saved)
    if original.read_bytes()!=nif.read_bytes():
        raise ValueError('Changed NIF')
    for tag in ('OutputFile','OutputPath'):
        assert (old.findtext(tag),old.find(tag).attrib)==(node.findtext(tag),node.find(tag).attrib)
    with NifFile(str(nif)) as nf:
        sizes = {s.name:len(s.verts) for s in nf.shapes}
    sizes = {s.get('target'):sizes[s.text] for s in node.findall('Shape')}
    filename,orig = local_records(mods,old,original.parent,external=external)
    data = osd_records(nif.parent/filename)
    assert list(data)[:len(orig)] == list(orig)
    for s in node.findall('Slider'):
        for d in s.findall('Data'):
            k = d.text.rsplit(chr(92),1)[1]
            r = data[k]
            size = sizes[d.get('target')]
            assert np.isfinite(r['xyz']).all() and (r['idx']<size).all()
            assert len(np.unique(r['idx'])) == len(r)
            if (any(s.get(a)=='true' for a in ('zap','uv','invert','clamp')) or
                    d.get('target').startswith(('3BA_', '3BBB_'))):
                assert np.array_equal(r,orig[k][orig[k]['idx']<size])
    body, cloth = project(saved,dest,{},choices=zaps)
    if body is None:
        if not entry.get('body_source'):
            raise ValueError('Missing embedded body after export')
        # Standalone accessories never serialize the fitting reference.
        body = result[0]
    for expected,actual in zip(result,[body,*cloth],strict=True):
        assert actual.name==expected.name and np.array_equal(expected.active,actual.active)
        for k in expected.morphs.keys() | actual.morphs.keys():
            a,b = dense(expected,k),dense(actual,k)
            if expected.to_global is not None and np.allclose(a,b,rtol=3e-7,atol=2e-7*max(1,np.abs(a).max())):
                continue
            if not np.array_equal(a,b):
                raise ValueError(f'Changed record {actual.name} / {k}')
    return body,cloth


def verify(cfg, ref, original, clothing, body, saved, mapping, anchors):
    # Independently check the defining relation at signed and mixed weights.
    # No pose influences the generated files.
    poses = [(i,a,t,weights(c,a,t)) for i,c in enumerate(cfg['cases']) for a in (0,.5,1)
             for t in ([-1,-.5,0,.5,1] if i<2 else [0,.5,1])]
    poses += [('single',1,1,{k:1.}) for k in ref.morphs]
    poses += [('BVore',1,1,{**weights(c,1,1),'BVoreL':1.,'BVoreR':1.}) for c in cfg['cases'][:2]]
    metrics = {}
    max_body = max_cloth = 0.
    for i,a,t,w in poses:
        target = mapping @ (ref.pose(w)-ref.vertices)
        src = original.pose(w)-original.vertices
        observed = body.pose(w)-body.vertices
        wanted = anchors @ (target-src)
        garment = np.vstack([m.pose(w)-o.pose(w) for m,o in zip(saved,clothing,strict=True)])
        eb, ec = error(observed,target).max(),error(garment,wanted).max()
        if not (eb < 1e-4 and ec < 1e-4):
            raise ValueError(f'Motion transfer drift {i} {a} {t}: {eb}, {ec}')
        max_body, max_cloth = max(max_body,eb),max(max_cloth,ec)
        if a==1 and t==1 and isinstance(i,int):
            metrics[str(i)] = dict(before=stats(error(src,target)),after=stats(error(observed,target)))
    return dict(poses=len(poses),max_body_error=float(max_body),max_garment_error=float(max_cloth),
                full_gain_motion=metrics)


def build(out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes = {}
    choices = read_choices(mods,hashes)
    ref,_ = project(cfg['reference'],mods,hashes)
    ref_node,_ = files(mods,cfg['reference'])
    defaults = {x.get('name'):(x.get('small'),x.get('big')) for x in ref_node.findall('Slider')}
    projects = {}
    dest = out/'mod'
    for label,e in targets(cfg):
        print(label,flush=True)
        name = e['slider_set']
        zaps = resolve_zaps(choices,name,'Rewrite - '+name)
        zaps.update(choices.get(PREFIX+name,{}))
        body,cloth = project(e,mods,hashes,invalid_rows={},choices=zaps)
        node,_ = files(mods,e)
        changed = {s.get('name'):defaults[s.get('name')] for s in node.findall('Slider')
                   if s.get('name') in body.morphs and s.get('name') in defaults
                   and defaults[s.get('name')] != (s.get('small'),s.get('big'))}
        result,report,mapping,anchors = convert(ref,body,cloth)
        output,repairs = export(e,mods,dest,result,prefix=PREFIX,zap_defaults=zaps,defaults=changed)
        new,garments = audit(mods,e,dest,output,zaps,result)
        check = verify(cfg,ref,body,cloth,new,garments,mapping,anchors)
        print(len(report['shared']),'shared', len(report['added']),'new',check['poses'],'checks',flush=True)
        projects[label] = dict(source=e,output=output,zaps=zaps,defaults=changed,
                               discarded_invalid_rows=repairs,transfer=report,verification=check)
    groups = slider_groups(GROUP,[p['output']['slider_set'] for p in projects.values()],
                           cfg['preset_compat_groups'])
    location = dest/'CalienteTools/BodySlide/SliderGroups'
    location.mkdir()
    groups.write(location/(GROUP+'.xml'),encoding='utf-8',xml_declaration=True)
    (out/'build.json').write_text(json.dumps(dict(projects=projects,inputs=hashes),indent=2,allow_nan=False))
    archive = shutil.make_archive(str(out/GROUP),'zip',dest)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for f in dest.rglob('*'):
            if f.is_file():
                assert z.read(f.relative_to(dest).as_posix())==f.read_bytes()


if __name__=='__main__':
    out = ROOT/'reports'/('stage1_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(out)
