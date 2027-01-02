"""Structural and deformation checks on the staged Imperial files."""
from pathlib import Path
import json
import sys
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
from assets import fixture, project, weights, osd_records, NifFile
from geometry import lengths, edges
from imperial import seams


def audit_files(out, item, mods):
    old = mods/item['source']['osp']
    new = out/'mod'/item['output']['osp']
    originals, current = [], []
    for target, path in ((originals, old), (current, new)):
        node, = ET.parse(path).getroot().findall('SliderSet')
        folder = path.parents[1]/'ShapeData'/node.findtext('DataFolder')
        nif = folder/node.findtext('SourceFile')
        osd, = folder.glob('*.osd')
        target.extend((node, nif, osd_records(osd)))
    s, src, source = originals
    d, dest, records = current
    assert src.read_bytes() == dest.read_bytes()
    assert source.keys() <= records.keys()
    assert all(s.findtext(k)==d.findtext(k) for k in ('OutputFile','OutputPath'))
    with NifFile(str(dest)) as nif:
        sizes = {m.name:len(m.verts) for m in nif.shapes}
    old_sliders = {x.get('name'):x for x in s.findall('Slider')}
    names = [x.get('name') for x in d.findall('Slider')]
    assert len(names) == len(set(names))
    assert set(names) == old_sliders.keys() | set(item['added'])
    count = 0
    for slider in d.findall('Slider'):
        name = slider.get('name')
        if name in old_sliders:
            assert slider.attrib == old_sliders[name].attrib
            assert {x.text for x in old_sliders[name]} <= {x.text for x in slider}
        for data in slider.findall('Data'):
            fn, key = data.text.split('\\')
            assert fn == osd.name and key == data.get('name')
            r = records[key]
            n = sizes[data.get('target')]
            assert len(r['idx']) == len(np.unique(r['idx']))
            assert np.isfinite(r['xyz']).all() and np.all(r['idx'] < n)
            if key in source and (slider.get('zap')=='true' or data.get('target').startswith('3B')
                                  or name in ('CBPC', 'WristSize','AnkleSize','NeckSeam')):
                original = source[key]
                assert np.array_equal(r,original[original['idx']<n])
            count += 1
    return count


def verify(out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    items = json.loads((out/'build.json').read_text())['projects']
    with zipfile.ZipFile(out/'DV Rewrite - Imperial.zip') as archive:
        assert archive.testzip() is None
        for p in (out/'mod').rglob('*'):
            if p.is_file():
                assert archive.read(p.relative_to(out/'mod').as_posix()) == p.read_bytes()
    poses = [(i, a, t, weights(c,a,t)) for i,c in enumerate(cfg['cases']) for a in (0,.5,1)
             for t in ([j/10 for j in range(11)] + ([-1,-.5] if i<2 else []))]
    summary = {}
    for item in items:
        count = audit_files(out,item,mods)
        body, clothing = project(item['output'],out/'mod',{},choices=item.get('saved_zaps'))
        if 'visible_faces' in item:
            assert item['visible_faces'] == {m.name:int(m.active.sum()) for m in clothing}
        result = dict(poses=len(poses), records=count, pieces={})
        for m in [body,*clothing]:
            pairs = edges(m.faces[m.active])
            rest = lengths(m.vertices,pairs)
            split = [(int(group[0]),int(x)) for group in seams(m.vertices) for x in group[1:]]
            worst = 0
            gap = 0
            for i,a,t,w in poses:
                v = m.pose(w)
                assert np.isfinite(v).all(),m.name
                if split:
                    gap = max(gap,float(lengths(v,np.asarray(split)).max()))
                excess = lengths(v,pairs) - 2*rest
                if len(excess) and excess.max() > worst:
                    worst = float(excess.max())
                    peak = dict(case=i,actor=a,weight=t,edge=pairs[excess.argmax()].tolist())
            if m is not body:
                assert gap < .001, (m.name,gap)
            result['pieces'][m.name] = dict(visible_faces=int(m.active.sum()),zaps=m.zaps,
                                           max_seam_gap=gap,peak_excess=worst if len(pairs) else None,
                                           peak_pose=peak if worst else None)
        summary[item['source']['slider_set']] = result
        print(item['output']['slider_set'],count,'data records,',len(poses),'pose checks')
    (out/'verification.json').write_text(json.dumps(summary,indent=2),encoding='utf8')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
