"""Local checks for folded straps and isolated tips below a body overhang."""
from dataclasses import replace

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from bridge import visibility, unsafe, islands
from geometry import edges
from imperial import dense, encode, seams
from layers import candidate, surface


def upper_bands(m,frame):
    if frame is None:
        return
    r,depth,h = frame
    x,y,z = m.vertices.T
    f = m.faces[m.active]
    active = np.unique(f)
    target = (abs(x)<.14*r)&(y>.4*depth)&(z>h+.55*r)&(z<h+2*r)
    if not target[active].any():
        return
    labels = islands(m.vertices,f,active)
    for label in np.unique(labels[active[target[active]]]):
        ids = np.flatnonzero(labels==label)
        lo,hi = x[ids].min(),x[ids].max()
        span = hi-lo
        if min(-lo,hi)<.45*r or span>3*r or max(np.ptp(y[ids]),np.ptp(z[ids]))>.15*span:
            continue
        t = (x[ids]-lo)/span
        ends = [ids[t<.06],ids[t>.94]]
        if np.any((t>.39)&(t<.61)):
            yield ids,ends,t


def sag(p,region):
    ids,(a,b),t = region
    l,r = p[a].mean(0),p[b].mean(0)
    mid = (t>.39)&(t<.61)
    chord = (1-t[mid])*l[1]+t[mid]*r[1]
    return float(np.median(chord-p[ids[mid],1])/max(1.,r[0]-l[0]))


def tips(m,ids,g):
    f = m.faces[m.active]
    pairs = edges(f)
    mask = np.zeros(len(m.vertices),bool)
    mask[ids] = g[ids]>.01
    if mask.sum()<2:
        return
    close = pairs[mask[pairs].all(1)]
    _,labels = connected_components(coo_matrix((np.ones(len(close)),close.T),shape=(len(g),len(g))),directed=False)
    unique,counts = np.unique(labels[mask],return_counts=True)
    for label in unique[(counts>=2)&(counts<=16)]:
        group = np.flatnonzero(labels==label)
        if not .14<g[group].max()<1:
            continue
        touch = np.isin(pairs,group)
        ring = np.unique(pairs[touch.any(1) & ~touch.all(1)])
        ring = ring[~np.isin(ring,group)]
        if len(ring)>=3 and np.all(g[ring]<=.01) and np.median(g[ring])<-.2:
            yield group


def isolated(body,parts,m,w,group,basis):
    p = m.pose(w)[group]@basis
    mid = p.mean(0)
    radius = np.linalg.norm(p[:,:2]-mid[:2],axis=1).max()+.85
    angles = np.arange(16)*np.pi/8
    circle = mid+radius*np.c_[np.sin(angles),np.cos(angles),np.zeros(16)]
    probes = np.vstack((p,circle))
    def view(a):
        return surface(a.pose(w)@basis,a.faces[a.active],probes,3)[0]
    skin = view(body)
    top = np.fmax.reduce([view(a) for a in parts.values()])
    n = len(p)
    return np.all(np.isfinite(skin)) and np.any((skin[:n]<-.1)&(top[:n]<.01)) and np.all(~(top[n:]>skin[n:]))


def straighten(body,m,frame,drivers,tests,primary):
    """Bridge a secondary horizontal strap only when it folds deep inward.
    Leave the attachment columns untouched and keep the original rest shape."""
    log = []
    if not primary:
        return m,log
    for region in upper_bands(m,frame):
        ids,(a,b),t = region
        before = [sag(m.pose(w),region) for _,w in primary]
        if max(before)<.3:
            continue
        # Carry each transverse section together so the strap retains its
        # posed width and thickness. Skip meshes without distinct sections.
        order = t.argsort()
        sections = np.split(order,np.flatnonzero(np.diff(t[order])>.035)+1)
        if len(sections)<4 or max(np.ptp(t[g]) for g in sections)>.06:
            continue
        centers = np.zeros_like(t)
        for g in sections:
            centers[g] = t[g].mean()
        t = centers
        u = np.clip(np.minimum(t,1-t)/.32,0,1)
        u[(t<.06)|(t>.94)] = 0
        fade = (u*u*(3-2*u))[:,None]
        trial = replace(m,morphs=m.morphs.copy())
        trial.active = m.active.copy()
        mask = np.zeros(len(m.vertices),bool)
        mask[ids] = True
        groups = [g for g in seams(m.vertices) if mask[g].any()]
        for key in sorted(drivers & m.morphs.keys()):
            field = dense(m,key)
            if not field[ids].any():
                continue
            left,right = field[a].mean(0),field[b].mean(0)
            target = (1-t[:,None])*left+t[:,None]*right
            arch = target[:,1]*4*t*(1-t)
            target[:,1] -= .16*arch
            target[:,2] += .09*arch
            for g in sections:
                field[ids[g]] += fade[g]*(target[g]-field[ids[g]].mean(0))
            for g in groups:
                field[g] = field[g].mean(0)
            trial.morphs[key] = encode(field)
        after = [sag(trial.pose(w),region) for _,w in primary]
        reason = unsafe(m,trial,tests)
        scores = {} if reason else visibility(body,m,trial,(ids,(a,b),fade),primary)
        ok = bool(scores) and max(map(abs,after))<.6*max(before) and all(
            y>=x-3 for x,y in scores.values())
        log.append(dict(before=before,after=after,accepted=ok,reason=reason,visibility=scores))
        if ok:
            m = trial
    return m,log



def tuck(body,parts,poses,drivers,tests,guard,average):
    """A small peak on a waist panel can emerge through the chest from below.
    Confirm the spot is visible and surrounded by skin before pulling it in."""
    c,s = np.cos(.8),np.sin(.8)
    basis = np.array([[1.,0,0],[0,s,c],[0,c,-s]])
    f = body.faces[body.active]
    _,y,z = body.vertices[f].mean(1).T
    skin = f[(y>1)&(z>87)&(z<109)]
    if not len(skin):
        return parts,{}
    out,log = parts.copy(),{}
    for k,m in parts.items():
        active = np.unique(m.faces[m.active])
        _,y,z = m.vertices[active].T
        ids = active[(y>3)&(z>65)&(z<84)]
        if len(ids)<2:
            continue
        goals = np.zeros((len(poses),len(m.vertices)))
        targets = []
        for i,w in enumerate(poses):
            p = m.pose(w)@basis
            q = body.pose(w)@basis
            if p[ids,2].max()<q[skin,2].min():
                continue
            g = np.full(len(p),np.nan)
            g[ids] = -surface(q,skin,p[ids],3)[0]
            if not np.any((g>.14)&(g<1)):
                continue
            for group in tips(m,ids,g):
                if isolated(body,parts,m,w,group,basis):
                    depth = float(g[group].max())
                    goals[i,group] = depth+.41
                    targets.append((i,group,depth))
        if not targets:
            continue
        A = average(m.vertices,edges(m.faces[m.active]))
        for _ in range(3):
            goals = np.maximum(goals,(A@goals.T).T)
        trial,stats = guard(m,candidate(m,poses,drivers,goals,-basis[:,2]),tests)
        result = []
        for i,group,depth in targets:
            w = poses[i]
            after = -surface(body.pose(w)@basis,skin,trial.pose(w)[group]@basis,3)[0]
            result.append(dict(pose=i,count=len(group),before=depth,
                               after=float(after.max()) if np.isfinite(after).all() else None))
        ok = all(r['after'] is not None and r['after']<-.02 for r in result)
        log[k] = dict(spots=result,accepted=ok,guard=stats)
        if ok:
            out[k] = trial
    return out,log
