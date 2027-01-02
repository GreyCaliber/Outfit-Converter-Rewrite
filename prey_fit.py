"""Check and clear the visible garment stack on a growing 3BA belly."""
from dataclasses import replace
import json
import subprocess

import numpy as np

from assets import ROOT
from cassandra import pack
from geometry import edges, lengths
from imperial import dense, encode, seams
from panels import limit_edges
from stage3 import PREY


def measure(body, parts, double, base, levels, views, proposed=None):
    pieces = [dict(name=k, faces=pack(m.faces[m.active], '<u2'), double=k in double)
              for k,m in parts.items()]
    groups = {'old':parts}
    if proposed is not None:
        groups['new'] = proposed
    frames = {}
    for t in levels:
        pose = {**base,PREY:t}
        garments = {label:{k:pack(m.pose(pose)) for k,m in group.items()}
                    for label,group in groups.items()}
        frames[str(t)] = dict(body=pack(body.pose(pose)),garments=garments)
    job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
               size=320,span=224,views=views,belly=dict(minY=22,depth=8))
    return json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                              input=json.dumps(job).encode()))


def relax(delta, pairs):
    """Spread large differences across adjacent vertices on sparse panels."""
    a,b = pairs.T
    for _ in range(24):
        diff = delta[a]-delta[b]
        norm = np.linalg.norm(diff,axis=1)
        bad = norm>1.2
        if not bad.any():
            break
        change = np.zeros_like(delta)
        shift = diff[bad]*(.7*(1-1.2/norm[bad]))[:,None]
        np.add.at(change,a[bad],-shift)
        np.add.at(change,b[bad],shift)
        counts = np.bincount(pairs[bad].ravel(),minlength=len(delta))
        delta += change/np.maximum(1,counts)[:,None]


def expand(m, base, severe, leading, buried, *, forward_bias=False):
    field = dense(m,PREY)
    p = m.pose({**base,PREY:1.})
    motion = np.linalg.norm(field,axis=1,keepdims=True)
    if severe:
        # Long triangles can cut through the skin even with clear vertices.
        # Give small supporting layers less room than buried outer panels.
        u = np.clip((p[:,1:2]-6)/40,0,1)
        factor = .09 if leading else .07 if buried else .04
        delta = factor*(p-[0,5,52])*u*(2-u)*np.clip((motion-2)/16,0,1)
        delta *= np.minimum(1,5.8/np.maximum(1e-9,np.linalg.norm(delta,axis=1,keepdims=True)))
        relax(delta,edges(m.faces))
        if leading:
            q = p+delta
            u = np.clip((q[:,1:2]-6)/26,0,1)
            delta += .042*(q-[0,37,48])*u*u*(3-2*u)*np.clip((87-q[:,2:3])/14,0,1)
    else:
        delta = .037*(p-[0,33,50])*np.clip((p[:,1:2]-8)/26,0,1)*np.clip((motion-4)/20,0,1)
    if forward_bias:
        # Reduce sideways/vertical pull near constrained seams while preserving forward belly clearance.
        delta[:,0] *= .55
        delta[:,2] *= .65
        delta[:,1] *= 1.15
    # Bound even rigid translations that the edge guard cannot detect.
    delta *= np.minimum(1,8./np.maximum(1e-9,np.linalg.norm(delta,axis=1,keepdims=True)))
    fixed = (motion[:,0]<1e-6)|(p[:,1]<6)
    delta[fixed] = 0
    for group in seams(m.vertices):
        delta[group] = 0 if fixed[group].any() else delta[group].mean(0)
    return replace(m,morphs={**m.morphs,PREY:encode(field+delta)})


def _redistribute_constrained(orig_field, tapered_field, desired_field, A, groups):
    """Carry spare outward displacement to unconstrained neighbors while pinning tight vertices."""
    kept = tapered_field - orig_field
    desired = desired_field - orig_field
    desired_norm = np.linalg.norm(desired,axis=1)
    kept_norm = np.linalg.norm(kept,axis=1)
    ratio = np.where(desired_norm>1e-5,np.clip(kept_norm/np.maximum(desired_norm,1e-5),0.,1.),0.)
    # Only redistribute into vertices that retained most of their requested motion.
    free = (ratio>.55)&(desired_norm>.05)
    if not free.any():
        return tapered_field
    boost = kept.copy()
    avg = A@kept
    diff = np.maximum(0.,desired_norm-kept_norm)
    smooth_diff = A@diff
    direction = desired/np.maximum(desired_norm[:,None],1e-9)
    extra = np.where(free[:,None],np.minimum(.35*smooth_diff[:,None],1.2)*direction,0.)
    boost = .85*kept+.15*avg
    boost[~free] = kept[~free]
    boost += extra
    for g in groups:
        boost[g] = boost[g].mean(0)
    return orig_field+boost


def _scale_delta(m, orig_field, target_field, scale):
    if scale==1.:
        return replace(m,morphs={**m.morphs,PREY:encode(target_field)})
    return replace(m,morphs={**m.morphs,PREY:encode(orig_field+scale*(target_field-orig_field))})


def _fingerprint(deltas):
    return tuple(round(float(np.linalg.norm(d)),3) for d in deltas)


def totals(views, variant, key):
    return {name:sum(row[variant][name][key] for row in views.values())
            for name in next(iter(views.values()))[variant]}


def compare(scores):
    """Reject losing visible coverage or shifting a problem to another angle."""
    summary = {}
    for level,views in scores.items():
        counts = [sum(totals(views,g,'blocked').values()) for g in ('old','new')]
        summary[level] = counts
        for row in views.values():
            def total(group,key):
                return sum(piece[key] for piece in row[group].values())
            tolerance = max(12,.005*total('old','area'))
            if (total('new','blocked')>total('old','blocked')+tolerance
                    or total('new','near')>total('old','near')+tolerance
                    or total('new','visible')<total('old','visible')-tolerance):
                return None
        if counts[1]>counts[0]+20:
            return None
    before,after = summary['1.0']
    return summary if before>=150 and after<.55*before else None


def fit_prey(body, parts, base, tests, views, double, transparent, guard, average, *,
             originals=None, fixed_names=(), diagnostics=None):
    """Fit only existing Prey records, committing the visible stack together.

    All pieces in ``parts`` participate in occlusion rasterization, while any
    piece listed in ``fixed_names`` stays unmodified. Transfer-based local edge
    tapering is aligned with the dual-baseline guard for both mild and severe
    candidates so one constrained edge cannot discard safe stack clearance.
    """
    attempts_tried = []

    def skip(reason, **extra):
        if diagnostics is not None:
            diagnostics['reason'] = reason
            if attempts_tried:
                diagnostics['attempts_tried'] = attempts_tried
            diagnostics.update(extra)
        return parts,{}

    if PREY not in body.morphs or not body.active.any():
        return skip('missing body Prey morph or inactive body')
    moving = []
    for k,m in parts.items():
        if k in fixed_names:
            continue
        if PREY not in m.morphs:
            continue
        if np.count_nonzero(np.linalg.norm(dense(m,PREY),axis=1)>30)<10:
            continue
        if not m.active.any() or not m.active.all():
            return skip(f'partially zapped moving piece {k}',limiting_piece=k)
        moving.append(k)
    if not moving or len(moving)>8 or all(k in transparent for k in moving):
        return skip('no eligible moving stack')
    skin = body.pose({**base,PREY:1.})
    if skin[body.faces[body.active],1].max()<45:
        return skip('belly expansion below threshold')
    angles = {**views,'opposite':(-85,0)}
    old = measure(body,parts,double,base,[1.],angles)['1.0']
    hits = totals(old,'old','blocked')
    area = totals(old,'old','covered')
    lead = max(moving,key=hits.get)
    if hits[lead]<max(150,.035*area[lead]) or area[lead]<2000:
        return skip('insufficient blocked samples on leading piece',limiting_piece=lead)
    severe = hits[lead]>.3*area[lead] and hits[lead]>6000
    checks = [(label,w) for label,w in tests if w.get(PREY)]

    # Cache per-piece topology and base expansions once across all fallback attempts.
    cache = {}
    for k in moving:
        m = parts[k]
        orig = originals.get(k,m) if originals else m
        f_active = m.faces[m.active]
        p_edges = edges(f_active)
        p_rest = lengths(m.vertices,p_edges)
        p_groups = seams(m.vertices)
        p_A = average(m.vertices,p_edges)
        orig_field = dense(m,PREY)
        std_trial = expand(m,base,severe,k==lead,hits[k]>100)
        std_field = dense(std_trial,PREY)
        fwd_trial = expand(m,base,severe,k==lead,hits[k]>100,forward_bias=True)
        fwd_field = dense(fwd_trial,PREY)
        cache[k] = dict(orig=orig,pairs=p_edges,rest=p_rest,groups=p_groups,A=p_A,
                        orig_field=orig_field,std_field=std_field,fwd_field=fwd_field)

    # Distinct, bounded schedule: standard transfer-based taper first, then tighter
    # local falloff, constrained-edge redistribution, scaled fallbacks, and forward bias.
    schedule = [
        ('taper_std/1.0',1.0,2,8,False,False),
        ('taper_tight/1.0',1.0,1,10,False,False),
        ('redistribute/1.0',1.0,1,10,True,False),
        ('taper_std/0.7',0.7,2,8,False,False),
        ('forward_bias/0.8',0.8,1,10,False,True),
        ('taper_tight/0.5',0.5,1,10,False,False),
    ]

    def evaluate_piece(k, target_field, rounds, smooth_steps, do_redistribute):
        m = parts[k]
        c = cache[k]
        trial = replace(m,morphs={**m.morphs,PREY:encode(target_field)})
        taper_diag = {}
        limited = limit_edges(c['orig'],m,trial,checks,c['A'],c['groups'],
                              pairs=c['pairs'],rest=c['rest'],
                              rounds=rounds,smooth_steps=smooth_steps,
                              diagnostics=taper_diag)
        tapered = limited is not trial and limited is not m
        if limited is m:
            return None,None,dict(status='taper_failed',reason=f'edge limit failed on {k}',
                                  tapered=False,**taper_diag)
        if do_redistribute:
            redist = _redistribute_constrained(c['orig_field'],dense(limited,PREY),
                                               target_field,c['A'],c['groups'])
            r_trial = replace(m,morphs={**m.morphs,PREY:encode(redist)})
            r_diag = {}
            r_lim = limit_edges(c['orig'],m,r_trial,checks,c['A'],c['groups'],
                                pairs=c['pairs'],rest=c['rest'],
                                rounds=rounds,smooth_steps=smooth_steps,
                                diagnostics=r_diag)
            if r_lim is not m:
                limited = r_lim
                tapered = True
                taper_diag = r_diag
        n,info = guard(m,limited,checks)
        strength = info.get('growth',{}).get('strength',0.)
        if info['fallback'] or strength<.4:
            return None,info,dict(status='guard_rejected',
                                  reason=info['fallback'] or f'growth strength {strength:.3f} < 0.4 on {k}',
                                  strength=round(float(strength),4),tapered=tapered,**taper_diag)
        return n,info,dict(status='ok',strength=round(float(strength),4),tapered=tapered,**taper_diag)

    seen_fingerprints = set()
    best_per_layer = {}
    last_reason = 'comparison rejected'
    last_meta = {}

    for idx,(label,scale,smooth_steps,rounds,do_redist,fwd_bias) in enumerate(schedule):
        output,log,deltas = parts.copy(),{},[]
        failed = False
        seam_abort = False
        for k in moving:
            c = cache[k]
            source_field = c['fwd_field'] if fwd_bias else c['std_field']
            target_field = c['orig_field'] + scale*(source_field-c['orig_field'])
            n,info,meta = evaluate_piece(k,target_field,rounds,smooth_steps,do_redist)
            if n is None:
                attempts_tried.append(dict(attempt=label,piece=k,**meta))
                last_reason = meta['reason']
                last_meta = dict(limiting_piece=k,
                                 limiting_pose=meta.get('limiting_pose'),
                                 limiting_edge=meta.get('limiting_edge'))
                failed = True
                if idx==0 and 'seam' in last_reason:
                    seam_abort = True
                break
            delta = dense(n,PREY)-c['orig_field']
            norm = float(np.linalg.norm(delta))
            if k not in best_per_layer or norm>best_per_layer[k][0]:
                best_per_layer[k] = (norm,n,info,meta,label)
            output[k] = n
            log[k] = dict(guard=info,tapered=meta['tapered'])
            deltas.append(delta)
        if failed:
            if seam_abort:
                break
            continue
        if max((float(np.linalg.norm(d)) for d in deltas),default=0.)<1e-5:
            attempts_tried.append(dict(attempt=label,status='zero_delta_skipped'))
            continue
        fp = _fingerprint(deltas)
        if fp in seen_fingerprints:
            attempts_tried.append(dict(attempt=label,status='duplicate_skipped'))
            continue
        seen_fingerprints.add(fp)
        scores = measure(body,parts,double,base,[.4,1.,1.5],angles,output)
        result = compare(scores)
        if result:
            log[lead].update(blocked=result,severe=severe,attempt=label,
                             smooth_steps=smooth_steps,attempts_tried=attempts_tried)
            if any(k in transparent for k in moving):
                log[lead]['alpha_unscored'] = True
            return output,log
        attempts_tried.append(dict(attempt=label,status='compare_rejected',
                                   blocked_100=[sum(totals(scores['1.0'],g,'blocked').values())
                                                for g in ('old','new')]))
        last_reason = f'compare rejected at {label}'

    # Per-layer mixed fallback: combine each moving layer's strongest valid tapered
    # edit if no uniform stack attempt passed, still validated as a full visible stack.
    if len(moving)>1 and set(moving)<=best_per_layer.keys():
        output,log,deltas = parts.copy(),{},[]
        labels = {}
        for k in moving:
            _,n,info,meta,lbl = best_per_layer[k]
            output[k] = n
            log[k] = dict(guard=info,tapered=meta['tapered'])
            labels[k] = lbl
            deltas.append(dense(n,PREY)-cache[k]['orig_field'])
        fp = _fingerprint(deltas)
        if fp not in seen_fingerprints:
            seen_fingerprints.add(fp)
            scores = measure(body,parts,double,base,[.4,1.,1.5],angles,output)
            result = compare(scores)
            if result:
                log[lead].update(blocked=result,severe=severe,attempt='per_layer_best',
                                 layer_attempts=labels,attempts_tried=attempts_tried)
                if any(k in transparent for k in moving):
                    log[lead]['alpha_unscored'] = True
                return output,log
            attempts_tried.append(dict(attempt='per_layer_best',status='compare_rejected',
                                       layer_attempts=labels))
            last_reason = 'compare rejected at per_layer_best'

    return skip(last_reason,**last_meta)
