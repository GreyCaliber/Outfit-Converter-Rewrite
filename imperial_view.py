"""Create a local comparison from saved output. DV Bench is a read-only comparator."""
import base64
import json
from pathlib import Path
import sys
import numpy as np
from assets import ROOT, fixture, project, weights
from bodyslide import read_choices, resolve_zaps


def pack(array, kind='<f4'):
    return base64.b64encode(np.asarray(array,dtype=kind).tobytes()).decode('ascii')


def models(out, cfg, item, zaps):
    mods = Path(cfg['mods_root'])
    entry = item['source']
    folder = mods/'[NoDelete] DV Bench Preview/CalienteTools/BodySlide/SliderSets'
    osp, = folder.glob('*TEWOBA*'+Path(entry['osp']).name)
    previous = dict(osp=osp.relative_to(mods).as_posix(), slider_set=entry['slider_set'])
    for root, e in [(mods, entry), (mods, previous), (out/'mod',item['output'])]:
        issues = {} if root == mods else None
        body, cloth = project(e,root,{},invalid_rows=issues,choices=zaps)
        yield [body,*cloth]


def render(out):
    cfg = fixture('inputs.json')
    records = json.loads((out/'build.json').read_text())['projects']
    hashes = {}
    choices = read_choices(Path(cfg['mods_root']), hashes)
    review = {}
    for item in records:
        label = 'Light' if 'Light' in item['source']['slider_set'] else 'Medium'
        data = []
        zaps = resolve_zaps(choices,item['source']['slider_set'],item['output']['slider_set'])
        review[label] = dict(choices=zaps,visible_faces={})
        for group in zip(*models(out,cfg,item,zaps), strict=True):
            m = group[0]
            if any(g.name!=m.name or not np.array_equal(g.faces,m.faces) or
                   not np.array_equal(g.active,m.active) or
                   not np.array_equal(g.vertices,m.vertices) for g in group):
                raise ValueError('Non-matching mesh '+m.name)
            frames = [[pack(g.pose(weights(c,a,t))) for c in cfg['cases'] for a in [0,1] for t in [0,1]]
                      for g in group]
            review[label]['visible_faces'][m.name] = int(m.active.sum())
            active = None if m.active.all() else pack(m.faces[m.active],'<u2')
            data.append(dict(name=m.name,faces=pack(m.faces,'<u2'),active=active,
                             zaps=m.zaps,rest=pack(m.vertices),frames=frames))
        template = (ROOT/'imperial_view.html').read_text(encoding='utf8')
        page = template.replace('/*DATA*/',json.dumps(data,separators=(',',':'))).replace('ARMOR',label)
        (out/(label+'.html')).write_text(page,encoding='utf8')
    (out/'viewer_zaps.json').write_text(json.dumps(dict(inputs=hashes,projects=review),indent=2))


if __name__=='__main__':
    render(Path(sys.argv[1]))
