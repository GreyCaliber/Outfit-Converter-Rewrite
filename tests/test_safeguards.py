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
from geometry import edge_budget, edges, field_fingerprint, lengths
from imperial import dense, encode, seams
from layers import check_lining, fit_rear_stack, rear_crossings, refine_lining, waist_step
from panels import limit_edges
from prey_fit import fit_prey
from shared_fit import (REVIEW_VIEWS, VIEWS, average, calibration, checks,
                        guard, synthetic_obody_checks)
from stage3 import PREY
from underbust import fit_underbust, measure as underbust_measure, obody_audit


class SafeguardTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        self.f = np.array([[0, 1, 2]])

    def test_dual_baseline_guard_blocks_cumulative_edge_budget_drift(self):
        zero = encode(np.zeros_like(self.v))
        baseline = Mesh('garment', self.v, self.f, {'Belly': zero})
        # Admissible first pass: rest=1.0, 2*rest=2.0, cap=2.5, first length=2.4 (dx=1.4).
        first = replace(baseline, morphs={'Belly': encode(np.array([[0., 0., 0.], [1.4, 0., 0.], [0., 0., 0.]]))})
        # Second pass tries to push edge length to 7.0 (far past baseline-derived cap 2.5).
        second = replace(first, morphs={'Belly': encode(np.array([[0., 0., 0.], [6.0, 0., 0.], [0., 0., 0.]]))})
        tests = [('p', {'Belly': 1.})]
        accepted, info = guard(first, second, tests, baseline=baseline)
        self.assertIsNone(info['fallback'])
        self.assertLess(info['regular']['strength'], 1.)
        self.assertIn('baseline_peak_increase', info)
        self.assertIn('baseline_local_increase', info)
        edge_len = np.linalg.norm(accepted.pose({'Belly': 1.})[1] - accepted.pose({'Belly': 1.})[0])
        self.assertLessEqual(edge_len, 2.5 + 0.0001)

    def test_dual_baseline_guard_handles_already_over_budget_previous_fit(self):
        baseline = Mesh('garment', self.v, self.f, {'Belly': encode(np.zeros_like(self.v))})
        # Previous accepted fit already sits at length 4.5 (above baseline cap 2.5).
        over = replace(baseline, morphs={'Belly': encode(np.array([[0., 0., 0.], [3.5, 0., 0.], [0., 0., 0.]]))})
        tests = [('p', {'Belly': 1.})]
        # Candidate that worsens (4.5 -> 5.5) must be stopped (strength=0.0, stays at 4.5).
        worse = replace(over, morphs={'Belly': encode(np.array([[0., 0., 0.], [4.5, 0., 0.], [0., 0., 0.]]))})
        kept, info_worse = guard(over, worse, tests, baseline=baseline)
        self.assertEqual(info_worse['regular']['strength'], 0.)
        self.assertAlmostEqual(float(np.linalg.norm(kept.pose({'Belly': 1.})[1] - kept.pose({'Belly': 1.})[0])), 4.5, places=4)
        self.assertTrue(info_worse.get('preexisting_over_budget'))
        # Candidate that preserves (4.5 -> 4.5) stays admissible.
        same = replace(over, morphs={'Belly': encode(np.array([[0., 0., 0.], [3.5, 0., 0.], [0., 0., 0.]]))})
        kept_same, info_same = guard(over, same, tests, baseline=baseline)
        self.assertIsNone(info_same['fallback'])
        self.assertTrue(info_same.get('over_budget_preserved'))
        self.assertAlmostEqual(float(np.linalg.norm(kept_same.pose({'Belly': 1.})[1] - kept_same.pose({'Belly': 1.})[0])), 4.5, places=4)
        # Candidate that reduces violation (4.5 -> 3.5, still > cap 2.5) must be accepted!
        better = replace(over, morphs={'Belly': encode(np.array([[0., 0., 0.], [2.5, 0., 0.], [0., 0., 0.]]))})
        reduced, info_better = guard(over, better, tests, baseline=baseline)
        self.assertIsNone(info_better['fallback'])
        self.assertEqual(info_better['regular']['strength'], 1.)
        self.assertTrue(info_better.get('over_budget_reduced'))
        self.assertAlmostEqual(float(np.linalg.norm(reduced.pose({'Belly': 1.})[1] - reduced.pose({'Belly': 1.})[0])), 3.5, places=4)

    def test_dual_baseline_guard_preserves_prior_tension_relief(self):
        baseline = Mesh('garment', self.v, self.f, {
            'Belly': encode(np.array([[0., 0., 0.], [5.0, 0., 0.], [0., 0., 0.]]))
        })
        relieved = replace(baseline, morphs={
            'Belly': encode(np.array([[0., 0., 0.], [1.5, 0., 0.], [0., 0., 0.]]))
        })
        reverted = replace(relieved, morphs={
            'Belly': encode(np.array([[0., 0., 0.], [3.5, 0., 0.], [0., 0., 0.]]))
        })
        accepted, info = guard(relieved, reverted, [('p', {'Belly': 1.})], baseline=baseline)
        self.assertIsNone(info['fallback'])
        self.assertLess(info['regular']['strength'], 1.)
        edge_len = np.linalg.norm(accepted.pose({'Belly': 1.})[1] - accepted.pose({'Belly': 1.})[0])
        self.assertLessEqual(edge_len, 2.0 + 0.5 * 1.12 + 0.5 + 0.0001)

    def test_dual_baseline_guard_checks_individual_seam_pairs(self):
        # Two distinct seam groups: (1, 3) already drifted to 0.2 on both baseline and m,
        # while (0, 4) is closed (0.0). Opening (0, 4) to 0.05 (< 0.2!) MUST still be rejected.
        v = np.array([
            [0., 0., 0.], [1., 0., 0.], [0., 1., 0.],
            [1., 0., 0.], [0., 0., 0.],
        ])
        f = np.array([[0, 1, 2], [4, 3, 2]])
        base_disp = np.zeros_like(v)
        base_disp[3, 0] = 0.2
        baseline = Mesh('garment', v, f, {'Belly': encode(base_disp)})
        trial_disp = base_disp.copy()
        trial_disp[4, 0] = 0.05
        trial = replace(baseline, morphs={'Belly': encode(trial_disp)})
        kept, info = guard(baseline, trial, [('p', {'Belly': 1.})], baseline=baseline)
        self.assertIs(kept, baseline)
        self.assertIn('seam', info['fallback'])
        self.assertEqual(sorted(info['limiting_seam']), [0, 4])

    def test_dual_baseline_guard_checks_seams_against_baseline(self):
        v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [1., 0., 0.]])
        f = np.array([[0, 1, 2], [3, 2, 1]])
        baseline = Mesh('garment', v, f, {'Belly': encode(np.zeros_like(v))})
        drifted = replace(baseline, morphs={'Belly': encode(np.array([[0., 0., 0.], [0., 0., 0.], [0., 0., 0.], [0.05, 0., 0.]]))})
        worse = replace(drifted, morphs={'Belly': encode(np.array([[0., 0., 0.], [0., 0., 0.], [0., 0., 0.], [0.08, 0., 0.]]))})
        kept, info = guard(drifted, worse, [('p', {'Belly': 1.})], baseline=baseline)
        self.assertIs(kept, drifted)
        self.assertIn('seam', info['fallback'])

    def test_transfer_local_tapering_preserves_unconstrained_vertices_and_matches_budget(self):
        # Build a strip of quads along X where only edge (0, 1) gets over-stretched;
        # vertices far along X remain unconstrained and should preserve outward displacement.
        xs = np.array([0., 1., 2., 3., 4., 5., 6.])
        v = np.array([[x, 0., z] for x in xs for z in (0., 1.)])
        f = np.array([[2 * i, 2 * i + 2, 2 * i + 1] for i in range(len(xs) - 1)] +
                     [[2 * i + 1, 2 * i + 2, 2 * i + 3] for i in range(len(xs) - 1)])
        pairs = edges(f)
        rest = lengths(v, pairs)
        A = average(v, pairs)
        groups = seams(v)
        zero = encode(np.zeros_like(v))
        baseline = Mesh('strip', v, f, {PREY: zero})
        desired = np.zeros_like(v)
        desired[:, 1] = 2.0  # Uniform outward belly clearance everywhere.
        desired[0, 0] = -4.0  # Single tight local stretch at left edge (0, 1)/(0, 2).
        trial = replace(baseline, morphs={PREY: encode(desired)})
        orig_morph_ref = trial.morphs[PREY]
        tests = [('growth/prey/1.5', {PREY: 1.5})]
        # Shared budget check.
        t_diag = {}
        tapered = limit_edges(baseline, baseline, trial, tests, A, groups,
                              pairs=pairs, rest=rest, rounds=8, smooth_steps=1, diagnostics=t_diag)
        # Input trial must not be mutated in place.
        self.assertIs(trial.morphs[PREY], orig_morph_ref)
        self.assertIsNot(tapered, baseline)
        accepted, info = guard(baseline, tapered, tests, baseline=baseline)
        self.assertIsNone(info['fallback'])
        self.assertEqual(info['growth']['strength'], 1.)
        # Unconstrained far end must retain outward Y clearance (~2.0).
        out_field = dense(accepted, PREY)
        self.assertGreater(out_field[-1, 1], 1.5)
        # Constrained edge must obey edge_budget().
        cap = edge_budget(rest, lengths(baseline.pose(tests[0][1]), pairs))[2]
        self.assertTrue(np.all(lengths(accepted.pose(tests[0][1]), pairs) <= cap + 0.0001))

    def test_failed_prey_candidate_does_not_mutate_input_meshes(self):
        v = np.array([[0., 30., 60.], [2., 30., 60.], [0., 30., 70.]])
        prey_vec = np.tile([0., 40., 0.], (3, 1))
        body = Mesh('body', v, self.f, {PREY: encode(prey_vec)})
        outer = Mesh('dress', v, self.f, {PREY: encode(prey_vec)})
        orig_morph = outer.morphs[PREY]
        orig_bytes = orig_morph.tobytes()
        diag = {}

        def reject_seam(m, n, tests):
            return m, {'fallback': 'seam at test', 'growth': {'strength': 0.}}

        fake_old = {'1.0': {'front': {'old': {'dress': {
            'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000,
        }}}}}
        with patch('prey_fit.measure', return_value=fake_old):
            with patch('prey_fit.np.count_nonzero', return_value=20):
                out, log = fit_prey(body, {'dress': outer}, {}, [('growth/p/1.5', {PREY: 1.5})],
                                    {'front': (0, 0)}, set(), set(), reject_seam,
                                    lambda v_, p_: np.eye(len(v_)), diagnostics=diag)
        self.assertEqual(log, {})
        self.assertIs(out['dress'], outer)
        self.assertIs(outer.morphs[PREY], orig_morph)
        self.assertEqual(outer.morphs[PREY].tobytes(), orig_bytes)
        self.assertIn('reason', diag)

    def test_prey_fit_keeps_fixed_occluder_visible_and_recovers_with_reduced_scale(self):
        v = np.array([[0., 30., 60.], [2., 30., 60.], [0., 30., 70.]])
        prey_vec = np.tile([0., 40., 0.], (3, 1))
        body = Mesh('body', v, self.f, {PREY: encode(prey_vec)})
        moving = Mesh('dress', v, self.f, {PREY: encode(prey_vec)})
        fixed = Mesh('belt', v, self.f, {PREY: encode(prey_vec)})
        seen_measure_parts = []
        calls = []

        def fake_guard(m, trial, tests):
            calls.append(trial)
            # First two full-scale attempts constrained; reduced scale succeeds.
            if len(calls) <= 2:
                return m, {'fallback': None, 'growth': {'strength': 0.1}}
            return trial, {'fallback': None, 'growth': {'strength': 0.9}}

        def fake_measure(body_, parts_, *args, **kwargs):
            seen_measure_parts.append(set(parts_.keys()))
            if len(args) < 5:
                return {'1.0': {'front': {'old': {
                    'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000},
                    'belt': {'blocked': 10, 'covered': 500, 'area': 500, 'near': 2, 'visible': 498},
                }}}}
            return {
                lv: {'front': {
                    'old': {
                        'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000},
                        'belt': {'blocked': 10, 'covered': 500, 'area': 500, 'near': 2, 'visible': 498},
                    },
                    'new': {
                        'dress': {'blocked': 50, 'covered': 3000, 'area': 4000, 'near': 5, 'visible': 3050},
                        'belt': {'blocked': 10, 'covered': 500, 'area': 500, 'near': 2, 'visible': 498},
                    },
                }}
                for lv in ('0.4', '1.0', '1.5')
            }

        with patch('prey_fit.measure', side_effect=fake_measure):
            with patch('prey_fit.limit_edges', side_effect=lambda orig, m, tr, *a, **kw: tr):
                with patch('prey_fit.np.count_nonzero', return_value=20):
                    out, log = fit_prey(body, {'dress': moving, 'belt': fixed}, {},
                                        [('growth/p/1.5', {PREY: 1.5})], {'front': (0, 0)},
                                        set(), set(), fake_guard, lambda v_, p_: np.eye(len(v_)),
                                        fixed_names={'belt'})
        # Fixed piece must remain unmodified AND still be passed to measure() as an occluder.
        self.assertIs(out['belt'], fixed)
        self.assertTrue(all('belt' in keys for keys in seen_measure_parts))
        self.assertIn('dress', log)
        self.assertNotIn('belt', log)

    def test_preset_case_role_decoupling_and_reordered_calibration(self):
        cfg = fixture('inputs.json')
        reordered = {**cfg, 'cases': list(reversed(cfg['cases']))}
        for role in ('xl', 'baphomet_xl', 'winter', 'plus', 'experimental_plus'):
            self.assertEqual(preset_case(cfg, role), preset_case(reordered, role))
        defaults = {'small': {}, 'big': {}}
        self.assertEqual(calibration(cfg, defaults), calibration(reordered, defaults))
        legacy = {
            'cases': [{k: v for k, v in c.items() if k != 'role'} for c in reversed(cfg['cases'])]
        }
        self.assertEqual(preset_case(legacy, 'plus')['profile'], 'baphomet.json')
        self.assertEqual(preset_case(legacy, 'winter')['mode'], 'interpolate_base_to_full')
        self.assertEqual(preset_case(legacy, 'xl')['profile'], 'bustier.json')

    def test_expanded_checks_intermediate_growth_and_advisory_obody_corners(self):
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
            'growth_combo/winter_50_belly/0.6',
            'growth_combo/plus_50_belly_giant/0.6',
            'growth_combo/plus_50_bvore_both/0.6',
        ):
            self.assertIn(key, poses)
        self.assertTrue({'opposite', 'rear_left', 'rear_right', 'rear_above'} <= REVIEW_VIEWS.keys())
        self.assertNotIn('opposite', VIEWS)
        corners = synthetic_obody_checks({'small': {}, 'big': {}})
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
        hit_f, idx, depth = hits(v[f], origins, -3)
        self.assertEqual(len(idx), 1)
        self.assertEqual(int(idx[0]), 0)
        self.assertIn(int(hit_f[0]), (0, 1))
        # axis=-3 gives depth = -1 * (origin_z - tri_z) = -1 * (-1 - 0) = +1.0.
        self.assertAlmostEqual(float(depth[0]), 1.0)

    def test_rear_crossings_masks_body_occluded_samples(self):
        inner_v = np.array([[-2., -6., 70.], [2., -6., 70.], [0., -6., 74.]])
        outer_v = np.array([[-2., -5., 70.], [2., -5., 70.], [0., -5., 74.]])
        body_v = np.array([[-3., -8., 68.], [3., -8., 68.], [0., -8., 76.]])
        inner = Mesh('inner', inner_v, self.f)
        outer = Mesh('outer', outer_v, self.f)
        body = Mesh('body', body_v, self.f)
        unmasked = rear_crossings([inner, outer], {}, angles=(0,), step=.5)
        masked = rear_crossings([inner, outer], {}, angles=(0,), step=.5, body=body)
        self.assertGreater(unmasked[0][0], 0)
        self.assertEqual(masked[0][0], 0)

    def test_waist_step_propagates_body_to_rear_crossings_and_check_lining(self):
        outer_v = np.array([[-8., -5., 75.], [8., -5., 75.], [0., -5., 85.]])
        inner = Mesh('inner', outer_v + [0., -1., 0.], self.f)
        outer = Mesh('outer', outer_v, self.f, {'AppleCheeks': encode(np.zeros_like(outer_v))})
        body_sentinel = object()
        seen_rc_bodies = []
        seen_cl_bodies = []

        def fake_rc(*args, **kwargs):
            seen_rc_bodies.append(kwargs.get('body'))
            return {0: [30 if len(seen_rc_bodies) == 1 else 5]}

        def fake_check(*args, **kwargs):
            seen_cl_bodies.append(kwargs.get('body'))
            return replace(outer, morphs=args[3]), {'scores': {'winter': [0, 0], 'plus': [0, 0]}}

        with patch('layers.lining_edges', return_value=np.array([[-1., -1., 0.], [1., -1., 0.], [0., -1., 0.]])):
            with patch('layers.rear_crossings', side_effect=fake_rc):
                with patch('layers.check_lining', side_effect=fake_check):
                    moved, info = waist_step(inner, outer, outer, {'xl': {}, 'winter': {}, 'plus': {}},
                                             [], lambda v, p: np.eye(len(v)),
                                             lambda m, n, t: (n, {'fallback': None}), False,
                                             body=body_sentinel)
        self.assertIsNotNone(info)
        self.assertTrue(seen_rc_bodies and all(b is body_sentinel for b in seen_rc_bodies))
        self.assertTrue(seen_cl_bodies and all(b is body_sentinel for b in seen_cl_bodies))

    def test_refine_lining_threads_body_into_refine_waistband(self):
        inner_v = np.array([[-2., -6., 65.], [2., -6., 65.], [0., -6., 75.]])
        outer_v = np.array([[-2., -5., 65.], [2., -5., 65.], [0., -5., 105.]])
        inner = Mesh('inner', inner_v, self.f)
        outer = Mesh('outer', outer_v, self.f, {
            'AppleCheeks': encode(np.zeros_like(outer_v)),
            'SSBBW3 body': encode(np.zeros_like(outer_v)),
        })
        body_sentinel = object()
        fake_detail = {'scores': {'winter': [100, 60], 'plus': [100, 60]}, 'guard': {}, 'peak_motion': 0.5}
        with patch('layers.lining_clearance', return_value=np.ones_like(outer_v)):
            with patch('layers.lining_edges', return_value=np.ones_like(outer_v)):
                with patch('layers.check_lining', return_value=(outer, fake_detail)):
                    with patch('layers.refine_waistband', return_value=(outer, None)) as rw:
                        refine_lining(inner, outer, outer, {}, {}, [], average, guard,
                                      xl={}, body=body_sentinel)
        self.assertEqual(rw.call_args.kwargs['body'], body_sentinel)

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
            with patch('layers.rear_crossings', side_effect=[{0: [80]}, {0: [20]}, {0: [80]}, {0: [20]}]):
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
                {0: [30]}, {0: [5]}, {0: [0]}, {0: [0]}, {0: [0]}, {0: [0]},
            ]):
                with patch('layers.check_lining', side_effect=fake_check):
                    moved, info = waist_step(inner, outer, outer, {'xl': {}, 'winter': {}, 'plus': {}},
                                             [], lambda v, p: np.eye(len(v)), lambda m, n, t: (n, {'fallback': None}), False)
        self.assertIsNotNone(info)
        self.assertEqual(info['attempt'], 'primary/0.7')
        self.assertEqual(len(attempts), 2)

    def test_underbust_measure_ignores_intentional_rest_opening(self):
        # Garment begins at x=2.1 while body ends at x=2.0 -> genuine opening.
        body_v = np.array([[-2., 6., 80.], [2., 6., 80.], [2., 6., 90.], [-2., 6., 90.]])
        body_f = np.array([[0, 1, 2], [0, 2, 3]])
        cloth_v = np.array([[2.1, 5., 80.], [6., 5., 80.], [6., 5., 90.], [2.1, 5., 90.]])
        body = Mesh('body', body_v, body_f)
        cloth = Mesh('cloth', cloth_v, body_f)
        _, _, exposed, score = underbust_measure(body, cloth, {}, 0, step=.5)
        self.assertEqual(exposed, 0)
        self.assertEqual(score(cloth), 0)

    def test_underbust_measure_shared_boundary_and_moving_opening(self):
        body_v = np.array([[-2., 6., 80.], [2., 6., 80.], [2., 6., 90.], [-2., 6., 90.]])
        body_f = np.array([[0, 1, 2], [0, 2, 3]])
        body = Mesh('body', body_v, body_f)
        # Shared boundary at x=2.0 produces legitimate hits on the overlapping column.
        shared_cloth = Mesh('cloth', np.array([[2.0, 5., 80.], [6., 5., 80.], [6., 5., 90.], [2.0, 5., 90.]]), body_f)
        _, _, shared_exposed, _ = underbust_measure(body, shared_cloth, {}, 0, step=.5)
        self.assertGreater(shared_exposed, 0)
        # Moving intentional opening: starts at x=0 at rest, shifts right to x=2.5 when posed.
        shift = np.tile([2.5, 0., 0.], (4, 1))
        moving_cloth = Mesh('cloth', np.array([[0., 5., 80.], [4., 5., 80.], [4., 5., 90.], [0., 5., 90.]]),
                            body_f, {'Open': encode(shift)})
        _, _, moving_exposed, score_moving = underbust_measure(body, moving_cloth, {'Open': 1.}, 0, step=.5)
        self.assertEqual(moving_exposed, 0)
        self.assertEqual(score_moving(moving_cloth), 0)
        # If an edit pulls a previously covering panel away to expose skin, score() MUST penalize it.
        covering = Mesh('cloth', np.array([[-2., 5., 80.], [2., 5., 80.], [2., 5., 90.], [-2., 5., 90.]]), body_f)
        _, _, _, score_cov = underbust_measure(body, covering, {}, 0, step=.5)
        pulled_away = Mesh('cloth', np.array([[3., 5., 80.], [6., 5., 80.], [6., 5., 90.], [3., 5., 90.]]), body_f)
        self.assertGreater(score_cov(pulled_away), 0)

    def test_underbust_records_diagnostics_and_transparent_tag_on_fallback(self):
        # Include an interior vertex (0, 5, 85) so open-edge pinning leaves nonzero support.
        v = np.array([
            [-4., 5., 80.], [0., 5., 80.], [4., 5., 80.],
            [-4., 5., 85.], [0., 5., 85.], [4., 5., 85.],
            [-4., 5., 90.], [0., 5., 90.], [4., 5., 90.],
        ])
        f = np.array([
            [0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4],
            [3, 4, 7], [3, 7, 6], [4, 5, 8], [4, 8, 7],
        ])
        cloth = Mesh('top', v, f, {
            'Breasts': encode(np.zeros_like(v)),
            'BreastGravity2': encode(np.zeros_like(v)),
        })
        body = Mesh('body', v, f)
        # Valid ratio (1.0/1.0=1.0 <= 1.5), nonzero-gain first pose, and >=60 contacts.
        sweep = [
            {'Breasts': 1.0, 'BreastGravity2': 0.5},
            {'Breasts': 1.0, 'BreastGravity2': 1.0},
        ]
        diag = {}
        fake_faces = np.repeat(np.array([[1, 4, 5]]), 61, axis=0)
        fake_gaps = np.full(61, 0.4)
        with patch('underbust.panel', return_value=cloth):
            with patch('underbust.measure', return_value=(fake_faces, fake_gaps, 100, lambda n: 20)):
                out, details = fit_underbust(body, {'top': cloth}, sweep, [],
                                             lambda v_, p_: np.eye(len(v_)),
                                             lambda m, n, t: (m, {'fallback': 'edge growth'}),
                                             diagnostics=diag)
        self.assertEqual(details, {})
        self.assertEqual(diag['reason'], 'edge growth')
        self.assertTrue(diag.get('attempts_tried'))
        self.assertIn('top', out)

    def test_underbust_tags_alpha_unscored_on_accepted_transparent_panel(self):
        # Include an interior vertex (0, 5, 85) so open-edge pinning leaves nonzero support.
        v = np.array([
            [-4., 5., 80.], [0., 5., 80.], [4., 5., 80.],
            [-4., 5., 85.], [0., 5., 85.], [4., 5., 85.],
            [-4., 5., 90.], [0., 5., 90.], [4., 5., 90.],
        ])
        f = np.array([
            [0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4],
            [3, 4, 7], [3, 7, 6], [4, 5, 8], [4, 8, 7],
        ])
        cloth = Mesh('top', v, f, {
            'Breasts': encode(np.zeros_like(v)),
            'BreastGravity2': encode(np.zeros_like(v)),
        })
        body = Mesh('body', v, f)
        sweep = [
            {'Breasts': 1.0, 'BreastGravity2': 0.5},
            {'Breasts': 1.0, 'BreastGravity2': 1.0},
        ]
        # Repeat a face referencing interior vertex 4 so hits >= 60.
        fake_faces = np.repeat(np.array([[1, 4, 5]]), 61, axis=0)
        fake_gaps = np.full(61, 0.4)
        with patch('underbust.panel', return_value=cloth):
            with patch('underbust.measure', return_value=(fake_faces, fake_gaps, 100, lambda n: 10)):
                out, details = fit_underbust(body, {'top': cloth}, sweep, [],
                                             lambda v_, p_: np.eye(len(v_)),
                                             lambda m, n, t: (n, {'fallback': None, 'regular': {'strength': 1.0}}),
                                             transparent={'top'})
        self.assertIn('top', details)
        self.assertTrue(details['top'].get('alpha_unscored'))
        self.assertIn('top', out)

    def test_rear_stack_skips_when_required_outer_layer_is_fixed(self):
        def sheet(name, y, dy):
            v = np.array([[x, y, z] for x in (-12., 12.) for z in (52., 74.)])
            move = encode(np.tile([0., dy, 0.], (4, 1)))
            return Mesh(name, v, np.array([[0, 1, 2], [2, 1, 3]]),
                        {'AppleCheeks': move, 'SSBBW3 body': move})
        plus = {'AppleCheeks': 2.28, 'SSBBW3 body': .46}
        winter = {'AppleCheeks': 1.5}
        parts = {'a': sheet('a', -10., -10.), 'b': sheet('b', -11., -9.2)}
        diag = {}
        out, log = fit_rear_stack(parts, winter, plus, [('winter', winter), ('plus', plus)],
                                  average, guard, fixed_names={'b'}, diagnostics=diag)
        self.assertEqual(log, {})
        self.assertIs(out, parts)
        self.assertIn('fixed', diag['reason'])

    def test_robe_visibility_reports_deep_occlusion_without_changing_near(self):
        # robe_visibility.cjs centers the orthographic camera at z=80.
        body_v = pack(np.array([[-5., 0., 75.], [0., 0., 85.], [5., 0., 75.]]))
        body_f = pack(np.array([[0, 1, 2]]), '<u2')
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

    def test_underbust_shallow_pushed_deeper_is_not_improvement(self):
        # Baseline fabric sits 7.9 units behind skin (shallow breakthrough);
        # pushing it further to 8.1 units behind skin must NOT score as improvement.
        body_v = np.array([[-3., 10., 80.], [3., 10., 80.], [3., 10., 90.], [-3., 10., 90.]])
        f = np.array([[0, 1, 2], [0, 2, 3]])
        body = Mesh('body', body_v, f)
        shallow = Mesh('cloth', body_v - [0., 7.9, 0.], f)
        deeper = Mesh('cloth', body_v - [0., 8.1, 0.], f)
        covered = Mesh('cloth', body_v + [0., 1.0, 0.], f)
        missing = Mesh('cloth', body_v + [20., 1.0, 0.], f)
        _, _, exposed, score = underbust_measure(body, shallow, {}, 0, step=.5)
        self.assertGreater(exposed, 0)
        self.assertEqual(score(shallow), exposed)
        self.assertEqual(score(deeper), exposed)
        self.assertEqual(score(missing), exposed)
        self.assertEqual(score(covered), 0)

    def test_underbust_deep_moving_shallow_is_not_new_exposure(self):
        # Baseline fabric already deeper than 8 units (advisory only).
        # Moving closer to skin (still behind skin) must NOT count as newly exposed.
        body_v = np.array([[-3., 10., 80.], [3., 10., 80.], [3., 10., 90.], [-3., 10., 90.]])
        f = np.array([[0, 1, 2], [0, 2, 3]])
        body = Mesh('body', body_v, f)
        deep = Mesh('cloth', body_v - [0., 8.5, 0.], f)
        shallower = Mesh('cloth', body_v - [0., 4.0, 0.], f)
        still_deep = Mesh('cloth', body_v - [0., 9.5, 0.], f)
        _, _, exposed, score = underbust_measure(body, deep, {}, 0, step=.5)
        self.assertEqual(exposed, 0)
        self.assertEqual(score(deep), 0)
        self.assertEqual(score(shallower), 0)
        self.assertEqual(score(still_deep), 0)

    def test_underbust_covered_becoming_exposed_regresses(self):
        body_v = np.array([[-3., 10., 80.], [3., 10., 80.], [3., 10., 90.], [-3., 10., 90.]])
        f = np.array([[0, 1, 2], [0, 2, 3]])
        body = Mesh('body', body_v, f)
        covered = Mesh('cloth', body_v + [0., 1.0, 0.], f)
        shallow_reg = Mesh('cloth', body_v - [0., 1.0, 0.], f)
        deep_reg = Mesh('cloth', body_v - [0., 9.0, 0.], f)
        missing_reg = Mesh('cloth', body_v + [20., 1.0, 0.], f)
        _, _, exposed, score = underbust_measure(body, covered, {}, 0, step=.5)
        self.assertEqual(exposed, 0)
        self.assertEqual(score(covered), 0)
        self.assertGreater(score(shallow_reg), 0)
        self.assertEqual(score(deep_reg), score(shallow_reg))
        self.assertEqual(score(missing_reg), score(shallow_reg))

    def test_field_fingerprint_distinguishes_direction_and_distribution(self):
        # Identical magnitudes with different directions must NOT collide.
        dx = np.array([[1., 0., 0.], [0., 0., 0.]])
        dy = np.array([[0., 1., 0.], [0., 0., 0.]])
        self.assertNotEqual(field_fingerprint(dx), field_fingerprint(dy))
        # Identical magnitudes with different spatial distributions must NOT collide.
        d0 = np.array([[1., 0., 0.], [0., 0., 0.]])
        d1 = np.array([[0., 0., 0.], [1., 0., 0.]])
        self.assertNotEqual(field_fingerprint(d0), field_fingerprint(d1))
        # Identical fields (including -0.0 vs +0.0) MUST collide.
        neg_zero = np.array([[1., -0., 0.], [-0., 0., 0.]])
        self.assertEqual(field_fingerprint(d0), field_fingerprint(neg_zero))
        # Multi-field digests distinguish which field carries the delta.
        self.assertNotEqual(field_fingerprint(dx, dy), field_fingerprint(dy, dx))

    def test_waist_step_does_not_deduplicate_equal_norm_directions(self):
        outer_v = np.array([[-8., -5., 75.], [8., -5., 75.], [0., -5., 85.]])
        inner = Mesh('inner', outer_v + [0., -1., 0.], self.f)
        outer = Mesh('outer', outer_v, self.f, {'AppleCheeks': encode(np.zeros_like(outer_v))})
        seen_steps = []

        def fake_check(inner_, orig_, outer_, changes_, *args, **kwargs):
            seen_steps.append(dense(replace(outer_, morphs=changes_), 'AppleCheeks'))
            return outer_, None

        # Construct base_delta so primary/0.5 and lateral/0.6 share the exact
        # same two-vertex L2 norm (0.594) yet have distinct directions.
        def fake_edges(*args, **kwargs):
            return np.array([[-1., -np.sqrt(0.2261 / 0.0475), 0.],
                             [1., -np.sqrt(0.2261 / 0.0475), 0.],
                             [0., -1., 0.]])

        with patch('layers.lining_edges', side_effect=fake_edges):
            with patch('layers.rear_crossings', return_value={0: [30]}):
                with patch('layers.check_lining', side_effect=fake_check):
                    waist_step(inner, outer, outer, {'xl': {}, 'winter': {}, 'plus': {}},
                               [], lambda v, p: np.eye(len(v)),
                               lambda m, n, t: (n, {'fallback': None}), False)
        # All 4 primary scales + lateral/0.6 should be evaluated (none collided).
        self.assertEqual(len(seen_steps), 5)
        self.assertEqual(round(float(np.linalg.norm(seen_steps[2])), 3),
                         round(float(np.linalg.norm(seen_steps[4])), 3))

    def test_underbust_does_not_deduplicate_equal_norm_directions(self):
        v = np.array([
            [-4., 5., 80.], [0., 5., 80.], [4., 5., 80.],
            [-4., 5., 85.], [0., 5., 85.], [4., 5., 85.],
            [-4., 5., 90.], [0., 5., 90.], [4., 5., 90.],
        ])
        f = np.array([
            [0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4],
            [3, 4, 7], [3, 7, 6], [4, 5, 8], [4, 8, 7],
        ])
        cloth = Mesh('top', v, f, {
            'Breasts': encode(np.zeros_like(v)),
            'BreastGravity2': encode(np.zeros_like(v)),
        })
        body = Mesh('body', v, f)
        sweep = [
            {'Breasts': 1.0, 'BreastGravity2': 0.5},
            {'Breasts': 1.0, 'BreastGravity2': 1.0},
        ]
        diag = {}
        fake_faces = np.repeat(np.array([[1, 4, 5]]), 61, axis=0)
        fake_gaps = np.full(61, 0.4)
        with patch('underbust.panel', return_value=cloth):
            with patch('underbust.measure', return_value=(fake_faces, fake_gaps, 100, lambda n: 95)):
                fit_underbust(body, {'top': cloth}, sweep, [],
                              lambda v_, p_: np.eye(len(v_)),
                              lambda m, n, t: (n, {'fallback': None, 'regular': {'strength': 1.0}}),
                              diagnostics=diag)
        statuses = {row['attempt']: row['status'] for row in diag['attempts_tried']}
        self.assertNotEqual(statuses.get('forward/0.8'), 'duplicate_skipped')
        self.assertNotEqual(statuses.get('downward/0.8'), 'duplicate_skipped')

    def test_limit_edges_reports_taper_applied_vs_unmodified_copy(self):
        xs = np.array([0., 1., 2., 3., 4.])
        v = np.array([[x, 0., z] for x in xs for z in (0., 1.)])
        f = np.array([[2 * i, 2 * i + 2, 2 * i + 1] for i in range(len(xs) - 1)] +
                     [[2 * i + 1, 2 * i + 2, 2 * i + 3] for i in range(len(xs) - 1)])
        pairs = edges(f)
        rest = lengths(v, pairs)
        A = average(v, pairs)
        groups = seams(v)
        baseline = Mesh('strip', v, f, {PREY: encode(np.zeros_like(v))})
        tests = [('growth/prey/1.5', {PREY: 1.5})]
        # Unconstrained candidate returns a fresh copy with taper_applied=False.
        mild_field = np.zeros_like(v)
        mild_field[:, 1] = 0.5
        mild_trial = replace(baseline, morphs={PREY: encode(mild_field)})
        diag_mild = {}
        out_mild = limit_edges(baseline, baseline, mild_trial, tests, A, groups,
                               pairs=pairs, rest=rest, rounds=6, smooth_steps=1, diagnostics=diag_mild)
        self.assertIsNot(out_mild, mild_trial)
        self.assertTrue(diag_mild['converged'])
        self.assertFalse(diag_mild['taper_applied'])
        self.assertEqual(diag_mild['affected_vertices'], 0)
        self.assertEqual(diag_mild['minimum_scale'], 1.0)
        self.assertEqual(diag_mild['rounds_used'], 0)
        # Constrained candidate actually attenuates vertices and reports taper_applied=True.
        tight_field = np.zeros_like(v)
        tight_field[:, 1] = 1.0
        tight_field[0, 0] = -4.0
        tight_trial = replace(baseline, morphs={PREY: encode(tight_field)})
        diag_tight = {}
        out_tight = limit_edges(baseline, baseline, tight_trial, tests, A, groups,
                                pairs=pairs, rest=rest, rounds=8, smooth_steps=1, diagnostics=diag_tight)
        self.assertIsNot(out_tight, baseline)
        self.assertTrue(diag_tight['converged'])
        self.assertTrue(diag_tight['taper_applied'])
        self.assertGreater(diag_tight['affected_vertices'], 0)
        self.assertLess(diag_tight['minimum_scale'], 1.0)
        self.assertGreaterEqual(diag_tight['rounds_used'], 1)
        # Input trial morph must remain untouched.
        np.testing.assert_array_equal(dense(tight_trial, PREY), tight_field)

    def test_prey_fit_reports_unmodified_copy_as_not_tapered_and_preserves_inputs(self):
        v = np.array([[0., 30., 60.], [2., 30., 60.], [0., 30., 70.]])
        prey_vec = np.tile([0., 40., 0.], (3, 1))
        body = Mesh('body', v, self.f, {PREY: encode(prey_vec)})
        moving = Mesh('dress', v, self.f, {PREY: encode(prey_vec)})
        orig_bytes = moving.morphs[PREY].tobytes()

        def copy_without_taper(orig, m, tr, *args, **kwargs):
            d = kwargs.get('diagnostics')
            if d is not None:
                d.update(converged=True, taper_applied=False, affected_vertices=0,
                         minimum_scale=1.0, rounds_used=0, smooth_steps=2)
            return replace(tr, morphs=tr.morphs.copy())

        def fake_measure(body_, parts_, *args, **kwargs):
            if len(args) < 5:
                return {'1.0': {'front': {'old': {
                    'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000},
                }}}}
            return {
                lv: {'front': {
                    'old': {'dress': {'blocked': 300, 'covered': 3000, 'area': 4000, 'near': 10, 'visible': 3000}},
                    'new': {'dress': {'blocked': 50, 'covered': 3000, 'area': 4000, 'near': 5, 'visible': 3050}},
                }}
                for lv in ('0.4', '1.0', '1.5')
            }

        with patch('prey_fit.measure', side_effect=fake_measure):
            with patch('prey_fit.limit_edges', side_effect=copy_without_taper):
                with patch('prey_fit.np.count_nonzero', return_value=20):
                    out, log = fit_prey(body, {'dress': moving}, {},
                                        [('growth/p/1.5', {PREY: 1.5})], {'front': (0, 0)},
                                        set(), set(),
                                        lambda m, tr, t: (tr, {'fallback': None, 'growth': {'strength': 1.0}}),
                                        lambda v_, p_: np.eye(len(v_)))
        self.assertIn('dress', log)
        self.assertFalse(log['dress']['tapered'])
        self.assertEqual(moving.morphs[PREY].tobytes(), orig_bytes)
        self.assertIsNot(out['dress'], moving)


if __name__ == '__main__':
    unittest.main()
