"""Read the pilot's unbuilt BodySlide inputs. No MO2 or Blender imports."""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np
from bodyslide import profile_file

ROOT = Path(__file__).resolve().parent
PILOT = ROOT / 'pilot'
sys.path.insert(0, str(ROOT / 'io_scene_nifly'))
from pyn.pynifly import NifFile


def fixture(name):
    return json.loads((PILOT / name).read_text(encoding='utf8'))


def source_identity(entry):
    """Fit options can differ when comparing reruns of the same project."""
    return {k:v for k,v in entry.items() if k not in ('calf_fit','accessory_fit','tunic_fit')}


def preset_case(cfg, role):
    """Resolve a configured preset case by role, falling back to profile/mode matching."""
    cases = cfg.get('cases', [])
    for case in cases:
        if case.get('role') == role:
            return case
    fallbacks = {
        'xl': ('bustier.json', 'add_winterweight'),
        'baphomet_xl': ('baphomet.json', 'add_winterweight'),
        'winter': ('bustier.json', 'interpolate_base_to_full'),
        'plus': ('baphomet.json', 'interpolate_base_to_full'),
    }
    target = fallbacks.get(role)
    if target:
        for case in cases:
            if (case.get('profile'), case.get('mode')) == target:
                return case
    return None


def blend(a, b, fraction):
    return {k: a.get(k, 0) * (1 - fraction) + b.get(k, 0) * fraction
            for k in sorted(a.keys() | b.keys())}


def pose_defaults(node, overrides=None):
    """Nonzero XYZ slider percentages in the OSP, including planned export edits."""
    overrides = overrides or {}
    result = {'small': {}, 'big': {}}
    for slider in node.findall('Slider'):
        if any(slider.get(k) == 'true' for k in ('zap', 'uv', 'clamp', 'invert')):
            continue
        name = slider.get('name')
        for i, size in enumerate(('small', 'big')):
            value = float(overrides[name][i] if name in overrides else slider.get(size, 0))
            if value:
                result[size][name] = value
    return result


def weights(case, actor, fraction, defaults=None):
    """Resolve each preset endpoint in percent, then return unit weights."""
    profile = fixture(case['profile'])
    if not (0 <= actor <= 1 and -1 <= fraction <= 1):
        raise ValueError('Invalid actor or Winterweight fraction')
    defaults = defaults or {}

    def preset(values):
        # Explicit zero overrides a default. Omission at one end is independent
        # of the other end, even when the other end supplies a preset value.
        small = {**defaults.get('small', {}), **values['small']}
        big = {**defaults.get('big', {}), **values['big']}
        return blend(small, big, actor)

    w = preset(profile['base'])
    if case['mode'] == 'add_winterweight':
        delta = fixture(case['delta'])['high' if fraction >= 0 else 'low']
        for k, value in delta.items():
            w[k] = w.get(k, 0) + fraction * value
    elif case['mode'] == 'interpolate_base_to_full' and fraction >= 0:
        w = blend(w, preset(profile['full']), fraction)
    else:
        raise ValueError('Unsupported case or loss on merged profile')
    return {k: v / 100 for k, v in w.items() if v}


def osd_records(path):
    # Keep raw indices, including entries with a zero vector in a zap.
    data = path.read_bytes()
    magic, version, count = struct.unpack_from('<4sII', data)
    if magic not in (b'\x00DSO', b'OSD\0') or version != 1:
        raise ValueError(f'Unsupported OSD header in {path}: {magic!r} v{version}')
    dtype = np.dtype([('idx', '<u2'), ('xyz', '<f4', 3)])
    pos = 12
    records = {}
    for _ in range(count):
        size = data[pos]
        name = data[pos+1:pos+1+size].decode('utf8')
        pos += size + 1
        n, = struct.unpack_from('<H', data, pos)
        pos += 2
        if name in records:
            raise ValueError(f'Duplicate {name} in {path}')
        records[name] = np.frombuffer(data, dtype=dtype, count=n, offset=pos)
        pos += n * dtype.itemsize
    if pos != len(data):
        raise ValueError(f'Trailing bytes in {path}')
    return records


@dataclass
class Mesh:
    name: str
    vertices: np.ndarray
    faces: np.ndarray
    morphs: dict = field(default_factory=dict)
    zaps: list = field(default_factory=list)
    to_global: np.ndarray = None
    active: np.ndarray = field(init=False)

    def __post_init__(self):
        self.active = np.ones(len(self.faces), dtype=bool)
        if self.faces.min() < 0 or self.faces.max() >= len(self.vertices):
            raise ValueError(f'Invalid triangles on {self.name}')

    def pose(self, w):
        v = self.vertices.copy()
        for name, rec in self.morphs.items():
            if name in w:
                v[rec['idx']] += rec['xyz'] * np.float64(w[name])
        return v

    def zap(self, name, indices):
        self.active &= ~np.isin(self.faces, indices).any(axis=1)
        self.zaps.append(name)


class MissingProvider(ValueError):
    pass


def external_osd(mods,rel):
    rel = Path(rel)
    if rel.anchor or '..' in rel.parts:
        raise ValueError(f'Invalid external OSD path {rel}')
    if (mods.parent/'ModOrganizer.ini').is_file():
        path = profile_file(mods,rel)
        if path is None:
            raise MissingProvider(f'No enabled external OSD for {rel} in the active MO2 profile')
        return path
    # Standalone fixtures have no profile or load order.
    matches = [d / rel for d in mods.iterdir() if (d / rel).is_file()]
    if len(matches) != 1:
        raise ValueError(f'Expected one external OSD for {rel}, got {matches}')
    return matches[0]


def skin_to_global(matrix,scale):
    """Row vectors multiply by R / scale to undo a global-to-skin transform."""
    r = np.asarray(matrix,dtype=float)
    if (r.shape!=(3,3) or not np.isfinite(r).all() or not np.isfinite(scale) or scale<=0
            or not np.allclose(r.T@r,np.eye(3),atol=1e-5) or np.linalg.det(r)<0):
        raise ValueError('Unsupported skin scale, shear or reflection')
    if scale!=1 or not np.allclose(r,np.eye(3),atol=1e-5):
        u,_,v = np.linalg.svd(r)
        return (u@v)/scale


def transform_record(rec,rotation):
    if rotation is None:
        return rec
    result = rec.copy()
    result['xyz'] = rec['xyz']@rotation
    return result


def clean_data(node):
    """Ignore only empty external ordinary placeholders on native extremities."""
    removed = []
    labels = {s.get('target'):s.text for s in node.findall('Shape') if s.get('DataFolder')}
    for slider in node.findall('Slider'):
        for d in slider.findall('Data'):
            if (d.text or '').strip():
                continue
            target = d.get('target')
            name = slider.get('name')
            if (labels.get(target) not in ('Hands','Feet') or d.get('local')=='true'
                    or d.get('name')!=target+name
                    or any(slider.get(k)=='true' for k in ('zap','uv','clamp','invert'))
                    or not any(x.text and x.get('target')!=target for x in slider.findall('Data'))):
                raise ValueError(f'Unresolved slider data for {target} / {name}')
            removed.append([target,name])
            slider.remove(d)
    return removed


def project(entry, mods, fingerprints, *, invalid_rows=None, choices=None, external=None, recovered=None):
    """Apply saved toggles over OSP defaults without changing vertex indices."""
    choices = choices or {}
    osp = mods / entry['osp']
    slider_set, = [s for s in ET.parse(osp).getroot().findall('SliderSet')
                   if s.get('name') == entry['slider_set']]
    clean_data(slider_set)
    folder = osp.parents[1] / 'ShapeData' / slider_set.findtext('DataFolder')
    src = folder / slider_set.findtext('SourceFile')
    shapes = {s.get('target'): s for s in slider_set.findall('Shape')}
    main = entry.get('target') or entry.get('body_target') or next(
        (k for k in shapes if k in ('3BA', '3BBB')),None)
    standalone = bool(entry.get('body_source') or entry.get('standalone'))
    if standalone != (main is None):
        raise ValueError('Expected one embedded body or an explicit standalone project')
    if main is not None and main not in shapes:
        raise ValueError(f'Unknown body target {main} in {entry["slider_set"]}')
    targets = [main] if 'target' in entry else [
        k for k in shapes if not k.startswith(('3BA_', '3BBB_'))]
    meshes = {}
    nif = NifFile(str(src))
    try:
        for k in targets:
            sh, = [sh for sh in nif.shapes if sh.name == shapes[k].text]
            x = sh.global_to_skin
            if not (sh.has_global_to_skin and np.isfinite(x.translation[:]).all()):
                raise ValueError(f'Invalid skin transform on {k}')
            rotation = skin_to_global(x.rotation,x.scale)
            vertices = np.array(sh.verts,dtype=float)
            if not np.allclose(x.translation[:],0,atol=1e-4):
                vertices -= x.translation[:]
            if rotation is not None:
                vertices = vertices@rotation
            meshes[k] = Mesh(k, vertices, np.array(sh.tris, dtype=np.int32),to_global=rotation)
    finally:
        nif.close()
    files = {}
    evidence = set()
    if external is None:
        external = {}
    for slider in slider_set.findall('Slider'):
        name = slider.get('name')
        if any(slider.get(k) == 'true' for k in ('uv', 'clamp', 'invert')):
            continue
        for data in slider.findall('Data'):
            k = data.get('target')
            if k not in meshes:
                continue
            file, key = data.text.rsplit('\\', 1)
            if data.get('local') == 'true':
                path = folder / file
            else:
                rel = Path('CalienteTools/BodySlide/ShapeData') / shapes[k].get('DataFolder') / file
                if rel not in external:
                    try:
                        external[rel] = external_osd(mods,rel)
                    except MissingProvider:
                        if not entry.get('body_source'):
                            raise
                        from hand_records import matching_osd
                        match = matching_osd(osp,slider_set,k,src,rel)
                        if not match:
                            raise
                        external[rel],sources = match
                        evidence.update(sources)
                        if recovered is not None:
                            recovered[rel.as_posix()] = external[rel].relative_to(mods.parent).as_posix()
                path = external[rel]
            if path not in files:
                files[path] = osd_records(path)
            rec = files[path][key]
            mesh = meshes[k]
            idx = rec['idx']
            if invalid_rows is not None and len(rec) and idx.max() >= len(mesh.vertices):
                keep = idx < len(mesh.vertices)
                invalid_rows[key] = int((~keep).sum())
                rec = rec[keep]
                idx = rec['idx']
            if len(rec) and (idx.max() >= len(mesh.vertices) or not np.isfinite(rec['xyz']).all()
                             or len(np.unique(idx)) != len(idx)):
                raise ValueError(f'Invalid morph indices or vectors for {path} {key}')
            if slider.get('zap') == 'true':
                if name not in choices and slider.get('small') != slider.get('big'):
                    raise ValueError(f'Weight-dependent zap {name}')
                if choices.get(name, float(slider.get('big', 0)) > 0):
                    mesh.zap(name, idx)
            elif len(rec) and np.any(rec['xyz']):
                if name in mesh.morphs:
                    raise ValueError(f'Duplicate slider {k} {name}')
                mesh.morphs[name] = transform_record(rec,mesh.to_global)
    for file in [osp, src, *files, *sorted(evidence)]:
        root = mods if file.is_relative_to(mods) else mods.parent
        fingerprints[file.relative_to(root).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    return meshes.pop(main) if main is not None else None, list(meshes.values())
