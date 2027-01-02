"""Geometry-only shared garment fit. No project names or vertex layouts."""
from dataclasses import replace
import json
import subprocess

import numpy as np
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree

from assets import ROOT, preset_case, weights
from bridge import anchors, repair
from cassandra import pack
from exterior import propose
from layers import (belly_front, cover_rear, fit_belts, fit_fittings, fit_layers,
                    fit_rear_stack, fit_waist, restore_inner_bands)
from layer_order import follow_layers
from local_fit import straighten, tuck
from panels import fit_calves, fit_panel, accessory_fit
from prey_fit import fit_prey
from underbust import fit_underbust
from geometry import stress_pose, edge_budget, edges, lengths, seam_pairs
from imperial import dense, encode, seams, skin_surface, correction
from stage3 import GIANT, PREY, SIDES

GROWTH = (GIANT,PREY,*SIDES)
LOCKED = {'CBPC','NeckSeam','WristSize','AnkleSize','Giant belly up','SSBBW WGBelly',*GROWTH}
VIEWS = dict(front=(0,0),back=(180,0),side=(85,0),quarter=(-45,8),below=(32,-30))
# Extra angles are reserved for final candidate verification in review(), keeping inner loops fast.
REVIEW_VIEWS = {**VIEWS,'opposite':(-85,0),'rear_left':(-135,10),'rear_right':(135,10),'rear_above':(180,28)}


def _primary_cases(cfg):
    roles = [c for role in ('xl','baphomet_xl','winter','plus') if (c:=preset_case(cfg,role)) is not None]
    return roles if roles else list(cfg['cases'][:4])


def calibration(cfg,defaults):
    poses = []
    for c in _primary_cases(cfg):
        for a,g in ((0,0),(1,0),(1,.5),(1,1)):
            w = weights(c,a,g,defaults)
            if w not in poses:
                poses.append(w)
    return poses


def checks(cfg,defaults):
    for i,c in enumerate(cfg['cases']):
        for a,g in ((1,1),(.5,.75),(1,0)):
            yield f'preset/{i}/{a}/{g}',weights(c,a,g,defaults)
        if c['mode']=='add_winterweight' and c['priority']=='primary':
            yield f'loss/{i}',weights(c,.5,-1,defaults)
    plus_case = preset_case(cfg,'plus') or cfg['cases'][3]
    winter_case = preset_case(cfg,'winter')
    plus_full = weights(plus_case,1,1,defaults)
    for key in GROWTH:
        for t in (.4,1.,1.5):
            yield f'growth/{key}/{t}',{**plus_full,key:t}
    # Intermediate actor weights and targeted regression checkpoints.
    for role,case in (('winter',winter_case),('plus',plus_case)):
        if case is None:
            continue
        for a in (.25,.5,.75):
            yield f'preset_mid/{role}/{a}/1',weights(case,a,1,defaults)
    if plus_case is not None:
        yield 'preset_plus_28',weights(plus_case,.28,1,defaults)
        yield 'growth_combo/belly_plus_giant/0.6',{**plus_full,PREY:.6,GIANT:.6}
        yield 'growth_combo/bvore_both/1.0',{**plus_full,**{k:1. for k in SIDES}}
        plus_50 = weights(plus_case,.5,1,defaults)
        yield 'growth_combo/plus_50_belly_giant/0.6',{**plus_50,PREY:.6,GIANT:.6}
        yield 'growth_combo/plus_50_bvore_both/0.6',{**plus_50,**{k:.6 for k in SIDES}}
    if winter_case is not None:
        yield 'preset_winter_59',weights(winter_case,.59,1,defaults)
        winter_50 = weights(winter_case,.5,1,defaults)
        yield 'growth_combo/winter_50_belly/0.6',{**winter_50,PREY:.6}


def synthetic_obody_checks(defaults):
    """Advisory-only synthetic OBody slider corner cases. Never used to reject fits."""
    base = {k:v/100 for k,v in defaults.get('big',{}).items() if v}
    corners = [
        ('obody_corner/high_grav_low_bust',{'Breasts':0.,'BreastGravity2':2.}),
        ('obody_corner/neg_bust_high_grav',{'Breasts':-.5,'BreastGravity2':1.5}),
        ('obody_corner/high_bust_neg_grav',{'Breasts':2.5,'BreastGravity2':-.8}),
        ('obody_corner/large_bust_zero_grav',{'Breasts':3.,'BreastGravity2':0.}),
    ]
    return [(label,{**base,**overrides}) for label,overrides in corners]


def clamp(v,limit):
    return v*np.minimum(1.,limit/np.maximum(1e-12,np.linalg.norm(v,axis=-1,keepdims=True)))


def average(v,pairs):
    """Bounded degree. Join nearby layers and mesh edges, independent of UV splits."""
    n = len(v)
    d,i = cKDTree(v).query(v,k=min(12,n))
    a,b = pairs.T
    scale = np.clip(np.median(lengths(v,pairs)),.45,1.2)
    src = np.r_[a,b,np.repeat(np.arange(n),i.shape[1])]
    dst = np.r_[b,a,i.ravel()]
    coeff = np.r_[np.tile(1/(1+(lengths(v,pairs)/scale)**2),2),np.exp(-.5*(d.ravel()/scale)**2)]
    A = coo_matrix((coeff,(src,dst)),shape=(n,n)).tocsr()
    return A.multiply(1/A.sum(axis=1).A).tocsr()


def panel_push(surface,v,faces):
    """Sample the interiors of broad panels. Every supported corner shares
    the strongest local push so a long edge can clear curved skin."""
    corners = v[faces]
    center = corners.mean(axis=1)
    radius = np.linalg.norm(corners-center[:,None],axis=2).max(axis=1)
    large = radius>3.
    support = faces[large]
    if not len(support):
        return np.zeros_like(v)
    xyz = corners[large]
    mid = center[large]
    points = np.concatenate([mid[:,None,:],(xyz+mid[:,None,:])*.5,
                             (xyz+np.roll(xyz,1,axis=1))*.5],axis=1)
    margin = np.repeat(.5+np.clip((radius[large]-3)*.065,0,.65),points.shape[1])
    pushes = correction(surface,points.reshape(-1,3),margin).reshape(points.shape)
    size = np.sum(pushes**2,axis=2)
    carry = pushes[np.arange(len(xyz)),size.argmax(axis=1)]
    maximum,minimum = np.zeros_like(v),np.zeros_like(v)
    for col in support.T:
        np.maximum.at(maximum,col,carry)
        np.minimum.at(minimum,col,carry)
    return clamp(maximum+minimum,1.2)


def local_goal(m,w,surface,A,faces,near):
    p = m.pose(w)
    motion = p-m.vertices
    # Broaden isolated displacement jumps without smoothing the rest mesh.
    goal = p+clamp(A@motion-motion,2.)*.68
    for _ in range(6):
        push = correction(surface,goal,.56)
        corners = goal[faces]
        centers = corners.mean(axis=1)
        need = correction(surface,centers,.56)
        # A long face may cross the skin even with both endpoints outside.
        spread = np.zeros_like(p)
        count = np.zeros(len(p))
        for col in faces.T:
            np.add.at(spread,col,need)
            np.add.at(count,col,1.)
        step = .55*push+.65*spread/np.maximum(1,count[:,None])
        goal += .8*(A@step)+.2*step
    for _ in range(5):
        step = panel_push(surface,goal,faces)
        if not np.any(step):
            break
        goal += .55*(A@step)+.45*step
    delta = goal-p
    return near*clamp(.6*delta+.4*(A@(A@delta)),7.5)


def smooth_jumps(fields,pairs,coeff):
    """Diffuse only edits that make neighboring vertices move far apart."""
    # Find the edges that need work across the calibration set. Apply the same
    # averaging to each driver's correction to keep the result linear in game.
    for _ in range(4):
        poses = (coeff@fields.reshape(len(fields),-1)).reshape(len(coeff),-1,3)
        peak = np.maximum.reduce([lengths(d,pairs) for d in poses])
        high = peak>1.8
        if not high.any():
            break
        a,b = pairs[high].T
        step = (fields[:,b]-fields[:,a])*(.5*(1-1.8/peak[high]))[None,:,None]
        count = np.bincount(np.r_[a,b],minlength=fields.shape[1])
        for x,delta in zip(fields,step):
            np.add.at(x,a,delta/count[a,None])
            np.add.at(x,b,-delta/count[b,None])
    return fields


def fit_piece(m,poses,surfaces,rest_tree,body_keys):
    faces = m.faces[m.active]
    pairs = edges(faces)
    A = average(m.vertices,pairs)
    groups = seams(m.vertices)
    distance = rest_tree.query(m.vertices)[0]
    near = np.clip((6-distance)/3,0,1)[:,None]
    used = np.zeros(len(distance),bool)
    used[faces] = True
    near[~used] = 0
    result = replace(m,morphs=m.morphs.copy())
    result.active = m.active.copy()

    def store(key,field):
        for g in groups:
            field[g] = field[g].mean(0)
        result.morphs[key] = encode(field)

    # Only use shared, active body sliders. No outfit-specific or zap drivers.
    drivers = sorted((set().union(*poses)&body_keys&m.morphs.keys())-LOCKED)
    if drivers and near.any():
        coeff = np.array([[w.get(k,0.) for k in drivers] for w in poses])
        solve = np.linalg.solve(coeff.T@coeff+.2*np.eye(len(drivers)),coeff.T)
        targets = np.array([local_goal(m,w,s,A,faces,near).ravel() for w,s in zip(poses,surfaces)])
        fields = np.array([dense(m,k) for k in drivers])
        support = np.clip((A@np.linalg.norm(fields,axis=2).T).T/.12,0,1)[:,:,None]
        changes = np.zeros_like(fields)
        # Redistribute residuals only to drivers with motion at this location.
        for _ in range(3):
            missing = targets-coeff@changes.reshape(len(drivers),-1)
            changes += (solve@missing).reshape(fields.shape)*support
            changes = clamp(changes,.65)
        changes = smooth_jumps(np.array([A@r for r in changes]),pairs,coeff)
        for k,field,r in zip(drivers,fields,changes):
            store(k,field+r)

    for k in GROWTH:
        if k not in m.morphs:
            continue
        field = dense(m,k)
        diff = A@field-field
        edit = near*(.075*field+.46*diff)
        candidate = field+clamp(edit,4.)
        if lengths(candidate,pairs).max() <= 1.08*lengths(field,pairs).max():
            store(k,candidate)
    return result


def guard(m,n,tests,*,baseline=None,cache=None):
    """Scale regular and growth edits separately with dual-baseline protection.

    Shares ``geometry.edge_budget()`` with ``panels.limit_edges()`` so both
    enforce identical caps. Compares seam pairs element-wise so a newly opened
    seam cannot hide behind a larger pre-existing seam. When a previous fit
    already exceeds a cap, allows candidates that preserve or reduce the
    violation while rejecting any candidate that worsens it.
    """
    if cache is not None:
        pairs,rest,split = cache['pairs'],cache['rest'],cache['split']
    else:
        pairs = edges(m.faces[m.active])
        rest = lengths(m.vertices,pairs)
        split = seam_pairs(seams(m.vertices))
    ref = baseline if baseline is not None else m
    posed = [(label,w,m.pose(w),ref.pose(w) if ref is not m else None) for label,w in tests]
    accepted = replace(m,morphs=m.morphs.copy())
    accepted.active = m.active.copy()
    info = {}
    for phase in ('regular','growth'):
        changed = {k:r for k,r in n.morphs.items() if r is not m.morphs.get(k) and
                   (k in GROWTH)==(phase=='growth')}
        if not changed:
            continue
        strength = 1.
        reason = None
        limiting_edge = None
        trial = replace(accepted,morphs={**accepted.morphs,**changed})
        for label,w,p,b in posed:
            if not changed.keys() & w.keys():
                continue
            prev_len = lengths(p,pairs)
            base_len = lengths(b,pairs) if b is not None else None
            _,_,cap = edge_budget(rest,prev_len,base_len)
            end = lengths(trial.pose(w),pairs)
            over = end>cap
            if over.any():
                start = lengths(accepted.pose(w),pairs)
                # Distinguish pre-existing over-budget edges from newly violating edges.
                pre = start>cap+.0001
                worsened = pre & (end>start+.0001)
                if worsened.any():
                    worst_i = int(np.flatnonzero(worsened)[np.argmax(end[worsened]-start[worsened])])
                    strength,reason,limiting_edge = 0.,label,pairs[worst_i].tolist()
                    break
                fresh = over & ~pre
                if fresh.any():
                    fresh_idx = np.flatnonzero(fresh)
                    denom = end[fresh]-start[fresh]
                    growing = denom>0
                    if growing.any():
                        use = fresh_idx[growing]
                        fractions = (cap[use]-start[use])/denom[growing]
                        min_pos = int(np.argmin(fractions))
                        fraction = float(fractions[min_pos])
                        if fraction<strength:
                            strength = max(0.,fraction*.995)
                            reason = label
                            limiting_edge = pairs[use[min_pos]].tolist()
        for k in changed:
            if strength>0:
                a = dense(m,k) if k in m.morphs else np.zeros_like(m.vertices)
                accepted.morphs[k] = encode(a+strength*(dense(n,k)-a))
        entry = dict(strength=strength,limited_by=reason)
        if limiting_edge is not None:
            entry['limiting_edge'] = limiting_edge
        info[phase] = entry
    peak,local = 0.,0.
    base_peak,base_local = 0.,0.
    preexisting_over = False
    over_reduced = False
    over_preserved = False
    for label,w,p,b in posed:
        q = accepted.pose(w)
        if not np.isfinite(q).all():
            return m,dict(fallback='nonfinite at '+label,limiting_pose=label)
        # Element-wise seam comparison so a newly opened seam cannot hide behind a larger one.
        if len(split):
            p_seams = lengths(p,split)
            b_seams = lengths(b,split) if b is not None else p_seams
            q_seams = lengths(q,split)
            seam_pre = (b is not None) & (p_seams>b_seams+.0001)
            seam_bad = ((seam_pre & (q_seams>p_seams+.0001)) |
                        ((~seam_pre) & (q_seams>np.minimum(p_seams,b_seams)+.0001)))
            if seam_bad.any():
                bad_i = int(np.flatnonzero(seam_bad)[0])
                return m,dict(fallback='seam at '+label,limiting_pose=label,
                              limiting_seam=split[bad_i].tolist())
        prev_len = lengths(p,pairs)
        base_len = lengths(b,pairs) if b is not None else None
        q_len = lengths(q,pairs)
        ref_excess,ref_peak,cap = edge_budget(rest,prev_len,base_len)
        prev_excess = np.maximum(0.,prev_len-2.*rest)
        after = np.maximum(0.,q_len-2.*rest)
        peak = max(peak,float(after.max(initial=0.)-prev_excess.max(initial=0.)))
        local = max(local,float(np.max(after-prev_excess,initial=0.)))
        if b is not None:
            base_excess = np.maximum(0.,base_len-2.*rest)
            base_peak = max(base_peak,float(after.max(initial=0.)-base_excess.max(initial=0.)))
            base_local = max(base_local,float(np.max(after-base_excess,initial=0.)))
        pre = prev_len>cap+.0001
        if pre.any():
            preexisting_over = True
            if np.any(q_len[pre]>prev_len[pre]+.0001):
                bad_i = int(np.flatnonzero(pre)[np.argmax(q_len[pre]-prev_len[pre])])
                return m,dict(fallback='edge growth at '+label,limiting_pose=label,
                              limiting_edge=pairs[bad_i].tolist())
            if np.any(q_len[pre]<prev_len[pre]-.0001):
                over_reduced = True
            else:
                over_preserved = True
        fresh_bad = (~pre) & (q_len>cap+.0001)
        if fresh_bad.any():
            bad_i = int(np.flatnonzero(fresh_bad)[np.argmax(q_len[fresh_bad]-cap[fresh_bad])])
            return m,dict(fallback='edge growth at '+label,limiting_pose=label,
                          limiting_edge=pairs[bad_i].tolist())
        peak_cap = ref_peak*1.12+.5001
        prev_peak_val = float(prev_excess.max(initial=0.))
        after_peak_val = float(after.max(initial=0.))
        if prev_peak_val>peak_cap:
            preexisting_over = True
            if after_peak_val>prev_peak_val+.0001:
                return m,dict(fallback='edge growth at '+label,limiting_pose=label)
        elif after_peak_val>peak_cap:
            return m,dict(fallback='edge growth at '+label,limiting_pose=label)
    result = dict(fallback=None,peak_increase=peak,local_increase=local,**info)
    if baseline is not None:
        result['baseline_peak_increase'] = base_peak
        result['baseline_local_increase'] = base_local
    if preexisting_over:
        result['preexisting_over_budget'] = True
        result['over_budget_reduced'] = over_reduced
        result['over_budget_preserved'] = over_preserved and not over_reduced
    return accepted,result


def best_strength(body,m,n,tests,double,steps=(1.,.75,.5,.25)):
    """Keep the share of an accepted edit with the lowest ordinary near-occlusion, or none of it."""
    if n is m or not steps:
        return m,dict(kept=0.)
    changed = [k for k,rec in n.morphs.items() if rec is not m.morphs.get(k)]
    poses = [(label,w) for label,w in tests if label.startswith(('preset','loss'))]
    if not changed or not poses:
        return m,dict(kept=0.)
    options = {}
    for t in steps:
        if t==1:
            options[str(t)] = n
            continue
        o = replace(m,morphs=m.morphs.copy())
        o.active = m.active.copy()
        for k in changed:
            start = dense(m,k) if k in m.morphs else np.zeros_like(m.vertices)
            o.morphs[k] = encode(start+t*(dense(n,k)-start))
        options[str(t)] = o
    options['0'] = m
    job = dict(body=pack(body.faces[body.active],'<u2'),size=384,span=192,views=VIEWS,
               pieces=[dict(name='p',faces=pack(m.faces[m.active],'<u2'),double=double)],
               frames={label:dict(body=pack(body.pose(w)),garments={k:dict(p=pack(o.pose(w)))
                       for k,o in options.items()}) for label,w in poses})
    raw = json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                             input=json.dumps(job).encode()))
    near = {k:float(np.mean([100*row[k]['p']['near']/max(1,row[k]['p']['area'])
                             for views in raw.values() for row in views.values()])) for k in options}
    hidden = {k:float(np.mean([100*(row[k]['p']['near']+row[k]['p'].get('deep',0))/max(1,row[k]['p']['area'])
                               for views in raw.values() for row in views.values()])) for k in options}
    best = min((k for k in options if k!='0'),key=near.get)
    if near[best]>near['0']-.01:
        best = '0'
    return options[best],dict(kept=float(best),near=near,hidden=hidden)


def fit(cfg,baseline,visible,defaults,*,transparent=(),double=(),calves=False,accessories=False,
        tunic=False,diagnostics=None):
    body = baseline[0]
    originals = {m.name:m for m in baseline[1:]}
    guard_cache = {}
    def piece_cache(m):
        entry = guard_cache.get(m.name)
        if entry is None:
            pairs = edges(m.faces[m.active])
            entry = dict(pairs=pairs,rest=lengths(m.vertices,pairs),split=seam_pairs(seams(m.vertices)))
            guard_cache[m.name] = entry
        return entry
    def dual_guard(m,trial,pose_tests):
        return guard(m,trial,pose_tests,baseline=originals.get(m.name),cache=piece_cache(m))

    poses = calibration(cfg,defaults)
    surfaces = [skin_surface(body,w) for w in poses]
    rest_tree = cKDTree(body.vertices)
    all_tests = list(checks(cfg,defaults))
    # Passes that fit growth fields keep the full matrix. Ordinary refinements
    # need only the preset and single-slider checks through 100%.
    tests = [(label,w) for label,w in all_tests if not stress_pose(label)]
    obody_corners = synthetic_obody_checks(defaults)
    frame = anchors(body,SIDES)
    drivers = ((set().union(*poses)-LOCKED)|set(SIDES)) & body.morphs.keys()
    posed = [tree.data for tree,_ in surfaces]
    output,log = [body],{}
    for m in baseline[1:]:
        if m.name not in visible:
            output.append(m)
            continue
        n = fit_piece(m,poses,surfaces,rest_tree,body.morphs.keys())
        selected,stats = guard(m,n,all_tests,cache=piece_cache(m))
        if not stats['fallback']:
            selected,band = repair(body,selected,frame,drivers,SIDES,all_tests)
            if band:
                stats['bridge'] = band
            A = average(m.vertices,piece_cache(m)['pairs'])
            candidate,contacts = propose(body,selected,poses,posed,drivers-set(SIDES),A)
            if contacts:
                trial,limit = dual_guard(selected,candidate,tests)
                selected,coverage = best_strength(body,selected,trial,tests,m.name in double)
                stats['exterior'] = dict(contacts=contacts,guard=limit,coverage=coverage)
        output.append(selected)
        log[m.name] = stats
    layered,details = fit_layers(body,{m.name:m for m in output[1:] if m.name in visible
                                      and not log[m.name]['fallback']},
                                poses,drivers-set(SIDES),tests,average,dual_guard)
    for name,info in details.items():
        log[name]['layers'] = info
    layered,waist = fit_waist(body,layered,poses,drivers-set(SIDES),tests,average,dual_guard)
    for name,info in waist.items():
        log[name]['rear_waist'] = info
    xl_case = preset_case(cfg,'xl') or cfg['cases'][0]
    winter_case = preset_case(cfg,'winter') or cfg['cases'][2]
    plus_case = preset_case(cfg,'plus') or cfg['cases'][3]
    primary_cases = _primary_cases(cfg)
    sweep = [weights(c,a,1,defaults) for c in primary_cases for a in (.25,.5,.75)]
    layered,belts = fit_belts(body,layered,poses,drivers-set(SIDES),tests,dual_guard,sweep)
    for name,info in belts.items():
        log[name]['rear_belt'] = info
    primary = [(f'preset/{i}/1/1',weights(c,1,1,defaults)) for i,c in enumerate(primary_cases)]
    for name,m in layered.items():
        layered[name],bands = straighten(body,m,frame,drivers-set(SIDES),tests,primary)
        if bands:
            log[name]['upper_bands'] = bands
    layered,spots = tuck(body,layered,poses,drivers-set(SIDES),tests,dual_guard,average)
    for name,info in spots.items():
        log[name]['overhang'] = info
    layered,restored = restore_inner_bands(originals,layered,poses+[w for _,w in tests],transparent)
    for name,info in restored.items():
        # Preserve diagnostics from earlier passes instead of overwriting log[name].
        entry = log.setdefault(name,{})
        entry['fallback'] = None
        entry['inner_band'] = info
    for name,m in layered.items():
        band = log[name].get('bridge')
        if band and 'skipped' not in band:
            layered,fittings = fit_fittings(m,layered,frame,poses,drivers-set(SIDES),
                                          tests,dual_guard,transparent)
            for key,info in fittings.items():
                log[key]['fitting'] = info
    base = weights(plus_case,1,1,defaults)
    xl_pose = weights(xl_case,1,1,defaults)
    winter = weights(winter_case,1,1,defaults)
    if tunic:
        layered,details = cover_rear(layered,poses,drivers-set(SIDES),tests,average,dual_guard,transparent)
        for name,detail in details.items():
            log[name]['outer_tunic'] = detail
            layered[name],front = belly_front(body,layered[name],PREY,base,all_tests,average,dual_guard)
            if front:
                log[name]['belly_front'] = front
    if calves:
        for name,m in layered.items():
            layered[name],detail = fit_calves(body,m,poses,drivers-set(SIDES),tests,VIEWS,
                                            name in double,average,dual_guard)
            if detail:
                log[name]['calves'] = detail
    if accessories:
        for name,m in layered.items():
            layered[name],detail = accessory_fit(body,originals[name],m,poses,drivers-set(SIDES),
                                                tests,VIEWS,name in double,average,dual_guard)
            if detail:
                log[name]['accessory'] = detail
    for original in baseline[1:]:
        name = original.name
        if name not in layered or name in transparent or 'inner_band' in log[name]:
            continue
        layered[name],panel = fit_panel(body,original,layered[name],layered,base,poses,
                                       drivers-set(SIDES),all_tests,VIEWS,name in double,average,dual_guard)
        if panel:
            log[name]['panel'] = panel
    # Keep excluded/protected pieces physically present as fixed occluders while
    # preventing downstream passes from modifying them.
    visible_parts = {m.name:layered.get(m.name,m) for m in output[1:] if m.name in visible}
    rear_fixed = {k for k in visible_parts if log.get(k,{}).get('fallback') or 'inner_band' in log.get(k,{})}
    if len(visible_parts)>=2:
        rear_diag = {}
        updated,details = fit_rear_stack(visible_parts,winter,base,tests,average,dual_guard,
                                         xl=xl_pose,body=body,transparent=transparent,
                                         fixed_names=rear_fixed,diagnostics=rear_diag)
        for k,m in updated.items():
            if k not in rear_fixed and m is not visible_parts[k]:
                layered[k] = m
                visible_parts[k] = m
        for name,detail in details.items():
            log[name]['rear_stack'] = detail
        if diagnostics is not None and rear_diag:
            diagnostics['rear_stack'] = rear_diag
    # Runs after the rear stack, which may decline a stack that is already partly repaired.
    followed,details = follow_layers(body,originals,visible_parts,rear_fixed,LOCKED|set(SIDES),
                                     tests,average,dual_guard,double)
    for k,m in followed.items():
        if m is not visible_parts[k]:
            layered[k] = visible_parts[k] = m
    for name,detail in details.items():
        log[name]['layer_order'] = detail
    prey_fixed = {k for k in visible_parts
                  if log.get(k,{}).get('fallback') or 'inner_band' in log.get(k,{})
                  or 'belly_front' in log.get(k,{}) or 'panel' in log.get(k,{})}
    if visible_parts:
        prey_diag = {}
        updated,details = fit_prey(body,visible_parts,base,all_tests,VIEWS,double,transparent,
                                   dual_guard,average,originals=originals,
                                   fixed_names=prey_fixed,diagnostics=prey_diag)
        for k,m in updated.items():
            if k not in prey_fixed and m is not visible_parts[k]:
                layered[k] = m
                visible_parts[k] = m
        for name,detail in details.items():
            log[name]['prey_clearance'] = detail
        if diagnostics is not None and prey_diag:
            diagnostics['prey_clearance'] = prey_diag
    bust_fixed = {k for k in visible_parts if log.get(k,{}).get('fallback') or 'inner_band' in log.get(k,{})}
    if visible_parts:
        winter_mid = [weights(winter_case,a,1,defaults) for a in (.25,.5,.75)]
        plus_mid = [weights(plus_case,a,1,defaults) for a in (.25,.5,.75)]
        bust_poses = [*winter_mid,winter,*plus_mid,base]
        underbust_diag = {}
        updated,details = fit_underbust(body,visible_parts,bust_poses,tests,average,dual_guard,
                                        originals=originals,obody_corners=obody_corners,
                                        transparent=transparent,fixed_names=bust_fixed,
                                        diagnostics=underbust_diag)
        for k,m in updated.items():
            if k not in bust_fixed and m is not visible_parts[k]:
                layered[k] = m
        for name,detail in details.items():
            log[name]['underbust'] = detail
        if diagnostics is not None and underbust_diag:
            diagnostics['underbust'] = underbust_diag
    return [body]+[layered.get(m.name,m) for m in output[1:]],log


def _layer_review_poses(cfg,defaults):
    specs = [('xl',1,1),('xl',1,0),('winter',.5,1),('winter',1,1),('plus',.5,1),('plus',1,1)]
    out = []
    for role,a,g in specs:
        case = preset_case(cfg,role)
        if case is not None:
            out.append((f'{role}/{a}/{g}',weights(case,a,g,defaults)))
    return out


def review(cfg,baseline,output,item,path):
    body = baseline[0]
    parts = [m for m in baseline[1:] if m.name in item['visible']]
    if not parts:
        raise ValueError('No visible garments')
    shapes = item['shapes']
    pieces = [dict(name=m.name,faces=pack(m.faces[m.active],'<u2'),double=shapes[m.name]['double'])
              for m in parts]
    summary = {}
    deep_summary = {}
    raw = {}
    cases = list(checks(cfg,item['pose_defaults']))
    for start in range(0,len(cases),10):
        frames = {}
        for label,w in cases[start:start+10]:
            variants = {k:{m.name:pack(m.pose(w)) for m in group[1:] if m.name in item['visible']}
                        for k,group in [('transfer',baseline),('fit',output)]}
            frames[label] = dict(body=pack(body.pose(w)),garments=variants)
        job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
                   size=384,span=192,views=REVIEW_VIEWS)
        raw.update(json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                                     input=json.dumps(job).encode())))
    path.with_suffix('.json').write_text(json.dumps(raw))
    from geometry_review import report
    item['geometry_file'] = 'geometry'+path.stem.removeprefix('review')+'.json'
    item['geometry'] = report(parts,output[1:],cases,raw,path.with_name(item['geometry_file']))
    for label,views in raw.items():
        category = 'stress' if stress_pose(label) else label.split('/')[0]
        for view,row in views.items():
            values = []
            deep_values = []
            for version in ('transfer','fit'):
                entries = list(row[version].values())
                area = sum(r['area'] for r in entries)
                values.extend([100*sum(r[k] for r in entries)/max(1,area) for k in ('near','visible')])
                deep_values.append(100*sum(r.get('deep',0) for r in entries)/max(1,area))
            summary.setdefault(category,[]).append(values)
            deep_summary.setdefault(category,[]).append(deep_values)
    # Reporting-only deep occlusion delta (never affects flags() or review_queue.json).
    item['review_deep'] = {
        k:[round(float(t),3),round(float(f),3),round(float(f-t),3)]
        for k,(t,f) in ((cat,np.mean(rows,axis=0)) for cat,rows in deep_summary.items())
    }
    if len(parts)>=2:
        from layer_order import review_order
        rest_map = {m.name:m for m in parts}
        fit_map = {m.name:m for m in output[1:] if m.name in rest_map}
        double_names = {m.name for m in parts if shapes[m.name]['double']}
        layer_poses = _layer_review_poses(cfg,item['pose_defaults'])
        layer_rev = review_order(body,rest_map,fit_map,layer_poses,double_names,
                                 body_shown=item.get('body_state','unknown')!='hidden')
        if layer_rev:
            item['layer_review'] = layer_rev
    return {k:np.mean(rows,axis=0).round(3).tolist() for k,rows in summary.items()}


LAYER_VIEW_LIMIT = 5.
LAYER_REGRESSION_LIMIT = 2.


def review_findings(item,path=None):
    """Classify an outfit into (flags, notes). Single source of truth for flags(), triage(), and build()."""
    reasons,notes = [],[]
    state = item.get('body_state','unknown')
    hidden = state=='hidden'
    if any(item.get('shapes',{}).get(k,{}).get('alpha') for k in item.get('visible',())):
        notes.append('Texture transparency not scored')
    if hidden:
        notes.append('Body hidden in game, skin not scored')
    elif state=='unused':
        notes.append('Mesh not used by any active armor')
    fit_data = item.get('fit',{})
    if any(r.get('fallback') for r in fit_data.values()):
        reasons.append('Unfitted piece')
    if any('skipped' in r.get('bridge',{}) for r in fit_data.values()):
        notes.append('Inspect center strap')
    if any(r.get('exterior',{}).get('guard',{}).get('fallback') for r in fit_data.values()):
        notes.append('Exterior correction skipped')
    if any(r.get('regular',{}).get('strength',1)<.5 for r in fit_data.values()):
        notes.append('Limited ordinary fit')
    for name,detail in fit_data.items():
        for kind,events in [('upper strap',detail.get('upper_bands',[])),
                             ('overhang',[detail['overhang']] if 'overhang' in detail else [])]:
            for event in events:
                if not event['accepted']:
                    notes.append(f'{kind} retained ({name})')
    metrics = item.get('review',{})
    if not hidden:
        for category,(old,coverage,new,visible) in metrics.items():
            if category=='stress':
                continue
            if new>old+.1 or visible<coverage-.5:
                reasons.append('Average regression on '+category)
        for category,limit in [('preset',1),('growth',5)]:
            if category in metrics and metrics[category][2]>limit:
                notes.append(f'{category} {metrics[category][2]:.1f}%')
        if path is not None and path.exists():
            worst = (0.,'')
            peak = (0.,'','')
            for pose,row in json.loads(path.read_text()).items():
                if stress_pose(pose):
                    continue
                for view,variants in row.items():
                    def ratio(key,metric):
                        pieces = list(variants[key].values())
                        return 100*sum(v[metric] for v in pieces)/max(1,sum(v['area'] for v in pieces))
                    loss = max(ratio('transfer','visible')-ratio('fit','visible'),
                               ratio('fit','near')-ratio('transfer','near'))
                    worst = max(worst,(loss,pose+' '+view))
                    fit_pieces = list(variants['fit'].values())
                    pct = 100*sum(v['near'] for v in fit_pieces)/max(1,sum(v['area'] for v in fit_pieces))
                    if pct>peak[0]:
                        piece = max(variants['fit'],key=lambda k:variants['fit'][k]['near'])
                        peak = (pct,pose+' '+view,piece)
            if worst[0]>2:
                reasons.append(f'Inspect {worst[1]} ({worst[0]:.1f} pp)')
            if peak[0]>5:
                notes.append(f'{peak[1]} {peak[0]:.1f}% ({peak[2]})')
    layer_rev = item.get('layer_review')
    if layer_rev:
        w_view = layer_rev.get('worst') or {}
        w_fit = w_view.get('fit',0.)
        w_delta = w_view.get('delta',w_fit-w_view.get('transfer',0.))
        if w_fit>LAYER_VIEW_LIMIT or w_delta>LAYER_REGRESSION_LIMIT:
            reasons.append(f"Layer order {w_view.get('pose','')} {w_view.get('view','')} ({w_fit:.1f}%)")
        else:
            wd = layer_rev.get('worst_delta') or {}
            if wd.get('delta',0.)>LAYER_REGRESSION_LIMIT:
                reasons.append(f"Layer order {wd.get('pose','')} {wd.get('view','')} ({wd.get('fit',0.):.1f}%)")
    return reasons,notes


def flags(item,path):
    """Triage only. Never treat low projected clipping as proof of a good fit."""
    return review_findings(item,path)[0]
