import unittest

import numpy as np

from assets import Mesh
from imperial import encode
from layer_order import follow_layers
from shared_fit import average, guard
from stage3 import PREY


def sheet(name,y,half=6.,morphs=None):
    """Front-facing (+Y) grid centred at z=80."""
    n = 7
    x,z = np.meshgrid(np.linspace(-half,half,n),80+np.linspace(-half,half,n))
    v = np.c_[x.ravel(),np.full(n*n,float(y)),z.ravel()]
    i = np.arange(n*n).reshape(n,n)
    a,b,c,d = i[:-1,:-1].ravel(),i[:-1,1:].ravel(),i[1:,1:].ravel(),i[1:,:-1].ravel()
    return Mesh(name,v,np.r_[np.c_[a,c,b],np.c_[a,d,c]],morphs or {})


def shift(dy):
    return encode(np.tile([0.,dy,0.],(49,1)))


class LayerOrderTests(unittest.TestCase):
    tests = [('preset/0/1/1',{'A':1.}),('growth/test/1.5',{'A':1.5})]

    def setUp(self):
        self.body = sheet('body',0.,8.,{'A':shift(1.)})
        self.rest = {'shirt':sheet('shirt',1.,morphs={'A':shift(1.)}),
                     'plate':sheet('plate',1.5,morphs={'A':shift(1.),PREY:shift(3.)})}

    def parts(self,shirt,plate):
        def edit(name,dy):
            m = self.rest[name]
            return m if dy is None else Mesh(name,m.vertices,m.faces,{**m.morphs,'A':shift(dy)})
        return dict(shirt=edit('shirt',shirt),plate=edit('plate',plate))

    def run_layers(self,parts,fixed=()):
        return follow_layers(self.body,self.rest,parts,set(fixed),{PREY},self.tests,average,guard,set())

    def height(self,m):
        return m.pose({'A':1.})[:,1]

    def test_outer_layer_follows_the_layer_pushed_through_it(self):
        parts = self.parts(3.,None)
        self.assertTrue((self.height(parts['plate'])<self.height(parts['shirt'])).all())
        out,log = self.run_layers(parts)
        self.assertTrue((self.height(out['plate'])>self.height(parts['shirt'])).all())
        self.assertIn(log['plate']['kept'],('match','lift'))
        self.assertLess(log['plate']['scores'][log['plate']['kept']][1],log['plate']['scores']['before'][1])
        self.assertIs(out['shirt'],parts['shirt'])

    def test_layers_already_in_order_are_unchanged(self):
        parts = self.parts(1.5,2.)
        out,log = self.run_layers(parts)
        self.assertIs(out['plate'],parts['plate'])
        self.assertIsNone(log['plate']['kept'])

    def test_fixed_piece_is_unchanged(self):
        parts = self.parts(3.,None)
        out,_ = self.run_layers(parts,fixed=['plate'])
        self.assertIs(out['plate'],parts['plate'])

    def test_growth_records_and_inputs_are_preserved(self):
        parts = self.parts(3.,None)
        before = {n:{k:r.tobytes() for k,r in m.morphs.items()} for n,m in parts.items()}
        out,_ = self.run_layers(parts)
        self.assertIs(out['plate'].morphs[PREY],parts['plate'].morphs[PREY])
        self.assertEqual(before,{n:{k:r.tobytes() for k,r in m.morphs.items()} for n,m in parts.items()})

    def test_single_piece_is_unchanged(self):
        parts = self.parts(3.,None)
        out,log = follow_layers(self.body,self.rest,{'shirt':parts['shirt']},set(),{PREY},self.tests,
                                average,guard,set())
        self.assertIs(out['shirt'],parts['shirt'])
        self.assertEqual(log,{})


if __name__ == '__main__':
    unittest.main()
