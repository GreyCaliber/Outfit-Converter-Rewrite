from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
from unittest.mock import patch

import numpy as np

from assets import ROOT, Mesh, fixture, preset_case
from batch_review import brief, build
from cassandra import pack
from exterior import hits
from imperial import dense, encode
from layers import check_lining, rear_crossings, waist_step
from prey_fit import fit_prey
from shared_fit import REVIEW_VIEWS, VIEWS, checks, guard, synthetic_obody_checks
from stage3 import GIANT, PREY
from underbust import fit_underbust, measure as underbust_measure, obody_audit


class SafeguardTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        self.f = np.array([[0, 1, 2]])

    def test_dual_baseline_guard_blocks_cumulative_edge_budget_drift(self):
        zero = encode(np.zeros_like(self.v))
        baseline = Mesh('garment', self.v, self.f, {'Belly': zero})
        # First pass already used +2.5 excess on an edge (rest=1, 2*rest=2, target len=4.5).
        first = replace(baseline, morphs={'Belly': encode(np.array([[0., 0., 0.], [3.5, 0., 0.], [0., 0., 0.]]))})
        # Second pass tries to add another +2.5 excess on top (would be +5.0 vs baseline).
        second = replace(first, morphs={'Belly': encode(np.array([[0., 0., 0.], [6.0, 0., 0.], [0., 0., 0.]]))})
        tests = [('p', {'Belly': 1.})]
        accepted, info = guard(first, second, tests, baseline=baseline)
        self.assertIsNone(info['fallback'])
        self.assertLess(info['regular']['strength'], 1.)
        self.assertIn('baseline_peak_increase', info)
        self.assertIn('baseline_local_increase', info)
        # Resulting excess over 2*rest should stay bounded relative to baseline.
        edge_len = np.linalg.norm(accepted.pose({'Belly': 1.})[1] - accepted.pose({'Belly': 1.})[0])
        self.assertLessEqual(edge_len, 2.5 + 0.0001)

    def test_dual_baseline_guard_preserves_prior_tension_relief(self):
        # Baseline has extreme edge length (excess=4.0 above 2*rest).
        baseline = Mesh('garment', self.v, self.f, {
            'Belly': encode(np.array([[0., 0., 0.], [5.0, 0., 0.], [0., 0., 0.]]))
        })
        # Previous accepted pass relieved tension down to length 2.5 (excess=0.5).
        relieved = replace(baseline, morphs={
            'Belly': encode(np.array([[0., 0., 0.], [1.5, 0., 0.], [0., 0., 0.]]))
        })
        # Later pass tries to push it back up to length 4.5 (excess=2.5, below baseline's 4.0
        # but +2.0 above relieved's peak allowance 0.5*1.12+0.5 = 1.06).
        reverted = replace(relieved, morphs={
            'Belly': encode(np.array([[0., 0., 0.], [3.5, 0., 0.], [0., 0., 0.]]))
        })
        accepted, info = guard(relieved, reverted, [('p', {'Belly': 1.})], baseline=baseline)
        self.assertIsNone(info['fallback'])
        self.assertLess(info['regular']['strength'], 1.)
        edge_len = np.linalg.norm(accepted.pose({'Belly': 1.})[1] - accepted.pose({'Belly': 1.})[0])
        self.assertLessEqual(edge_len, 2.0 + 0.5 * 1.12 + 0.5 + 0.0001)

    def test_dual_baseline_guard_checks_seams_against_baseline(self):
        v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [1., 0., 0.]])
        f = np.array([[0, 1, 2], [3, 2, 1]])
        baseline = Mesh('garment', v, f, {'Belly': encode(np.zeros_like(v))})
        # Simulate a seam drift on previous mesh relative to baseline.
        drifted = replace(baseline, morphs={'Belly': encode(np.array([[0., 0., 0.], [0., 0., 0.], [0., 0., 0.], [0.05, 0., 0.]]))})
        trial = replace(drifted, morphs={'Belly': encode(np.array([[0., 0., 0.], [0., 0., 0.], [0., 0., 0.], [0.05, 0., 0.]]))})
        kept, info = guard(drifted, trial, [('p', {'Belly': 1.})], baseline=baseline)
        self.assertIs(kept, drifted)
        self.assertIn('seam', info['fallback'])

    def test_preset_case_role_decoupling(self):
        cfg = fixture('inputs.json')
        reordered = {**cfg, 'cases': list(reversed(cfg['cases']))}
        for role in ('xl', 'baphomet_xl', 'winter', 'plus', 'experimental_plus'):
            self.assertEqual(preset_case(cfg, role), preset_case(reordered, role))
        # Legacy fixtures without explicit role keys fall back to (profile, mode).
        legacy = {
            'cases': [{k: v for k, v in c.items() if k != 'role'} for c in reversed(cfg['cases'])]
        }
        self.assertEqual(preset_case(legacy, 'plus')['profile'], 'baphomet.json')
        self.assertEqual(preset_case(legacy, 'winter')['mode'], 'interpolate_base_to_full')
        self.assertEqual(preset_case(legacy, 'xl')['profile'], 'bustier.json')

    def test_expanded_checks_and_advisory_obody_corners(self):
        cfg = fixture('inputs.json')
        poses = dict(checks(cfg, {'small': {}, 'big': {}}))
        for key in (
            'preset_mid/winter/0.25/1',
            'preset_mid/winter/0.5/1',
            'preset_mid/winter/0.75/1',
            'preset_mid/plus/0.25/1',
            'preset_mid/plus/0.5/1',
            'preset_mid/plus/0.75/1',
            'preset_plus_28',
            'preset_winter_59',
            'growth_combo/belly_plus_giant/0.6',
            'growth_combo/bvore_both/1.0',
        ):
            self.assertIn(key, poses)
        self.assertTrue({'opposite', 'rear_left', 'rear_right', 'rear_above'} <= REVIEW_VIEWS.keys())
        self.assertNotIn('opposite', VIEWS)
        corners = synthetic_obody_checks({'small': {}, 'big': {}})
        # Advisory corner checks must stay outside checks().
        for label, _ in corners:
            self.assertNotIn(label, poses)
        audit = obody_audit(1.0, corners)
        self.assertTrue(audit['advisory'])
        self.assertIn('obody_corner/high_grav_low_bust', audit['sign_inversions'])
        self.assertIn('obody_corner/high_bust_neg_grav', audit['amplifications'])

    def test_exterior_hits_deduplicates_shared_edge_ties(self):
        # Two triangles sharing the diagonal from (0,0) to (1,1) hit by one ray right on the edge.
        v = np.array([[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.]])
        f = np.array([[0, 1, 2], [0, 2, 3]])
        origins = np.array([[0.5, 0.5, -1.0]])
        directions = np.array([[0.0, 0.0, 1.0]])
        idx, depth, hit_v, hit_f = hits(v, f, origins, directions)
        self.assertEqual(len(idx), 1)
        self.assertEqual(int(idx[0]), 0)
        self.assertAlmostEqual(float(depth[0]), 1.0)
        self.assertEqual(hit_v.shape, (1, 3))
        self.assertEqual(len(hit_f), 1)

    def test_rear_crossings_masks_body_occluded_samples(self):
        inner_v = np.array([[-2., -6., 70.], [2., -6., 70.], [0., -6., 74.]])
        outer_v = np.array([[-2., -5., 70.], [2., -5., 70.], [0., -5., 74.]])
        body_v = np.array([[-3., -8., 68.], [3., -8., 68.], [0., -8., 76.]])
        inner = Mesh('inner', inner_v, self.f)
        outer = Mesh('outer', outer_v, self.f)
        body = Mesh('body', body_v, self.f)
        unmasked = rear_crossings([inner, outer], {}, angles=(0,), step=.5)
        masked = rear_crossings([inner, outer], {}, angles=(0,), step=.5, body=body)
        self.assertGreater(unmasked['0'], 0)
        self.assertEqual(masked['0'], 0)

    def test_check_lining_accepts_tapered_partial_strength(self):
        inner_v = np.array([[-2., -6., 70.], [2., -6., 70.], [0., -6., 74.]])
        outer_v = np.array([[-2., -5., 70.], [2., -5., 70.], [0., -5., 74.]])
        inner = Mesh('inner', inner_v, self.f)
        outer = Mesh('outer', outer_v, self.f, {'AppleCheeks': encode(np.zeros_like(outer_v))})
        changes = {'AppleCheeks': encode(np.array([[0., -2., 0.], [0., -2., 0.], [0., -2., 0.]]))}
        called = []

        def fake_guard(m, trial, tests):
            called.append(trial)
            if len(called) == 1:
                return m, {'fallback': None, 'regular': {'strength': 0.5}}
            return trial, {'fallback': None, 'regular': {'strength': 0.6}}

        with patch('layers.limit_edges', return_value=replace(outer, morphs=changes)):
            with patch('layers.rear_crossings', side_effect=[{'0': 80}, {'0': 20}, {'0': 80}, {'0': 20}]):
                moved, info = check_lining(inner, outer, outer, changes, {}, {}, [], fake_guard,
                                           average=lambda v, p: np.eye(len(v)))
        self.assertIsNotNone(info)
        self.assertTrue(info['guard'].get('tapered'))
        self.assertEqual(info['guard']['regular']['strength'], 0.6)

    def test_waist_step_recovers_with_reduced_scale_fallback(self):
        outer_v = np.array([[-8., -5., 75.], [8., -5., 75.], [0., -5., 85.]])
        inner = Mesh('inner', outer_v + [0., -1., 0.], self.f)
        outer = Mesh('outer', outer_v, self.f, {'AppleCheeks': encode(np.zeros_like(outer_v))})
        attempts = []

        def fake_check(inner_, orig_, outer_, changes_, *args, **kwargs):
            attempts.append(changes_['AppleCheeks'])
            if len(attempts) == 1:
                return outer_, None
            return replace(outer_, morphs=changes_), {'scores': {'winter': [0, 0], 'plus': [0, 0]}}

        with patch('layers.lining_edges', return_value=np.array([[-1., -1., 0.], [1., -1., 0.], [0., -1., 0.]])):
            with patch('layers.rear_crossings', side_effect=[
                {'0': 30}, {'0': 5}, {'0': 0}, {'0': 0}, {'0': 0}, {'0': 0},
            ]):
                with patch('layers.check_lining', side_effect=fake_check):
                    moved, info = waist_step(inner, outer, outer, {'xl': {}, 'winter': {}, 'plus': {}},
                                             [], lambda v, p: np.eye(len(v)), lambda m, n, t: (n, {'fallback': None}), False)
        self.assertIsNotNone(info)
        self.assertEqual(info['attempt'], 'primary/0.7')
        self.assertEqual(len(attempts), 2)

    def test_underbust_measure_ignores_intentional_rest_opening(self):
        # Skin sits at y=6 across the center, garment sits at x>1 only (leaving x<=1 open at rest).
        body_v = np.array([[-2., 6., 80.], [2., 6., 80.], [2., 6., 90.], [-2., 6., 90.]])
        body_f = np.array([[0, 1, 2], [0, 2, 3]])
        cloth_v = np.array([[2., 5., 80.], [6., 5., 80.], [6., 5., 90.], [2., 5., 90.]])
        body = Mesh('body', body_v, body_f)
        cloth = Mesh('cloth', cloth_v, body_f)
        _, _, exposed, score = underbust_measure(body, cloth, {}, 0, step=.5)
        self.assertEqual(exposed, 0)
        self.assertEqual(score(cloth), 0)

    def test_underbust_records_diagnostics_and_transparent_tag_on_fallback(self):
        v = np.array([[0., 5., 80.], [2., 5., 80.], [0., 5., 90.]])
        cloth = Mesh('top', v, self.f, {'Breasts': encode(np.zeros_like(v)), 'BreastGravity2': encode(np.zeros_like(v))})
        body = Mesh('body', v, self.f)
        diag = {}
        with patch('underbust.panel', return_value=cloth):
            with patch('underbust.measure', return_value=(self.f, np.array([0.4]), 100, lambda n: 20)):
                out, details = fit_underbust(body, {'top': cloth}, [{'Breasts': 1.0, 'BreastGravity2': 0.5}],
                                             [], lambda v_, p_: np.eye(len(v_)),
                                             lambda m, n, t: (m, {'fallback': 'edge growth'}),
                                             diagnostics=diag)
        self.assertEqual(details, {})
        self.assertEqual(diag['reason'], 'edge growth')
        self.assertIn('top', out)

    def test_prey_fit_records_fallback_attempt_and_transparent_flag(self):
        v = np.array([[0., 30., 60.], [2., 30., 60.], [0., 30., 70.]])
        prey_vec = np.tile([0., 40., 0.], (3, 1))
        body = Mesh('body', v, self.f, {PREY: encode(prey_vec)})
        outer = Mesh('dress', v, self.f, {PREY: encode(prey_vec)})
        calls = []

        def fake_guard(m, trial, tests):
            calls.append(trial)
            if len(calls) == 1:
                return m, {'fallback': 'edge growth', 'growth': {'strength': 0.0}}
            return trial, {'fallback': None, 'growth': {'strength': 0.9}}

        def fake_measure(*args, **kwargs):
            if len(args) < 7:
                return {'1.0': {'front': {'old': {'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000}}}}}
            return {
                lv: {'front': {
                    'old': {'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000}},
                    'new': {'dress': {'blocked': 50, 'covered': 3000, 'area': 4000, 'near': 5, 'visible': 3050}},
                }}
                for lv in ('0.4', '1.0', '1.5')
            }

        with patch('prey_fit.measure', side_effect=fake_measure):
            with patch('prey_fit.np.count_nonzero', return_value=20):
                out, log = fit_prey(body, {'dress': outer}, {}, [], {'front': (0, 0)}, set(), set(),
                                    fake_guard, lambda v_, p_: np.eye(len(v_)))
        self.assertEqual(log['dress']['attempt'], 'scale/0.7')
        self.assertEqual(len(calls), 2)

    def test_robe_visibility_reports_deep_occlusion_without_changing_near(self):
        # robe_visibility.cjs centers the orthographic camera at z=80.
        body_v = pack(np.array([[-5., 0., 75.], [0., 0., 85.], [5., 0., 75.]]))
        body_f = pack(np.array([[0, 1, 2]]), '<u2')
        # Garment sits 1 unit in front (gap=-1 => visible), 1 unit behind (gap=1 => near),
        # and 4 units behind (gap=4 > 2 => deep, not near).
        vis_v = pack(np.array([[-5., 1., 75.], [0., 1., 85.], [5., 1., 75.]]))
        near_v = pack(np.array([[-5., -1., 75.], [0., -1., 85.], [5., -1., 75.]]))
        deep_v = pack(np.array([[-5., -4., 75.], [0., -4., 85.], [5., -4., 75.]]))
        job = {
            'body': body_f,
            'pieces': [{'name': 'cloth', 'faces': body_f, 'double': True}],
            'size': 64,
            'span': 20,
            'views': {'front': [0, 0]},
            'frames': {
                'test': {
                    'body': body_v,
                    'garments': {
                        'vis': {'cloth': vis_v},
                        'near': {'cloth': near_v},
                        'deep': {'cloth': deep_v},
                    },
                }
            },
        }
        out = json.loads(subprocess.check_output(
            ['node', str(ROOT / 'robe_visibility.cjs')],
            input=json.dumps(job).encode(),
        ))
        vis_row = out['test']['front']['vis']['cloth']
        near_row = out['test']['front']['near']['cloth']
        deep_row = out['test']['front']['deep']['cloth']
        self.assertGreater(vis_row['visible'], 0)
        self.assertEqual(vis_row['near'], 0)
        self.assertEqual(vis_row['deep'], 0)
        self.assertGreater(near_row['near'], 0)
        self.assertEqual(near_row['deep'], 0)
        self.assertGreater(deep_row['deep'], 0)
        self.assertEqual(deep_row['near'], 0)

    def test_deep_delta_is_reporting_only_in_batch_review(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            item = {
                'source': {},
                'fit': {},
                'flags': [],
                'review_file': 'review1.json',
                'review': {k: [0, 100, 0, 100] for k in ('preset', 'growth', 'loss')},
                'review_deep': {'preset': [1.0, 5.5, 4.5]},
                'pass_diagnostics': {'underbust': {'reason': 'no single eligible underbust panel'}},
            }
            (root / 'build.json').write_text(json.dumps({'projects': {'outfit': item}}))
            for fname in ('review1.json', 'errors.json'):
                (root / fname).write_text('{}')
            with redirect_stdout(StringIO()):
                brief(root)
            build(root)
            self.assertEqual(json.loads((root / 'review_queue.json').read_text())['outfits'], [])
            row = json.loads((root / 'triage.json').read_text())['projects'][0]
            self.assertEqual(row['deep_delta'], {'preset': [1.0, 5.5, 4.5]})
            self.assertEqual(row['pass_diagnostics'], item['pass_diagnostics'])
            html = (root / 'index.html').read_text(encoding='utf8')
            self.assertIn('Deep occlusion (reporting only)', html)
            self.assertIn('+4.50 pp', html)


if __name__ == '__main__':
    unittest.main()
