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
