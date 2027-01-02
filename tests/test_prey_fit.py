import unittest
from unittest.mock import patch

import numpy as np

from assets import Mesh
from imperial import encode
from prey_fit import compare, expand, fit_prey, measure
from shared_fit import average, guard
from stage3 import PREY


def sheet(y, motion):
    v = np.array([[x,y,z] for x in (-20.,-7.,7.,20.) for z in (35.,55.,75.)])
    f = np.array([[i,i+1,i+3] for i in range(9) if i%3!=2])
    faces = np.vstack([f,f[:,0,None]+[4,3,1]])
    return Mesh('cloth',v,faces,{PREY:encode(np.tile([0.,motion,0.],(12,1))),
                                 'other':encode(v*.1)})


class PreyTests(unittest.TestCase):
    def setUp(self):
        self.body = sheet(5.,50.)
        self.parts = {'cloth':sheet(6.,48.9)}
        self.tests = [(str(t),{PREY:t}) for t in (.4,1.,1.5)]
        self.views = {'front':(0,0)}

    def fit(self, transparent=(), check=guard):
        return fit_prey(self.body,self.parts,{},self.tests,self.views,(),transparent,check,average)

    def test_projection_excludes_a_remote_panel_and_hidden_skin(self):
        def blocked():
            scores = measure(self.body,self.parts,(),{},[1.],self.views)
            return scores['1.0']['front']['old']['cloth']['blocked']
        self.assertGreater(blocked(),2000)
        self.parts['cloth'] = sheet(6.,35.)
        self.assertEqual(blocked(),0)
        self.body.active[:] = False
        with patch('prey_fit.measure',side_effect=AssertionError):
            self.assertIs(self.fit()[0],self.parts)

    def test_only_prey_changes_and_untouched_back_stays_fixed(self):
        moved,log = self.fit()
        self.assertIn('cloth',log)
        self.assertEqual(log['cloth']['blocked']['1.0'][1],0)
        original = self.parts['cloth']
        self.assertIs(moved['cloth'].morphs['other'],original.morphs['other'])
        np.testing.assert_array_equal(moved['cloth'].pose({}),original.vertices)
        for severe in (False,True):
            back = sheet(-60.,40.)
            n = expand(back,{},severe,True,True)
            np.testing.assert_array_equal(n.pose({PREY:1}),back.pose({PREY:1}))

    def test_skip_unreliable_or_missing_geometry(self):
        with patch('prey_fit.measure',side_effect=AssertionError):
            self.assertIs(self.fit({'cloth'})[0],self.parts)
            m = self.parts['cloth']
            m.active[0] = False
            self.assertIs(self.fit()[0],self.parts)
            m.active[:] = True
            del m.morphs[PREY]
            self.assertIs(self.fit()[0],self.parts)

    def test_reject_entire_stack_when_second_layer_fails(self):
        self.parts['lining'] = sheet(5.,48.)
        def reject(m,n,tests):
            if m is self.parts['lining']:
                return m,dict(fallback='seam')
            return guard(m,n,tests)
        with patch('prey_fit.measure',wraps=measure) as render:
            self.assertIs(self.fit(check=reject)[0],self.parts)
            self.assertEqual(render.call_count,1)

    def test_reject_local_regression_despite_total_improvement(self):
        def row(n):
            return {'panel':dict(blocked=n,near=n,area=3000,visible=3000-n)}
        views = {'front':dict(old=row(600),new=row(12)),
                 'side':dict(old=row(10),new=row(80))}
        self.assertIsNone(compare({'1.0':views}))
