"""Preserve clear layer order in the neutral 3BA neckline and hip regions."""
from dataclasses import replace
from itertools import combinations

import numpy as np

from exterior import hits, solve
from geometry import edges
from imperial import dense, encode, seams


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


def lift(p,faces,outer,under,axis,A):
    """Accumulate the largest local rise needed on each supporting triangle."""
    height,idx = outer
    gap = under-height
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


def candidate(m,poses,drivers,goals,axis):
    ids = np.max(goals,axis=0)>.001
    keys = sorted(drivers & m.morphs.keys())
    fields = np.array([dense(m,k) for k in keys])
    if not keys or not ids.any():
        return m
    scale = np.minimum(1.,np.linalg.norm(fields[:,ids],axis=2).max(axis=1)/.5)
    targets = np.zeros((len(poses),int(ids.sum()),3))
    targets[:,:,abs(axis)-1] = np.sign(axis)*goals[:,ids]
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
                n = candidate(m,poses,drivers,goals,axis)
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
