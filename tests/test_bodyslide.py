import tempfile
import unittest
from pathlib import Path

import numpy as np

from assets import Mesh, external_osd
from bodyslide import SELECTION, read_choices, resolve_zaps, selection_file, slider_groups


class BodySlideTests(unittest.TestCase):
    def test_external_osd_uses_enabled_priority_and_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mods = root/'mods'
            rel = Path('CalienteTools/BodySlide/ShapeData/Ref/shared.osd')
            ini = root/'ModOrganizer.ini'
            ini.write_text('selected_profile=@ByteArray(My Game)\n')
            profile = root/'profiles/My Game/modlist.txt'
            profile.parent.mkdir(parents=True)
            profile.write_text('-disabled\n+high\n+low\n')
            for name in ('disabled','low','high'):
                path = mods/name/rel
                path.parent.mkdir(parents=True)
                path.touch()
                if name=='disabled':
                    with self.assertRaisesRegex(ValueError,'No enabled'):
                        external_osd(mods,rel)
                else:
                    self.assertEqual(external_osd(mods,rel),path)
            path = root/'overwrite'/rel
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertEqual(external_osd(mods,rel),path)
            path.unlink()
            ini.write_text('selected_profile=\n')
            with self.assertRaisesRegex(ValueError,'active MO2 profile'):
                external_osd(mods,rel)
            ini.unlink()
            with self.assertRaisesRegex(ValueError,'Expected one'):
                external_osd(mods,rel)

    def test_portable_profile_priority_and_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mods = root/'mods'
            (root/'ModOrganizer.ini').write_text('[General]\nselected_profile=@ByteArray(Test Profile)\n')
            profile = root/'profiles/Test Profile'
            profile.mkdir(parents=True)
            (profile/'modlist.txt').write_text('-disabled\n+high\n+low\n')
            self.assertEqual(read_choices(mods, {}), {})
            for mod in ('disabled', 'low', 'high'):
                path = mods/mod/SELECTION
                path.parent.mkdir(parents=True)
                path.write_text('<BuildSelection/>')
            self.assertEqual(selection_file(mods), mods/'high'/SELECTION)
            override = root/'overwrite'/SELECTION
            override.parent.mkdir(parents=True)
            override.write_text('''<BuildSelection>
                <ZapChoice project="A" zap="strap" choice="true"/>
                <ZapChoice project="A" zap="belt" choice="true"/>
                <ZapChoice project="A" zap="skirt" choice="false"/>
                <ZapChoice project="Rewrite - A" zap="strap" choice="false"/>
                <ZapChoice project="B" zap="skirt" choice="true"/>
                <Built project="B"/>
            </BuildSelection>''')
            hashes = {}
            choices = read_choices(mods, hashes)
            self.assertEqual(list(hashes), [(Path('overwrite')/SELECTION).as_posix()])
            self.assertEqual(resolve_zaps(choices, 'A', 'Rewrite - A'),
                             {'strap': False, 'belt': True, 'skirt': False})
            self.assertEqual(resolve_zaps(choices, 'unknown'), {})
            override.write_text('<BuildSelection><ZapChoice project="A" zap="x"/></BuildSelection>')
            with self.assertRaises(ValueError):
                read_choices(mods, {})

    def test_partial_and_overlapping_masks(self):
        faces = np.array([[0,1,2],[1,2,3],[2,3,4]])
        m = Mesh('cloth', np.zeros((5,3)), faces.copy())
        m.zap('left', [0])
        self.assertEqual(m.active.tolist(), [False, True, True])
        m.zap('trim', [1])
        self.assertEqual(m.active.tolist(), [False, False, True])
        np.testing.assert_array_equal(m.faces, faces)

    def test_group_membership(self):
        for extras in ([], ['3BA', 'CBBE', '3ba', 'pilot']):
            tree = slider_groups('Pilot', ['Light', 'Medium'], extras)
            groups = tree.getroot().findall('Group')
            self.assertEqual([g.get('name') for g in groups], ['Pilot', *extras[:2]])
            for group in groups:
                self.assertEqual([m.get('name') for m in group], ['Light', 'Medium'])
