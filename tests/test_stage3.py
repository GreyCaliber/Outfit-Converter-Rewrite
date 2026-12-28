import unittest
import numpy as np

from assets import fixture
from geometry import lengths
from stage3 import ALLOWED, GIANT, PREY, SIDES, limit_edges
from stage3_review import scenarios


class Stage3Tests(unittest.TestCase):
    def test_limits_relative_motion_and_welds_seams(self):
        field = np.array([[0.,0.,0.],[6.,0.,0.],[6.,0.,0.],[9.,2.,1.]])
        pairs = np.array([[0,1]])
        out = limit_edges(field,pairs,3.,[[1,2]])
        self.assertLess(lengths(out,pairs).max(),3.001)
        np.testing.assert_array_equal(out[1],out[2])
        np.testing.assert_array_equal(out[3],[9.,2.,1.])

    def test_flat_and_zero_motion(self):
        for x in (0.,4.):
            field = np.full((3,3),x)
            np.testing.assert_array_equal(limit_edges(field.copy(),np.array([[0,1],[0,2]]),0.,[]),field)

    def test_only_main_growth_and_local_belly(self):
        self.assertEqual(set(ALLOWED['Robe']),{'Belly',GIANT,PREY,*SIDES})
        self.assertEqual(set(ALLOWED['Skirt']),{GIANT,PREY})
        self.assertEqual(ALLOWED['T1-strap'],SIDES)

    def test_absolute_overrides_and_unmodified_presets(self):
        rows = dict(scenarios(fixture('inputs.json')))
        base = rows['preset/3/1/1']
        self.assertAlmostEqual(base[GIANT],.08)
        for t in (0,.4,.7,1,1.5):
            self.assertEqual(rows[f'giant/3/{t}'],{**base,GIANT:t})
            self.assertEqual(rows[f'both/3/{t}'],{**base,'BVoreL':t,'BVoreR':t})
        self.assertIn('preset/0/0/-1',rows)
        self.assertIn('preset/1/0.5/-1',rows)
