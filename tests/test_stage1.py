import unittest
import numpy as np
from assets import Mesh
from imperial import encode, dense
from stage1 import convert
from surface_map import closest, bind


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0.,0,0],[1.,0,0],[0,1.,0]])
        self.f = np.array([[0,1,2]])

    def test_interiors_edges_and_degenerate(self):
        triangles = np.array([self.v,self.v,self.v,self.v*0])
        p = np.array([[.3,.5,1.],[.7,.7,0.],[-1.,-2.,0.],[0.,0.,4.]])
        d2,w = closest(p,triangles)
        np.testing.assert_allclose(w.sum(axis=1),1.)
        np.testing.assert_allclose(d2,[1.,.08,5.,16.])
        np.testing.assert_allclose(w[:3],[[.2,.3,.5],[0.,.5,.5],[1.,0.,0.]],atol=1e-12)

    def test_large_triangle_away_from_centroid(self):
        v = np.vstack([self.v*100,self.v+[2.,0.,1.]])
        mesh = Mesh('test',v,np.array([[0,1,2],[3,4,5]]))
        p = np.array([[2.,.2,.2],[2.,.2,.9],[100.,0.,0.]])
        mapping = bind(mesh,p)
        np.testing.assert_allclose(mapping@v,[[2.,.2,0],[2.,.2,1],[100.,0,0]])

    def test_preserve_authored_offsets_and_garment_only_motion(self):
        ref = Mesh('ref',self.v,self.f,{'shared':encode(3*self.v),'new':encode(self.v)})
        body = Mesh('src',self.v,self.f,{'shared':encode(self.v)})
        cloth = Mesh('g',self.v+[0,0,.25],self.f,
                     {'shared':encode(-self.v),'custom':encode(2*self.v)})
        (converted, panel),_,_,_ = convert(ref,body,[cloth])
        np.testing.assert_allclose(dense(panel,'shared'),self.v)
        np.testing.assert_allclose(dense(panel,'new'),self.v)
        np.testing.assert_allclose(dense(panel,'custom'),2*self.v)
        np.testing.assert_allclose(dense(cloth,'shared'),-self.v)
        np.testing.assert_allclose(dense(converted,'shared'),3*self.v)
        np.testing.assert_array_equal(cloth.vertices,panel.vertices)

    def test_identity_transfer_is_inert(self):
        ref = Mesh('body',self.v,self.f,{'shared':encode(2*self.v)})
        cloth = Mesh('g',self.v+.25,self.f,{'shared':encode(-self.v)})
        (_,panel),_,_,_ = convert(ref,ref,[cloth])
        self.assertIs(panel.morphs['shared'],cloth.morphs['shared'])
