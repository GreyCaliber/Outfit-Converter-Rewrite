"""Read the pilot's unbuilt BodySlide inputs. No MO2 or Blender imports."""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parent
PILOT = ROOT / 'pilot'
sys.path.insert(0, str(ROOT / 'io_scene_nifly'))
from pyn.pynifly import NifFile


def fixture(name):
    return json.loads((PILOT / name).read_text(encoding='utf8'))


def blend(a, b, fraction):
    return {k: a.get(k, 0) * (1 - fraction) + b.get(k, 0) * fraction
            for k in sorted(a.keys() | b.keys())}


def weights(case, actor, fraction):
    """Actor and WW are independent fractions. Result is in unit weights."""
    profile = fixture(case['profile'])
    if not (0 <= actor <= 1 and -1 <= fraction <= 1):
        raise ValueError('Invalid actor or Winterweight fraction')
    base = profile['base']
    w = blend(base['small'], base['big'], actor)
    if case['mode'] == 'add_winterweight':
        delta = fixture(case['delta'])['high' if fraction >= 0 else 'low']
        for k, value in delta.items():
            w[k] = w.get(k, 0) + fraction * value
    elif case['mode'] == 'interpolate_base_to_full' and fraction >= 0:
        full = profile['full']
        w = blend(w, blend(full['small'], full['big'], actor), fraction)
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


def external_osd(mods,rel):
    matches = [d / rel for d in mods.iterdir() if (d / rel).is_file()]
    if len(matches) != 1:
        raise ValueError(f'Expected one external OSD for {rel}, got {matches}')
    return matches[0]


def project(entry, mods, fingerprints, *, invalid_rows=None, choices=None):
    """Apply saved toggles over OSP defaults without changing vertex indices."""
    choices = choices or {}
    osp = mods / entry['osp']
    slider_set, = [s for s in ET.parse(osp).getroot().findall('SliderSet')
                   if s.get('name') == entry['slider_set']]
    folder = osp.parents[1] / 'ShapeData' / slider_set.findtext('DataFolder')
    src = folder / slider_set.findtext('SourceFile')
    shapes = {s.get('target'): s for s in slider_set.findall('Shape')}
    main = entry.get('target') or next(k for k in shapes if k in ('3BA', '3BBB'))
    targets = [main] if 'target' in entry else [
        k for k in shapes if not k.startswith(('3BA_', '3BBB_'))]
    meshes = {}
    nif = NifFile(str(src))
    try:
        for k in targets:
            sh, = [sh for sh in nif.shapes if sh.name == shapes[k].text]
            x = sh.global_to_skin
            if not (sh.has_global_to_skin and np.isfinite(x.translation[:]).all()
                    and np.allclose(np.asarray(x.rotation), np.eye(3), atol=1e-5)
                    and np.isclose(x.scale, 1)):
                raise ValueError(f'Nonidentity skin transform on {k}')
            # Translations cancel in morph vectors. Only rest points need the
            # inverse global-to-skin translation. The original NIF stays intact.
            vertices = np.array(sh.verts,dtype=float)
            if not np.allclose(x.translation[:],0,atol=1e-4):
                vertices -= x.translation[:]
            meshes[k] = Mesh(k, vertices, np.array(sh.tris, dtype=np.int32))
    finally:
        nif.close()
    files = {}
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
                    external[rel] = external_osd(mods,rel)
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
                mesh.morphs[name] = rec
    for file in [osp, src, *files]:
        fingerprints[file.relative_to(mods).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    return meshes.pop(main), list(meshes.values())
