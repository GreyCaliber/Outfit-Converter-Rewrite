"""Extra clearance for standalone, broad cloth panels at large expansion."""
from dataclasses import replace
import json
import subprocess

import numpy as np
from scipy.spatial import cKDTree

from assets import ROOT
from cassandra import pack
from exterior import solve
from geometry import edge_budget, edges, lengths
from imperial import correction, dense, encode, seams, skin_surface
from stage3 import PREY, SIDES


def fit_calves(body,m,poses,drivers,tests,views,double,average,guard):
    """Clear close-fitting leg panels without moving the toe or sole."""
    z = m.vertices[:,2]
    roll = np.clip((z-11)/6,0,1)*np.clip((55-z)/10,0,1)
    if z.min()>26 or not 32<=z.max()<=71:
        return m,None
    return fit_surface(body,m,poses,drivers,tests,views,double,average,guard,roll)


def accessory_fit(body,original,m,poses,drivers,tests,views,double,average,guard):
    """Finish the thigh on split boots or the chain on a compact collar."""
    x,y,z = m.vertices.T
    thigh = False
    if z.min()>86 and z.max()>110 and abs(x).max()<9:
        roll = np.clip((z-93)/9,0,1)
        margin = .18
    elif (z.min()>8 and 58<z.max()<70 and abs(x).max()<19 and
          np.min(x)<-6 and np.max(x)>6):
        roll = np.clip((z-38)/9,0,1)
        thigh = z.min()>26 and z.min()<40
        margin = .6 if thigh else .54
    else:
        return m,None
    return fit_surface(body,m,poses,drivers,tests,views,double,average,guard,roll,
                       reach=5.,limit=3.,margin=margin,rounds=6,original=original,centers=thigh)


def fit_surface(body,m,poses,drivers,tests,views,double,average,guard,roll,*,
                reach=4.,limit=2.,margin=.55,rounds=5,original=None,centers=False):
    keys = sorted(m.morphs.keys() & drivers)
    if not keys or not m.active.all() or not (roll>.5).any() or not body.active.any():
        return m,None
    A = average(m.vertices,edges(m.faces))
    fields = np.array([dense(m,k) for k in keys])
    scale = np.minimum(1.,np.linalg.norm(fields[:,roll>.5],axis=2).max(axis=1)/.35)
    if centers:
        count = np.maximum(1,np.bincount(m.faces.ravel(),minlength=len(roll)))[:,None]
    goals = []
    for w in poses:
        p = m.pose(w)
        surf = skin_surface(body,w)
        mask = roll*np.clip((reach-surf[0].query(p)[0])/2,0,1)
        q = p.copy()
        for _ in range(rounds):
            push = correction(surf,q,margin)
            if centers:
                # A flat plate can cross the thigh between correctly seated corners.
                mid = correction(surf,q[m.faces].mean(1),margin)
                carry = np.zeros_like(q)
                for col in m.faces.T:
                    np.add.at(carry,col,mid)
                push = .62*push+.65*carry/count
            q += mask[:,None]*(A@push)
        delta = q-p
        goals.append(delta*np.minimum(1.,limit/np.maximum(1.e-9,np.linalg.norm(delta,axis=1,keepdims=True))))
    changes = solve(poses,keys,np.array(goals),scale)
    for g in seams(m.vertices):
        changes[:,g] = changes[:,g].mean(1,keepdims=True)
    trial = replace(m,morphs=m.morphs.copy())
    for k,field,delta in zip(keys,fields,changes):
        if np.any(delta):
            trial.morphs[k] = encode(field+delta)
    n,stats = guard(m,trial,tests)
    if original is not None and n is not m:
        n = limit_edges(original,m,n,tests,A,seams(m.vertices))
    if n is m:
        return m,None
    result = improvement(body,m,n,tests,views,double,accessory=original is not None)
    if result:
        return n,dict(near=result,guard=stats)
    return m,None


def panel_keys(m):
    """Separate a long hip wrap or a full upper panel from belts and cups."""
    if not m.active.all():
        return ()
    x,y,z = m.vertices.T
    if z.min()<40 and 74<z.max()<90 and x.min()<-10 and x.max()>10 and y.min()<-8:
        return (PREY,)
    if 76<z.min()<89 and z.max()>98 and y.min()<-4 and y.max()>5:
        return tuple(SIDES)
    return ()


def rear_motion(m,poses,drivers,A):
    """Smooth displacement across broad rear folds, retaining outward travel."""
    _,y,z = m.vertices.T
    mask = np.clip((-y-4)/5,0,1)*np.clip((z-40)/12,0,1)*np.clip((81-z)/10,0,1)
    keys = sorted(m.morphs.keys() & drivers)
    if not keys or not np.any(mask>.5):
        return {}
    goals = []
    for w in poses:
        field = m.pose(w)-m.vertices
        smooth = field
        for _ in range(5):
            smooth = A@smooth
        delta = smooth-field
        # Averaging alone pulls the cloth back inside the convex seat.
        direction = field/np.maximum(1.,np.linalg.norm(field,axis=1,keepdims=True))
        inward = .6*np.linalg.norm(delta,axis=1,keepdims=True)-(direction*delta).sum(1,keepdims=True)
        delta += direction*np.maximum(0,inward)
        delta[:,1] = np.minimum(delta[:,1],-.35*np.linalg.norm(delta[:,[0,2]],axis=1))
        goals.append(mask[:,None]*delta)
    scale = [min(1.,np.linalg.norm(dense(m,k)[mask>.5],axis=1).max()/.45) for k in keys]
    return dict(zip(keys,solve(poses,keys,np.array(goals),np.array(scale))))


def clearance(body,m,key,base,A):
    """Probe active skin moving with this slider, including triangle interiors."""
    skin = np.unique(body.faces[body.active])
    skin = skin[np.linalg.norm(dense(body,key)[skin],axis=1)>6]
    motion = np.linalg.norm(dense(m,key),axis=1)
    f = m.faces[m.active]
    f = f[(motion[f]>5).all(1)]
    if len(skin)<6 or len(f)<60:
        return
    count = np.maximum(1,np.bincount(f.ravel(),minlength=len(motion)))[:,None]
    delta = np.zeros_like(m.vertices)
    # Use a tighter neighborhood where opposing surfaces can meet.
    reach,limit = (9.,5.) if key==PREY else (6.,3.)
    for t in (1.,1.5):
        w = {**base,key:t}
        p = m.pose(w)
        tree,normals = skin_surface(body,w)
        surface = cKDTree(tree.data[skin]),normals[skin]
        mask = np.clip((motion-6)/10,0,1)*np.clip((reach-surface[0].query(p)[0])/2,0,1)
        for _ in range(8):
            current = p+delta*t
            push = correction(surface,current,.72)
            center = correction(surface,current[f].mean(1),.9)
            spread = np.zeros_like(p)
            for col in f.T:
                np.add.at(spread,col,center)
            delta += mask[:,None]*(A@(.4*push+.9*spread/count))*(.8/t)
    return A@(delta*np.minimum(1.,limit/np.maximum(1.e-9,np.linalg.norm(delta,axis=1,keepdims=True))))


def limit_edges(original,m,n,tests,A,groups,*,pairs=None,rest=None,
                rounds=6,smooth_steps=2,diagnostics=None):
    """Retain the shared transfer edge budget across passes without mutating ``n``.

    Tapers locally around constrained edges and handles already-over-budget
    edges by capping them at ``before`` so safe corrective movement is not
    rejected merely because earlier distortion cannot vanish in one pass.
    """
    if pairs is None:
        pairs = edges(m.faces[m.active])
    if rest is None:
        rest = lengths(m.vertices,pairs)
    changed = [k for k,v in n.morphs.items() if v is not m.morphs.get(k)]
    if not changed:
        if diagnostics is not None:
            diagnostics.update(converged=True,taper_applied=False,affected_vertices=0,
                               minimum_scale=1.0,rounds_used=0,smooth_steps=smooth_steps)
        return n
    out = replace(n,morphs=n.morphs.copy())
    out.active = n.active.copy()
    base_fields = {k:(dense(m,k) if k in m.morphs else np.zeros_like(m.vertices)) for k in changed}
    pose_limits = []
    for label,w in tests:
        before = lengths(m.pose(w),pairs)
        base_len = lengths(original.pose(w),pairs) if original is not m else None
        _,_,cap = edge_budget(rest,before,base_len)
        pose_limits.append((label,w,before,np.maximum(before,cap)))
    worst = None
    taper_applied = False
    affected = np.zeros(len(m.vertices),dtype=bool)
    min_scale = 1.0
    rounds_used = 0
    for _ in range(rounds):
        mask = np.ones(len(m.vertices))
        for label,w,before,limit in pose_limits:
            after = lengths(out.pose(w),pairs)
            bad = after>limit+.00005
            if bad.any():
                bad_idx = np.flatnonzero(bad)
                overflow = after[bad]-limit[bad]
                local_top = int(np.argmax(overflow))
                if worst is None or overflow[local_top]>worst[0]:
                    worst = (float(overflow[local_top]),label,pairs[bad_idx[local_top]].tolist())
                denom = after[bad]-before[bad]
                growing = denom>0
                if growing.any():
                    use = bad_idx[growing]
                    fraction = np.clip((limit[use]-before[use])/denom[growing],0.,1.)
                    for col in pairs[use].T:
                        np.minimum.at(mask,col,fraction*.98)
        if mask.min()==1:
            if diagnostics is not None:
                diagnostics.update(converged=True,taper_applied=taper_applied,
                                   affected_vertices=int(affected.sum()),
                                   minimum_scale=round(min_scale,4),
                                   rounds_used=rounds_used,smooth_steps=smooth_steps)
            return out
        for _ in range(smooth_steps):
            mask = np.minimum(mask,A@mask)
        for g in groups:
            mask[g] = mask[g].min()
        taper_applied = True
        affected |= mask<(1.-1e-6)
        min_scale = min(min_scale,float(mask.min()))
        rounds_used += 1
        if mask.max()<1e-4:
            break
        for k in changed:
            field = base_fields[k]
            out.morphs[k] = encode(field+mask[:,None]*(dense(out,k)-field))
    if diagnostics is not None:
        diagnostics.update(converged=False,taper_applied=taper_applied,
                           affected_vertices=int(affected.sum()),
                           minimum_scale=round(min_scale,4),
                           rounds_used=rounds_used,smooth_steps=smooth_steps)
        if worst is not None:
            diagnostics.update(limiting_pose=worst[1],limiting_edge=worst[2],overflow=round(worst[0],4))
    return m


def improvement(body,m,n,tests,views,double,*,accessory=False):
    """Require fewer shallow breakthroughs without a visible loss in any view."""
    pieces = [dict(name='panel',faces=pack(m.faces[m.active],'<u2'),double=double)]
    before,after = 0,0
    for start in range(0,len(tests),8):
        frames = {label:dict(body=pack(body.pose(w)),
                             garments={k:dict(panel=pack(o.pose(w)))
                                       for k,o in [('old',m),('new',n)]})
                  for label,w in tests[start:start+8]}
        job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
                   size=384,span=192,views={**views,'opposite':[-85,0]})
        scores = json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                                    input=json.dumps(job).encode()))
        for angles in scores.values():
            for row in angles.values():
                a,b = row['old']['panel'],row['new']['panel']
                tolerance = max(12,.008*a['area']) if accessory else max(5,.002*a['area'])
                if b['near']>a['near']+tolerance or b['visible']<a['visible']-tolerance:
                    return
                before += a['near']
                after += b['near']
    if before>100 and after<(.5 if accessory else .8)*before:
        return dict(before=before,after=after)


def fit_panel(body,original,m,parts,base,poses,drivers,tests,views,double,average,guard):
    keys = panel_keys(m)
    if not keys or not set(keys)<=m.morphs.keys():
        return m,None
    # Do not separate layered panels that need to move together.
    for other in parts.values():
        if other is m:
            continue
        ids = np.unique(other.faces[other.active])
        if any(np.count_nonzero(np.linalg.norm(dense(other,k)[ids],axis=1)>6)>30 for k in keys):
            return m,None
    A = average(m.vertices,edges(m.faces[m.active]))
    groups = seams(m.vertices)
    changes = {k:clearance(body,m,k,base,A) for k in keys}
    if any(v is None for v in changes.values()):
        return m,None
    if PREY in keys:
        changes.update(rear_motion(m,poses,drivers,A))
    else:
        tests = tests+[(f'both/{t}',{**base,**dict.fromkeys(keys,t)}) for t in (.4,1.,1.4,1.5)]
    trial = replace(m,morphs=m.morphs.copy())
    trial.active = m.active.copy()
    for k,delta in changes.items():
        if np.any(delta):
            for g in groups:
                delta[g] = delta[g].mean(0)
            trial.morphs[k] = encode(dense(m,k)+delta)
    n,stats = guard(m,trial,tests)
    if n is m:
        return m,None
    n = limit_edges(original,m,n,tests,A,groups)
    if n is m:
        return m,None
    check = tests if PREY in keys else [(l,w) for l,w in tests if any(w.get(k) for k in keys)]
    result = improvement(body,m,n,check,views,double)
    if result:
        return n,dict(near=result,guard=stats)
    return m,None
