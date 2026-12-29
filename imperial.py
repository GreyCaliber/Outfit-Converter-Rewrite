"""Standalone, staged TEWOBA pilot with read-only BodySlide preferences."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import struct
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from assets import ROOT, NifFile, fixture, osd_records, project, weights, external_osd, clean_data, transform_record
from geometry import edges
from bodyslide import read_choices, resolve_zaps, slider_groups


DTYPE = np.dtype([('idx', '<u2'), ('xyz', '<f4', 3)])


def encode(field):
    if not np.isfinite(field).all() or len(field) > 65535:
        raise ValueError('Invalid displacement field')
    ids = np.flatnonzero(np.any(np.abs(field) > 1e-7, axis=1))
    r = np.empty(len(ids), dtype=DTYPE)
    r['idx'], r['xyz'] = ids, field[ids]
    return r


def write_osd(path, records):
    """Maintain original ordering, full float32 payloads and explicit zero vectors."""
    with path.open('xb') as f:
        f.write(struct.pack('<4sII', b'\x00DSO', 1, len(records)))
        for k, r in records.items():
            name = k.encode('utf8')
            if len(name) > 255:
                raise ValueError(f'OSD record name too long: {k}')
            if r.dtype != DTYPE:
                raise TypeError(k)
            f.write(struct.pack('B', len(name)) + name + struct.pack('<H', len(r)))
            f.write(r.tobytes())


def inputs(cfg):
    for e in cfg['outfits']:
        if e['osp'].startswith('TEWOBA Replacer (3BA)/'):
            yield e


def binding(source, vertices, k=10, radius=.45):
    dist, idx = cKDTree(source).query(vertices, k=min(k, len(source)))
    w = 1 / (radius**2 + dist**2)**1.5
    w /= w.sum(axis=1, keepdims=True)
    return csr_matrix((w.ravel(), idx.ravel(), np.arange(len(vertices)+1)*w.shape[1]),
                      shape=(len(vertices), len(source)))


def dense(m, name):
    field = np.zeros_like(m.vertices)
    if name in m.morphs:
        r = m.morphs[name]
        field[r['idx']] = r['xyz']
    return field


def transfer(ref, body, garments):
    """Transfer missing body controls through the outfit's own embedded body."""
    # Near-exact coincidences dominate on the two different 3BA topologies.
    to_body = binding(ref.vertices, body.vertices, 5, .001)
    to_cloth = [binding(body.vertices, m.vertices) for m in garments]
    selected = [k for k in ref.morphs if k not in body.morphs and
                (k.startswith(('SSBBW', 'Giant belly', 'BVore', 'StruggleSlider'))
                 or k in {'BubbleButt', 'Vore prey belly', 'FatBelly'})]
    for name in selected:
        on_body = to_body @ dense(ref, name)
        body.morphs[name] = encode(on_body)
        for m, mapping in zip(garments, to_cloth):
            if name not in m.morphs:
                r = encode(mapping @ on_body)
                if len(r):
                    m.morphs[name] = r
    return selected


def neighborhoods(vertices, sigma):
    """Positive spatial averaging connects UV duplicates and close shell layers."""
    tree = cKDTree(vertices)
    d = tree.sparse_distance_matrix(tree, 2.8*sigma, output_type='coo_matrix')
    d.data = np.exp(-.5*(d.data/sigma)**2)
    mat = d.tocsr()
    return mat.multiply(1 / mat.sum(axis=1).A).tocsr()


def skin_surface(body, w):
    xyz = body.pose(w)
    f = body.faces[body.active]
    a, b, c = xyz[f].transpose(1, 0, 2)
    normals = np.cross(b-a, c-a)
    n = np.zeros_like(xyz)
    for ids in f.T:
        np.add.at(n, ids, normals)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
    return cKDTree(xyz), n


def strap_path(m, posed, body, surface, fittings):
    """Fit rings along the convex chest silhouette, preserving section width.

    The Imperial strap has four cross-sections on each side between its rear
    clasp and the span across the fittings. Only apply to that topology.
    """
    v = m.vertices
    signature = hashlib.sha256(m.faces.astype('<i4').tobytes()+v.astype('<f4').tobytes()).hexdigest()
    if signature != 'd4cf443a9467e7c0270d14210126126fc540afb5e6aba854674e655b9fe6420a':
        raise ValueError('Unexpected Imperial strap topology')
    tree, _ = surface
    base = body.vertices
    # Planes tangent to the posed breast surface prevent long straight edges
    # between sections from taking a shortcut through it.
    angle = np.deg2rad([0, 51, 93, 128, 158])
    normals = np.stack([np.sin(angle), np.cos(angle)],axis=1)
    rings = [
        [[12,13,21,24],[10,11,20,25],[8,9,19,26],[6,7,18,27]],
        [[60,61,69,71],[57,58,68,73],[56,59,67,74],[54,55,66,75]]
    ]
    goal = posed.copy()
    mid = [14,15,22,23,62,63,70,72]
    center = []
    for sign, side in zip((-1,1), rings):
        band = ((base[:,0]*sign>0)&(base[:,0]*sign<11.5)&(base[:,1]>0)&
                (np.abs(base[:,2]-v[mid,2].mean())<7))
        cloud = tree.data[band,:2] * [sign,1]
        support = (cloud @ normals.T).max(axis=0)+.28
        cap = fittings[fittings[:,0]*sign>0]
        for j,ids in enumerate(side):
            corner = np.linalg.solve(normals[j:j+2],support[j:j+2])*[sign,1]
            z = posed[ids,2].mean()
            if j==0:
                # The band is behind the fitting. The front corner is the
                # attachment, not a clearance point on the naked body.
                corner[0] = cap[:,0].mean()
                corner[1] = min(cap[:,1].max()-.98,support[0]-.72)
                z = cap[:,2].mean()+.18
                center.append([0,support[0]+1.15,z+.22])
            if j==1:
                corner[1] += .65
            if j in (2,3):
                # Use the local height of the wrap. The widest point on
                # the side of the chest can be well below the rear band.
                side_height = tree.data[band,2]
                local = cloud @ normals[j:j+2].T - .07*np.abs(side_height[:,None]-z)
                fitted = local.max(axis=0)+.28
                corner = np.linalg.solve(normals[j:j+2], fitted)*[sign,1]
            # Translate a cross-section as a unit. Preserve a fraction of the
            # authored change in height without shearing its side walls.
            local = v[ids]-v[ids].mean(0)
            local[:,2] += .19*(posed[ids,2]-posed[ids,2].mean()-local[:,2])
            local[:,2] *= 1+np.clip((support[0]-10)/80,0,.4)
            goal[ids] = local + [*corner,z]
    goal[mid] = v[mid]-v[mid].mean(0)+np.mean(center,axis=0)
    goal[mid,2] += (v[mid,2]-v[mid,2].mean())*np.clip((goal[mid,1].mean()-10)/38,0,.95)
    return goal


def panel_clearance(mesh, xyz, smooth, surface, rounds=6):
    """Project contact samples on broad faces back onto all their incident corners."""
    f = mesh.faces
    pairs = edges(f)
    ids = np.concatenate((f, pairs[:,[0,1,1]], pairs[:,[0,0,1]]))
    # The maximum required motion in each direction protects against a
    # single buried long edge being diluted by its other clear neighbors.
    skirt = mesh.name=='Skirt'
    for _ in range(rounds):
        points = xyz[ids].mean(1)
        margin = .38 if skirt else .24
        if skirt:
            # Cover the interiors of the broadest expanded panels.
            corners = xyz[ids]
            radius = np.linalg.norm(corners-points[:,None,:],axis=2).max(axis=1)
            margin += np.clip((radius-4)*.09,0,.55)
        pushes = correction(surface, points, margin)
        if skirt:
            for i in range(3):
                extra = correction(surface,(points[:len(f)]+xyz[f[:,i]])*.5,margin[:len(f)])
                prev = pushes[:len(f)]
                use = (extra**2).sum(1) > (prev**2).sum(1)
                prev[use] = extra[use]
        plus = np.zeros_like(xyz)
        minus = np.zeros_like(xyz)
        for col in ids.T:
            np.maximum.at(plus, col, pushes)
            np.minimum.at(minus, col, pushes)
        step = plus + minus
        if not skirt:
            # The body is open at the neck. Do not push the collar rim
            # toward an artificial surface across that opening.
            dz = np.ptp(mesh.vertices[:,2])
            depth = (mesh.vertices[:,2].max()-mesh.vertices[:,2])/dz
            step *= np.clip(3*depth-1,0,1)[:,None]
        xyz += .8*(smooth @ step) + .2*step
    return xyz


def correction(surface, xyz, margin=.15):
    """Estimate a smooth displacement from nearby outward-facing tangent planes."""
    tree, normals = surface
    d, i = tree.query(xyz, k=6)
    delta = xyz[:, None] - tree.data[i]
    signed = np.einsum('ijk,ijk->ij', delta, normals[i])
    weights = 1 / (.08 + d*d)**2
    weights /= weights.sum(axis=1, keepdims=True)
    distance = np.sum(signed*weights, axis=1)
    direction = np.einsum('ij,ijk->ik', weights, normals[i])
    return direction * np.clip(margin-distance, 0, 1.2)[:, None]


def calibration(cfg):
    samples = []
    for case in cfg['cases'][:4]:
        for actor in (0, 1):
            for t in (0, .5, 1):
                w = weights(case, actor, t)
                if w not in samples:
                    samples.append(w)
    return samples


def seams(v):
    """Return groups of coincident rest vertices, including split UVs."""
    pairs = cKDTree(v).query_pairs(1e-4,output_type='ndarray')
    if not len(pairs):
        return []
    graph = csr_matrix((np.ones(len(pairs)),pairs.T),shape=(len(v),len(v)))
    _, labels = connected_components(graph, directed=False)
    return [np.flatnonzero(labels==i) for i in np.unique(labels[pairs[:,0]])]


def fit(m, samples, surfaces, body, fittings=None, *, drivers=None, adjust=None, ridge=.10):
    """One set of shared morphs per piece. Fit spatially coherent pose corrections."""
    allowed = sorted(set(m.morphs).intersection(set().union(*samples)) -
                     {'CBPC','AnkleSize','WristSize','NeckSeam'})
    if drivers is not None:
        allowed = [k for k in allowed if k in drivers]
    if not allowed:
        return
    coeff = np.array([[w.get(k, 0) for k in allowed] for w in samples])
    # Penalize cancellation between strongly correlated sliders.
    pinv = np.linalg.solve(coeff.T @ coeff + ridge*np.eye(len(allowed)), coeff.T)
    radius = {'T1-nips':.38, 'T1-strap':.9, 'Cloak-main':1.1, 'Gorget':1.1,
              'Abs':.85,'Skirt':1.1}.get(m.name, .64)
    smooth = neighborhoods(m.vertices, radius)
    corrections = []
    lower = (body.vertices[:,2] < 87) & (np.abs(body.vertices[:,0])<19)
    for w, surface in zip(samples, surfaces):
        posed = m.pose(w)
        motion = posed - m.vertices
        goal = m.vertices + smooth @ motion
        if m.name == 'Skirt':
            surface = (cKDTree(surface[0].data[lower]),surface[1][lower])
        for _ in range(4):
            step = correction(surface, goal)
            goal += .9*(smooth @ step)
        if m.name=='T1-nips':
            # Give the central boss clearance for the band underneath.
            for side in (-1,1):
                use = m.vertices[:,0]*side>0
                patch = goal[use]
                span = np.ptp(patch,axis=0)
                r2 = np.sum(((patch[:,[0,2]]-patch[:,[0,2]].mean(0))/span[[0,2]])**2,axis=1)
                goal[use,1] += np.exp(-r2*11)*min(1.15,span[0]*.11)
        if m.name=='T1-strap':
            goal = strap_path(m, goal, body, surface, fittings.pose(w))
        if m.name in ('Skirt','Cloak-main','Gorget'):
            goal = panel_clearance(m,goal,smooth,surface,9 if m.name=='Skirt' else 6)
        if m.name in ('Cloak-main','Gorget','Cloak-upper'):
            depth = (m.vertices[:,2].max()-m.vertices[:,2])/np.ptp(m.vertices[:,2])
            goal = posed + (goal-posed)*np.clip(3*depth-.74,0,1)[:,None]
        if adjust is not None:
            goal = adjust(m,w,posed,goal)
        corrections.append((goal-posed).ravel())
    update = (pinv @ np.asarray(corrections)).reshape(len(allowed), -1, 3)
    for group in seams(m.vertices):
        update[:,group] = update[:,group].mean(axis=1,keepdims=True)
    for k, change in zip(allowed, update):
        m.morphs[k] = encode(dense(m,k) + change)


def sanitize(records, tree, sizes):
    """Only discard nonexistent vertices. A stale whole-shape zap must stay whole."""
    result = {}
    for slider in tree.findall('Slider'):
        for data in slider.findall('Data'):
            _, key = data.text.rsplit('\\', 1)
            n = sizes[data.get('target')]
            record = records[key]
            valid = record['idx'] < n
            if not valid.all():
                kept = record[valid]
                if slider.get('zap') == 'true' and not np.array_equal(np.sort(kept['idx']),np.arange(n)):
                    raise ValueError(f'Ambiguous partial zap {key}')
                result[key] = int((~valid).sum())
                records[key] = kept
    return result


def local_records(mods,node,src,*,external=None):
    """Bundle only the referenced external records alongside the local OSD."""
    clean_data(node)
    data = node.findall('Slider/Data')
    filename, = {d.text.split(chr(92))[0] for d in data if d.get('local')=='true'}
    records = osd_records(src/filename)
    folders = {s.get('target'):s.get('DataFolder') for s in node.findall('Shape')}
    cache = {}
    if external is None:
        external = {}
    for d in data:
        if d.get('local')=='true':
            continue
        file,key = d.text.rsplit(chr(92),1)
        rel = Path('CalienteTools/BodySlide/ShapeData')/folders[d.get('target')]/file
        if rel not in cache:
            if rel not in external:
                external[rel] = external_osd(mods,rel)
            cache[rel] = osd_records(external[rel])
        record = cache[rel][key]
        if key in records and not np.array_equal(records[key],record):
            raise ValueError(f'External OSD name conflict {key}')
        records[key] = record
        d.text = filename+chr(92)+key
        d.set('local','true')
    return filename,records


def export(entry, mods, dest, meshes, *, prefix='Rewrite - ', zap_defaults=None, defaults=None,
           external=None, split_sets=False):
    osp = mods/entry['osp']
    xml = ET.parse(osp)
    node, = [s for s in xml.getroot().findall('SliderSet') if s.get('name')==entry['slider_set']]
    for other in xml.getroot().findall('SliderSet'):
        if other is not node:
            xml.getroot().remove(other)
    name = prefix + entry['slider_set']
    node.set('name',name)
    src = osp.parents[1]/'ShapeData'/node.findtext('DataFolder')
    # Stable within the pack even when worker boundaries or manifest order change.
    tag = hashlib.sha256(entry['slider_set'].casefold().encode()).hexdigest()[:16]
    stem = prefix + ('set-'+tag if entry.get('unique_folder') else src.name)
    node.find('DataFolder').text = stem
    original = src/node.findtext('SourceFile')
    target = dest/'CalienteTools/BodySlide'
    folder = target/'ShapeData'/stem
    folder.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(original,folder/original.name)
    with NifFile(str(original)) as nif:
        sizes = {sh.name:len(sh.verts) for sh in nif.shapes}
    filename,records = local_records(mods,node,src,external=external)
    osd = src/filename
    repairs = sanitize(records,node,{s.get('target'):sizes[s.text] for s in node.findall('Shape')})
    sliders = {s.get('name'):s for s in node.findall('Slider')}
    for key, (small, big) in (defaults or {}).items():
        sliders[key].attrib.update(small=small, big=big)
    for key, enabled in (zap_defaults or {}).items():
        if key in sliders and sliders[key].get('zap') == 'true':
            sliders[key].attrib.update(small='100' if enabled else '0', big='100' if enabled else '0')
    for mesh in meshes:
        for k, r in mesh.morphs.items():
            if k not in sliders:
                sliders[k] = ET.SubElement(node, 'Slider', name=k, invert='false', small='0', big='0')
            d = next((x for x in sliders[k].findall('Data') if x.get('target')==mesh.name), None)
            if d is None:
                key = mesh.name+k
                if key in records:
                    raise ValueError(f'OSD name conflict {key}')
                d = ET.SubElement(sliders[k],'Data',name=key,target=mesh.name,local='true')
                d.text = osd.name+'\\'+key
            key = d.text.rsplit('\\',1)[1]
            if mesh.to_global is not None:
                if key in records and np.array_equal(transform_record(records[key],mesh.to_global),r):
                    continue
                r = transform_record(r,np.linalg.inv(mesh.to_global))
            records[key] = r
    write_osd(folder/osd.name,records)
    # One OSP may contain dozens of independent sets sharing a ShapeData folder.
    filename = original.with_suffix('.osp').name if split_sets else osp.name
    if entry.get('unique_osp'):
        filename = 'set-'+tag+'.osp'
    path = target/'SliderSets'/(prefix+filename)
    path.parent.mkdir(parents=True,exist_ok=True)
    ET.indent(xml,space='    ')
    xml.write(path,encoding='utf-8',xml_declaration=True)
    readback = osd_records(folder/osd.name)
    if list(readback)!=list(records) or any(not np.array_equal(readback[k], v) for k,v in records.items()):
        raise ValueError('OSD round trip failed')
    saved = dict(osp=path.relative_to(dest).as_posix(), slider_set=name)
    if entry.get('body_source'):
        saved['standalone'] = True
    if 'body_target' in entry:
        saved['body_target'] = entry['body_target']
    return saved, repairs


def build(out):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes = {}
    choices = read_choices(mods, hashes)
    ref, _ = project(cfg['reference'],mods,hashes)
    samples = calibration(cfg)
    results = []
    for entry in inputs(cfg):
        print(entry['slider_set'], flush=True)
        source = entry['slider_set']
        zaps = resolve_zaps(choices, source, 'Rewrite - ' + source)
        body, cloth = project(entry,mods,hashes,invalid_rows={},choices=zaps)
        added = transfer(ref, body, cloth)
        surfaces = [skin_surface(body,w) for w in samples]
        fittings, = [m for m in cloth if m.name=='T1-nips']
        for m in sorted(cloth,key=lambda m:m.name=='T1-strap'):
            fit(m, samples, surfaces, body, fittings)
        saved, repairs = export(entry, mods, out/'mod', [body]+cloth)
        check, garments = project(saved, out/'mod', {},choices=zaps)
        for before, after in zip([body]+cloth, [check]+garments, strict=True):
            if (before.name != after.name or not np.array_equal(before.faces,after.faces)
                    or not np.array_equal(before.active, after.active)):
                raise ValueError('Readback shape mismatch')
            for w in samples:
                if not np.allclose(before.pose(w),after.pose(w),rtol=0,atol=1e-6):
                    raise ValueError(f'Readback drift on {before.name}')
        results.append(dict(source=entry,output=saved,added=added,invalid_indices_removed=repairs,
                            saved_zaps=zaps, visible_faces={m.name:int(m.active.sum()) for m in garments}))
    if len(results)!=2:
        raise ValueError('Expected both TEWOBA pilot outfits')
    groups = slider_groups('DV Rewrite - Imperial', [r['output']['slider_set'] for r in results],
                           cfg['preset_compat_groups'])
    location = out/'mod/CalienteTools/BodySlide/SliderGroups'
    location.mkdir()
    groups.write(location/'DV Rewrite - Imperial.xml',encoding='utf-8',xml_declaration=True)
    (out/'build.json').write_text(json.dumps(dict(projects=results,inputs=hashes),indent=2),encoding='utf8')
    shutil.make_archive(str(out/'DV Rewrite - Imperial'),'zip',out/'mod')


if __name__ == '__main__':
    out = ROOT/'reports'/('imperial_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(out)
