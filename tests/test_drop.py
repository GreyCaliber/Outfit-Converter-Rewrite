import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import numpy as np

from assets import Mesh
from batch import ground_plane
from drop_mods import PREFIX, FULL, classify, coverage, discover, enabled, install, native_parts, profile


class DropTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.mods = self.root/'mods'
        self.source = self.mods/'Example & More'
        self.source.mkdir(parents=True)
        (self.root/'ModOrganizer.ini').write_text('selected_profile=@ByteArray(My Profile)\n')
        self.order = profile(self.mods)
        self.order.parent.mkdir(parents=True)
        self.before = b'\xef\xbb\xbf# header\r\n+Old\r\n-Other\r\n'
        self.order.write_bytes(self.before)
        self.dest = self.mods/(PREFIX+self.source.name)
        self.asset = 'CalienteTools/BodySlide/SliderSets/Test.osp'
        mock = patch('drop_mods.running',return_value=False)
        self.running = mock.start()
        self.addCleanup(mock.stop)

    def install(self,version):
        ready = self.root/version
        file = ready/'mod'/self.asset
        file.parent.mkdir(parents=True)
        file.write_text(version)
        install(self.mods,self.source,ready,self.order)

    def test_bottom_priority_preserves_encoding_and_removes_duplicates(self):
        blob = self.before+b'-NEW\r\n+New\r\n'
        result = enabled(blob,'New')
        self.assertEqual(result,self.before.replace(b'+Old',b'+New\r\n+Old'))
        self.assertEqual(enabled(result,'New'),result)
        self.assertEqual(enabled(b'+a\n','X'),b'+X\n+a\n')

    def test_managed_update_and_rollback(self):
        self.install('v1')
        self.assertEqual(self.order.read_bytes(),enabled(self.before,self.dest.name))
        self.assertEqual((self.root/'v1/modlist.before.txt').read_bytes(),self.before)
        (self.dest/'meta.ini').write_text('MO2')
        self.install('v2')
        self.assertEqual((self.dest/'meta.ini').read_text(),'MO2')
        self.assertEqual((self.root/'v2/previous-mod'/self.asset).read_text(),'v1')
        with patch('drop_mods.os.replace',side_effect=OSError('locked')):
            with self.assertRaises(OSError):
                self.install('v3')
        self.assertEqual((self.dest/self.asset).read_text(),'v2')
        (self.dest/self.asset).write_text('manual')
        with self.assertRaisesRegex(ValueError,'changed'):
            self.install('v4')
        self.assertEqual((self.dest/self.asset).read_text(),'manual')
        self.assertEqual(list(self.source.iterdir()),[])

    def test_open_mo2_and_unmanaged_destinations(self):
        self.running.return_value = True
        with self.assertRaisesRegex(ValueError,'Close MO2'):
            self.install('v1')
        self.assertFalse(self.dest.exists())
        self.running.return_value = False
        self.dest.mkdir()
        with self.assertRaisesRegex(ValueError,'not managed'):
            self.install('v2')
        self.assertEqual(self.order.read_bytes(),self.before)

    def test_partial_reference_and_floor(self):
        v = np.column_stack((np.zeros(100),np.zeros(100),np.arange(10.,110.)))
        self.assertEqual(coverage(v,v),'full')
        self.assertEqual(coverage(v[:10],v),'partial')
        with self.assertRaises(ValueError):
            coverage(v+100,v)
        plane = Mesh('plane',np.array([[-80.,-80.,0.],[80.,80.,0.],[-80.,80.,0.]]),
                     np.array([[0,1,2]]))
        self.assertTrue(ground_plane(plane))
        plane.vertices[:,2] += 30
        self.assertFalse(ground_plane(plane))

    def test_discovery_keeps_variants_and_isolates_colliding_assets(self):
        path = self.source/self.asset
        path.parent.mkdir(parents=True)
        path.write_text('<SliderSetInfo><SliderSet name="a"/><SliderSet name="b"/></SliderSetInfo>')
        with patch('drop_mods.classify',side_effect=[
                ({'slider_set':k},(k,'same destination','boots.nif','same.osd','same.nif')) for k in 'ab']):
            entries,skipped = discover(self.mods,self.source,None)
        self.assertFalse(skipped)
        self.assertEqual(entries,[dict(slider_set=k,variant_output='same destination',
                                       unique_osp=True,unique_folder=True) for k in 'ab'])
        with patch('drop_mods.classify',side_effect=[
                ({'slider_set':k},('a',k,k,k,k)) for k in 'aA']):
            entries,skipped = discover(self.mods,self.source,None)
        self.assertFalse(entries)
        self.assertEqual(len(skipped),2)
        with self.assertRaises(ValueError):
            discover(self.mods,self.dest,None)

    def test_keep_local_hand_and_foot_targets_only(self):
        node = ET.fromstring("""<SliderSet><Shape target="A">artHands</Shape>
            <Shape target="B">Feet</Shape><Shape target="C">Bracers</Shape></SliderSet>""")
        def piece(name,x,z):
            v = np.array([[x,0,z],[x,1,z],[x+1,1,z+1]],float)
            return Mesh(name,v,np.array([[0,1,2]]))
        hand,foot,cloth = piece('A',26,62),piece('B',10,-8),piece('C',26,76)
        self.assertEqual(native_parts(node,[hand,foot,cloth]),['A','B'])
        with self.assertRaisesRegex(ValueError,'only'):
            native_parts(node,[hand])
        with self.assertRaisesRegex(ValueError,'geometry'):
            native_parts(node,[piece('A',2,96),cloth])

    def test_nested_cbbe_folder_and_partial_3ba(self):
        node = ET.fromstring(r"""<SliderSet name="Outfit">
            <Shape target="BaseShapeHR">CBBE</Shape>
            <DataFolder>Pack\Body</DataFolder><SourceFile>armor.nif</SourceFile>
            <OutputPath>meshes</OutputPath><OutputFile>armor</OutputFile>
            <Slider><Data local="true">armor.osd\shape</Data></Slider>
            </SliderSet>""")
        v = np.column_stack((np.zeros(100),np.zeros(100),np.arange(10.,110.)))
        ref = Mesh('body',v,np.array([[0,1,2]]))
        with patch('drop_mods.project',return_value=(ref,[ref])) as load:
            def scan():
                return classify(self.mods,self.source/self.asset,node,ref)[0]
            self.assertEqual(scan()['body_target'],'BaseShapeHR')
            self.assertNotIn('partial_source',scan())
            node.find('Shape').set('target','3BA')
            node.find('Shape').text = '3BA'
            load.return_value = Mesh('part',v[:10],ref.faces),[ref]
            self.assertEqual(scan()['partial_source'],FULL)
            node.find('DataFolder').text = '../outside'
            with self.assertRaises(ValueError):
                scan()
