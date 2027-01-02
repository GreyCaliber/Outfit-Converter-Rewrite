import json
import unittest
from unittest.mock import patch

import numpy as np
from scipy.sparse import eye

from assets import Mesh
from imperial import dense, encode
from layers import fit_fittings
from panels import clearance, fit_calves, improvement, limit_edges, panel_keys, rear_motion
from shared_fit import guard
from stage3 import PREY, SIDES


class FittingTests(unittest.TestCase):
    def test_only_raise_paired_crowns_over_a_buried_band(self):
        # Two shallow square domes, open on the skin side.
        v = np.array([[x+dx,y,96.+dz] for x in (-6.,6.)
                      for dx,y,dz in [(-2,8.,-2),(2,8.,-2),(2,8.,2),(-2,8.,2),(0,9.,0)]])
        f = np.array([[j+i,j+(i+1)%4,j+4] for i in range(4) for j in (0,5)])
        shell = Mesh('shell',v,f,{'gain':encode(np.tile([0.,1.,0.],(10,1)))})
        strip = np.array([[x,7.9,z] for x in (-9.,9.) for z in (95.,97.)])
        band = Mesh('connector',strip,np.array([[0,1,2],[1,2,3]]),
                    {'gain':encode(np.tile([0.,3.2,0.],(4,1)))})
        w = {'gain':1.}
        def fit(transparent=()):
            return fit_fittings(band,{'connector':band,'shell':shell},(6.,8.,96.),
                                [{},w],{'gain'},[('high',w)],guard,transparent)
        parts,log = fit()
        self.assertIs(parts['connector'],band)
        json.dumps(log,allow_nan=False)
        self.assertLess(max(log['shell']['after'][1]),max(log['shell']['before'][1]))
        delta = parts['shell'].pose(w)-shell.pose(w)
        self.assertTrue(np.all(delta[[4,9],1]>0))
        np.testing.assert_array_equal(np.delete(delta,[4,9],axis=0),0.)
        self.assertFalse(fit({'shell'})[1])
        self.assertFalse(fit({'connector'})[1])
        shell.active[::2] = False
        self.assertFalse(fit()[1])
        shell.active[:] = True
        band.vertices[:,1] += 2.
        self.assertFalse(fit()[1])


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.f = np.array([[0,1,2],[1,2,3]])
        self.v = np.array([[-13.,-10.,65.],[14.,-11.,80.],[0.,8.,72.],[0.,-8.,25.]])
        self.mesh = Mesh('fabric',self.v,self.f)

    def test_panel_geometry_and_hidden_faces(self):
        self.assertEqual(panel_keys(self.mesh),(PREY,))
        self.mesh.active[0] = False
        self.assertFalse(panel_keys(self.mesh))
        self.mesh.active[:] = True
        self.v[:,2] = [81,90,100,101]
        self.assertEqual(panel_keys(self.mesh),tuple(SIDES))
        self.v[:,2] = 96
        self.assertFalse(panel_keys(self.mesh))

    def test_ignore_zapped_skin_and_unrelated_drivers(self):
        body = Mesh('body',self.v,self.f)
        body.active[:] = False
        self.assertIsNone(clearance(body,self.mesh,PREY,{},eye(4)))
        self.mesh.morphs['custom'] = encode(self.v)
        self.assertFalse(rear_motion(self.mesh,[{}],{'shape'},eye(4)))

    @patch('panels.improvement')
    @patch('panels.correction')
    def test_calf_pass_keeps_sole_and_requires_view_gain(self,pressure,score):
        v = np.array([[0.,0.,5.],[2.,0.,35.],[0.,0.,35.],[2.,0.,60.]])
        body = Mesh('body',v,self.f)
        cloth = Mesh('boot',v,self.f,{'size':encode(np.tile([0.,.5,0.],(4,1)))})
        w = {'size':1.}
        pressure.return_value = np.tile([0.,.1,0.],(4,1))
        def run():
            return fit_calves(body,cloth,[w],{'size'},[('full',w)],{},True,
                              lambda points,pairs:eye(len(points)),guard)
        score.return_value = None
        self.assertIs(run()[0],cloth)
        score.return_value = dict(before=700,after=120)
        trial,info = run()
        self.assertEqual(info['near'],score.return_value)
        delta = trial.pose(w)-cloth.pose(w)
        np.testing.assert_array_equal(delta[[0,3]],0.)
        self.assertTrue((delta[[1,2],1]>0).all())

    def test_prior_edge_excess_leaves_no_extra_budget(self):
        delta = np.zeros_like(self.v)
        delta[0,0] = -100
        prior = Mesh('fabric',self.v,self.f,{'grow':encode(delta)})
        trial = Mesh('fabric',self.v,self.f,{'grow':encode(2*delta)})
        result = limit_edges(self.mesh,prior,trial,[('stress',{'grow':1.})],eye(4),[])
        np.testing.assert_array_equal(dense(result,'grow'),delta)
        np.testing.assert_array_equal(dense(prior,'grow'),delta)

    @patch('panels.subprocess.check_output')
    def test_mirrored_view_can_veto_an_average_improvement(self,run):
        def metrics(near,visible=800):
            return dict(panel=dict(near=near,visible=visible,area=1000))
        views = dict(side=dict(old=metrics(200),new=metrics(30)),
                     opposite=dict(old=metrics(40),new=metrics(20)))
        def score():
            run.return_value = json.dumps(dict(high=views)).encode()
            return improvement(self.mesh,self.mesh,self.mesh,[('high',{})],{},True)
        self.assertEqual(score(),dict(before=240,after=50))
        views['opposite']['new'] = metrics(55)
        self.assertIsNone(score())
        views['opposite']['new'] = metrics(20,750)
        self.assertIsNone(score())
