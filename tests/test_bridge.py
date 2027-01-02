import unittest
from dataclasses import replace

import numpy as np

from assets import Mesh
from bridge import anchors, bridge, detect, unsafe
from imperial import dense, encode


class StrapTests(unittest.TestCase):
    sides = ('L','R')

    def setUp(self):
        # Duplicate the center column to simulate a split UV seam.
        v = np.array([[x,8.,z] for x in (-6,0,0,6) for z in (95.5,96.5)])
        triangles = np.array([[0,2,1],[1,2,3],[4,6,5],[5,6,7]])
        motion = np.zeros_like(v)
        motion[:,1] = np.where(v[:,0]==0,1.,16.)
        motion[:,0] = v[:,0]*2
        self.m = Mesh('any',v,triangles,{'fit':encode(motion),'trim':encode(v)})
        body = replace(self.m,morphs={side:encode(motion*(v[:,0:1]*sign>0))
                                      for side,sign in zip(self.sides,(-1,1))})
        self.frame = anchors(body,self.sides)

    def test_band_follows_ends_preserving_split_and_custom_controls(self):
        m = self.m
        n = bridge(m,detect(m,self.frame),{'fit'},self.sides)
        p = n.pose({'fit':1})
        self.assertGreater(p[2,1],p[0,1])
        np.testing.assert_array_equal(p[2:4],p[4:6])
        np.testing.assert_array_equal(p[[0,1,6,7]],m.pose({'fit':1})[[0,1,6,7]])
        self.assertIs(n.morphs['trim'],m.morphs['trim'])
        self.assertIsNone(unsafe(m,n,[('test',{'fit':1})]))

    def test_skip_zapped_half_broad_front_and_absent_landmarks(self):
        self.assertIsNone(anchors(self.m,self.sides))
        self.assertIsNone(detect(self.m,None))
        broad = self.m.vertices.copy()
        broad[::2,2] -= 4
        self.assertIsNone(detect(replace(self.m,vertices=broad),self.frame))
        self.m.zap('right',[6,7])
        self.assertIsNone(detect(self.m,self.frame))

    def test_keep_motion_without_anchor_support(self):
        field = np.zeros_like(self.m.vertices)
        field[2:6,1] = .05
        self.m.morphs['local'] = encode(field)
        n = bridge(self.m,detect(self.m,self.frame),{'fit','local'},self.sides)
        self.assertIs(n.morphs['local'],self.m.morphs['local'])

    def test_reject_spikes_and_opened_seams(self):
        for index,reason in [(0,'edge growth'),(2,'seam')]:
            field = dense(self.m,'fit')
            field[index,1] += 100
            n = replace(self.m,morphs={'fit':encode(field)})
            self.assertIn(reason,unsafe(self.m,n,[('test',{'fit':1})]))
