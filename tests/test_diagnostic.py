"""Run with python -B -m unittest discover -s tests."""
import unittest
from unittest.mock import patch
import numpy as np

from assets import fixture, weights
from geometry import Surface, proper_crossings, stretch


def edge_hits(a, b):
    """Independent line segment / triangle solution for nondegenerate random pairs."""
    hit = np.zeros(len(a), dtype=bool)
    for i in range(3):
        m = np.stack((b[:, 1]-b[:, 0], b[:, 2]-b[:, 0], a[:, i]-a[:, (i+1)%3]), axis=2)
        rhs = (a[:, i]-b[:, 0])[:, :, None]
        u, v, t = np.linalg.solve(m, rhs)[:, :, 0].T
        hit |= (u > 0) & (v > 0) & (u+v < 1) & (t > 0) & (t < 1)
    return hit


class Crossings(unittest.TestCase):
    def test_both_directions_and_candidate_search(self):
        rng = np.random.default_rng(1618)
        a = rng.normal(size=(130, 3, 3))
        b = rng.normal(size=(90, 3, 3))
        a[:10] *= 8
        b[:20] *= .05
        x, y = np.repeat(a, len(b), axis=0), np.tile(b, (len(a), 1, 1))
        expected = edge_hits(x, y) | edge_hits(y, x)
        np.testing.assert_array_equal(proper_crossings(x, y), expected)
        full = expected.reshape(len(a), len(b))
        witness = Surface(b).crossed(a)
        np.testing.assert_array_equal(witness >= 0, full.any(1))
        matched = np.flatnonzero(witness >= 0)
        self.assertTrue(full[matched, witness[matched]].all())

    def test_contacts(self):
        flat = np.array([[[0,0,0], [1,0,0], [0,1,0]]], float)
        tri = np.array([flat[0], [[.2,.2,0],[.5,.2,1],[.2,.8,1]],
                        [[.2,.2,-1],[.2,.2,1],[.3,.5,0]],
                        [[.2,.2,-1],[.2,.2,1],[.2,.2,1]]], float)
        np.testing.assert_array_equal(Surface(flat).crossed(tri), [-1,-1,0,-1])

    def test_stretch_absolute_floor(self):
        r = stretch(np.array([[1,2],[2,3]]), np.array([.001,1]), np.array([.1,3.5]))
        self.assertEqual(r['flagged'], 1)
        self.assertEqual(r['edge'], [2,3])


class Profiles(unittest.TestCase):
    def test_defaults_apply_per_endpoint_before_gain_or_loss(self):
        defaults = {'small': {'x': 80, 'y': 50}, 'big': {'x': 20, 'y': 40}}
        profile = {'base': {'small': {'x': 0}, 'big': {'y': 0}},
                   'full': {'small': {'y': 0}, 'big': {'x': -20}}}
        delta = {'high': {'x': 100}, 'low': {'y': 100}}
        case = dict(profile='p', mode='add_winterweight', delta='d')
        with patch('assets.fixture', side_effect={'p': profile, 'd': delta}.__getitem__):
            self.assertEqual(weights(case, 0, 0, defaults), {'y': .5})
            self.assertEqual(weights(case, 1, 0, defaults), {'x': .2})
            self.assertEqual(weights(case, .5, .5, defaults), {'x': .6, 'y': .25})
            self.assertEqual(weights(case, .5, -1, defaults), {'x': .1, 'y': -.75})
            merged = dict(profile='p', mode='interpolate_base_to_full')
            self.assertEqual(weights(merged, .5, 1, defaults), {'x': .3, 'y': .2})
            self.assertEqual(weights(merged, .5, .5, defaults), {'x': .2, 'y': .225})

    def test_pilot_low_weight_defaults_and_explicit_ankle(self):
        defaults = {'small': dict(NeckSeam=100, WristSize=100, AnkleSize=100), 'big': {}}
        cases = fixture('inputs.json')['cases']
        for i, ankle in enumerate((1.4, 1.8, .6, 1.)):
            case = cases[i]
            low = weights(case, 0, 1, defaults)
            self.assertEqual(low['AnkleSize'], ankle)
            self.assertEqual(low['NeckSeam'], 1)
            self.assertEqual(low['WristSize'], 2 if i < 2 else 1)
            self.assertEqual(weights(case, 1, 1, defaults), weights(case, 1, 1))

    def test_preserve_signed_gain_and_loss(self):
        case = fixture('inputs.json')['cases'][0]
        self.assertAlmostEqual(weights(case, 1, 1)['BreastsSmall'], -4.4)
        self.assertAlmostEqual(weights(case, 1, 1)['Breasts'], 3.93)
        self.assertAlmostEqual(weights(case, 1, -1)['Breasts'], 1.83)
        self.assertAlmostEqual(weights(case, 0, 1)['Breasts'], 3.6)

    def test_merged_endpoint(self):
        for c in fixture('inputs.json')['cases']:
            if c['mode'] != 'interpolate_base_to_full':
                continue
            for actor, size in enumerate(('small', 'big')):
                for frac, field in enumerate(('base', 'full')):
                    expected = fixture(c['profile'])[field][size]
                    self.assertEqual(weights(c, actor, frac),
                                     {k: v/100 for k, v in expected.items() if v})
            with self.assertRaises(ValueError):
                weights(c, 1, -0.5)


if __name__ == '__main__':
    unittest.main()
