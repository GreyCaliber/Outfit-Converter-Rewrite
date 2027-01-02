"""Preserve clear layer order in the neutral 3BA neckline and hip regions."""
from dataclasses import replace
from itertools import combinations

import numpy as np
from scipy.spatial import cKDTree

from exterior import hits, solve
from geometry import edges, field_fingerprint
from imperial import dense, encode, seams
from panels import limit_edges


def samples(axis,step):
    if axis==3:
        x,y = np.mgrid[-7:7:step,2:36:step]
        return np.c_[x.ravel(),y.ravel(),np.zeros(x.size)]
    y,z = np.mgrid[-46:32:step,42:89:step]
    return np.c_[np.zeros(y.size),y.ravel(),z.ravel()]


def patch(m,axis):
    f = m.faces[m.active]
    x,y,z = m.vertices[f].mean(axis=1).T
    if axis==3:
        return f[(z>97)&(y>0)&(abs(x)<9)]
    return f[(z>53)&(z<85)&(axis*x>4)]


def surface(p,f,grid,axis):
    h = np.full(len(grid),np.nan)
    face = np.full(len(grid),-1,int)
    if len(f):
        a,j,d = hits(p[f],grid,axis)
        h[j],face[j] = -d,a
    return h,face


def order(heights):
    """Ignore open edges, intersecting designs and coincident linings."""
    result = {}
    for a,b in combinations(heights,2):
        d = heights[a]-heights[b]
        d = d[np.isfinite(d)]
        if len(d)<30:
            continue
        gap = np.median(d)
        if .3<abs(gap)<4 and np.mean(d*np.sign(gap)>0)>=.98:
            outer,inner = (a,b) if gap>0 else (b,a)
            result.setdefault(outer,set()).add(inner)
    return result


def lift(p,faces,outer,under,axis,A,limit=None):
    """Accumulate the largest local rise needed on each supporting triangle."""
    height,idx = outer
    gap = under-height
    if limit is None:
        limit = 1.8 if axis==3 else 2.6
    valid = (gap>-.18)&(gap<limit)
    amount = np.zeros(len(p))
    if np.any(valid):
        for col in faces[idx[valid]].T:
            np.maximum.at(amount,col,gap[valid]+.38)
        for _ in range(4):
            amount = np.maximum(amount,A@amount)
        amount = .65*amount+.35*(A@amount)
    return amount


def rear_crossings(stack, pose, angles=(-55,-30,0,30,55), step=.75, *, band=None, body=None):
    """Count exposed reversals in an explicitly ordered inner-to-outer stack.

    A ray counts only if the inner piece is frontmost and the intended
    cover is within six units. Transparent triangles are treated as solid.
    When body is supplied, reversals hidden behind the posed body are masked.
    Compare with the same stack at rest to identify intentional overlaps.
    """
    low,high = band if band is not None else (39,87)
    x,z = np.mgrid[-52:52:step,low:high:step]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    posed = [(m.pose(pose),m.faces[m.active]) for m in stack]
    body_posed = (body.pose(pose),body.faces[body.active]) if body is not None and body.active.any() else None
    result = {}
    for angle in angles:
        t = np.deg2rad(angle)
        c,s = np.cos(t),np.sin(t)
        rotation = np.array([[c,s,0],[-s,c,0],[0,0,1]])
        heights = [surface(p@rotation,f,grid,-2)[0] for p,f in posed]
        front = np.fmax.reduce(heights)
        if band is not None:
            # At glancing angles the front of the waistband also projects
            # into the frame. Keep only hits behind the body's centre.
            front[-grid[:,0]*s-front*c>=0] = np.nan
        if body_posed is not None:
            skin = surface(body_posed[0]@rotation,body_posed[1],grid,-2)[0]
            front[skin>front] = np.nan
        result[angle] = [int(np.count_nonzero((a==front)&(a>b)&(a-b<6)))
                         for a,b in combinations(heights,2)]
    return result


def rear_clearance(m, pose, amount, coefficients, tests, average, guard, *, lift_back=0.):
    """Opt-in radial offset for a reviewed rear panel at full body gain.

    Coefficients distribute the offset over existing size morphs. Apply
    increasing amounts in stack order, then review the stack as a unit.
    """
    if not m.active.all() or not len(m.faces) or not coefficients.keys() <= m.morphs.keys():
        return m,dict(fallback='incomplete panel or missing driver')
    x,y,z = m.pose(pose).T
    mask = np.clip((-y-9)/13,0,1)*np.clip((z-25)/20,0,1)*np.clip((95-z)/12,0,1)
    direction = np.c_[x/36,(y+9)/36,(z-61)/55]
    delta = direction*mask[:,None]*amount
    A = average(m.vertices,edges(m.faces))
    for _ in range(5):
        delta = .4*delta+.6*(A@delta)
    delta[mask==0] = 0
    # Restore depth lost to expansion before adding clearance around the sides.
    delta[:,1] -= lift_back*np.clip(-y/36,0,1)*np.clip((z-3)/32,0,1)*np.clip((95-z)/12,0,1)
    # A full dress may reach the shoulders. Pin its upper section even
    # when the current pose lowers it into the rear fitting region.
    if m.vertices[:,2].max()>95:
        delta *= np.clip((88-m.vertices[:,2:3])/10,0,1)
    for group in seams(m.vertices):
        delta[group] = delta[group].mean(0)
    changed = {k:encode(dense(m,k)+delta*f) for k,f in coefficients.items()}
    return guard(m,replace(m,morphs={**m.morphs,**changed}),tests)


def rear_faces(m):
    faces = m.faces[m.active]
    _,y,z = m.vertices[faces].mean(1).T
    return faces[(y< -4)&(z>44)&(z<82)]


def rear_order(heights):
    """Require a complete, acyclic ordering of overlapping rear panels."""
    ranks = dict.fromkeys(heights,0)
    for a,b in combinations(heights,2):
        gap = heights[a]-heights[b]
        gap = gap[np.isfinite(gap)]
        if len(gap)<80:
            return []
        depth = np.median(gap)
        # Some panels tuck into the lining at the hem. Check exposed
        # reversals separately with all the overlying panels present.
        if not .4<abs(depth)<5 or np.mean(gap*np.sign(depth)>0)<.78:
            return []
        ranks[a if depth>0 else b] += 1
    if len(set(ranks.values()))!=len(ranks):
        return []
    return sorted(ranks,key=ranks.get)


def lining_clearance(inner, outer, winter, plus, average):
    """Estimate residual breakthroughs where a narrow underlayer meets a dress."""
    x,z = np.mgrid[-46:46:.38,43:91:.38]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    f = outer.faces
    amount = np.zeros(len(outer.vertices))
    for pose in (winter,plus):
        lining = surface(inner.pose(pose),inner.faces,grid,-2)[0]
        cover,index = surface(outer.pose(pose),f,grid,-2)
        gap = lining-cover
        near = (gap>-.04)&(gap<3)&(cover>6)
        np.maximum.at(amount,f[index[near]],np.minimum(.94,gap[near]+.29)[:,None])
    A = average(outer.vertices,edges(f))
    for _ in range(3):
        amount = np.maximum(amount,A@amount)
    for _ in range(3):
        amount = .5*(amount+A@amount)
    x,y,z = outer.vertices.T
    amount *= np.clip((-y-1)/4,0,1)*np.clip((88-z)/9,0,1)*np.clip((z-50)/10,0,1)
    delta = np.c_[x/20,-np.ones_like(x),(z-70)/20]*amount[:,None]
    for g in seams(outer.vertices):
        delta[g] = delta[g].mean(0)
    return delta


def lining_edges(inner, outer, poses, average):
    """Sample the inner mesh directly so thin strips cannot fall between rays."""
    faces = outer.faces
    amount = np.zeros(len(outer.vertices))
    pairs = edges(inner.faces)
    for pose in poses:
        v = inner.pose(pose)
        samples = np.vstack([v,v[inner.faces].mean(1),v[pairs].mean(1)])
        samples = samples[samples[:,1]<0]
        if not len(samples):
            continue
        p = outer.pose(pose)
        for angle in (0,65,-65):
            t = np.deg2rad(angle)
            c,s = np.cos(t),np.sin(t)
            rotation = np.array([[c,s,0],[-s,c,0],[0,0,1]])
            grid = samples@rotation
            depth = -grid[:,1].copy()
            grid[:,1] = 0
            cover,index = surface(p@rotation,faces,grid,-2)
            gap = depth-cover
            hit = (gap>-.04)&(gap<3)&(cover>5)
            np.maximum.at(amount,faces[index[hit]],np.minimum(1.65,gap[hit]+.54)[:,None])
    A = average(outer.vertices,edges(faces))
    for _ in range(3):
        amount = np.maximum(amount,A@amount)
    for _ in range(6):
        amount = .55*amount+.45*(A@amount)
    x,y,z = outer.vertices.T
    amount *= np.clip((85-z)/6,0,1)*np.clip((z-49)/8,0,1)
    amount *= np.clip(-y/2,0,1)*(1+.45*np.clip((6-abs(x))/3,0,1))
    # A lateral push can open the centre seam. Turn outward only at the hips.
    direction = np.c_[x*np.clip((abs(x)-4)/4,0,1),y,(z-70)*.2]
    delta = np.minimum(amount,1.8)[:,None]*direction/np.maximum(1,np.linalg.norm(direction,axis=1,keepdims=True))
    for group in seams(outer.vertices):
        delta[group] = delta[group].mean(0)
    return delta


def narrow_lining(inner,outer):
    low,high = np.min(inner.vertices[:,2]),np.max(inner.vertices[:,2])
    return low>=58 and high<=84 and high-low<=18 and outer.vertices[:,2].max()>95


def close_lining_order(parts,heights):
    """Allow a thin rest gap only for a fully covered two-piece lining."""
    if len(heights)!=2:
        return []
    inner,outer = sorted(heights,key=lambda k:parts[k].vertices[:,2].max())
    if not narrow_lining(parts[inner],parts[outer]):
        return []
    mask = np.isfinite(heights[inner])
    gap = heights[outer][mask]-heights[inner][mask]
    if len(gap)>=80 and np.all(gap>.05) and .3<np.median(gap)<=.4:
        return [inner,outer]
    return []


def refine_lining(inner, original, outer, winter, plus, tests, average, guard, *, xl=None, body=None):
    """Keep a covered inner band tucked without shrinking the band itself."""
    if not narrow_lining(inner,original):
        return outer,None
    delta = lining_clearance(inner,outer,winter,plus,average)
    if not np.any(delta):
        return outer,None
    key = 'AppleCheeks'
    changes = outer.morphs.copy()
    changes[key] = encode(dense(outer,key)+.44*delta)
    moved,detail = check_lining(inner,original,outer,changes,winter,plus,tests,guard,
                                average=average,body=body)
    if not detail or 'SSBBW3 body' not in moved.morphs:
        return moved,detail
    if sum(pair[1] for pair in detail['scores'].values())<50:
        return moved,detail
    delta = lining_edges(inner,moved,(winter,plus),average)
    if not np.any(delta):
        return moved,detail
    changes = moved.morphs.copy()
    for key,scale in [('AppleCheeks',.31),('SSBBW3 body',1.05)]:
        changes[key] = encode(dense(moved,key)+scale*delta)
    result,extra = check_lining(inner,original,moved,changes,winter,plus,tests,guard,
                                average=average,body=body)
    if not extra:
        return moved,detail
    detail['edge_scores'] = extra['scores']
    for label,(_,after) in extra['scores'].items():
        detail['scores'][label][1] = after
    detail.update(guard=extra['guard'],peak_motion=extra['peak_motion'])
    if xl is None:
        xl = dict(tests).get('preset/0/1/1')
    if xl is not None:
        result,waist = refine_waistband(inner,original,result,xl,winter,plus,tests,average,guard,body=body)
        if waist:
            detail['waistband'] = waist['band']
            for label,pose in [('winter',winter),('plus',plus)]:
                counts = rear_crossings([inner,result],pose,body=body)
                detail['scores'][label][1] = int(np.sum(list(counts.values())))
            detail.update(guard=waist['guard'],peak_motion=waist['peak_motion'])
    return result,detail


def refine_waistband(inner,original,outer,xl,winter,plus,tests,average,guard,*,body=None):
    """Clear residual hip strips without disturbing the centre or upper torso."""
    poses = {'xl':xl,'winter':winter,'plus':plus}
    first,info = waist_step(inner,original,outer,poses,tests,average,guard,False,body=body)
    if not info or info['band']['xl'][1]<10:
        return first,info
    final,extra = waist_step(inner,original,first,poses,tests,average,guard,True,body=body)
    if not extra:
        return first,info
    for label in poses:
        extra['band'][label][0] = info['band'][label][0]
    return final,extra


def waist_step(inner,original,outer,poses,tests,average,guard,residual,*,body=None):
    xl,winter,plus = poses['xl'],poses['winter'],poses['plus']
    def samples(m,pose):
        views = rear_crossings([inner,m],pose,(-75,-62,0,62,75),.2,band=(79,88),body=body)
        return np.array(list(views.values()))

    before = samples(outer,xl)
    if not residual and before.sum()<20:
        return outer,None
    base_delta = lining_edges(inner,outer,poses.values() if residual else [xl],average)
    x,_,z = outer.vertices.T
    base_delta *= (np.clip((abs(x)-5)/3,0,1)*np.clip((z-69)/4,0,1))[:,None]
    # Alternative direction keeps more lateral hip outward bias when glancing angles regress.
    alt_delta = base_delta.copy()
    alt_delta[:,1] *= .75
    alt_delta[:,0] *= 1.15
    base_scale = .45 if residual else .35
    attempts = [(f'primary/{s}',base_delta,base_scale*s) for s in (1.,.7,.5,.3)]
    attempts.append(('lateral/0.6',alt_delta,base_scale*.6))
    seen = set()
    for label,delta,scale in attempts:
        step = scale*delta
        if not np.any(step):
            continue
        fp = field_fingerprint(step)
        if fp in seen:
            continue
        seen.add(fp)
        changes = outer.morphs.copy()
        changes['AppleCheeks'] = encode(dense(outer,'AppleCheeks')+step)
        moved,info = check_lining(inner,original,outer,changes,winter,plus,tests,guard,
                                  require_gain=False,average=average,body=body)
        if not info:
            continue
        band = {}
        ok = True
        for name,pose in poses.items():
            old = before if name=='xl' else samples(outer,pose)
            new = samples(moved,pose)
            if np.any(new>old+2) or new.sum()>old.sum() or (name=='xl' and new.sum()>.4*old.sum()):
                ok = False
                break
            band[name] = [int(old.sum()),int(new.sum())]
        if ok:
            info['band'] = band
            info['attempt'] = label
            return moved,info
    return outer,None


def check_lining(inner,original,outer,changes,winter,plus,tests,guard,*,
                 require_gain=True,average=None,body=None):
    """Guard cumulative movement against the original and compare to the last accepted fit.

    Attempts local edge tapering via limit_edges() and reduced strengths when
    the primary edit exceeds edge budgets, rather than discarding safe partial wins.
    """
    trial = replace(original,morphs=changes)
    moved,info = guard(original,trial,tests)
    tapered = False
    taper_meta = {}
    if (info['fallback'] or info['regular']['strength']<1.) and average is not None:
        t_diag = {}
        limited = limit_edges(original,outer,replace(outer,morphs=changes.copy()),
                              tests,average(outer.vertices,edges(outer.faces[outer.active])),
                              seams(outer.vertices),diagnostics=t_diag)
        if limited is not outer:
            taper_moved,taper_info = guard(original,limited,tests)
            if not taper_info['fallback']:
                moved,info = taper_moved,taper_info
                tapered = bool(t_diag.get('taper_applied',limited is not outer))
                taper_meta = {k:t_diag[k] for k in ('taper_applied','affected_vertices',
                                                     'minimum_scale','rounds_used') if k in t_diag}
    if info['fallback'] or info['regular']['strength']<.3:
        return outer,None
    peak = 0.
    for _,pose in tests:
        peak = max(peak,float(np.linalg.norm(moved.pose(pose)-original.pose(pose),axis=1).max()))
    if peak>6.:
        return outer,None
    scores = {}
    for label,pose in [('winter',winter),('plus',plus)]:
        # The standard grid can miss a strip narrower than a single sample.
        step = .75 if require_gain else .35
        old,new = [np.array(list(rear_crossings([inner,m],pose,step=step,body=body).values()))
                   for m in (outer,moved)]
        if np.any(new>old+5) or new.sum()>old.sum():
            return outer,None
        scores[label] = [int(old.sum()),int(new.sum())]
    before,after = np.sum(list(scores.values()),axis=0)
    if require_gain and (before<50 or after>.6*before):
        return outer,None
    if tapered or taper_meta:
        info = {**info,'tapered':tapered,**taper_meta}
    return moved,dict(scores=scores,guard=info,peak_motion=peak)


def fit_rear_stack(parts, winter, plus, tests, average, guard, *,
                   xl=None, body=None, transparent=(), fixed_names=(), diagnostics=None):
    """Resolve loss of rear coverage as one edit, including outer trim.

    All pieces in ``parts`` participate in ordering and occlusion checks, while
    pieces in ``fixed_names`` are never modified. Reject incomplete stacks,
    uncertain neutral order and weak improvements. Alpha panels participate as
    solid geometry, so keep edits bounded and tag any transparent participant
    as alpha_unscored.
    """
    def skip(reason, **extra):
        if diagnostics is not None:
            diagnostics['reason'] = reason
            diagnostics.update(extra)
        return parts,{}

    faces = {k:rear_faces(m) for k,m in parts.items()}
    faces = {k:f for k,f in faces.items() if len(f)}
    if not 2<=len(faces)<=6:
        return skip('stack size outside 2..6')
    coeff = {'AppleCheeks':.20,'SSBBW3 body':1.18}
    for k,f in faces.items():
        m = parts[k]
        if not m.active.all() or not coeff.keys()<=m.morphs.keys():
            return skip(f'incomplete panel or missing driver on {k}')
        if not all(np.any(dense(m,key)[f]) for key in coeff):
            return skip(f'zero driver motion on {k}')
    x,z = np.mgrid[-23:23:.4,42:83:.4]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    heights = {k:surface(parts[k].vertices,f,grid,-2)[0] for k,f in faces.items()}
    names = rear_order(heights)
    if not names:
        names = close_lining_order(parts,heights)
        if names and any(any(v) for v in rear_crossings([parts[k] for k in names],{},body=body).values()):
            return skip('neutral crossing on close lining')
    if not names:
        return skip('ambiguous rear order')
    # Estimate how much the first covering panel has sunk behind its lining.
    x,z = np.mgrid[-50:50:.6,40:86:.6]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    under,outer = [surface(parts[k].pose(plus),faces[k],grid,-2)[0] for k in names[:2]]
    gap = under-outer
    overlap = gap[np.isfinite(gap)]
    if len(overlap)<300 or np.mean(overlap>0)<.35:
        return skip('insufficient rear overlap')
    depth = float(np.clip(np.percentile(overlap,90)+.5,0,3.))
    if depth<.6:
        return skip('shallow rear gap')
    fixed_outer = [k for k in names[1:] if k in fixed_names]
    if fixed_outer:
        return skip(f'required outer layer {fixed_outer[0]} is fixed',limiting_piece=fixed_outer[0])

    def score(group,pose):
        views = rear_crossings([group[k] for k in names],pose,body=body)
        return np.array(list(views.values()))

    neutral = score(parts,{})
    before = score(parts,plus)
    if before[:,0].sum()<max(100,8*neutral[:,0].sum()):
        return skip('insufficient plus crossing gain')
    alpha_flag = any(k in transparent for k in names)
    last_reason = 'regression'
    for scale in (1.,.7,.5):
        output,log = parts.copy(),{}
        failed = False
        for rank,key in enumerate(names[1:]):
            amount = scale*depth*min(.49+.13*rank,.75)
            shift = scale*depth*min(.52+.30*rank,.9)
            moved,info = rear_clearance(parts[key],plus,amount,coeff,tests,average,guard,
                                        lift_back=shift)
            if info['fallback'] or info['regular']['strength']<.8:
                last_reason = info['fallback'] or f'limited strength on {key}'
                failed = True
                break
            # The edge guard cannot detect a whole accessory drifting away.
            change = {k:dense(moved,k)-dense(parts[key],k) for k in coeff}
            peak = 0.
            for _,pose in tests:
                motion = sum(pose.get(k,0)*d for k,d in change.items())
                peak = max(peak,float(np.linalg.norm(motion,axis=1).max()))
            if peak>6.:
                last_reason = f'peak motion {peak:.2f} on {key}'
                failed = True
                break
            output[key] = moved
            log[key] = dict(guard=info,radial=amount,depth=shift,peak_motion=peak)
        if failed:
            continue
        scores = {}
        ok = True
        for label,pose in [('plus',plus),('winter',winter)]:
            old = before if label=='plus' else score(parts,pose)
            new = score(output,pose)
            if (new.sum()>old.sum()+5 or np.any(new.sum(1)>old.sum(1)+10)
                    or np.any(new.sum(0)>old.sum(0)+10)):
                last_reason = f'{label} angle regression'
                ok = False
                break
            if label=='plus' and (new.sum()>.55*old.sum() or new[:,0].sum()>.35*old[:,0].sum()):
                last_reason = 'insufficient plus reduction'
                ok = False
                break
            scores[label] = dict(before=old.sum(0).tolist(),after=new.sum(0).tolist())
        if not ok:
            continue
        # Score local lining cleanup independently when there is no third layer
        # overlapping the inner band's height range.
        inner,key = names[0],names[1]
        upper_clear = len(names)==2 or all(
            parts[extra].vertices[:,2].min()>parts[inner].vertices[:,2].max() or
            parts[extra].vertices[:,2].max()<parts[inner].vertices[:,2].min()
            for extra in names[2:])
        if upper_clear:
            output[key],detail = refine_lining(parts[inner],parts[key],output[key],
                                               winter,plus,tests,average,guard,
                                               xl=xl,body=body)
            if detail:
                log[key].update(lining=detail,guard=detail['guard'],peak_motion=detail['peak_motion'])
                for label,(_,after) in detail['scores'].items():
                    scores[label]['after'] = [after]
        meta = dict(stack=names,scores=scores,attempt=f'scale/{scale}')
        if alpha_flag:
            meta['alpha_unscored'] = True
        log[names[1]].update(meta)
        return output,log
    return skip(last_reason)


def cover_rear(parts,poses,drivers,tests,average,guard,transparent):
    """Keep the rear of a long outer tunic over its lower armor layer."""
    x,z = np.mgrid[-50:50:.52,27:92:.52]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    faces = {k:rear_faces(m) for k,m in parts.items() if k not in transparent}
    out,log = parts.copy(),{}
    for name,f in faces.items():
        m = parts[name]
        if not len(f) or m.vertices[:,2].max()<98:
            continue
        outer = surface(m.vertices,f,grid,-2)[0]
        for key,h in faces.items():
            other = parts[key]
            if not len(h) or other.vertices[:,2].max()>85:
                continue
            rest = surface(other.vertices,h,grid,-2)[0]-outer
            overlap = rest[np.isfinite(rest)]
            if len(overlap)<500 or np.percentile(overlap,99)>-.2:
                continue
            def gap(o,w):
                return surface(other.pose(w),h,grid,-2)[0]-surface(o.pose(w),f,grid,-2)[0]
            gaps = [gap(m,w) for w in poses]
            before = [int((d>0).sum()) for d in gaps]
            if max(before)<100 or any(not np.isfinite(d).any() for d in gaps):
                continue
            # A broad offset avoids forming bumps at each intersection.
            x,y,z = m.vertices.T
            mask = np.clip((5-y)/13,0,1)*np.clip((z-36)/12,0,1)*np.clip((97-z)/24,0,1)
            A = average(m.vertices,edges(m.faces[m.active]))
            amount = np.array([max(0,np.nanpercentile(d,99)+.45) for d in gaps])
            goals = np.minimum(amount[:,None]*(A@(A@(A@mask))),6.)
            side = .58*np.clip(x/13,-1,1)*np.clip((y+13)/10,0,1)
            direction = np.c_[side,-np.ones_like(y),np.zeros_like(z)]
            trial = candidate(m,poses,drivers,goals,direction[goals.max(0)>.001])
            n,stats = guard(m,trial,tests)
            after = [int((gap(n,w)>0).sum()) for w in poses]
            if sum(after)>.5*sum(before) or any(a>b+5 for a,b in zip(after,before)):
                continue
            if any((gap(n,w)>0).sum()>(gap(m,w)>0).sum()+5 for _,w in tests):
                continue
            log[name] = dict(inner=key,before=before,after=after,guard=stats)
            out[name] = n
            break
    return out,log


def belly_front(body,m,key,base,tests,average,guard):
    """Clear the leading face of broad fabric at full expansion."""
    faces = m.faces[m.active]
    _,y,z = m.vertices[faces].mean(1).T
    faces = faces[(y>2)&(z>60)]
    if key not in m.morphs or not len(faces):
        return m,None
    x,z = np.mgrid[-56:56:.6,10:94:.6]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    A = average(m.vertices,edges(m.faces[m.active]))
    amount = np.zeros(len(m.vertices))
    rows = []
    for t in (1.,1.5):
        w = {**base,key:t}
        p = m.pose(w)
        skin = surface(body.pose(w),body.faces[body.active],grid,2)[0]
        row = surface(p,faces,grid,2)
        skin[row[0]<40] = np.nan
        amount = np.maximum(amount,lift(p,faces,row,skin,2,A,limit=4.)/t)
        rows.append((w,skin,row[0]))
    before = [int((skin>h).sum()) for _,skin,h in rows]
    if min(before)<30:
        return m,None
    shift = A@amount
    for g in seams(m.vertices):
        shift[g] = shift[g].mean()
    field = dense(m,key)
    field[:,1] += shift
    trial = replace(m,morphs={**m.morphs,key:encode(field)})
    trial.active = m.active.copy()
    n,stats = guard(m,trial,tests)
    after = [int((skin>surface(n.pose(w),faces,grid,2)[0]).sum()) for w,skin,_ in rows]
    if all(a<=b*.5 for a,b in zip(after,before)):
        return n,dict(before=before,after=after,guard=stats)
    return m,None


def candidate(m,poses,drivers,goals,direction):
    ids = np.max(np.abs(goals),axis=0)>.001
    keys = sorted(drivers & m.morphs.keys())
    fields = np.array([dense(m,k) for k in keys])
    if not keys or not ids.any():
        return m
    scale = np.minimum(1.,np.linalg.norm(fields[:,ids],axis=2).max(axis=1)/.5)
    targets = goals[:,ids,None]*direction
    change = solve(poses,keys,targets,scale)
    groups = [g for g in seams(m.vertices) if ids[g].any()]
    n = replace(m,morphs=m.morphs.copy())
    n.active = m.active.copy()
    for key,delta,field in zip(keys,change,fields):
        if np.any(delta):
            field[ids] += delta
            for g in groups:
                field[g] = field[g].mean(0)
            n.morphs[key] = encode(field)
    return n


def fitting_profile(m,frame):
    """Paired small open shells at the connector ends. Pin their entire rim."""
    radius,depth,height = frame
    p = m.vertices
    faces = m.faces[m.active]
    if not len(faces) or len(np.unique(faces))!=len(p):
        return
    x,y,z = p.T
    if (np.max(abs(abs(x)-radius))>.55*radius or np.max(abs(z-height))>.45*radius
            or np.max(abs(y-depth))>.4*radius or np.any(np.ptp(np.sign(x[faces]),axis=1))):
        return
    # Weld coincident UV splits for boundary detection only.
    _,idx,inv = np.unique(p.round(3),axis=0,return_index=True,return_inverse=True)
    f = inv.ravel()[faces]
    pairs = np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    links,count = np.unique(np.sort(pairs,axis=1),axis=0,return_counts=True)
    rim = idx[np.unique(links[count==1])]
    if np.any(count>2) or min(np.sum(x[rim]*s>0) for s in (-1,1))<3:
        return
    distance = cKDTree(p[rim]).query(p)[0]
    if distance.max()<.1*radius:
        return
    return np.minimum(1.,1.5*distance/distance.max())


def fitting_gap(band,cap,w):
    """Median strap breakthrough on each shell in a front projection."""
    p = cap.pose(w)
    gaps = []
    for sign in (-1,1):
        side = p[cap.vertices[:,0]*sign>0]
        lo,hi = side.min(0),side.max(0)
        x,z = np.mgrid[lo[0]:hi[0]:48j,lo[2]:hi[2]:48j]
        grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
        outer = surface(p,cap.faces[cap.active],grid,2)[0]
        inner = surface(band.pose(w),band.faces[band.active],grid,2)[0]
        overlap = (inner-outer)[np.isfinite(inner)&np.isfinite(outer)]
        if len(overlap)<80:
            return
        gaps.append(float(np.median(overlap)))
    return np.array(gaps)


def fit_fittings(band,parts,frame,poses,drivers,tests,guard,transparent):
    """Keep the supported bridge clear of skin. Raise only a buried shell's crown."""
    if band.name in transparent:
        return parts,{}
    out,log = parts.copy(),{}
    for name,m in parts.items():
        if m is band or name in transparent:
            continue
        profile = fitting_profile(m,frame)
        if profile is None:
            continue
        rest = fitting_gap(band,m,{})
        if rest is None or rest.max()>=0:
            continue
        before = [fitting_gap(band,m,w) for w in poses]
        if any(g is None for g in before):
            continue
        need = np.min(before,axis=1).clip(0)
        if need.max()<.2*frame[0]:
            continue
        goals = np.minimum(1.6*need,.7*frame[0])[:,None]*profile
        trial,stats = guard(m,candidate(m,poses,drivers,goals,np.array([0,1,0])),tests)
        after = np.array([fitting_gap(band,trial,w) for w in poses])
        if (np.any(after>np.asarray(before)+.05) or
                np.maximum(after,0).sum()>.5*np.maximum(before,0).sum()):
            continue
        out[name] = trial
        log[name] = dict(band=band.name,before=np.asarray(before).tolist(),
                         after=after.tolist(),guard=stats)
    return out,log


def fit_layers(body,parts,poses,drivers,tests,average,guard):
    log = {}
    parts = parts.copy()
    for axis in (3,1,-1):
        faces = {k:patch(m,axis) for k,m in parts.items()}
        faces = {k:f for k,f in faces.items() if len(f)}
        if len(faces)<2:
            continue
        grid = samples(axis,.45 if axis==3 else .65)
        rest = {k:surface(parts[k].vertices,f,grid,axis)[0] for k,f in faces.items()}
        pairs = order(rest)
        if not pairs:
            continue
        # Resolve inside to outside. Cycles are ambiguous and left alone.
        if axis==3:
            for inner in set.union(*pairs.values()):
                pairs.setdefault(inner,set())
            faces[None] = patch(body,axis)
            for inner in pairs:
                pairs[inner].add(None)
        layers = {**parts,None:body}
        relevant = set(pairs).union(*pairs.values())
        frames = {k:[surface(layers[k].pose(w),faces[k],grid,axis) for w in poses]
                  for k in relevant}
        while pairs:
            ready = [k for k in pairs if not pairs[k].intersection(pairs)]
            if not ready:
                break
            for k in ready:
                inside = pairs.pop(k)
                m = parts[k]
                under = [np.fmax.reduce([frames[j][i][0] for j in inside]) for i in range(len(poses))]
                def score(rows):
                    return [int(np.sum((a-h>.01)&(a-h<3))) for a,(h,_) in zip(under,rows)]
                before = score(frames[k])
                if max(before)<12:
                    continue
                A = average(m.vertices,edges(m.faces[m.active]))
                goals = np.array([lift(m.vertices,faces[k],s,a,axis,A)
                                  for s,a in zip(frames[k],under)])
                direction = np.eye(3)[abs(axis)-1]*np.sign(axis)
                n = candidate(m,poses,drivers,goals,direction)
                trial,stats = guard(m,n,tests)
                check = [surface(trial.pose(w),faces[k],grid,axis) for w in poses]
                after = score(check)
                accept = sum(after)<.8*sum(before) and all(a<=b+4 for a,b in zip(after,before))
                log.setdefault(k,{})[str(axis)] = dict(inside=sorted(j for j in inside if j is not None),
                    before=before,after=after,accepted=accept,guard=stats)
                if accept:
                    parts[k] = trial
                    frames[k] = check
    return parts,log


def waist_faces(m):
    f = m.faces[m.active]
    x,y,z = m.vertices[f].mean(1).T
    return f[(y<-4)&(abs(x)<10)&(z>65)&(z<86)]


def fit_waist(body,parts,poses,drivers,tests,average,guard):
    """Probe the sloping back of the waist from above and behind. Use the
    frontmost garment at each sample so covered underwear stays tucked."""
    faces = {k:waist_faces(m) for k,m in parts.items()}
    faces = {k:f for k,f in faces.items() if len(f)}
    skin = waist_faces(body)
    if not faces or not len(skin):
        return parts,{}
    s,c = np.sin(.68),np.cos(.68)
    basis = np.array([[1.,0,0],[0,s,-c],[0,c,s]])
    x,y = np.mgrid[-17:17:.45,14:77:.45]
    grid = np.c_[x.ravel(),y.ravel(),np.zeros(x.size)]
    def views(m,f):
        return [surface(m.pose(w)@basis,f,grid,3) for w in poses]
    rows = {k:views(parts[k],f) for k,f in faces.items()}
    under = [h for h,_ in views(body,skin)]
    outer = np.fmax.reduce([[h for h,_ in group] for group in rows.values()])
    out,log = parts.copy(),{}
    for k,f in faces.items():
        m = parts[k]
        exposed = [np.where(h==top,b,np.nan) for (h,_),top,b in zip(rows[k],outer,under)]
        def score(group):
            return [int(np.sum((a-h>.01)&(a-h<3))) for a,(h,_) in zip(exposed,group)]
        before = score(rows[k])
        if max(before)<40:
            continue
        A = average(m.vertices,edges(m.faces[m.active]))
        # The first slider solve compromises between half and full gain.
        # Re-sample remaining contacts once, keeping one total edge budget.
        goals = np.zeros((len(poses),len(m.vertices)))
        current = rows[k]
        for _ in range(2):
            for i,(row,a) in enumerate(zip(current,exposed)):
                if np.any((a-row[0]>.01)&(a-row[0]<3)):
                    goals[i] += lift(m.vertices,f,row,a,3,A,limit=3.)
            goals = np.minimum(goals,3.5)
            trial,stats = guard(m,candidate(m,poses,drivers,goals,basis[:,2]),tests)
            current = views(trial,f)
            after = score(current)
            if not any(after):
                break
        accept = sum(after)<.6*sum(before) and all(a<=b+4 for a,b in zip(after,before))
        log[k] = dict(before=before,after=after,accepted=accept,guard=stats)
        if accept:
            out[k] = trial
    return out,log


def belt_faces(m):
    """Short cross-back band at the upper waist, in neutral 3BA space."""
    f = m.faces[m.active]
    x,y,z = m.vertices[f].mean(1).T
    band = f[(abs(x)<8)&(y<-4)&(z>71)&(z<89)]
    if len(band)<8:
        return
    x,_,z = m.vertices[np.unique(band)].T
    if x.min()<-5 and x.max()>5 and .5<np.ptp(z)<5 and z.mean()>79:
        return band


def belt_support(m):
    f = m.faces[m.active]
    x,y,z = m.vertices[f].mean(1).T
    return f[(abs(x)<11)&(y<-2)&(z>68)&(z<92)]


def restore_inner_bands(transfer,parts,poses,transparent):
    """Keep transfer motion for waistbands pushed through an enclosing layer."""
    faces = {k:m.faces[m.active] for k,m in parts.items() if m.active.any()}
    bounds = {}
    for k,f in faces.items():
        v = parts[k].vertices[np.unique(f)]
        bounds[k] = v.min(0),v.max(0)
    result,log = parts.copy(),{}
    for k,(low,high) in bounds.items():
        # A short band wrapping both hips, with a longer layer below it.
        if not (low[0]<-5 and high[0]>5 and 65<low[2] and high[2]<89
                and high[2]-low[2]<14 and k not in transparent):
            continue
        band = parts[k]
        tri = band.vertices[faces[k]]
        area = np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
        # Fix outward views around the neutral 3BA waist at (0, -2).
        centers = tri.mean(1)
        x,y,_ = centers.T
        y = y+2
        direction = np.where(abs(x)>abs(y),np.sign(x),2*np.sign(y))
        sides = {a:np.flatnonzero(direction==a) for a in (-1,1,-2,2)}
        if not area.sum() or any(area[ids].sum()<.05*area.sum() for ids in sides.values()):
            continue

        def coverage(points,outer,neutral=False):
            # Weight by rest area so dense trim cannot dominate. Misses count
            # as exposed. A small depth margin excludes coincident surfaces.
            covered = np.zeros(len(points),bool)
            for axis,ids in sides.items():
                _,idx,depth = hits(outer,points[ids],axis)
                covered[ids[idx]] = depth<-.05
                if neutral and np.average(covered[ids],weights=area[ids])<.90:
                    return 0.
            return float(np.average(covered,weights=area))

        for key,(bottom,top) in bounds.items():
            if key in transparent or bottom[2]>low[2]-4 or top[2]<high[2]:
                continue
            shell = parts[key]
            rest = coverage(centers,shell.vertices[faces[key]],neutral=True)
            if rest<.95:
                continue
            # Compare only the inner piece against the same final outer mesh.
            before,after = [],[]
            for w in poses:
                outer = shell.pose(w)[faces[key]]
                before.append(coverage(band.pose(w)[faces[k]].mean(1),outer))
                after.append(coverage(transfer[k].pose(w)[faces[k]].mean(1),outer))
            if (after and min(after)>=.75 and all(a>=b for a,b in zip(after,before))
                    and np.mean(after)-np.mean(before)>=.10):
                result[k] = transfer[k]
                log[k] = dict(outer=key,rest=rest,before=before,after=after)
                break
    return result,log


def fit_belts(body,parts,poses,drivers,tests,guard,intermediate):
    """Seat a thick waistband on the next layer. A buried inner edge can
    drive a vertex clearance pass too far out. Measure the exposed face."""
    bands = {k:f for k,m in parts.items() if (f:=belt_faces(m)) is not None}
    if len(bands)!=1 or len(parts)<2:
        return parts,{}
    k,f = next(iter(bands.items()))
    m = parts[k]
    skin = belt_support(body)
    ids = np.unique(f)
    buried = surface(body.vertices,skin,m.vertices[ids],-2)[0]
    if not np.any(buried>.8):
        return parts,{}
    under = [(a,belt_support(a)) for a in parts.values() if a is not m]
    under = [(a,t) for a,t in under if len(t)]
    if not under:
        return parts,{}
    c,s = np.cos(.95),np.sin(.95)
    basis = np.array([[1.,0,0],[0,s,-c],[0,c,s]])
    u,v = np.mgrid[-18:18:.35,12:65:.35]
    grid = np.c_[u.ravel(),v.ravel(),np.zeros(u.size)]

    def height(piece,faces,w):
        return surface(piece.pose(w)@basis,faces,grid,3)[0]

    def frame(w):
        top = height(m,f,w)
        base = height(body,skin,w)
        lining = np.fmax.reduce([height(a,t,w) for a,t in under])
        valid = np.isfinite(top)&np.isfinite(base)
        if valid.sum()<24 or np.sum(valid&np.isfinite(lining))<8:
            return
        return valid,top,np.fmax(base,lining)

    rows = [frame(w) for w in poses]
    shifts = np.zeros(len(poses))
    for i,row in enumerate(rows):
        if row is not None:
            valid,top,support = row
            # Reserve clearance at the tightest part of the span. Allow a
            # small outward correction where low weights already clip.
            shifts[i] = np.clip(np.quantile((top-support)[valid],.002)-.3,-.4,.55)
    if shifts.max()<.25:
        return parts,{}
    x,y,z = m.vertices.T
    fade = np.clip((-y-1.5)/2.5,0,1)*np.clip((10-abs(x))/3,0,1)
    fade *= np.clip((z-76)/4,0,1)*np.clip((89-z)/4,0,1)
    # Include one ring for the taper, leaving detached trim alone.
    active = m.faces[m.active]
    ring = active[np.isin(active,ids).any(axis=1)]
    fade[~np.isin(np.arange(len(x)),ring)] = 0
    tilt = 1+.28*np.clip((z-z[ids].min())/np.ptp(z[ids]),0,1)
    goals = shifts[:,None]*(fade*tilt)
    trial,stats = guard(m,candidate(m,poses,drivers,goals,-basis[:,2]),tests)
    before,after,gaps = [],[],[]
    for w,row in zip(poses+intermediate,rows+[frame(w) for w in intermediate]):
        if row is None:
            continue
        valid,top,support = row
        old = (top-support)[valid]
        new = (height(trial,f,w)-support)[valid]
        if not np.isfinite(new).all():
            return parts,{}
        before.append(int(np.sum(old<0)))
        after.append(int(np.sum(new<0)))
        gaps.append([float(np.median(old)),float(np.median(new))])
    peak = np.max(gaps,axis=0).tolist()
    accept = peak[1]<peak[0]-.1 and all(a<=b for a,b in zip(after,before))
    log = dict(before=before,after=after,peak_median=peak,accepted=accept,guard=stats)
    return ({**parts,k:trial} if accept else parts),{k:log}
