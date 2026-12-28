"""Compare serialized Stage 2 and 3 with the same active pieces, body and cameras."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from assets import ROOT, NifFile, fixture, project, weights
from cassandra import pack, cutout
from stage1 import files
from stage3 import GIANT, PREY, SIDES

VIEWS = dict(front=(0,0),side=(80,0),quarter=(-42,0),under=(25,-45),rear=(165,-12))
COLLAR_VIEWS = dict(front=(0,30),left=(-57,9),right=(57,9),side=(76,7),opposite=(-76,7))


def scenarios(cfg):
    for i,c in enumerate(cfg['cases']):
        for a in (0,.5,1):
            for t in ([0,.5,1,-1] if i<2 else [0,.5,1]):
                yield f'preset/{i}/{a}/{t}',weights(c,a,t)
        if i==4:
            continue
        base = weights(c,1,1)
        for t in (0,.4,.7,1,1.5):
            for name,keys in [('giant',[GIANT]),('prey',[PREY]),('left',SIDES[:1]),
                              ('right',SIDES[1:]),('both',SIDES)]:
                yield f'{name}/{i}/{t}',{**base,**dict.fromkeys(keys,t)}
        yield f'lift/{i}/0.7',{**base,GIANT:.7,'Giant belly up':.4}
        for n in range(1,4):
            yield f'bump{n}/{i}/0.7',{**base,PREY:.7,'StruggleSlider'+str(n):.4}
            for side in 'LR':
                yield f'struggle{side}{n}/{i}/0.7',{**base,'BVore'+side:.7,'BVoreStruggle'+side+str(n):.4}


def review(out,label,item,cfg):
    base = out.parent/item['source']/'mod'
    inputs = {}
    body,before = project(item['baseline'],base,inputs,choices=item['zaps'])
    _,after = project(item['output'],out/'mod',inputs,choices=item['zaps'])
    with NifFile(str(files(base,item['baseline'])[1])) as nf:
        shapes = {s.name:s for s in nf.shapes}
        if label=='Cassandra':
            robe, = before
            s = shapes[robe.name]
            path = Path(cfg['mods_root'])/'[NoDelete] Buxom Wench Yuriana Place Above Outputs'/s.textures['Diffuse']
            params = dict(robe=pack(robe.faces[robe.active],'<u2'),uv=pack(s.uvs),
                          mask=cutout(path,s.alpha_property.properties.threshold))
        else:
            params = dict(pieces=[dict(name=m.name,faces=pack(m.faces[m.active],'<u2'),
                               double=bool(shapes[m.name].shader.properties.Shader_Flags_2 & 16))
                               for m in before if m.active.any()])
    results = {}
    poses = list(scenarios(cfg))
    versions = ('stage2','stage3')
    detail = item['output']['slider_set'].startswith('DV Stage 4b - ')
    views = COLLAR_VIEWS if detail else VIEWS
    offset = np.array([0.,16.,22.]) if detail else 0.
    if detail:
        versions = ('stage4','stage4b')
    if item['output']['slider_set'].startswith('DV Stage 4 - '):
        versions = ('stage3','stage4')
        plus = cfg['cases'][3]
        for t in (.38,.5,.625,.75,.875,1):
            base_pose = weights(plus,1,1)
            poses.extend([(f'sweep/actor/{t}',weights(plus,t,1)),(f'sweep/gain/{t}',weights(plus,1,t)),
                          (f'sweep/giant/{t}',{**base_pose,GIANT:t}),(f'sweep/prey/{t}',{**base_pose,PREY:t})])
    for start in range(0,len(poses),16):
        frames = {}
        for key,w in poses[start:start+16]:
            def posed(ms):
                pieces = {m.name:pack(m.pose(w)-offset) for m in ms if m.active.any()}
                return pieces['Robe'] if label=='Cassandra' else pieces
            frames[key] = dict(body=pack(body.pose(w)-offset),garments=dict(zip(versions,(posed(before),posed(after)))))
        job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,size=512,
                   span=44 if detail else 236,views=views,**params)
        raw = subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],input=json.dumps(job).encode())
        results.update(json.loads(raw))
    (out/(label+'.json')).write_text(json.dumps(results))
    bins = {}
    for key,row in results.items():
        kind,_,t = key.split('/')[:3]
        bucket = kind if kind in ('preset','sweep') else ('zero' if t=='0' else
                 'stress' if t=='1.5' else kind if kind in ('giant','prey','left','right','both') else 'mixed')
        for view,variants in row.items():
            for version,parts in variants.items():
                if detail:
                    parts = {'Cloak-main':parts['Cloak-main']}
                values = [parts] if label=='Cassandra' else list(parts.values())
                area = sum(p['area'] for p in values)
                if not area:
                    continue
                bins.setdefault(bucket,{}).setdefault(version,[]).append(
                    [100*sum(p[k] for p in values)/area for k in ('near','visible')])
    summary = {k:{v:np.mean(rows,axis=0).round(4).tolist() for v,rows in versions.items()}
               for k,versions in bins.items()}
    print(label,len(results),summary,flush=True)
    return dict(poses=len(results),summary=summary,inputs=inputs)


if __name__=='__main__':
    out = Path(sys.argv[1])
    report = json.loads((out/'build.json').read_text())
    cfg = fixture('inputs.json')
    checks = {k:review(out,k,item,cfg) for k,item in report['projects'].items()}
    detail = any(v['output']['slider_set'].startswith('DV Stage 4b - ') for v in report['projects'].values())
    (out/'comparison.json').write_text(json.dumps(dict(views=COLLAR_VIEWS if detail else VIEWS,metrics=['near_pct','visible_pct'],
                                                      checks=checks),indent=2))
