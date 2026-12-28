"""Cassandra pilot. Only Stage 1 and the installed robe texture feed the repair."""
from dataclasses import replace
from datetime import datetime
import base64
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

import numpy as np
from scipy.ndimage import maximum_filter
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree

from assets import ROOT, NifFile, fixture, osd_records, project, weights
from bodyslide import slider_groups
from cassandra import cutout
from geometry import edges, lengths
from imperial import dense, encode, export, seams
from stage1 import audit, files
from surface_map import bind

GROUP = 'DV Stage 2 - Cassandra'
CHEST = ('Breasts', 'BreastsNewSH', 'DoubleMelon')
REAR = ('BigButt', 'ChubbyButt', 'Butt')
DRIVERS = CHEST + REAR + ('Belly', 'ChubbyLegs', 'AppleCheeks', 'BigTorso')
LIMIT = .15  # maximum outward displacement per driver at unit weight
CALIBRATION = ((0,1), (1,1), (3,1), (1,0))  # case, gain, at actor 100


def load(source, cfg):
    item = json.loads((source/'build.json').read_text())['projects']['Cassandra']
    entry = item['output']
    hashes = {}
    body, (robe,) = project(entry,source/'mod',hashes)
    with NifFile(str(files(source/'mod',entry)[1])) as nif:
        shape, = [s for s in nif.shapes if s.name=='Robe']
        uv = np.array(shape.uvs)
        tex = Path(cfg['mods_root'])/'[NoDelete] Buxom Wench Yuriana Place Above Outputs'/shape.textures['Diffuse']
        mask = cutout(tex,shape.alpha_property.properties.threshold)
        hashes[tex.name] = hashlib.sha256(tex.read_bytes()).hexdigest()
    return item,body,robe,uv,mask,hashes


def unit(v):
    return v / np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-10)


def normals(vertices, faces):
    a,b,c = vertices[faces].transpose(1,0,2)
    area = np.cross(b-a,c-a)
    sums = np.zeros_like(vertices)
    for col in faces.T:
        np.add.at(sums,col,area)
    return unit(sums)


def samples(mesh, uv, mask):
    """Opaque vertex, triangle center and edge midpoint samples with their supports."""
    ids = np.arange(len(mesh.vertices))
    faces = mesh.faces[mesh.active]
    pairs = edges(faces)
    supports = np.vstack([np.repeat(ids[:,None],3,axis=1),faces,pairs[:,[0,1,1]]])
    bary = np.repeat([[1/3,1/3,1/3]],len(supports),axis=0)
    bary[len(ids)+len(faces):] = [.5,.5,0.]
    coords = np.einsum('ij,ijk->ik',bary,uv[supports])
    raw = np.frombuffer(base64.b64decode(mask['bits']),dtype='u1')
    alpha = np.unpackbits(raw,bitorder='little').reshape(mask['h'],mask['w'])
    xx,yy = np.floor(coords*[mask['w'],mask['h']]).astype(int).T
    # A two-texel border includes geometry supporting a visible cutout edge.
    visible = maximum_filter(alpha,5,mode='wrap')[yy%mask['h'],xx%mask['w']]>0
    return supports[visible],bary[visible],pairs


def contact(body, robe, uv, mask, poses):
    """Union of near-contact patches. Smooth only the correction mask and direction."""
    x = robe.vertices
    support,bary,pairs = samples(robe,uv,mask)
    ids = np.arange(len(x))
    left,right = np.vstack([pairs,cKDTree(x).query_pairs(1e-4,output_type='ndarray')]).T
    rows,cols = np.r_[ids,left,right],np.r_[ids,right,left]
    adj = coo_matrix((np.ones(len(rows)),(rows,cols))).tocsr()
    adj = adj.multiply(1/adj.sum(axis=1).A).tocsr()
    anchors = bind(body,x)
    direction = anchors @ normals(body.vertices,body.faces)
    risk = np.zeros(len(x))
    for w in poses:
        y = body.pose(w)
        points = np.einsum('ij,ijk->ik',bary,robe.pose(w)[support])
        nearest = bind(replace(body,vertices=y),points)
        n = normals(y,body.faces)
        direction += anchors @ n
        gap = np.sum((points-nearest@y)*unit(nearest@n),axis=1)
        # Fall off from full contact at -0.10 to no support beyond +0.20.
        need = np.clip((.20-gap)/.30,0,1)
        for col in support.T:
            np.maximum.at(risk,col,need)
    for _ in range(2):
        risk = np.maximum(risk,1.4*(adj@risk)).clip(0,1)
    return (adj@risk)[:,None]*unit(adj@direction)


def allowance(robe, field, drivers=DRIVERS):
    """Keep the original garment motion and add bounded room where each driver acts."""
    result = replace(robe,morphs=robe.morphs.copy())
    groups = seams(robe.vertices)
    for key in drivers:
        if key not in DRIVERS or key not in robe.morphs:
            raise ValueError(f'Unexpected Cassandra driver {key}')
        original = dense(robe,key)
        magnitude = np.linalg.norm(original,axis=1,keepdims=True)
        change = field * LIMIT * np.sqrt(np.minimum(1.,magnitude))
        for group in groups:
            change[group] = change[group].mean(0)
        result.morphs[key] = encode(original+change)
    return result


def checks(cfg, before, after):
    pairs = edges(before.faces)
    rest = lengths(before.vertices,pairs)
    split = np.array([(g[0],i) for g in seams(before.vertices) for i in g[1:]],dtype=int).reshape(-1,2)
    modified = np.zeros(len(before.vertices),bool)
    for k in DRIVERS:
        delta = np.linalg.norm(dense(after,k)-dense(before,k),axis=1)
        assert delta.max() <= LIMIT+1e-6
        modified |= delta>1e-6
    rows = []
    for i,c in enumerate(cfg['cases']):
        for a in (0,.5,1):
            for t in [j/10 for j in range(11)]+([-1,-.5] if i<2 else []):
                w = weights(c,a,t)
                v,y = before.pose(w),after.pose(w)
                gap = lengths(y,split).max(initial=0)
                assert np.isfinite(y).all() and gap < .001
                ext = [float((lengths(q,pairs)-2*rest).max()) for q in (v,y)]
                rows.append(dict(case=i,actor=a,gain=t,seam_gap=float(gap),edge_excess=ext,
                                 max_edit=float(np.linalg.norm(y-v,axis=1).max())))
    return dict(vertices_changed=int(modified.sum()),total_vertices=len(modified),poses=rows)


def build(source,out):
    cfg = fixture('inputs.json')
    item,body,robe,uv,mask,hashes = load(source,cfg)
    field = contact(body,robe,uv,mask,[weights(cfg['cases'][i],1,t) for i,t in CALIBRATION])
    edited = allowance(robe,field)
    dest = out/'mod'
    src = item['source']
    mods = Path(cfg['mods_root'])
    saved,repairs = export(src,mods,dest,[body,edited],prefix='DV Stage 2 - ',
                           defaults=item['defaults'],zap_defaults=item['zaps'])
    _,after = audit(mods,src,dest,saved,item['zaps'],[body,edited])
    # Compare the serialized files with Stage 1, including auxiliary and UV data.
    original = files(source/'mod',item['output'])[1]
    node,nif = files(dest,saved)
    assert original.read_bytes()==nif.read_bytes()
    baseline,output = (osd_records(p.with_suffix('.osd')) for p in [original,nif])
    touched = {d.get('name') for s in node.findall('Slider') if s.get('name') in DRIVERS
               for d in s.findall('Data') if d.get('target')==robe.name}
    assert list(baseline)==list(output) and len(touched)==len(DRIVERS)
    assert {k for k,v in output.items() if v.tobytes()!=baseline[k].tobytes()}==touched
    stats = checks(cfg,robe,after[0])
    groups = slider_groups(GROUP,[saved['slider_set']],cfg['preset_compat_groups'])
    folder = dest/'CalienteTools/BodySlide/SliderGroups'
    folder.mkdir()
    groups.write(folder/(GROUP+'.xml'),encoding='utf-8',xml_declaration=True)
    report = dict(output=saved,source=source.name,inputs=hashes,drivers=DRIVERS,
                  limit=LIMIT,calibration=CALIBRATION,invalid_rows=repairs,**stats)
    (out/'build.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    archive = shutil.make_archive(str(out/GROUP),'zip',dest)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for f in dest.rglob('*'):
            if f.is_file():
                assert z.read(f.relative_to(dest).as_posix())==f.read_bytes()
    print(stats['vertices_changed'],'vertices,',len(stats['poses']),'poses')


if __name__=='__main__':
    out = ROOT/'reports'/('stage2_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(Path(sys.argv[1]),out)
