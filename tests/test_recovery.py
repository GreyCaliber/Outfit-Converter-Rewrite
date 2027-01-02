from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from assets import clean_data, skin_to_global, transform_record
from drop_mods import FIRST_PERSON, EXTREMITY_ONLY, classify, report_scan
from hand_records import consensus
from imperial import encode


class RecoveryTests(unittest.TestCase):
    def test_rotated_and_scaled_vectors(self):
        # Quarter turn around Z, then uniform scale and translation.
        rotation = np.array([[0,-1,0],[1,0,0],[0,0,1.]])
        matrix = skin_to_global(rotation,2.)
        point = np.array([-3.,8.,11.])
        np.testing.assert_allclose((point-[1.,2.,5.])@matrix,[3.,2.,3.])
        raw = encode(np.array([[0.,0.,0.],[-4.,6.,6.]]))
        mapped = transform_record(raw,matrix)
        np.testing.assert_array_equal(mapped['idx'],[1])
        np.testing.assert_allclose(mapped['xyz'],[[3.,2.,3.]])
        np.testing.assert_array_equal(transform_record(mapped,np.linalg.inv(matrix)),raw)
        self.assertIsNone(skin_to_global(np.eye(3),1.))

    def test_reject_unsupported_transforms(self):
        for r,s in [(np.diag([-1,1,1]),1.),(np.eye(3),0.),(np.eye(3),float('nan')),
                    (np.array([[1,.03,0],[0,1,0],[0,0,1]]),1.)]:
            with self.assertRaises(ValueError):
                skin_to_global(r,s)

    def test_only_empty_external_extremity_placeholder_is_ignored(self):
        xml = r"""<SliderSet>
            <Shape target="Hands" DataFolder="CBBE">Hands</Shape>
            <Slider name="ShoulderWidth">
                <Data target="Cloth" local="true">g.osd\garment</Data>
                <Data target="Hands" name="HandsShoulderWidth"/>
            </Slider></SliderSet>"""
        node = ET.fromstring(xml)
        self.assertEqual(clean_data(node),[['Hands','ShoulderWidth']])
        self.assertEqual(clean_data(node),[])
        self.assertEqual(node.findtext('Slider/Data'),r'g.osd\garment')
        for changes in [('Slider','zap','true'),('Slider/Data[@target="Hands"]','local','true'),
                        ('Slider/Data[@target="Hands"]','name','other')]:
            node = ET.fromstring(xml)
            node.find(changes[0]).set(*changes[1:])
            with self.assertRaises(ValueError):
                clean_data(node)

    def test_donor_consensus(self):
        with self.assertRaises(ValueError):
            consensus({'a':(b'same',)})
        with self.assertRaises(ValueError):
            consensus({'a':(b'x',),'b':(b'y',)})
        self.assertEqual(consensus({'a':(b'x',),'b':(b'x',)}),'a')

    def test_expected_exclusions_by_output_or_name(self):
        for name,file in [('Gloves','1stpersongauntletsf'),('Bracers 1st','armor'),
                          ('Helm','FirstPersonHelmet')]:
            node = ET.fromstring(f'<SliderSet name="{name}"><OutputFile>{file}</OutputFile></SliderSet>')
            with self.assertRaisesRegex(ValueError,FIRST_PERSON):
                classify(None,None,node,None)

    def test_scan_splits_issues_from_kept_originals(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root = Path(tmp)
            entry = dict(slider_set='A',recovered_osds={'old':'local'})
            report_scan(root,root,[entry],[['a',FIRST_PERSON],['b',EXTREMITY_ONLY],['c','missing']])
            self.assertEqual(json.loads((root/'issues.json').read_text()),[['c','missing']])
            self.assertEqual(json.loads((root/'repairs.json').read_text())['A']['recovered_osds'],
                             {'old':'local'})
