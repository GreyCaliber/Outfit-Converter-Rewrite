import unittest

import numpy as np
from scipy.sparse import eye

from assets import Mesh
from exterior import drape, drape_mask, hits, straighten, targets


class ExteriorTests(unittest.TestCase):
    def setUp(self):
        self.panel = np.array([[-4.,3.,-4.],[4.,3.,-4.],[0.,3.,4.]])
        self.faces = np.array([[0,1,2]])

    def test_outer_layer_occludes_inner_and_skip_degenerate(self):
        triangles = np.array([self.panel,self.panel+[0,1,0],self.panel*0])
        body = np.array([[0,3.5,0],[0,5,0],[8,4,0]])
        for sign,expected in [(1,1),(-1,0)]:
            f,j,d = hits(triangles,body,2*sign)
            np.testing.assert_array_equal(f,[expected,expected])
            np.testing.assert_array_equal(j,[0,1])
            np.testing.assert_allclose(d,[-.5,1.] if sign==1 else [-.5,-2.])

    def test_center_poke_lifts_all_corners(self):
        q = np.array([[0.,3.5,0.],[.1,3.6,0.]])
        zone = {'chest':(2,self.faces,np.arange(2))}
        delta,counts = targets(self.panel,q,zone,eye(3))
        self.assertEqual(counts,{'chest':2})
        self.assertTrue(np.all(delta[:,1]>.6))
        np.testing.assert_array_equal(delta[:,[0,2]],0)
        self.assertFalse(targets(self.panel,q+10,zone,eye(3))[1])

    def test_hanging_panel_uses_active_faces_and_keeps_hem(self):
        v = np.array([[x,-12.,z] for z in range(10,76,5) for x in (-3.,3.)])
        f = np.array([[i,i+1,i+2] for i in range(len(v)-2)])
        m = Mesh('cloth',v,f)
        shift = drape(v,v,np.array([[5.,-25.,60.]]),drape_mask(m))
        self.assertTrue(np.all(shift[v[:,2]==60,1]<-13))
        np.testing.assert_array_equal(shift[v[:,2]==10],0)
        fields = np.array([v*[-2,0,0],v*[-3,0,-.2]])
        fitted = fields+straighten(v,fields,drape_mask(m))
        np.testing.assert_allclose(fitted[:,v[:,2]==50,0],0.)
        np.testing.assert_array_equal(fitted[:,v[:,2]==70],fields[:,v[:,2]==70])
        m.active[:] = False
        self.assertIsNone(drape_mask(m))
