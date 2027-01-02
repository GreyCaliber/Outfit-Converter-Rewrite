"""Compare three saved Imperial projects with common zaps and cameras."""
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

from assets import ROOT, NifFile, fixture, project, weights
from cassandra import pack
from stage1 import files

VIEWS = dict(front=(0,0),side=(90,0),rear=(180,0),quarter=(45,0),under=(-35,-22),collar=(0,23))
LABELS = ('stage1','stage2','rewrite')


def load(out,label,report,mods,hashes):
    source = out.parent/report['source']
    base = json.loads((source/'build.json').read_text())['projects'][label]
    item = report['projects'][label]
    rewrite = dict(osp='CalienteTools/BodySlide/SliderSets/Rewrite - '+Path(base['source']['osp']).name,
                   slider_set='Rewrite - '+base['source']['slider_set'])
    groups = []
    for root,entry,key in [(source/'mod',base['output'],'stage1'),(out/'mod',item['output'],'stage2'),
                           (mods/'[NoDelete] DV Rewrite - Imperial',rewrite,'rewrite')]:
        assets = {}
        b,cloth = project(entry,root,assets,choices=item['zaps'])
        hashes.setdefault(key,{}).update(assets)
        groups.append({'Body':b,**{m.name:m for m in cloth}})
        if key=='stage1':
            if any(report['inputs'][name]!=digest for name,digest in assets.items()):
                raise ValueError('Stage 1 changed')
            with NifFile(str(files(root,entry)[1])) as nif:
                sided = {s.name:bool(s.shader.properties.Shader_Flags_2 & 16) for s in nif.shapes}
                if any(s.alpha_property for s in nif.shapes):
                    raise ValueError('Check Imperial texture masks')
    for other in groups[1:]:
        assert other.keys()==groups[0].keys()
        for name,m in groups[0].items():
            o = other[name]
            assert (np.array_equal(m.vertices,o.vertices) and np.array_equal(m.faces,o.faces)
                    and np.array_equal(m.active,o.active)),name
    return groups,sided


def viewer(out,label,cfg,groups,sided):
    poses = [weights(c,a,t) for c in cfg['cases'] for a in (0,1) for t in (0,1)]
    poses += [weights(c,a,-1) for c in cfg['cases'][:2] for a in (0,1)]
    parts = []
    for name,m in groups[0].items():
        frames = [[pack(g[name].pose(w)) for w in poses] for g in groups]
        if name=='Body':
            assert frames[0]==frames[1]
        parts.append(dict(name=name,rest=pack(m.vertices),faces=pack(m.faces,'<u2'),zaps=m.zaps,
                          frames=frames,double=sided[m.name],
                          active=None if m.active.all() else pack(m.faces[m.active],'<u2')))
    template = (ROOT/'stage1_view.html').read_text(encoding='utf8')
    page = template.replace('OUTFIT','Imperial '+label).replace('/*MODEL*/',
                        json.dumps(dict(parts=parts,imperial=True),separators=(',',':')))
    (out/(label+'.html')).write_text(page,encoding='utf8')


def compare(cfg,groups,sided):
    body = groups[0]['Body']
    pieces = [dict(name=k,faces=pack(m.faces[m.active],'<u2'),double=sided[k])
              for k,m in groups[0].items() if k!='Body' and m.active.any()]
    result = {}
    for i,c in enumerate(cfg['cases']):
        frames = {}
        for a in (0,.5,1):
            for t in [0,.5,1]+([-1] if i<2 else []):
                w = weights(c,a,t)
                variants = {key:{p['name']:pack(g[p['name']].pose(w)) for p in pieces}
                            for key,g in zip(LABELS,groups,strict=True)}
                variants['rewrite_common'] = variants['rewrite'].copy()
                variants['rewrite']['body'] = pack(groups[2]['Body'].pose(w))
                frames[f'{i}/{a}/{t}'] = dict(body=pack(body.pose(w)),garments=variants)
        job = dict(size=480,body=pack(body.faces[body.active],'<u2'),pieces=pieces,views=VIEWS,frames=frames)
        raw = subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],input=json.dumps(job).encode())
        result.update(json.loads(raw))
    return result


def summarize(scores):
    """Average per-view projected armor area hidden by skin within two units."""
    ratios = {}
    for pose,views in scores.items():
        for angle,variants in views.items():
            for key,pieces in variants.items():
                area = sum(p['area'] for p in pieces.values())
                near = sum(p['near'] for p in pieces.values())
                ratios.setdefault(key,[]).append((100*near/area,pose,angle))
    result = {}
    for key,samples in ratios.items():
        worst,pose,angle = max(samples)
        result[key] = dict(views=len(samples),mean_percent=float(np.mean([s[0] for s in samples])),
                           worst_percent=worst,pose=pose,angle=angle)
    return result


def review(out):
    cfg = fixture('inputs.json')
    report = json.loads((out/'build.json').read_text())
    hashes = {}
    summary = {}
    for label in ('Light','Medium'):
        groups,sided = load(out,label,report,Path(cfg['mods_root']),hashes)
        viewer(out,label,cfg,groups,sided)
        print(label,'viewer ready',flush=True)
        scores = compare(cfg,groups,sided)
        summary[label] = summarize(scores)
        (out/(label+'.json')).write_text(json.dumps(scores,allow_nan=False))
    (out/'comparison.json').write_text(json.dumps(dict(inputs=hashes,views=VIEWS,summary=summary),indent=2))


if __name__=='__main__':
    review(Path(sys.argv[1]))
