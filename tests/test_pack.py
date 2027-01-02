import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np

from assets import Mesh,project,source_identity
from batch_review import build
from imperial import dense,encode
from pack_merge import apply_rerun,collect,read
from pack_run import group_path
from stage1 import convert,convert_body,hand_support


class PackTests(unittest.TestCase):
    def test_hand_motion_tapers_only_for_cross_body_binding(self):
        v = np.array([[-26.,4.,60.],[27.,2.,71.5],[25.,0.,77.]])
        q = v.copy()
        self.assertIsNone(hand_support(v,q))
        q[0,0] = -13.
        np.testing.assert_allclose(hand_support(v,q),[0.,.5,1.])
        # A flared skirt also reaches out past the wrists.
        v[1,0] = 0.
        self.assertIsNone(hand_support(v,q))

    def test_hand_keeps_original_slider_when_anchor_hits_leg(self):
        v = np.array([[13.,0.,60.],[14.,0.,60.],[13.,1.,60.]])
        f = np.array([[0,1,2]])
        body = Mesh('body',v,f)
        ref = Mesh('ref',v,f,{'gain':encode(np.ones_like(v))})
        hand = Mesh('glove',v+[14.,0.,0.],f,{'gain':encode(v*.01)})
        meshes,info,_,_ = convert(ref,body,[hand],standalone=True)
        np.testing.assert_array_equal(dense(meshes[1],'gain'),dense(hand,'gain'))
        self.assertEqual(info['pieces']['glove']['free_hand'],3)
        self.assertFalse(np.array_equal(dense(convert(ref,body,[hand])[0][1],'gain'),
                                        dense(hand,'gain')))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        config = patch('assets.fixture',return_value={'mods_root':str(self.root/'mods')})
        config.start()
        self.addCleanup(config.stop)

    def group(self,i,name,path):
        group = self.root/f'group{i:03}'
        osp = f'BodySlide/SliderSets/{name}.osp'
        root = ET.Element('SliderSetInfo')
        node = ET.SubElement(root,'SliderSet',name='DV '+name)
        for tag,text in [('DataFolder','fabric'),('SourceFile',name+'.nif'),
                         ('OutputPath',path),('OutputFile','top')]:
            ET.SubElement(node,tag).text = text
        ET.SubElement(ET.SubElement(node,'Slider'),'Data',local='true').text = name+'.osd\\shape'
        asset = group/'mod'/osp
        asset.parent.mkdir(parents=True)
        ET.ElementTree(root).write(asset)
        folder = group/'mod/BodySlide/ShapeData/fabric'
        folder.mkdir(parents=True)
        for ext in ('.nif','.osd'):
            (folder/(name+ext)).write_bytes(b'asset')
        for report in ('review1.json','geometry1.json'):
            (group/report).write_text('{}')
        item = dict(source=dict(slider_set=name),output=dict(osp=osp,slider_set='DV '+name),
                    zaps={},review_file='review1.json',geometry_file='geometry1.json')
        (group/'progress.json').write_text(json.dumps({name:item}))
        (group/'errors.json').write_text('{}')
        source = self.root/'original'
        source.write_bytes(b'original')
        (group/'inputs.json').write_text(json.dumps({str(source):hashlib.sha256(b'original').hexdigest()}))
        (group/'triage.json').write_text('{}')
        return group

    def test_resume_requires_complete_matching_group(self):
        g = self.group(1,'A','mesh')
        entries = [dict(slider_set='A')]
        self.assertEqual(group_path(self.root,1,entries,'DV '),(g,True))
        self.assertFalse(group_path(self.root,1,entries,'New ')[1])
        self.assertFalse(group_path(self.root,1,[dict(slider_set='B')],'DV ')[1])
        (g/'inputs.json').unlink()
        dest,done = group_path(self.root,1,entries,'DV ')
        self.assertFalse(done)
        self.assertNotEqual(dest,g)

    def test_variants_require_matching_explicit_destinations(self):
        a = self.group(1,'A','meshes/armor')
        b = self.group(2,'B','MESHES/ARMOR')
        def mark(group,key,path):
            progress = read(group/'progress.json')
            progress[key]['source']['variant_output'] = path
            (group/'progress.json').write_text(json.dumps(progress))
        mark(a,'A','meshes/armor/top')
        with self.assertRaisesRegex(ValueError,'Game output conflict'):
            collect([a,b])
        mark(b,'B','meshes/armor/top')
        self.assertEqual(len(collect([a,b])[2]),6)
        mark(b,'B','meshes/armor/other')
        with self.assertRaisesRegex(ValueError,'Variant destination changed'):
            collect([a,b])

    def test_merge_rejects_game_collisions_and_changed_inputs(self):
        a = self.group(1,'A','meshes/armor')
        b = self.group(2,'B','MESHES/ARMOR')
        with self.assertRaisesRegex(ValueError,'Game output conflict'):
            collect([a,b])
        (b/'inputs.json').write_text(json.dumps({str(self.root/'original'):'new hash'}))
        with self.assertRaisesRegex(ValueError,'Inconsistent'):
            collect([a,b])

    def test_resume_checks_active_providers(self):
        g = self.group(1,'A','mesh')
        (self.root/'ModOrganizer.ini').write_text('selected_profile=@ByteArray(Test)\n')
        order = self.root/'profiles/Test/modlist.txt'
        order.parent.mkdir(parents=True)
        rel = 'CalienteTools/BodySlide/ShapeData/Ref/ext.osd'
        for name in ('a','b'):
            path = self.root/'mods'/name/rel
            path.parent.mkdir(parents=True)
            path.write_bytes(b'data')
        progress = read(g/'progress.json')
        progress['A']['external_osds'] = {rel:'mods/a/'+rel}
        (g/'progress.json').write_text(json.dumps(progress))
        def reusable():
            return group_path(self.root,1,[dict(slider_set='A')],'DV ')[1]
        order.write_text('+a\n+b\n')
        self.assertTrue(reusable())
        order.write_text('+b\n+a\n')
        self.assertFalse(reusable())
        order.write_text('+a\n+b\n')
        (self.root/'mods/a/CalienteTools/BodySlide/BuildSelection.xml').write_text('<BuildSelection/>')
        self.assertFalse(reusable())

    def test_viewer_selection_and_source_identity(self):
        source = dict(slider_set='A',body_source={'osp':'ref'})
        self.assertEqual(source_identity(dict(source,calf_fit=True,tunic_fit=True)),source)
        self.assertNotEqual(source_identity(dict(source,body_source={'osp':'new'})),source)
        projects = {}
        for name in ('A','B'):
            projects[name] = dict(fit={},flags=[],review_file='review.json',
                                  review={key:[0]*4 for key in ('preset','loss','growth')})
        (self.root/'review.json').write_text('{}')
        (self.root/'build.json').write_text(json.dumps(dict(projects=projects,inputs={})))
        with patch('batch_review.viewer') as viewer:
            build(self.root,self.root,[2])
            self.assertEqual(viewer.call_count,1)
            html = (self.root/'index.html').read_text(encoding='utf8')
            self.assertIn('project2.html',html)
            self.assertNotIn('project1.html',html)
            with self.assertRaises(ValueError):
                build(self.root,self.root,[3])

    def test_missing_assets_and_changed_inputs_cannot_resume(self):
        group = self.group(1,'A','mesh')
        def reusable():
            return group_path(self.root,1,[dict(slider_set='A')],'DV ')[1]
        for path in ('mod/BodySlide/ShapeData/fabric/A.nif','mod/BodySlide/ShapeData/fabric/A.osd',
                     'review1.json','geometry1.json','progress.json'):
            file = group/path
            data = file.read_bytes()
            file.write_bytes(b'')
            self.assertFalse(reusable(),path)
            with self.assertRaises(ValueError):
                collect([group])
            file.write_bytes(data)
        self.assertTrue(reusable())
        (self.root/'original').write_bytes(b'changed')
        self.assertFalse(reusable())

    def test_modified_output_and_unrelated_files(self):
        group = self.group(1,'A','mesh')
        (group/'mod/stray.txt').write_text('extra')
        _,_,paths = collect([group])
        self.assertEqual(len(paths),3)
        progress = read(group/'progress.json')
        progress['A']['asset_hashes'] = {p.as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
                                         for p,f in paths.items()}
        (group/'progress.json').write_text(json.dumps(progress))
        collect([group])
        (group/'mod/BodySlide/ShapeData/fabric/A.osd').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'assets changed'):
            collect([group])

    def test_ordered_reruns_keep_project_identity(self):
        state = collect([self.group(1,'A','mesh')])
        for i,key in enumerate(('calf_fit','accessory_fit','tunic_fit'),2):
            group = self.group(i,'A','mesh')
            progress = read(group/'progress.json')
            progress['A']['source'][key] = True
            (group/'progress.json').write_text(json.dumps(progress))
            apply_rerun(*state,group)
            self.assertEqual(state[0]['A'][0],group)
            self.assertTrue(all(p.is_relative_to(group) for p in state[2].values()))
        for field in ('zaps','source','external_osds'):
            changed = read(group/'progress.json')
            changed['A'][field] = {'changed':True}
            (group/'progress.json').write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError,'Incompatible'):
                apply_rerun(*state,group)
            (group/'progress.json').write_text(json.dumps(progress))
        with self.assertRaisesRegex(ValueError,'output paths'):
            apply_rerun(*state,self.group(5,'A','different'))

    def test_missing_reference_is_explicit(self):
        group = self.group(1,'A','mesh')
        with self.assertRaisesRegex(ValueError,'embedded body'):
            project(dict(osp='BodySlide/SliderSets/A.osp',slider_set='DV A'),group/'mod',{})
        with self.assertRaisesRegex(ValueError,'Unknown body target'):
            project(dict(osp='BodySlide/SliderSets/A.osp',slider_set='DV A',body_target='missing'),
                    group/'mod',{})

    def test_body_projection_matches_accessory_fit(self):
        v = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        f = np.array([[0,1,2]])
        ref = Mesh('ref',v,f,{'gain':encode(v)})
        original = Mesh('body',v,f)
        body = convert_body(ref,original)
        meshes,_,_,_ = convert(ref,original,[Mesh('cloth',v,f)])
        np.testing.assert_array_equal(dense(body,'gain'),dense(meshes[0],'gain'))
        self.assertFalse(original.morphs)
