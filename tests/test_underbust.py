import json
import unittest
from unittest.mock import patch

import numpy as np

from assets import Mesh
from imperial import encode
from shared_fit import average, guard
from underbust import fit_underbust, panel


def sheet(name,y):
    x,z = np.mgrid[-12:13:1.,70:105:1.]
    points = np.c_[x.ravel(),np.full(x.size,y),z.ravel()]
    a = np.arange(x.size).reshape(x.shape)[:-1,:-1].ravel()
    b = a+x.shape[1]
    faces = np.vstack([np.c_[a,b,b+1],np.c_[a,b+1,a+1]])
    delta = np.zeros_like(points)
    if name=='skin':
        delta[:,1] = .8*np.exp(-((points[:,2]-87)**2+points[:,0]**2)/20)
    return Mesh(name,points,faces,{'Breasts':encode(delta),
                                   'BreastGravity2':encode(np.zeros_like(delta))})


class UnderbustTests(unittest.TestCase):
    def setUp(self):
        self.body = sheet('skin',7.)
        self.m = sheet('fabric',7.45)
        self.parts = {'fabric':self.m}
        self.pose = {'Breasts':1.}
        self.full = {'Breasts':2.65,'BreastGravity2':3.06}

    def run_fit(self):
        return fit_underbust(self.body,self.parts,[self.pose,{'Breasts':1.4},self.full],
                             [('base',{})],average,guard)

    def test_reduces_breakthrough_without_moving_edges_or_rest(self):
        output,log = self.run_fit()
        json.dumps(log,allow_nan=False)
        for before,after in log['fabric']['scores'][:-1]:
            self.assertLess(after,before)
        result = output['fabric']
        np.testing.assert_array_equal(result.pose({}),self.m.vertices)
        np.testing.assert_allclose(result.pose(self.full),self.m.pose(self.full),atol=1e-5)
        x,_,z = self.m.vertices.T
        fixed = (abs(x)==12)|(z==70)|(z>=99)
        np.testing.assert_array_equal(result.pose(self.pose)[fixed],self.m.vertices[fixed])

    def test_open_zapped_short_or_layered_is_skipped(self):
        self.assertIs(panel(self.parts),self.m)
        self.assertIsNone(panel(dict(self.parts,trim=sheet('trim',8.))))
        self.m.active[0] = False
        self.assertIsNone(panel(self.parts))
        self.m.active[:] = True
        self.m.faces = self.m.faces[np.abs(self.m.vertices[self.m.faces,0].mean(1))>2]
        self.m.active = np.ones(len(self.m.faces),bool)
        self.assertIsNone(panel(self.parts))
        self.m = sheet('band',7.)
        self.m.vertices[:,2] -= 10.
        self.assertIsNone(panel({'band':self.m}))

    def test_clear_fit_and_bad_holdout_retain_original(self):
        self.body = sheet('skin',4.)
        self.assertIs(self.run_fit()[0],self.parts)
        self.body = sheet('skin',7.)
        from underbust import measure
        def bad_view(body,m,w,angle,step=.45):
            if angle==43:
                return [],[],0,lambda n:20
            return measure(body,m,w,angle,step)
        with patch('underbust.measure',bad_view):
            self.assertIs(self.run_fit()[0],self.parts)

    def test_missing_cancellation_driver_skips_edit(self):
        del self.m.morphs['BreastGravity2']
        self.assertIs(self.run_fit()[0],self.parts)
