import json
import unittest

import numpy as np

from assets import Mesh
from imperial import encode
from layers import fit_belts, fit_layers, fit_waist, order
from shared_fit import average, guard


class LayerTests(unittest.TestCase):
    def test_only_thick_supported_back_band_is_seated(self):
        f = np.array([[0,1,2],[2,1,3]])
        def panel(name,y):
            v = np.array([[x,y,z] for x in (-9.,9.) for z in (74.,89.)])
            return Mesh(name,v,f)
        body = panel('skin',-6.)
        lining = panel('cloth',-6.2)
        v = np.array([[x,y,z] for y in (-6.6,-5.) for x in (-6.,0.,6.)
                      for z in ((80.,84.) if y<-6 else (80.,81.))])
        faces = np.vstack([f+i for i in (0,2,6,8)])
        band = Mesh('any',v,faces,{'gain':encode(np.tile([0.,-1.,0.],(len(v),1)))})
        w = {'gain':1.}
        def run():
            return fit_belts(body,{'any':band,'cloth':lining},[w],{'gain'},
                             [('test',w)],guard,[{'gain':.5}])
        out,log = run()
        json.dumps(log,allow_nan=False)
        self.assertTrue(log['any']['accepted'])
        self.assertEqual(log['any']['after'],[0,0])
        self.assertIs(out['cloth'],lining)
        np.testing.assert_array_equal(out['any'].vertices,v)
        self.assertTrue(np.all(out['any'].pose(w)[:,1]>band.pose(w)[:,1]))
        lining.active[:] = False
        self.assertEqual(run()[1],{})
        lining.active[:] = True
        band.vertices[6:,1] = -6.1
        self.assertEqual(run()[1],{})

    def test_rear_waist_moves_exposed_panel_only(self):
        f = np.array([[0,1,2],[2,1,3]])
        outward = np.array([0.,-np.cos(.68),np.sin(.68)])
        vertices = np.array([[x,-10.+s*np.sin(.68),75.+s*np.cos(.68)]
                             for x in (-5.,5.) for s in (-5.,5.)])
        def panel(name,offset,motion):
            return Mesh(name,vertices+offset*outward,f,
                        {'gain':encode(np.tile(outward*motion,(4,1)))})
        body = panel('skin',0.,2.)
        outer = panel('outer',1.,.5)
        inner = panel('inner',.6,.5)
        w = {'gain':1.}
        def fit():
            return fit_waist(body,{'outer':outer,'inner':inner},[w],{'gain'},
                             [('test',w)],average,guard)
        out,log = fit()
        json.dumps(log,allow_nan=False)
        self.assertTrue(log['outer']['accepted'])
        self.assertEqual(log['outer']['after'],[0])
        self.assertIs(out['inner'],inner)
        np.testing.assert_array_equal(out['outer'].vertices,outer.vertices)
        self.assertTrue(np.all((out['outer'].pose(w)-body.pose(w))@outward>0))
        outer.active[:] = False
        self.assertTrue(fit()[1]['inner']['accepted'])
        body.active[:] = False
        self.assertEqual(fit()[1],{})

    def test_ambiguous_crossings_and_coincident_layers_are_ignored(self):
        base = np.zeros(100)
        self.assertEqual(order({'a':base,'b':base}),{})
        self.assertEqual(order({'a':base,'b':np.linspace(-1,3,100)}),{})
        self.assertEqual(order({'a':base,'b':base-1.}),{'a':{'b'}})

    def test_order_follows_rest_geometry_with_renamed_pieces_and_zaps(self):
        f = np.array([[0,1,2],[2,1,3]])
        def sheet(name,h,rise):
            v = np.array([[x,y,h] for x in (-4.,4.) for y in (3.,8.)])
            return Mesh(name,v,f,{'lift':encode(np.tile([0.,0.,rise],(4,1)))})
        shell = sheet('a',103.,.5)
        cloth = sheet('b',102.,2.)
        body = sheet('c',100.,.2)
        w = {'lift':1.}
        def run():
            return fit_layers(body,{'b':cloth,'a':shell},[w],{'lift'},
                              [('test',w)],average,guard)
        out,log = run()
        json.dumps(log,allow_nan=False)
        self.assertTrue(log['a']['3']['accepted'])
        self.assertIs(out['b'],cloth)
        self.assertTrue(np.all(out['a'].pose(w)[:,2]>cloth.pose(w)[:,2]))
        self.assertTrue(np.all(shell.pose(w)[:,2]<cloth.pose(w)[:,2]))
        cloth.active[:] = False
        self.assertEqual(run()[1],{})
