import base64
import unittest
import numpy as np

from assets import Mesh
from imperial import dense, encode
from stage2 import allowance, LIMIT, samples


class Stage2Tests(unittest.TestCase):
    def setUp(self):
        x = np.array([[0.,0,0],[1.,0,0],[0.,1,0],[0.,0,0]])
        f = np.array([[0,1,2],[3,2,1]])
        self.robe = Mesh('Robe',x,f,{'Breasts':encode(2+x),'BVoreL':encode(x)})
        self.field = np.eye(4,3)

    def test_bounded_seams_and_inactive_vertices(self):
        out = allowance(self.robe,self.field,['Breasts'])
        delta = dense(out,'Breasts')-dense(self.robe,'Breasts')
        self.assertLessEqual(np.linalg.norm(delta,axis=1).max(),LIMIT+1e-6)
        np.testing.assert_array_equal(delta[0],delta[3])
        np.testing.assert_allclose(delta[0],[LIMIT/2,0,0],atol=1e-6)
        self.assertIs(out.morphs['BVoreL'],self.robe.morphs['BVoreL'])
        self.assertTrue(np.array_equal(self.robe.vertices,out.vertices))
        out = allowance(self.robe,self.field*0,['Breasts'])
        np.testing.assert_array_equal(out.pose({'Breasts':4}),self.robe.pose({'Breasts':4}))

    def test_protected_control_rejected(self):
        with self.assertRaises(ValueError):
            allowance(self.robe,self.field,['BVoreL'])

    def test_cutouts_and_midpoints(self):
        uv = np.full((4,2),.5)
        for byte in (0,255):
            mask = dict(w=8,h=8,bits=base64.b64encode(bytes([byte])*8))
            support,weights,pairs = samples(self.robe,uv,mask)
            self.assertEqual(len(support),6+len(pairs) if byte else 0)
            if byte:
                np.testing.assert_allclose(weights.sum(axis=1),1.)
                mid = np.einsum('ij,ijk->ik',weights,self.robe.vertices[support])
                np.testing.assert_allclose(mid[-len(pairs):],self.robe.vertices[pairs].mean(1))
