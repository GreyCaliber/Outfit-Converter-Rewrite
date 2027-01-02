"""Build static exterior viewers from the saved Stage 1 files."""
from pathlib import Path
import json
import sys
import numpy as np

from assets import ROOT, fixture, weights, project, NifFile
from cassandra import cutout, pack
from stage1 import files, stats, error
from surface_map import bind


def render(out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    manifest = json.loads((out/'build.json').read_text())
    hashes = {}
    ref,_ = project(cfg['reference'],mods,hashes)
    # Endpoints interpolate linearly on both axes. Gain/loss are separate segments.
    poses = [weights(case,a,t) for case in cfg['cases'] for a in (0,1) for t in (0,1)]
    poses += [weights(case,a,-1) for case in cfg['cases'][:2] for a in (0,1)]
    def frames(m):
        return [pack(m.pose(w)) for w in poses]
    def geometry(m):
        return dict(rest=pack(m.vertices),faces=pack(m.faces,'<u2'),
                    active=None if m.active.all() else pack(m.faces[m.active],'<u2'))
    full = dict(**geometry(ref),frames=frames(ref))
    comparison = {}
    template = (ROOT/'stage1_view.html').read_text(encoding='utf8')
    for label,item in manifest['projects'].items():
        e = item['source']
        body,cloth = project(e,mods,hashes,invalid_rows={},choices=item['zaps'])
        after,converted = project(item['output'],out/'mod',{},choices=item['zaps'])
        reverse = bind(after,ref.vertices,snap=.001)
        comparison[label] = {}
        for i,case in enumerate(cfg['cases']):
            w = weights(case,1,1)
            dv = ref.pose(w)-ref.vertices
            comparison[label][str(i)] = {
                name:stats(error(reverse@(m.pose(w)-m.vertices),dv))
                for name,m in [('source',body),('stage1',after)]}
        if any(manifest['inputs'].get(k)!=v for k,v in hashes.items()):
            raise ValueError('Source changed after export')
        data = dict(parts=[],ref=full)
        with NifFile(str(files(mods,e)[1])) as nif:
            for m,new in zip([body,*cloth],[after,*converted],strict=True):
                if (m.name!=new.name or not np.array_equal(m.faces,new.faces)
                    or not np.array_equal(m.vertices,new.vertices) or not np.array_equal(m.active,new.active)):
                    raise ValueError('Mismatched comparison topology or zaps')
                shape, = [s for s in nif.shapes if s.name==m.name]
                part = dict(**geometry(m),name='Body' if m is body else m.name,
                            frames=[frames(m),frames(new)],zaps=m.zaps,
                            double=bool(shape.shader.properties.Shader_Flags_2 & 16))
                if shape.alpha_property:
                    texture = mods/'[NoDelete] Buxom Wench Yuriana Place Above Outputs'/shape.textures['Diffuse']
                    part.update(uv=pack(shape.uvs),mask=cutout(texture,shape.alpha_property.properties.threshold))
                data['parts'].append(part)
        title = 'Cassandra' if label=='Cassandra' else 'Imperial '+label
        page = template.replace('OUTFIT',title).replace('/*MODEL*/',json.dumps(data,separators=(',',':')))
        (out/(label+'.html')).write_text(page,encoding='utf8')
        print(label,flush=True)
    (out/'reference_check.json').write_text(json.dumps(comparison,indent=2,allow_nan=False))


if __name__=='__main__':
    render(Path(sys.argv[1]))
