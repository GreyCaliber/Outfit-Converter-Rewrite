"""Read-only visual comparison of local Cassandra builds, independent of any solver."""
import base64
import json
import struct
import sys
import numpy as np
from assets import ROOT, NifFile, ET, Path, fixture, project, weights

sys.path.insert(0, str(ROOT / 'io_scene_nifly/tri'))
from tripfile import TripFile


def pack(x, dtype='<f4'):
    return base64.b64encode(np.asarray(x, dtype=dtype).tobytes()).decode('ascii')


def cutout(file, threshold):
    """Decode the 3-bit BC3 alpha indices and retain only the binary cutout."""
    buf = file.read_bytes()
    if buf[:4] != b'DDS ' or buf[84:88] != b'DXT5':
        raise ValueError('Expected a DXT5 robe texture')
    h, w = struct.unpack_from('<II', buf, 12)
    blocks = np.frombuffer(buf, '<u8', count=w*h//8, offset=128)[::2]
    a = (blocks & 255).astype(np.int32)
    b = ((blocks >> 8) & 255).astype(np.int32)
    colors = [a, b]
    for i in range(1, 7):
        lo = ((5-i)*a+i*b+2)//5 if i < 5 else (0 if i == 5 else 255)
        colors.append(np.where(a > b, ((7-i)*a+i*b+3)//7, lo))
    table = np.stack(colors, axis=1)
    bits = (blocks[:, None] >> np.arange(16, 64, 3, dtype=np.uint64)) & 7
    values = np.take_along_axis(table, bits.astype(int), axis=1)
    pixels = values.reshape(h//4, w//4, 4, 4).transpose(0, 2, 1, 3).reshape(h, w)
    return dict(w=w, h=h, bits=pack(np.packbits(pixels >= threshold, bitorder='little'), 'u1'))


def built(nif_path, tri_path, meshes, poses):
    tri = TripFile.from_filepath(str(tri_path))
    assert tri.is_valid
    result = []
    with NifFile(str(nif_path)) as nif:
        for mesh in meshes:
            shape, = [s for s in nif.shapes if s.name == mesh.name]
            rest = np.array(shape.verts, dtype=float)
            assert np.array_equal(shape.tris, mesh.faces) and np.array_equal(rest, mesh.vertices)
            recs = {}
            for key, offsets in tri.shapes[mesh.name].items():
                if offsets:
                    idx, xyz = zip(*offsets)
                    recs[key] = np.array(idx), np.array(xyz)
            frames = []
            for w in poses:
                v = rest.copy()
                for key in sorted(recs.keys() & w.keys()):
                    idx, xyz = recs[key]
                    v[idx] += xyz * w[key]
                frames.append(v)
            result.append(frames)
    return result


def main():
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    orig, = [e for e in cfg['outfits'] if 'DX Cassandra Frost Witch' in e['slider_set']]
    s, = [s for s in ET.parse(mods/orig['osp']).getroot() if s.get('name') == orig['slider_set']]
    poses = [{}]
    for case in cfg['cases'][:4]:
        poses.extend(weights(case, 1, t) for t in (0, 1))
    out = ROOT/'reports'/'cassandra'
    out.mkdir(exist_ok=True, parents=True)
    entries = [orig]
    for mod in ('[NoDelete] DV [NoDelete] Buxom Wench Yuriana Obody', '[NoDelete] DV Bench Preview'):
        path, = (mods/mod/'CalienteTools/BodySlide/SliderSets').glob('*Cassandra*Cuirass*.osp')
        node, = ET.parse(path).getroot().findall('SliderSet')
        entries.append(dict(osp=path.relative_to(mods).as_posix(), slider_set=node.get('name')))
    data = dict(models=[])
    for i, entry in enumerate(entries):
        body, (robe,) = project(entry, mods, {})
        models = (body, robe)
        positions = [[m.pose(w) for w in poses] for m in models]
        if i < 2:
            directory = mods/('[NoDelete] zBodyslide Output', '[NoDelete] zzzBSoutputs')[i]/s.findtext('OutputPath')
            stem = s.findtext('OutputFile')
            nif = directory/(stem+'_1.nif')
            actual = built(nif, directory/(stem+'.tri'), models, poses)
            rms = np.sqrt(np.mean(np.sum((actual[1][2]-positions[1][2])**2, axis=1)))
            print(directory.relative_to(mods).parts[0], 'robe RMS', rms)
            positions = actual
            if not i:
                with NifFile(str(nif)) as source:
                    sh, = [sh for sh in source.shapes if sh.name == 'Robe']
                    data['uv'] = pack(sh.uvs)
                    texture = mods/'[NoDelete] Buxom Wench Yuriana Place Above Outputs'/sh.textures['Diffuse']
                    data['mask'] = cutout(texture, sh.alpha_property.properties.threshold)
                    data['twoSided'] = bool(sh.shader.properties.Shader_Flags_2 & 16)
                    # Conservative transparency test across both complete adjacent faces.
                    mask = data['mask']
                    raw = np.frombuffer(base64.b64decode(mask['bits']), dtype='u1')
                    alpha = np.unpackbits(raw, bitorder='little').reshape(mask['h'],mask['w'])
                    adjacent = robe.faces[np.isin(robe.faces, [1966, 3490]).sum(axis=1) == 2]
                    assert len(adjacent) == 2
                    for face in adjacent:
                        xy = np.array(sh.uvs)[face] * [mask['w'], mask['h']]
                        x0, y0 = xy.min(axis=0).astype(int)
                        x1, y1 = xy.max(axis=0).astype(int)
                        assert not alpha[y0-1:y1+2, x0-1:x1+2].any(), 'Recheck tracked edge visibility'
        faces = [pack(m.faces, '<u2') for m in models]
        if not i:
            data['faces'] = faces
        assert faces == data['faces']
        data['models'].append([[pack(v) for v in frames] for frames in positions])
    template = (ROOT/'exterior.html').read_text(encoding='utf8')
    (out/'index.html').write_text(template.replace('/*MODEL*/',json.dumps(data, separators=(',',':'))), encoding='utf8')
    print(out/'index.html')


if __name__ == '__main__':
    main()
