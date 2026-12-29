from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from assets import Mesh
from geometry_review import compare_piece, report
from batch_review import brief, build
from imperial import encode


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[1.,1.,0.]])
        self.f = np.array([[0,1,2],[2,1,3]])
        self.base = Mesh('cloth',self.v,self.f)
        self.tests = [('normal',{'move':1.})]

    def mesh(self,goal):
        return Mesh('cloth',self.v,self.f,{'move':encode(goal-self.v)})

    def test_rotation_and_uniform_scale_do_not_flag_stretch_or_folds(self):
        goal = 2*self.v[:,[2,0,1]] + [3,4,5]
        self.assertEqual(compare_piece(self.base,self.mesh(goal),self.tests),{})

    def test_fold_is_relative_to_transfer_and_active_faces_only(self):
        goal = self.v.copy()
        goal[3] = [0,0,.1]
        bent = self.mesh(goal)
        self.assertEqual(compare_piece(self.base,bent,self.tests)['normal']['fold']['count'],2)
        self.assertEqual(compare_piece(bent,bent,self.tests),{})
        self.assertEqual(compare_piece(bent,self.base,self.tests),{})
        self.base.active[1] = bent.active[1] = False
        self.assertEqual(compare_piece(self.base,bent,self.tests),{})

    def test_new_stretch_preserves_source_face_ids_and_skips_degenerate_rest(self):
        self.f = np.vstack([[0,0,0],self.f])
        a,b = self.mesh(self.v),self.mesh(self.v*[1,.2,1])
        a.active[1] = b.active[1] = False
        event = compare_piece(a,b,self.tests)['normal']['stretch']
        self.assertEqual(event,dict(before=0,after=1,count=1,face=2))
        self.assertEqual(compare_piece(b,b,self.tests),{})

    def test_track_individual_seams(self):
        self.v = np.vstack([self.v,self.v[1]])
        self.f[1,1] = 4
        goal = self.v.copy()
        goal[4,2] += .3
        row = compare_piece(self.mesh(self.v),self.mesh(goal),self.tests)['normal']
        self.assertEqual(row['seam']['vertices'],[1,4])
        self.assertAlmostEqual(row['seam']['increase'],.3)

    def test_geometry_advisories_do_not_trigger_visual_queue(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            peak = dict(piece='Band <A>',pose='preset/0/1/1',value=17)
            item = dict(source={},fit={},flags=[],review_file='review1.json',
                        review={k:[0]*4 for k in ('preset','growth','loss')},
                        geometry_file='geometry1.json',geometry={'normal':{'fold':peak},'stress':{}})
            (root/'build.json').write_text(json.dumps({'projects':{'outfit':item}}))
            for f in ('geometry1.json','review1.json','errors.json'):
                (root/f).write_text('{}')
            with redirect_stdout(StringIO()):
                brief(root)
            build(root)
            self.assertEqual(json.loads((root/'review_queue.json').read_text())['outfits'],[])
            row = json.loads((root/'triage.json').read_text())['projects'][0]
            self.assertEqual(row['geometry'],item['geometry'])
            self.assertIn('Band &lt;A&gt;', (root/'index.html').read_text(encoding='utf8'))

    def test_cumulative_edge_budget_and_stress_are_reported_separately(self):
        saved = self.mesh(self.v*[10,1,1])
        tests = [('preset/0/1/1',{'move':.5}),('growth/test/1.5',{'move':1.})]
        views = {label:{'back':{v:{'cloth':{'area':3}} for v in ('fit','transfer')}}
                 for label,_ in tests}
        with TemporaryDirectory() as folder:
            path = Path(folder)/'geometry.json'
            peaks = report([self.base],[saved],tests,views,path)
            rows = json.loads(path.read_text())['cloth']
        self.assertEqual(peaks['normal']['edge']['value'],3.)
        self.assertEqual(peaks['stress']['edge']['value'],7.5)
        self.assertEqual(rows[tests[0][0]]['views']['back']['fit'],{'area':3})
