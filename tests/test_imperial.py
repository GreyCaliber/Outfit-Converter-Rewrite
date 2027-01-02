import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

from assets import osd_records
from imperial import DTYPE, binding, sanitize, seams, write_osd


class ImperialTests(unittest.TestCase):
    def test_zero_payload_order_and_precision(self):
        records = {'Zap':np.array([(3,[0,0,0]),(0,[0,1,0])],dtype=DTYPE),
                   'Motion':np.array([(1,[.1234,-3.7,1.e-9])],dtype=DTYPE)}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'trial.osd'
            write_osd(path,records)
            disk=osd_records(path)
            self.assertEqual(list(records),list(disk))
            for k, values in records.items():
                self.assertEqual(values.tobytes(),disk[k].tobytes())

    def test_stale_whole_piece_zap(self):
        s=ET.fromstring('<SliderSet><Slider zap="true"><Data target="panel">trial.osd\\zap</Data></Slider></SliderSet>')
        r={'zap':np.array([(i,[0,1,0]) for i in (2,3,0,1)],dtype=DTYPE)}
        self.assertEqual(sanitize(r,s,{'panel':3}),{'zap':1})
        self.assertEqual(r['zap']['idx'].tolist(),[2,0,1])
        r['zap']=r['zap'][:1]
        with self.assertRaises(ValueError):
            sanitize(r,s,{'panel':2})

    def test_coincident_and_transitive(self):
        v=np.array([[0.,0,0],[0.,0,0],[1,0,0],[1.00008,0,0],[1.00016,0,0]])
        self.assertEqual([list(map(int,g)) for g in seams(v)],[[0,1],[2,3,4]])

    def test_binding_preserves_translation(self):
        rng=np.random.default_rng(2026)
        mapping=binding(rng.normal(size=(12,3)),rng.normal(size=(30,3)))
        np.testing.assert_allclose(mapping@np.tile([1,-2,3],(12,1)),np.tile([1,-2,3],(30,1)))
