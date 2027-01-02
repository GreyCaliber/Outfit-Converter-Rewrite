import unittest
from unittest.mock import patch
import numpy as np

from assets import Mesh
from stage2_imperial import drivers, layer, repair, selections


class ImperialStage2Tests(unittest.TestCase):
    def setUp(self):
        self.mesh = Mesh('Gorget',np.array([[1.,4.,102.],[0.,0.,110.],[2.,-6.,105.]]),
                         np.array([[0,1,2]]))

    def test_collar_keeps_rim_and_back(self):
        goal = self.mesh.vertices + [0.,12.,0.]
        moved = layer(self.mesh,{},goal,goal.copy())
        np.testing.assert_array_equal(moved[1:],goal[1:])
        self.assertAlmostEqual(moved[0,2]-goal[0,2],.85)
        np.testing.assert_array_equal(moved[:,:2],goal[:,:2])
        rest = self.mesh.vertices
        np.testing.assert_array_equal(layer(self.mesh,{},rest,rest.copy()),rest)

    def test_repair_keeps_hidden_faces(self):
        self.mesh.zap('hide',[0])
        with patch('stage2_imperial.calibration',return_value=[]):
            out = repair({'cases':[]},None,{'Gorget':self.mesh})
        self.assertFalse(out['Gorget'].active.any())
        self.assertEqual(out['Gorget'].zaps,['hide'])

    def test_control_domains(self):
        protected = {'Giant belly up','Giant belly (coldsteelj)','SSBBW WGBelly','BVoreL',
                     'BVoreR','Vore prey belly','CBPC','WristSize','AnkleSize','NeckSeam'}
        for name in ('Skirt','Gorget','T1-strap','B1-belt'):
            self.assertFalse(protected & drivers(name))
        self.assertNotIn('Breasts',drivers('Skirt'))
        self.assertNotIn('Butt',drivers('Gorget'))

    def test_explicit_zap_overrides(self):
        item = {'source':{'slider_set':'A'},'output':{'slider_set':'DV Stage 1 - A'}}
        choices = {'A':{'a':True,'b':True,'c':True,'d':True},'Rewrite - A':{'b':False},
                   'DV Stage 1 - A':{'c':False,'d':True},'DV Stage 2 - A':{'d':False}}
        self.assertEqual(selections(choices,item),{'a':True,'b':False,'c':False,'d':False})
