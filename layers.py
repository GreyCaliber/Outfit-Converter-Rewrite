"""Preserve clear layer order in the neutral 3BA neckline and hip regions."""
from dataclasses import replace
from itertools import combinations

import numpy as np
from scipy.spatial import cKDTree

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


def rear_faces(m):
    faces = m.faces[m.active]
    _,y,z = m.vertices[faces].mean(1).T
    return faces[(y< -4)&(z>44)&(z<82)]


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
