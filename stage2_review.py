"""Read-only comparison. DV Bench is used exclusively here, never for export."""
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import numpy as np

from assets import ROOT, fixture, project, weights
from cassandra import pack
from stage2 import load, CHEST, REAR

VIEWS = dict(front=(0,0), left=(-45,0), right=(45,0), below=(28,-28), back=(180,0))


def review(out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    report = json.loads((out/'build.json').read_text())
    _,b,r,uv,mask,inputs = load(out.parent/report['source'],cfg)
    if inputs!=report['inputs']:
        raise ValueError('Stage 1 or mask changed since conversion')
    _,(new,) = project(report['output'],out/'mod',{})
    folder = mods/'[NoDelete] DV Bench Preview/CalienteTools/BodySlide/SliderSets'
    osp, = folder.glob('*Cassandra*Cuirass*.osp')
    node, = ET.parse(osp).getroot().findall('SliderSet')
    entry = dict(osp=osp.relative_to(mods).as_posix(),slider_set=node.get('name'))
    _,(bench,) = project(entry,mods,inputs)
    for m in (bench,new):
        assert np.array_equal(m.faces,r.faces) and np.array_equal(m.vertices,r.vertices)
        assert np.array_equal(m.active,r.active) and m.active.all()

    poses = [weights(c,a,t) for c in cfg['cases'] for a in (0,1) for t in (0,1)]
    poses += [weights(c,a,-1) for c in cfg['cases'][:2] for a in (0,1)]
    def part(m,models):
        return dict(name='Body' if m is b else m.name,rest=pack(m.vertices),faces=pack(m.faces,'<u2'),
                    active=None,zaps=[],double=m is not b,
                    frames=[[pack(v.pose(w)) for w in poses] for v in models])
    model = dict(bench=True,parts=[part(b,[b]),dict(part(r,[r,new,bench]),uv=pack(uv),mask=mask)])
    template = (ROOT/'stage1_view.html').read_text(encoding='utf8')
    html = template.replace('OUTFIT','Cassandra').replace('/*MODEL*/',json.dumps(model,separators=(',',':')))
    (out/'Cassandra.html').write_text(html,encoding='utf8')

    # For the swap tests only, substitute a subset of old garment channels.
    # All variants are projected with the very same body, UVs and camera.
    results = {}
    for i,c in enumerate(cfg['cases']):
        frames = {}
        for actor in (0,.5,1):
            for gain in ([0,.5,1,-1] if i<2 else [0,.5,1]):
                w = weights(c,actor,gain)
                base = r.pose(w)
                candidates = dict(stage1=base,stage2=new.pose(w),bench=bench.pose(w))
                if actor==gain==1:
                    for name,keys in [('chest',CHEST),('chest_rear',CHEST+REAR)]:
                        sel = {k:w.get(k,0) for k in keys}
                        candidates[name] = base + (bench.pose(sel)-r.pose(sel))
                frames[f'{i}/{actor}/{gain}'] = dict(body=pack(b.pose(w)),
                    garments={k:pack(v) for k,v in candidates.items()})
        data = dict(body=pack(b.faces,'<u2'),robe=pack(r.faces,'<u2'),uv=pack(uv),
                    mask=mask,size=640,views=VIEWS,frames=frames)
        raw = subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],input=json.dumps(data).encode())
        results.update(json.loads(raw))
        print('profile',i,flush=True)
    data = dict(views=VIEWS,inputs=inputs,frames=results)
    (out/'visibility.json').write_text(json.dumps(data,indent=2,allow_nan=False))


if __name__=='__main__':
    review(Path(sys.argv[1]))
