import json
import unittest

import numpy as np

from assets import Mesh
from imperial import encode
from layers import fit_layers, order
from shared_fit import average, guard


class LayerTests(unittest.TestCase):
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
