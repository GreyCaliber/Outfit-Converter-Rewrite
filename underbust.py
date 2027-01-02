"""Local support for fabric that sinks between the bust and abdomen."""
from dataclasses import replace

import numpy as np

from geometry import edges, field_fingerprint, lengths
from imperial import dense, encode, seams
from layers import surface
from panels import limit_edges


def front(vertices,faces,grid):
    if not len(grid):
        return np.empty(0)
    # Cull only in screen space so occluding folds are retained.
    x,z = vertices[:,0],vertices[:,2]
    left,right = grid[:,0].min(),grid[:,0].max()
    low,high = grid[:,2].min(),grid[:,2].max()
    keep = ~((x[faces]<left).all(1)|(x[faces]>right).all(1)|
             (z[faces]<low).all(1)|(z[faces]>high).all(1))
    return surface(vertices,faces[keep],grid,2)[0]


def panel(parts):
    """Require one unzapped panel spanning the neutral upper abdomen."""
    candidates = []
    for m in parts.values():
        x,y,z = m.vertices.T
        near = (abs(x)<8)&(y>3)&(z>78)&(z<97)
        if near[m.faces[m.active]].any():
            candidates.append(m)
    if len(candidates)!=1:
        return None
    m = candidates[0]
    if (not m.active.all() or m.vertices[:,2].max()<100 or
            not {'Breasts','BreastGravity2'}<=m.morphs.keys()):
        return None
    x,z = np.mgrid[-5:5:.4,81:91:.4]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    if np.mean(front(m.vertices,m.faces,grid)>3)<.96:
        return None
    return m


def measure(body,m,w,angle,step=.45):
    """Fit only shallow front breakthroughs; ignore intentional or moving openings.

    Posed rays with no garment hit (``NaN``) represent openings or necklines
    that may shift under large deformation, and baseline hits deeper than 8
    units often strike a back panel seen through a front opening so they stay
    advisory. During candidate scoring, baseline shallow or covered rays remain
    counted if exposed at any depth (including ``>= 8``) or missing, so pushing
    fabric deeper or pulling a panel aside never scores as an improvement.
    """
    c,s = np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
    rotation = np.array([[1,0,0],[0,c,s],[0,-s,c]])
    x,z = np.mgrid[-8:8:step,51:115:step]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    skin = front(body.pose(w)@rotation,body.faces[body.active],grid)
    y = skin*c+grid[:,2]*s
    height = grid[:,2]*c-skin*s
    good = (height>66)&(height<99)&(y>4)
    grid,skin = grid[good],skin[good]
    if not len(grid):
        return m.faces[:0],skin,0,lambda n:0
    cover,index = surface(m.pose(w)@rotation,m.faces,grid,2)
    gap = skin-cover
    # Only target shallow front garment penetrations; absent rays can be moving
    # intentional openings and deep hits (>=8) can be back panels behind openings.
    contact = (gap>0)&(gap<8)
    was_bad_or_covered = np.isfinite(cover)&(gap<8)
    faces = m.faces[index[contact]]
    centers = m.vertices[faces].mean(1)
    local = (centers[:,1]>4)&(centers[:,2]>78)&(centers[:,2]<95)
    def score(n):
        h = front(n.pose(w)@rotation,n.faces,grid)
        d = skin-h
        regressed_or_unfixed = was_bad_or_covered&((d>0)|np.isnan(h))
        new_open_hit = np.isnan(cover)&(d>0)&(d<8)
        return int(np.count_nonzero(regressed_or_unfixed|new_open_hit))
    return faces[local],gap[contact][local],int(contact.sum()),score


def obody_audit(ratio, corner_poses):
    """Advisory assessment of paired-slider sign inversions and amplification."""
    if not corner_poses:
        return {}
    gains = {}
    inversions = []
    amplifications = []
    for label,w in corner_poses:
        gain = float(w.get('Breasts',0)-ratio*w.get('BreastGravity2',0))
        gains[label] = round(gain,4)
        if gain<0:
            inversions.append(label)
        elif gain>2.2:
            amplifications.append(label)
    return dict(gains=gains,sign_inversions=inversions,amplifications=amplifications,
                advisory=True)


def fit_underbust(body,parts,sweep,tests,average,guard,*,
                  originals=None,obody_corners=None,transparent=(),fixed_names=(),diagnostics=None):
    """Keep the neutral neckline, hem and rear fixed while supporting the front."""
    attempts_tried = []

    def skip(reason, **extra):
        if diagnostics is not None:
            diagnostics['reason'] = reason
            if attempts_tried:
                diagnostics['attempts_tried'] = attempts_tried
            diagnostics.update(extra)
        return parts,{}

    m = panel(parts)
    if m is None or not sweep:
        return skip('no single eligible underbust panel')
    if m.name in fixed_names:
        return skip(f'underbust panel {m.name} is fixed',limiting_piece=m.name)
    # Growth checks use full Plus as their base. Project the regular edit
    # onto a pair of sliders whose net displacement there is zero.
    base = sweep[-1]
    gravity = base.get('BreastGravity2',0)
    if gravity<=0:
        return skip('base BreastGravity2 nonpositive',limiting_piece=m.name)
    ratio = base.get('Breasts',0)/gravity
    audit = obody_audit(ratio,obody_corners)
    if not 0<ratio<=1.5:
        return skip(f'gravity ratio {ratio:.3f} outside (0, 1.5]',limiting_piece=m.name,
                    **({'obody_audit':audit} if audit else {}))
    amount = np.zeros(len(m.vertices))
    views = []
    hits = 0
    for w in sweep:
        gain = w.get('Breasts',0)-ratio*w.get('BreastGravity2',0)
        faces,gap,count,score = measure(body,m,w,27)
        views.append((count,score))
        # Avoid amplifying tiny breakthroughs when gain sits near zero.
        if gain<.1:
            continue
        hits += len(faces)
        np.maximum.at(amount,faces,np.minimum(1.35,(gap+.35)/gain)[:,None])
    if hits<60:
        return skip(f'insufficient contacts ({hits})',limiting_piece=m.name,
                    **({'obody_audit':audit} if audit else {}))
    pairs_m = edges(m.faces)
    rest_m = lengths(m.vertices,pairs_m)
    A = average(m.vertices,pairs_m)
    for _ in range(3):
        amount = np.maximum(amount,A@amount)
    for _ in range(4):
        amount = .5*(amount+A@amount)
    x,y,z = m.vertices.T
    amount *= np.clip((10-abs(x))/5,0,1)*np.clip((y-2)/3,0,1)
    amount *= np.clip((z-73)/7,0,1)*np.clip((99-z)/6,0,1)
    groups = seams(m.vertices)
    # Pin open edges, after welding coincident UV splits for this test only.
    weld = np.arange(len(amount))
    for group in groups:
        weld[group] = group[0]
    f = weld[m.faces]
    pairs = np.sort(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
    unique,counts = np.unique(pairs,axis=0,return_counts=True)
    amount[np.isin(weld,unique[counts==1])] = 0.
    for group in groups:
        amount[group] = amount[group].mean()

    # Tighter central lower-region mask for cases where wide upper pushes regress at 0°.
    center_amount = amount*np.clip((6-abs(x))/4,0,1)*np.clip((94-z)/5,0,1)
    for group in groups:
        center_amount[group] = center_amount[group].mean()

    all_tests = tests+[(f'underbust/{i}',w) for i,w in enumerate(sweep)]
    orig = originals.get(m.name,m) if originals else m
    # Distinct, bounded fallback schedule: full/reduced primary, local edge tapering,
    # tighter central lower focus, and alternative forward/downward support vectors.
    candidates = [
        ('primary/1.0',amount,np.array([0.,.4,-.85]),1.,2),
        ('primary_tight/1.0',amount,np.array([0.,.4,-.85]),1.,1),
        ('primary/0.7',amount,np.array([0.,.4,-.85]),.7,0),
        ('center_focus/0.8',center_amount,np.array([0.,.45,-.82]),.8,1),
        ('primary/0.5',amount,np.array([0.,.4,-.85]),.5,0),
        ('forward/0.8',amount,np.array([0.,.6,-.80]),.8,0),
        ('downward/0.8',amount,np.array([0.,.2,-.95]),.8,0),
        ('primary/0.3',amount,np.array([0.,.4,-.85]),.3,0),
    ]
    seen_fps = set()
    last_reason = 'no candidate passed'
    last_meta = {}
    for label,weights_vec,direction,scale,taper_steps in candidates:
        delta = (weights_vec*scale)[:,None]*direction
        if not np.any(delta):
            continue
        changes = m.morphs.copy()
        for key,factor in [('Breasts',1.),('BreastGravity2',-ratio)]:
            changes[key] = encode(dense(m,key)+factor*delta)
        trial = replace(m,morphs=changes)
        moved,info = guard(m,trial,all_tests)
        tapered = False
        used_limit = False
        taper_meta = {}
        if (info['fallback'] or info['regular']['strength']<.8) and taper_steps:
            t_diag = {}
            limited = limit_edges(orig,m,trial,all_tests,A,groups,
                                  pairs=pairs_m,rest=rest_m,rounds=8,
                                  smooth_steps=taper_steps,diagnostics=t_diag)
            if limited is not m:
                t_moved,t_info = guard(m,limited,all_tests)
                if not t_info['fallback'] and t_info['regular']['strength']>=.5:
                    moved,info = t_moved,t_info
                    used_limit = True
                    tapered = bool(t_diag.get('taper_applied',limited is not trial))
                    taper_meta = {k:t_diag[k] for k in ('taper_applied','affected_vertices',
                                                         'minimum_scale','rounds_used') if k in t_diag}
        min_strength = .8 if label=='primary/1.0' and not used_limit else .3
        if info['fallback'] or info['regular']['strength']<min_strength:
            last_reason = info['fallback'] or f"strength {info['regular']['strength']:.2f}"
            last_meta = {k:info[k] for k in ('limiting_pose','limiting_edge') if k in info}
            attempts_tried.append(dict(attempt=label,status='guard_rejected',tapered=tapered,
                                       reason=last_reason,**taper_meta))
            continue
        fp = field_fingerprint(dense(moved,'Breasts')-dense(m,'Breasts'),
                               dense(moved,'BreastGravity2')-dense(m,'BreastGravity2'))
        if fp in seen_fps:
            attempts_tried.append(dict(attempt=label,status='duplicate_skipped'))
            continue
        seen_fps.add(fp)
        if np.max(np.abs(moved.pose(base)-m.pose(base)))>1e-4:
            last_reason = 'base cancellation drift'
            attempts_tried.append(dict(attempt=label,status='cancellation_drift'))
            continue
        scores = [[count,score(moved)] for count,score in views]
        reduction = sum(a-b for a,b in scores)
        required = .2*hits if label=='primary/1.0' else max(15.,.1*hits)
        if reduction<required or any(b>a+4 for a,b in scores):
            last_reason = 'primary angle regression or weak reduction'
            attempts_tried.append(dict(attempt=label,status='primary_rejected',
                                       tapered=tapered,reduction=int(reduction),scores=scores,**taper_meta))
            continue
        checks = {}
        ok = True
        for angle in (0,43):
            rows = []
            for w in sweep:
                _,_,before,score = measure(body,m,w,angle,.55)
                rows.append([before,score(moved)])
            if sum(a-b for a,b in rows)<0 or any(b>a+5 for a,b in rows):
                last_reason = f'holdout angle {angle} regression'
                attempts_tried.append(dict(attempt=label,status='holdout_rejected',
                                           angle=angle,tapered=tapered,rows=rows,**taper_meta))
                ok = False
                break
            checks[str(angle)] = rows
        if not ok:
            continue
        entry = dict(guard=info,scores=scores,contacts=hits,checks=checks,
                     gravity_ratio=ratio,attempt=label,tapered=tapered,
                     attempts_tried=attempts_tried,**taper_meta)
        if m.name in transparent:
            entry['alpha_unscored'] = True
        if audit:
            entry['obody_audit'] = audit
        return {**parts,m.name:moved},{m.name:entry}
    return skip(last_reason,limiting_piece=m.name,
                **last_meta,**({'obody_audit':audit} if audit else {}))
