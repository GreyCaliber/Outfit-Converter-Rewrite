import unittest
import numpy as np

from assets import Mesh
from stage3 import SIDES
from stage4 import CONTROLS, band, collar, hem, repair, skirt


class Stage4Tests(unittest.TestCase):
    def test_collar_is_optional_and_local(self):
        self.assertNotIn('Cloak-main',CONTROLS)
        v = np.array([[3.,6.,99.5],[-3.,6.,99.5],[2.,5.,102.],[9.,5.,102.],[0.,-6.,101.]])
        delta = collar(v,np.zeros_like(v))
        np.testing.assert_array_equal(delta[0],delta[1])
        np.testing.assert_array_equal(delta[3:],0.)
        self.assertLess(delta[0,1],0.)
        self.assertGreater(delta[2,2],0.)
        self.assertLess(np.linalg.norm(delta,axis=1).max(),.20)

    def test_hem_tapers_away_from_front(self):
        v = np.array([[0.,5.,71.3],[0.,-9.,71.3],[0.,6.,94.],[11.,5.,71.3]])
        delta = hem(v,np.zeros_like(v))
        self.assertLess(delta[0,2],0)
        np.testing.assert_array_equal(delta[1:3],0.)
        self.assertLess(np.linalg.norm(delta[3]),.01)
        self.assertFalse(set(SIDES).intersection(CONTROLS['Robe']))

    def test_front_rings_move_together_without_bridge_shear(self):
        a,b = [band(np.zeros((91,3)),k) for k in SIDES]
        np.testing.assert_array_equal(a[[12,13,21,24]],b[[60,61,69,71]])
        np.testing.assert_array_equal(a[[14,15,22,23,62,63,70,72]],0.)
        self.assertFalse(np.any(a*b))

    def test_waistband_follows_each_panel(self):
        v = np.zeros((100,3))
        v[[48,49,98]] = [[0.,-10.,77.],[-6.,-10.,77.],[6.,-10.,77.]]
        v[[50,51]] = [[-3.,-10.,77.],[3.,-10.,77.]]
        d = np.zeros_like(v)
        d[[48,49,98],1] = [-4.,-6.,-8.]
        updated = skirt(v,d,'Butt')
        np.testing.assert_allclose(updated[[50,51],1],[-5.,-6.])
        np.testing.assert_array_equal(updated[0],0.)

    def test_rejects_foreign_mesh_before_using_indices(self):
        m = Mesh('Skirt',np.eye(3),np.array([[0,1,2]]))
        with self.assertRaisesRegex(ValueError,'topology'):
            repair(None,None,{'Skirt':m})
