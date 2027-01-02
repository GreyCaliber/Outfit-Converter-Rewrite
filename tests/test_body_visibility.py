import base64
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
import zlib

import body_visibility as bv

ROOT = Path(__file__).resolve().parent.parent


def _sub(kind, payload):
    return kind + struct.pack('<H', len(payload)) + payload


def _rec(kind, form, subs, *, compressed=False):
    raw = b''.join(subs)
    flags = 0
    if compressed:
        flags = 0x40000
        raw = struct.pack('<I', len(raw)) + zlib.compress(raw)
    return kind + struct.pack('<III', len(raw), flags, form) + b'\0' * 8 + raw


def _grup(label, records):
    body = b''.join(records)
    return b'GRUP' + struct.pack('<I', 24 + len(body)) + label + b'\0' * 12 + body


def _cstr(text):
    return text.encode('cp1252') + b'\0'


def _write_plugin(path, *, masters=(), armas=(), armos=()):
    header = _rec(b'TES4', 0, [_sub(b'MAST', _cstr(m)) for m in masters])
    chunks = [header]
    if armas:
        chunks.append(_grup(b'ARMA', armas))
    if armos:
        chunks.append(_grup(b'ARMO', armos))
    path.write_bytes(b''.join(chunks))


def _arma(form, slots, mesh, *, tag=b'BOD2', compressed=False):
    subs = [_sub(tag, struct.pack('<I', slots))]
    if mesh is not None:
        subs.append(_sub(b'MOD3', _cstr(mesh)))
    return _rec(b'ARMA', form, subs, compressed=compressed)


def _armo(form, slots, links, *, tag=b'BOD2', compressed=False):
    subs = [_sub(tag, struct.pack('<I', slots))]
    subs.extend(_sub(b'MODL', struct.pack('<I', link)) for link in links)
    return _rec(b'ARMO', form, subs, compressed=compressed)


def _pack_arr(arr, fmt):
    raw = struct.pack(f'<{len(arr)}{fmt}', *arr)
    return base64.b64encode(raw).decode('ascii')


def _plane_verts(y):
    return [-6., y, 74., 6., y, 74., 6., y, 86., -6., y, 86.]


class BodyVisibilityTests(unittest.TestCase):
    def test_mesh_key_normalizes_case_slashes_prefix_weight_and_ext(self):
        self.assertEqual(bv.mesh_key('Meshes/Armor/Cuirass_0.NIF'), 'armor\\cuirass')
        self.assertEqual(bv.mesh_key('meshes\\armor\\cuirass_1.nif'), 'armor\\cuirass')
        self.assertEqual(bv.mesh_key('Armor/Gloves.nif'), 'armor\\gloves')

    def test_armor_table_and_body_state_cases(self):
        slot32 = 1 << (bv.BODY_SLOT - 30)
        slot33 = 1 << (33 - 30)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            base_esp = root / 'base.esp'
            patch_esp = root / 'patch.esp'
            _write_plugin(
                base_esp,
                armas=[
                    _arma(0x100, slot32, r'meshes\armor\cuirass_1.nif'),
                    _arma(0x101, slot33, r'meshes\armor\gloves_1.nif'),
                    _arma(0x102, 0, r'meshes\actors\character\character assets\femalebody_1.nif'),
                    _arma(0x103, slot32, r'meshes\armor\withbody_1.nif'),
                    _arma(0x104, slot32, r'meshes\armor\missing_addon_1.nif'),
                    _arma(0x105, slot32, r'meshes\armor\unpatched_1.nif'),
                    _arma(0x106, slot32, r'meshes\armor\compressed_1.nif', tag=b'BODT', compressed=True),
                ],
                armos=[
                    _armo(0x200, slot32, [0x100]),
                    _armo(0x201, slot33, [0x101]),
                    _armo(0x202, slot32, [0x103, 0x102]),
                    _armo(0x203, slot32, [0x104, 0x999]),
                    _armo(0x204, slot32, [0x105]),
                    _armo(0x205, slot32, [0x106], tag=b'BODT', compressed=True),
                ],
            )
            # Later plugin overrides both ARMA 0x105 and ARMO 0x204 from base.esp to remove slot 32.
            _write_plugin(
                patch_esp,
                masters=['base.esp'],
                armas=[_arma(0x105, 0, r'meshes\armor\unpatched_1.nif')],
                armos=[_armo(0x204, 0, [0x105])],
            )
            table = bv.armor_table([base_esp, patch_esp])
            standalone = {'body_source': {'osp': 'b.osp', 'slider_set': 'Body'}}
            self.assertEqual(bv.body_state(standalone, r'armor\cuirass_0.nif', table), 'hidden')
            self.assertEqual(bv.body_state(standalone, r'armor\gloves_0.nif', table), 'shown')
            self.assertEqual(bv.body_state(standalone, r'armor\withbody_0.nif', table), 'shown')
            self.assertEqual(bv.body_state(standalone, r'armor\missing_addon_0.nif', table), 'shown')
            self.assertEqual(bv.body_state(standalone, r'armor\never_used_0.nif', table), 'unused')
            self.assertEqual(bv.body_state(standalone, r'armor\unpatched_0.nif', table), 'shown')
            self.assertEqual(bv.body_state(standalone, r'armor\compressed_0.nif', table), 'hidden')
            # Embedded body and partial_source always report 'own'.
            self.assertEqual(bv.body_state({}, r'armor\cuirass_0.nif', table), 'own')
            self.assertEqual(
                bv.body_state({'body_source': {}, 'partial_source': {}}, r'armor\cuirass_0.nif', table),
                'own',
            )
            # Unreadable table keeps skin scoring via 'unknown' (still 'own' when no body_source).
            self.assertEqual(bv.body_state(standalone, r'armor\cuirass_0.nif', None), 'unknown')
            self.assertEqual(bv.body_state({}, r'armor\cuirass_0.nif', None), 'own')

    def test_active_plugins_and_missing_profile_fallback(self):
        with TemporaryDirectory() as directory:
            instance = Path(directory)
            # Missing ModOrganizer.ini warns once and returns None without raising.
            buf = StringIO()
            with redirect_stdout(buf):
                self.assertIsNone(bv.load_armor_table(instance))
            self.assertIn('WARNING:', buf.getvalue())

            mods = instance / 'mods'
            profile = instance / 'profiles' / 'Default'
            profile.mkdir(parents=True)
            (mods / 'Enabled').mkdir(parents=True)
            (mods / 'Disabled').mkdir(parents=True)
            (instance / 'overwrite').mkdir()
            (instance / 'Stock Game' / 'Data').mkdir(parents=True)
            (instance / 'ModOrganizer.ini').write_text('[General]\nselected_profile=@ByteArray(Default)\n', encoding='utf8')
            (profile / 'modlist.txt').write_text('+Enabled\n-Disabled\n', encoding='utf8')
            (profile / 'plugins.txt').write_text('*active.esp\ninactive.esp\n', encoding='utf8')
            (profile / 'loadorder.txt').write_text('# comment\nSkyrim.esm\nactive.esp\ninactive.esp\nccbg.esl\n', encoding='utf8')
            slot32 = 1 << (bv.BODY_SLOT - 30)
            _write_plugin(instance / 'Stock Game' / 'Data' / 'Skyrim.esm')
            _write_plugin(mods / 'Enabled' / 'active.esp', armas=[_arma(0x1, slot32, r'meshes\a.nif')], armos=[_armo(0x2, slot32, [0x1])])
            _write_plugin(instance / 'overwrite' / 'active.esp', armas=[_arma(0x1, 0, r'meshes\a.nif')], armos=[_armo(0x2, 0, [0x1])])
            _write_plugin(mods / 'Enabled' / 'inactive.esp')
            _write_plugin(mods / 'Enabled' / 'ccbg.esl')
            found = bv.active_plugins(instance)
            self.assertEqual([p.name for p in found], ['Skyrim.esm', 'active.esp', 'ccbg.esl'])
            self.assertEqual(found[1], instance / 'overwrite' / 'active.esp')
            table = bv.load_armor_table(instance)
            self.assertEqual(bv.body_state({'body_source': {'osp': 'b.osp', 'slider_set': 'Body'}}, 'a.nif', table), 'shown')


class LayerOrderScriptTests(unittest.TestCase):
    def _run_layer_order(self, body_shown=None):
        faces = [0, 2, 1, 0, 3, 2]
        job = {
            'span': 192,
            'views': {'front': [0, 0]},
            'bodyFaces': _pack_arr(faces, 'H'),
            'pieces': [
                {'rest': _pack_arr(_plane_verts(1.), 'f'), 'faces': _pack_arr(faces, 'H'), 'double': False},
                {'rest': _pack_arr(_plane_verts(2.), 'f'), 'faces': _pack_arr(faces, 'H'), 'double': False},
            ],
            'frames': {
                'pose': {
                    'body': _pack_arr(_plane_verts(4.), 'f'),
                    'g': {
                        'fit': [
                            _pack_arr(_plane_verts(3.), 'f'),
                            _pack_arr(_plane_verts(1.), 'f'),
                        ],
                    },
                },
            },
        }
        if body_shown is not None:
            job['bodyShown'] = body_shown
        out = subprocess.check_output(
            ['node', str(ROOT / 'layer_order.cjs')],
            input=json.dumps(job).encode(),
        )
        return json.loads(out)['pose']['front']['fit']

    def test_body_shown_false_counts_inversion_behind_skin_and_default_unchanged(self):
        default = self._run_layer_order()
        explicit_true = self._run_layer_order(True)
        hidden = self._run_layer_order(False)
        self.assertEqual(default, explicit_true)
        self.assertGreater(default['near'], 0)
        self.assertEqual(default['area'], 0)
        self.assertEqual(default['inv'], 0)
        self.assertEqual(hidden['near'], 0)
        self.assertEqual(hidden['deep'], 0)
        self.assertGreater(hidden['area'], 0)
        self.assertEqual(hidden['inv'], hidden['area'])
        self.assertEqual(hidden['pair'], {'0>1': hidden['inv']})


if __name__ == '__main__':
    unittest.main()
