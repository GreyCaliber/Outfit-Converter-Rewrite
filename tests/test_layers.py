import json
import unittest

import numpy as np

from assets import Mesh
from imperial import encode
from layers import cover_rear, fit_belts, fit_layers, fit_waist, order, restore_inner_bands
from shared_fit import average, guard
from layers import fit_rear_stack, lining_edges, rear_clearance, rear_crossings, rear_order, refine_lining


class LayerTests(unittest.TestCase):
    def test_close_lining_requires_a_complete_neutral_cover(self):
        from layers import close_lining_order
        f = np.array([[0,1,2]])
        def panel(top):
            return Mesh('panel',np.array([[0.,-10.,64.],[1.,-10.,65.],[1.,-10.,top]]),f,{})
        parts = {'dress':panel(108.),'band':panel(76.)}
        h = {'dress':np.full(100,10.32),'band':np.full(100,10.)}
        self.assertEqual(rear_order(h),[])
        self.assertEqual(close_lining_order(parts,h),['band','dress'])
        for depth in (np.nan,9.9,10.01):
            h['dress'][0] = depth
            self.assertEqual(close_lining_order(parts,h),[])
        h['dress'][:] = 10.32
        self.assertEqual(close_lining_order(parts,dict(h,trim=h['dress'])),[])
        parts['dress'] = panel(82.)
        self.assertEqual(close_lining_order(parts,h),[])

    def test_waist_retry_retains_first_fit_on_rejection(self):
        from unittest.mock import patch
        from layers import refine_waistband
        first = {'band':{'xl':[100,20],'winter':[50,10],'plus':[1,0]}}
        extra = {'band':{'xl':[20,2],'winter':[10,0],'plus':[0,0]}}
        def run(retry):
            with patch('layers.waist_step',side_effect=[('first',first),retry]) as step:
                result = refine_waistband('inner','original','outer',{},{},{},[],average,guard)
                self.assertEqual(step.call_args.args[1:3],('original','first'))
                return result
        self.assertEqual(run(('first',None)),('first',first))
        moved,detail = run(('final',extra))
        self.assertEqual(moved,'final')
        self.assertEqual(detail['band'],{'xl':[100,2],'winter':[50,0],'plus':[1,0]})

    def test_waistband_counts_only_rear_hits_at_high_resolution(self):
        faces = np.array([[0,1,2],[2,1,3]])
        def layer(x):
            v = np.array([[x,y,z] for y in (-8.,8.) for z in (80.,86.)])
            return Mesh('panel',v,faces,{})
        stack = [layer(-15.),layer(-14.)]
        def hits():
            return rear_crossings(stack,{},(80,),.2,band=(79,88))[80][0]
        self.assertGreater(hits(),0)
        for m in stack:
            m.vertices[:,1] += 12.
        self.assertEqual(hits(),0)

    def test_thin_lining_samples_preserve_center_front_and_shoulder(self):
        faces = np.array([[0,1,2],[2,1,3]])
        def sheet(width,y):
            return np.array([[x,y,z] for x in (-width,width) for z in (63.,75.)])
        inner = Mesh('lining',sheet(.05,-11.),faces,{})
        verts = np.vstack([sheet(.5,-10.8),sheet(.5,5.),sheet(.5,-10.8)+[0,0,35]])
        outer = Mesh('dress',verts,np.vstack([faces,faces+4,faces+8]),{})
        delta = lining_edges(inner,outer,[{}],average)
        self.assertTrue(np.all(delta[:4,1]<0))
        np.testing.assert_array_equal(delta[:4,0],0.)
        np.testing.assert_array_equal(delta[4:],0.)
        self.assertLessEqual(np.linalg.norm(delta,axis=1).max(),1.800001)
        inner.vertices[:,1] = 5.
        np.testing.assert_array_equal(lining_edges(inner,outer,[{}],average),0.)

    def test_lining_refinement_moves_only_the_outer_rear(self):
        def sheet(y):
            v = np.array([[x,y,z] for x in (-10.,10.) for z in (63.,75.)])
            return Mesh('cloth',v,np.array([[0,1,2],[2,1,3]]),
                        {'AppleCheeks':encode(np.tile([0.,-5.,0.],(4,1)))})
        inner = sheet(-11.)
        cover = sheet(-10.8)
        top = np.array([[0.,-9.,105.]])
        cover = Mesh('outer',np.vstack([cover.vertices,top]),
                     np.vstack([cover.faces,[1,4,3]]),cover.morphs)
        winter,plus = {'AppleCheeks':2.06},{'AppleCheeks':2.28}
        tests = [('winter',winter),('plus',plus)]
        def run(lining):
            return refine_lining(lining,cover,cover,winter,plus,tests,average,guard)
        old = inner.pose(plus).copy()
        moved,info = run(inner)
        self.assertIsNotNone(info)
        for a,b in info['scores'].values():
            self.assertLess(b,a)
        np.testing.assert_array_equal(inner.pose(plus),old)
        np.testing.assert_array_equal(moved.pose(plus)[-1],top[0])
        np.testing.assert_array_equal(moved.pose({}),cover.vertices)
        self.assertIs(run(sheet(-9.))[0],cover)
        inner.vertices[0,2] = 35.
        self.assertIs(run(inner)[0],cover)

    def test_rear_order_requires_consistent_pairwise_evidence(self):
        a = np.zeros(100)
        self.assertEqual(rear_order({'outer':a+2,'inside':a,'trim':a+3}),
                         ['inside','outer','trim'])
        for other in (a+.1, a+7, np.full(100,np.nan), np.tile([-1.,1.],50)):
            self.assertFalse(rear_order({'a':a,'b':other}))
        # Each pair overlaps in a different area and suggests a cycle.
        self.assertFalse(rear_order({'a':np.r_[a,a+1,a+np.nan],
                                     'b':np.r_[a+1,a+np.nan,a],
                                     'c':np.r_[a+np.nan,a,a+1]}))

    def test_rear_stack_detects_gain_crossing_without_names(self):
        def sheet(name,y,dy):
            v = np.array([[x,y,z] for x in (-12.,12.) for z in (52.,74.)])
            move = encode(np.tile([0.,dy,0.],(4,1)))
            return Mesh(name,v,np.array([[0,1,2],[2,1,3]]),
                        {'AppleCheeks':move,'SSBBW3 body':move,'other':move})
        plus = {'AppleCheeks':2.28,'SSBBW3 body':.46}
        winter = {'AppleCheeks':1.5}
        tests = [('winter',winter),('plus',plus)]
        parts = {'a':sheet('a',-10.,-10.),'b':sheet('b',-11.,-9.2)}
        def run():
            return fit_rear_stack(parts,winter,plus,tests,average,guard)
        moved,log = run()
        self.assertEqual(log['b']['stack'],['a','b'])
        self.assertIs(moved['a'],parts['a'])
        self.assertIs(moved['b'].morphs['other'],parts['b'].morphs['other'])
        for score in log['b']['scores'].values():
            self.assertLess(sum(score['after']),sum(score['before']))
        def reject(*args):
            return args[0],dict(fallback='guard rejected')
        self.assertIs(fit_rear_stack(parts,winter,plus,tests,average,reject)[0],parts)
        extreme = tests+[('overshoot',{'AppleCheeks':50.})]
        self.assertIs(fit_rear_stack(parts,winter,plus,extreme,average,guard)[0],parts)
        parts['b'] = sheet('b',-11.,-10.)
        self.assertIs(run()[0],parts)
        parts['b'] = sheet('b',-11.,-9.2)
        # The same rear panel can be attached to a full dress. Its upper
        # vertices must stay fixed even when a pose pulls them below z=95.
        dress = parts['b']
        v = np.vstack([dress.vertices,[-12.,-11.,90.],[12.,-11.,110.]])
        f = np.vstack([dress.faces,[1,4,3],[3,4,5]])
        field = np.tile([0.,-9.2,0.],(6,1))
        field[4:,2] = -5.
        parts['b'] = Mesh('b',v,f,{key:encode(field) for key in dress.morphs})
        moved,log = run()
        self.assertIn('b',log)
        for _,pose in tests:
            np.testing.assert_array_equal(moved['b'].pose(pose)[4:],parts['b'].pose(pose)[4:])
        parts['b'] = dress
        parts['b'].active[0] = False
        self.assertIs(run()[0],parts)
        parts['b'].active[:] = True
        del parts['b'].morphs['AppleCheeks']
        self.assertIs(run()[0],parts)

    def test_rear_stack_counts_exposed_crossings_and_preserves_rest(self):
        faces = np.array([[0,1,2],[2,1,3]])
        def panel(y):
            v = np.array([[x,y,z] for x in (-8.,8.) for z in (50.,70.)])
            return Mesh(str(y),v,faces,{'gain':encode(np.zeros_like(v))})
        inner,outer,cover = panel(-36.),panel(-35.5),panel(-41.)
        pose = {'gain':1.}
        def score(*layers):
            return rear_crossings(layers,pose,angles=[0])[0][0]
        self.assertGreater(score(inner,outer),0)
        self.assertEqual(score(inner,outer,cover),0)
        cover.active[:] = False
        self.assertEqual(score(inner,outer,cover),score(inner,outer))
        def fit(m,key='gain'):
            return rear_clearance(m,pose,1.5,{key:1.},[('full',pose)],average,guard)[0]
        moved = fit(outer)
        self.assertEqual(score(inner,moved),0)
        np.testing.assert_array_equal(moved.pose({}),outer.vertices)
        self.assertIs(fit(cover),cover)
        self.assertIs(fit(outer,'missing'),outer)
        front = panel(14.)
        np.testing.assert_array_equal(fit(front).pose(pose),front.vertices)

    def test_rear_cover_requires_clear_rest_order_and_visible_lower_layer(self):
        f = np.array([[0,1,2],[2,1,3]])
        def panel(name,y,d,upper=False):
            v = np.array([[x,y,z] for x in (-14.,14.) for z in (49.,72.)])
            if upper:
                v = np.vstack([v,[0.,-4.,105.]])
            return Mesh(name,v,f,{'size':encode(np.tile([0.,d,0.],(len(v),1)))})
        cover = panel('fabric',-12.,-1.,True)
        inner = panel('lining',-11.,-3.)
        w = {'size':1.}
        def run(transparent=()):
            return cover_rear({'fabric':cover,'lining':inner},[{},w],{'size'},
                              [('test',w)],average,guard,transparent)
        parts,log = run()
        self.assertIn('fabric',log)
        self.assertIs(parts['lining'],inner)
        self.assertLess(log['fabric']['after'][1],log['fabric']['before'][1])
        self.assertFalse(run({'fabric'})[1])
        inner.active[:] = False
        self.assertFalse(run()[1])
        inner.active[:] = True
        inner.vertices[:,1] -= 2.
        self.assertFalse(run()[1])

    def test_tucked_band_requires_active_opaque_wrap_and_consistent_gain(self):
        def wrap(name,radius,bottom,top,motion):
            xy = np.array([[-1,-1],[1,-1],[1,1],[-1,1]])
            v = np.array([[radius*x,radius*y-2,z] for x,y in xy for z in (bottom,top)])
            f = np.vstack([(np.array([[0,1,2],[2,1,3]])+i)%8 for i in range(0,8,2)])
            delta = np.c_[np.repeat(xy,2,axis=0)*motion,np.zeros(8)]
            return Mesh(name,v,f,{'expand':encode(delta)})

        original = wrap('inner',8.,73.,78.,0.)
        fitted = wrap('inner',8.,73.,78.,2.)
        shell = wrap('cover',9.,60.,81.,0.)
        high = {'expand':1.}
        def run(transparent=(),poses=({}, high)):
            return restore_inner_bands({'inner':original,'cover':shell},
                                       {'inner':fitted,'cover':shell},poses,transparent)
        parts,log = run()
        self.assertIs(parts['inner'],original)
        self.assertIs(parts['cover'],shell)
        self.assertEqual(log['inner']['before'],[1.,0.])
        self.assertEqual(log['inner']['after'],[1.,1.])
        json.dumps(log,allow_nan=False)
        self.assertEqual(run({'cover'})[1],{})
        self.assertEqual(run(poses=[{}])[1],{})
        shell.active[:2] = False
        self.assertEqual(run()[1],{})
        shell.active[:] = False
        self.assertEqual(run()[1],{})
        shell.active[:] = True
        # A single bad pose blocks restoration even if the mean improves.
        original.morphs['loss'] = fitted.morphs['expand']
        self.assertEqual(run(poses=[high,high,{'loss':1.}])[1],{})
        shell.vertices[:,:2] = original.vertices[:,:2]
        self.assertEqual(run()[1],{})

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
