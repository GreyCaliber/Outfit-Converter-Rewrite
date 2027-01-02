from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from assets import Mesh
from batch_review import brief, triage, worst_case
from shared_fit import flags
from local_fit import sag, tips, upper_bands


class LocalTests(unittest.TestCase):
    def test_stress_is_reported_without_masking_ordinary_regressions(self):
        def view(n):
            def parts(x):
                return {'cloth':dict(area=100,near=x,visible=100-x)}
            return {'front':dict(transfer=parts(0),fit=parts(n))}

        with TemporaryDirectory() as directory:
            path = Path(directory)/'review.json'
            raw = {'growth_combo/both/0.6':view(30),'growth/test/1.5':view(20),
                   'preset_mid/plus/0.5/1':view(1)}
            path.write_text(json.dumps(raw))
            item = dict(visible=[],fit={},review={'preset':[0]*4,'growth':[0]*4,
                                                 'stress':[0,100,25,75]})
            item['flags'] = flags(item,path)
            reasons,_,peak,extra = triage(item,path)
            self.assertEqual(reasons,[])
            self.assertEqual(peak,1)
            self.assertIn('growth_combo',extra)
            self.assertEqual(worst_case(path)[0],1)
            raw['growth/test/1.0'] = view(8)
            path.write_text(json.dumps(raw))
            self.assertIn('growth/test/1.0',flags(item,path)[0])
            self.assertEqual(worst_case(path)[0],8)

    def test_high_fold_is_independent_of_shape_name_and_zaps(self):
        v = np.array([[x,6.,z] for x in (-5.,-2.,0.,2.,5.) for z in (101.,101.4)])
        f = np.vstack([np.array([[0,1,2],[1,3,2]])+i for i in range(0,8,2)])
        m = Mesh('arbitrary',v,f)
        frame = (6.,8.,96.)
        region, = upper_bands(m,frame)
        self.assertAlmostEqual(sag(v,region),0)
        p = v.copy()
        p[4:6,1] -= 5
        self.assertAlmostEqual(sag(p,region),.5)
        m.active[2:6] = False
        self.assertFalse(list(upper_bands(m,frame)))

    def test_only_isolated_exposed_tips_with_a_buried_ring(self):
        m = Mesh('piece',np.zeros((6,3)),np.array([[0,1,2],[0,3,4],[1,4,5]]))
        g = np.array([.4,.3,-1.,-1.,-1.,-1.])
        ids = np.arange(6)
        group, = tips(m,ids,g)
        np.testing.assert_array_equal(group,[0,1])
        g[2] = np.nan
        self.assertFalse(list(tips(m,ids,g)))
        g[2] = 3.
        self.assertFalse(list(tips(m,ids,g)))

    def test_brief_preserves_stress_and_failures_and_selects_only_requested_rows(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            raw = {'growth/test/1.5':{'front':{'fit':{'a':{'area':100,'near':20}}}}}
            (root/'review.json').write_text(json.dumps(raw))
            base = dict(flags=[],fit={},review_file='review.json',
                        review={'preset':[0]*4,'growth':[0]*4})
            projects = dict(one=dict(base,source={'slider_set':'one'}),
                            two=dict(base,source={'slider_set':'two'},
                                     fit={'part':{'overhang':{'accepted':False}}}))
            (root/'progress.json').write_text(json.dumps(projects))
            (root/'errors.json').write_text(json.dumps({'broken':'error'}))
            output = StringIO()
            with redirect_stdout(output):
                brief(root,limit=1)
                brief(root,select=[1,1])
                with self.assertRaises(ValueError):
                    brief(root,select=[0])
            self.assertIn('1 errors | 1 review | 1 stress only',output.getvalue())
            self.assertIn('broken',output.getvalue())
            for name,expected in [('review_queue','two'),('selected','one')]:
                data = json.loads((root/(name+'.json')).read_text())
                self.assertEqual(data['outfits'],[{'slider_set':expected}])
            detail = json.loads((root/'triage.json').read_text())
            self.assertIn('1.5',detail['projects'][0]['stress'])
            self.assertEqual(detail['errors'],{'broken':'error'})
