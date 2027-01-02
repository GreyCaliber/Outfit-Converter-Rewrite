from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from assets import Mesh
from batch_review import brief, triage, worst_case
from imperial import encode
from shared_fit import best_strength, flags, review_findings
from stage3 import PREY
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
            projects = dict(one=dict(base,source={'slider_set':'one'},
                                     fit={'part':{'overhang':{'accepted':False}}}),
                            two=dict(base,source={'slider_set':'two'},
                                     fit={'part':{'fallback':'seam'}}))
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
            self.assertIn('overhang retained (part)',detail['projects'][0]['notes'])
            self.assertEqual(detail['errors'],{'broken':'error'})

    def test_review_findings_hidden_body_regression_notes_and_layers(self):
        def make_view(t_near, f_near):
            def side(n):
                return {'cloth': dict(area=100, near=n, visible=100 - n)}
            return {'front': dict(transfer=side(t_near), fit=side(f_near))}

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'review.json'
            path.write_text(json.dumps({'preset/xl/1/1': make_view(12, 16)}))
            high_regressing = dict(
                body_state='hidden',
                visible=['cloth'],
                shapes={'cloth': {'alpha': False}},
                fit={},
                review={'preset': [12., 88., 16., 84.], 'growth': [6., 94., 8., 92.]},
            )
            reasons, notes = review_findings(high_regressing, path)
            self.assertEqual(reasons, [])
            self.assertIn('Body hidden in game, skin not scored', notes)

            # Same scores when body is shown (or missing/unknown) flag regressions vs transfer.
            for state in ('shown', 'unknown', None):
                item = dict(high_regressing)
                if state is None:
                    item.pop('body_state')
                else:
                    item['body_state'] = state
                r, n = review_findings(item, path)
                self.assertIn('Average regression on preset', r)
                self.assertIn('Average regression on growth', r)
                self.assertIn('Inspect preset/xl/1/1 front (4.0 pp)', r)
                self.assertNotIn('Body hidden in game, skin not scored', n)

            # High score that improved over transfer goes to notes only, never flags.
            path.write_text(json.dumps({'preset/xl/1/1': make_view(20, 8)}))
            improved = dict(
                body_state='shown',
                visible=['cloth'],
                shapes={'cloth': {'alpha': True}},
                fit={},
                review={'preset': [20., 80., 8., 92.], 'growth': [10., 90., 6., 94.]},
            )
            r, n = review_findings(improved, path)
            self.assertEqual(r, [])
            self.assertIn('preset 8.0%', n)
            self.assertIn('growth 6.0%', n)
            self.assertIn('Texture transparency not scored', n)

            # Skipped/limited/retained passes alone produce notes, not flags.
            skipped = dict(
                body_state='shown',
                visible=[],
                shapes={},
                fit={
                    'p': {
                        'bridge': {'skipped': 'no_support'},
                        'exterior': {'guard': {'fallback': 'edge'}},
                        'regular': {'strength': 0.25},
                        'overhang': {'accepted': False},
                        'upper_bands': [{'accepted': False}],
                    }
                },
                review={'preset': [0., 100., 0., 100.]},
            )
            r, n = review_findings(skipped)
            self.assertEqual(r, [])
            for expected in ('Inspect center strap', 'Exterior correction skipped',
                             'Limited ordinary fit', 'upper strap retained (p)',
                             'overhang retained (p)'):
                self.assertIn(expected, n)

            # Unfitted piece still flags even when the body is hidden.
            unfitted = dict(high_regressing, fit={'p': {'fallback': 'seam'}})
            self.assertEqual(flags(unfitted, path), ['Unfitted piece'])

            # Layer-order flags trigger on >5% worst view or >2 pp regression (even when hidden).
            layer_abs = dict(
                high_regressing,
                layer_review={'worst': {'pose': 'winter/1/1', 'view': 'back', 'transfer': 4.0, 'fit': 5.5, 'delta': 1.5}},
            )
            self.assertEqual(flags(layer_abs, path), ['Layer order winter/1/1 back (5.5%)'])
            layer_reg = dict(
                high_regressing,
                layer_review={
                    'worst': {'pose': 'plus/1/1', 'view': 'side', 'transfer': 3.0, 'fit': 4.0, 'delta': 1.0},
                    'worst_delta': {'pose': 'winter/0.5/1', 'view': 'back', 'transfer': 1.0, 'fit': 3.5, 'delta': 2.5},
                },
            )
            self.assertEqual(flags(layer_reg, path), ['Layer order winter/0.5/1 back (3.5%)'])

    def _plane(self, name, y, morphs=None):
        # Front-facing (+Y) winding centered at z=80 to match robe_visibility.cjs culling/camera.
        v = np.array([[-6., y, 74.], [6., y, 74.], [6., y, 86.], [-6., y, 86.]])
        f = np.array([[0, 2, 1], [0, 3, 2]])
        return Mesh(name, v, f, morphs or {})

    def _shift(self, dy):
        return encode(np.tile([0., dy, 0.], (4, 1)))

    def test_exterior_scoring_keeps_full_strength_when_coverage_improves(self):
        body = self._plane('body', 0.)
        m = self._plane('cloth', -1., {'A': self._shift(0.)})
        n = self._plane('cloth', -1., {'A': self._shift(1.2)})
        tests = [('preset/0/1/1', {'A': 1.}), ('growth/test/1.5', {'A': -2.})]
        out, info = best_strength(body, m, n, tests, True)
        self.assertIs(out, n)
        self.assertEqual(info['kept'], 1.0)
        self.assertLess(info['near']['1.0'], info['near']['0'] - .01)
        self.assertEqual(set(info['hidden']), set(info['near']))
        # Same-object short-circuit keeps original without scoring.
        same, same_info = best_strength(body, m, m, tests, True)
        self.assertIs(same, m)
        self.assertEqual(same_info, {'kept': 0.})

    def test_exterior_scoring_rejects_edit_that_worsens_coverage(self):
        body = self._plane('body', 0.)
        m = self._plane('cloth', 1., {'A': self._shift(0.)})
        n = self._plane('cloth', 1., {'A': self._shift(-2.)})
        tests = [('preset/0/1/1', {'A': 1.})]
        out, info = best_strength(body, m, n, tests, True)
        self.assertIs(out, m)
        self.assertEqual(info['kept'], 0.0)
        self.assertGreater(info['near']['1.0'], info['near']['0'])

    def test_exterior_scoring_keeps_partial_strength_on_overshoot(self):
        body = self._plane('body', 0.)
        m = self._plane('cloth', -1., {'A': self._shift(0.), 'B': self._shift(1.8)})
        n = self._plane('cloth', -1., {'A': self._shift(4.), 'B': self._shift(0.3)})
        tests = [('preset/0/1/1', {'A': 1.}), ('preset/1/1/1', {'B': 1.})]
        out, info = best_strength(body, m, n, tests, True)
        self.assertEqual(info['kept'], 0.5)
        self.assertIsNot(out, m)
        self.assertIsNot(out, n)
        self.assertLess(info['near']['0.5'], info['near']['0'])
        self.assertLess(info['near']['0.5'], info['near']['1.0'])

    def test_exterior_scoring_rejects_edit_bad_only_at_intermediate_weight(self):
        body = self._plane('body', 0.)
        # A and B cancel at 100% weight and are zero at 0%, but A leads at 50% weight.
        m = self._plane('cloth', 0.5, {'A': self._shift(0.), 'B': self._shift(0.)})
        n = self._plane('cloth', 0.5, {'A': self._shift(-1.5), 'B': self._shift(1.5)})
        tests = [
            ('preset/0/0/1', {'A': 0., 'B': 0.}),
            ('preset_mid/winter/0.5/1', {'A': 1., 'B': 0.}),
            ('preset/0/1/1', {'A': 1., 'B': 1.}),
        ]
        out, info = best_strength(body, m, n, tests, True)
        self.assertIs(out, m)
        self.assertEqual(info['kept'], 0.0)
        self.assertGreater(info['near']['1.0'], info['near']['0'])

    def test_exterior_scoring_preserves_inputs_and_growth_records(self):
        body = self._plane('body', 0.)
        growth_rec = self._shift(5.)
        growth_bytes = growth_rec.tobytes()
        m = self._plane('cloth', -1., {'A': self._shift(0.), 'B': self._shift(1.8), PREY: growth_rec})
        n = self._plane('cloth', -1., {'A': self._shift(4.), 'B': self._shift(0.3), PREY: growth_rec})
        m_a_bytes, n_a_bytes = m.morphs['A'].tobytes(), n.morphs['A'].tobytes()
        m_active, n_active = m.active.copy(), n.active.copy()
        tests = [('preset/0/1/1', {'A': 1.}), ('preset/1/1/1', {'B': 1.})]
        out, info = best_strength(body, m, n, tests, True)
        self.assertEqual(info['kept'], 0.5)
        self.assertIs(out.morphs[PREY], growth_rec)
        self.assertEqual(growth_rec.tobytes(), growth_bytes)
        self.assertEqual(m.morphs['A'].tobytes(), m_a_bytes)
        self.assertEqual(n.morphs['A'].tobytes(), n_a_bytes)
        np.testing.assert_array_equal(m.active, m_active)
        np.testing.assert_array_equal(n.active, n_active)

