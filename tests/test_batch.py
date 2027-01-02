from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree

from assets import Mesh, fixture, pose_defaults
from batch import zap_state
from geometry import edges, lengths
from imperial import dense, encode, local_records, write_osd
from shared_fit import GIANT, average, calibration, checks, fit_piece, guard, panel_push, smooth_jumps


class BatchTests(unittest.TestCase):
    def test_pose_defaults_use_export_overrides_and_only_xyz_sliders(self):
        node = ET.fromstring("""<SliderSet>
        <Slider name="NeckSeam" hidden="true" small="100" big="0"/>
        <Slider name="CBPC" small="100" big="100"/>
        <Slider name="Custom" small="0" big="-45"/>
        <Slider name="zap" zap="true" small="100"/>
        <Slider name="uv" uv="true" small="100"/>
        <Slider name="clamp" clamp="true" big="50"/>
        <Slider name="invert" invert="true" big="100"/>
        </SliderSet>""")
        defaults = pose_defaults(node, {'CBPC': ('0','0')})
        self.assertEqual(defaults, {'small': {'NeckSeam': 100}, 'big': {'Custom': -45}})
        self.assertEqual(pose_defaults(node)['small']['CBPC'], 100)
        cfg = fixture('inputs.json')
        self.assertEqual(calibration(cfg,defaults)[0]['NeckSeam'], 1)
        poses = dict(checks(cfg,defaults))
        self.assertEqual(poses['preset/2/0.5/0.75']['NeckSeam'], .5)
        self.assertEqual(poses['loss/0']['NeckSeam'], .5)
        self.assertEqual(poses[f'growth/{GIANT}/1.5']['Custom'], -.45)

    def setUp(self):
        self.v = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        self.f = np.array([[0,1,2]])

    def test_linked_zaps(self):
        node = ET.fromstring("""<SliderSet>
        <Slider name="a" zap="true" big="0" zaptoggles="x;y;"/>
        <Slider name="b" zap="true" big="100" zaptoggles="x;"/>
        <Slider name="x" zap="true" big="0" hidden="true"/>
        <Slider name="y" zap="true" big="100" hidden="true"/>
        </SliderSet>""")
        self.assertEqual(zap_state(node,{'a':True}),{'a':True,'x':True,'y':False})
        self.assertEqual(zap_state(node,{'a':True,'b':False,'y':True}),
                         {'a':True,'b':False,'x':False,'y':True})
        self.assertEqual(zap_state(node,{'a':False}),{'a':False})

    def test_localize_only_referenced_osd(self):
        node = ET.fromstring(r"""<SliderSet><Shape target="B" DataFolder="Ref"/>
        <Slider><Data target="A" local="true">a.osd\test</Data>
        <Data target="B">b.osd\shared</Data></Slider></SliderSet>""")
        with TemporaryDirectory() as directory:
            mods = Path(directory)
            src = mods/'outfit'
            src.mkdir()
            folder = mods/'body/CalienteTools/BodySlide/ShapeData/Ref'
            folder.mkdir(parents=True)
            write_osd(src/'a.osd',{'test':encode(self.v)})
            write_osd(folder/'b.osd',{'shared':encode(2*self.v),'other':encode(self.v)})
            file,records = local_records(mods,node,src)
            self.assertEqual(file,'a.osd')
            self.assertEqual(list(records),['test','shared'])
            self.assertEqual(node.findall('Slider/Data')[1].text,r'a.osd\shared')
            self.assertEqual(node.findall('Slider/Data')[1].get('local'),'true')

    def test_export_keeps_resolved_provider_for_readback(self):
        xml = r"""<SliderSet><Shape target="B" DataFolder="Ref"/>
        <Slider><Data target="A" local="true">a.osd\test</Data>
        <Data target="B">b.osd\shared</Data></Slider></SliderSet>"""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            mods = root/'mods'
            src = mods/'outfit'
            src.mkdir(parents=True)
            write_osd(src/'a.osd',{'test':encode(self.v)})
            (root/'ModOrganizer.ini').write_text('selected_profile=@ByteArray(Test)\n')
            order = root/'profiles/Test/modlist.txt'
            order.parent.mkdir(parents=True)
            order.write_text('+high\n+low\n')
            rel = Path('CalienteTools/BodySlide/ShapeData/Ref/b.osd')
            for name,factor in [('low',2),('high',3)]:
                (mods/name/rel).parent.mkdir(parents=True)
                write_osd(mods/name/rel,{'shared':encode(self.v*factor)})
            pinned = {}
            def load(cache):
                return local_records(mods,ET.fromstring(xml),src,external=cache)[1]['shared']
            expected = load(pinned)
            self.assertEqual(pinned,{rel:mods/'high'/rel})
            order.write_text('-high\n+low\n')
            np.testing.assert_array_equal(load(pinned),expected)
            np.testing.assert_array_equal(load({}),encode(self.v*2))

    def test_panel_midpoint_contacts(self):
        p = self.v*14
        tree = cKDTree(np.array([[5.,5.,.25],[6.,5.,.25],[5.,6.,.25],
                                 [4.,5.,.25],[5.,4.,.25],[4.,4.,.25]]))
        surface = tree,np.tile([0.,0.,1.],(6,1))
        push = panel_push(surface,p,self.f)
        self.assertTrue(np.all(push[:,2]>0))
        np.testing.assert_array_equal(panel_push(surface,self.v,self.f),0.)

    def test_preserve_uniform_motion_and_limit_single_jump(self):
        pairs = edges(self.f)
        A = average(self.v,pairs)
        constant = np.tile([3.,5.,1.],(3,1))
        np.testing.assert_allclose(A@constant,constant)
        edit = constant.copy()
        edit[0,0] += 10.
        out = smooth_jumps(edit[None],pairs,np.ones((1,1)))[0]
        self.assertLess(lengths(out,pairs).max(),2.)

    def test_limit_growth_independent_of_ordinary_fit(self):
        zero = encode(self.v*0)
        m = Mesh('any',self.v,self.f,{'Belly':zero,GIANT:zero})
        n = replace(m,morphs={'Belly':encode(np.ones_like(self.v)),GIANT:encode(40*self.v)})
        result,info = guard(m,n,[('normal',{'Belly':1}),('high',{'Belly':1,GIANT:1.5})])
        self.assertIsNone(info['fallback'])
        self.assertLess(info['growth']['strength'],1.)
        self.assertEqual(info['regular']['strength'],1.)
        np.testing.assert_allclose(dense(result,'Belly'),1.)
        np.testing.assert_array_equal(dense(m,'Belly'),0.)

    def test_fit_independent_of_name_and_preserves_custom_controls(self):
        tree = cKDTree(np.vstack((self.v,self.v+.1)))
        surface = tree,np.tile([0.,0.,1.],(6,1))
        fields = {'Belly':encode(.2*self.v),'Decor':encode(self.v)}
        def apply(name):
            cloth = Mesh(name,self.v,self.f,fields)
            return fit_piece(cloth,[{'Belly':1.,'Decor':1.}],[surface],tree,{'Belly'})
        a,b = apply('Plate'),apply('Dress')
        np.testing.assert_array_equal(dense(a,'Belly'),dense(b,'Belly'))
        self.assertIs(a.morphs['Decor'],fields['Decor'])
        self.assertTrue(np.any(dense(a,'Belly')[:,2]>0))
