"""Exterior clearance from body samples projected onto garment triangles."""
from dataclasses import replace

import numpy as np
from scipy.spatial import cKDTree

from imperial import dense, encode, seams


def hits(tri,points,axis):
    """Intersect parallel rays through points with triangles. Return outermost
    triangle per point and signed depth. Positive depth means skin is outside.
    """
    dim = abs(axis)-1
    uv = [i for i in range(3) if i!=dim]
    plane = tri[:,:,uv]
    center = plane.mean(axis=1)
    radius = np.linalg.norm(plane-center[:,None],axis=2).max(axis=1)
    q = points[:,uv]
    ix = cKDTree(q).query_ball_point(center,radius+1e-6)
    f = np.repeat(np.arange(len(tri)),[len(a) for a in ix])
    if not len(f):
        return f,f,np.empty(0)
    i = np.concatenate(ix).astype(int)
    a,b,c = plane[f].transpose(1,0,2)
    e,g,d = b-a,c-a,q[i]-a

    def cross(x,y):
        return x[:,0]*y[:,1]-x[:,1]*y[:,0]

    det = cross(e,g)
    valid = abs(det)>1e-8
    det[~valid] = 1.
    u,v = cross(d,g)/det,cross(e,d)/det
    valid &= (u>=0)&(v>=0)&(u+v<=1)
    i,f,u,v = i[valid],f[valid],u[valid],v[valid]
    a,b,c = tri[f,:,dim].T
    depth = np.sign(axis)*(points[i,dim]-((1-u-v)*a+u*b+v*c))
    best = np.full(len(q),np.inf)
    np.minimum.at(best,i,depth)
    keep = depth==best[i]
    # Rays hitting a shared triangle edge or vertex tie in depth. Keep one
    # winning hit per query ray so contact counts and pushes are not inflated.
    f,i,depth = f[keep],i[keep],depth[keep]
    if len(i):
        _,first = np.unique(i,return_index=True)
        return f[first],i[first],depth[first]
    return f,i,depth


def zones(v):
    """Directional tests in the common neutral 3BA coordinate frame."""
    x,y,z = v.T
    chest = (z>89)&(z<102)&(y>4.8)&(abs(x)<11)
    hip = (z>55)&(z<83)&(abs(x)<19)
    side = (z>88)&(z<100)&(abs(x)<12)&(y>-4)&(y<6.8)
    return {'chest':(2,chest),'rear':(-2,hip&(y<-6)&(-y*1.65>abs(x))),
            'left':(-1,hip&(x<-7)&(-x>abs(y)*.94)),
            'right':(1,hip&(x>7)&(x>abs(y)*.94)),
            'chest_left':(-1,side&(x<-7.8)),'chest_right':(1,side&(x>7.8))}


def regions(body,m):
    faces = m.faces[m.active]
    cloth = zones(m.vertices[faces].mean(1))
    skin = zones(body.vertices)
    active = np.zeros(len(body.vertices),bool)
    active[body.faces[body.active]] = True
    return {k:(axis,faces[mask],np.flatnonzero(skin[k][1]&active))
            for k,(axis,mask) in cloth.items() if mask.any() and (skin[k][1]&active).any()}


def targets(p,q,regions,A):
    """Spread pressure from each breakthrough to all three corners and
    nearby layers. Ignore deep hits against unrelated layers."""
    out = np.zeros_like(p)
    counts = {}
    for key,(axis,faces,ids) in regions.items():
        f,_,d = hits(p[faces],q[ids],axis)
        chest = key.startswith('chest')
        use = (d>.015)&(d<(2.4 if chest else 6.))
        if not use.any():
            continue
        # Avoid pulling narrow tucked straps out from underneath other
        # layers for a few grazing contacts.
        tri = p[faces[np.unique(f[use])]]
        e,g = (tri[:,1:]-tri[:,:1]).transpose(1,0,2)
        area = .5*np.linalg.norm(np.cross(e,g),axis=1).sum()
        if area<(8 if chest else 32) or (chest and use.sum()<2):
            continue
        counts[key] = int(use.sum())
        amount = np.zeros(len(p))
        for col in faces[f[use]].T:
            np.maximum.at(amount,col,d[use]+(.75 if chest else .86))
        for _ in range(3):
            amount = np.maximum(amount,1.09*(A@amount))
        amount = .75*amount+.25*(A@amount)
        out[:,abs(axis)-1] += np.sign(axis)*np.minimum(amount,2.7 if chest else 5.5)
    return out,counts


def drape_mask(m):
    """Identify a long narrow hanging back panel in the reference pose."""
    x,y,z = m.vertices.T
    used = np.zeros(len(z),bool)
    used[m.faces[m.active]] = True
    rear = used & (y<-7) & (z<76)
    tail = rear & (z<50)
    if not tail.any() or np.max(abs(x[tail]))>11 or not (rear & (z>67)).any():
        return
    # Reject separate accessories or a full skirt when the back panel
    # does not run continuously down the middle.
    if (x[tail].min()>0 or x[tail].max()<0 or
            np.diff(np.sort(z[rear])).max(initial=0)>6):
        return
    return rear*np.clip((-y-7)/4,0,1)*np.clip((76-z)/7,0,1)


def side_band(m):
    """Look for a thin, nearly horizontal strap wrapping the side of the chest."""
    x,y,z = m.vertices.T
    used = np.zeros(len(z),bool)
    used[m.faces[m.active]] = True
    side = used & (abs(x)>8)&(z>89)&(z<99)
    core = side & (y>.8)&(y<4.8)
    if not core.any() or np.ptp(z[core])>.9 or np.ptp(y[core])<2:
        return
    # Taper beyond the band into its attachment at the cup.
    roll = np.clip((y-1.6)/1.8,0,1)*np.clip((6.7-y)/1.5,0,1)
    return side*roll*np.clip(2-abs(z-z[core].mean()),0,1)


def side_clearance(body,q,p,mask):
    """Sample through the actual strap as a thin strip can lie entirely
    between rows of body vertices. Carry each section outward as a unit."""
    move = np.zeros(len(p))
    f = body.faces[body.active]
    x,_,z = body.vertices[f].mean(1).T
    for sign in (-1,1):
        ix = np.flatnonzero((mask>.8)&(sign*p[:,0]>0))
        skin = f[(sign*x>2)&(sign*x<12)&(z>85)]
        if not len(ix) or not len(skin):
            continue
        _,_,gap = hits(q[skin],p[ix],sign)
        depth = -gap
        buried = depth[(depth>.08)&(depth<1.8)]
        if len(buried)>=3:
            side = sign*p[:,0]>0
            move[side] = sign*mask[side]*(np.percentile(buried,95)+.35)
    return move


def drape(v,p,q,mask):
    # The free hem hangs under the seat. Carry most of the seat expansion
    # down the panel so large poses do not pull it back toward the calves.
    z = v[:,2]
    seat = q[(q[:,2]>44)&(q[:,2]<82)&(abs(q[:,0])<25)]
    if not len(seat):
        return np.zeros_like(v)
    depth = -seat[:,1].min()
    t = np.clip((58-z)/54,0,1)
    fall = 1-.12*t*t*(3-2*t)
    result = np.zeros_like(v)
    result[:,1] = np.minimum(0,-depth-1.6-p[:,1]+.6*(v[:,1]+12))
    result[:,1] += (v[:,1]-p[:,1]-result[:,1])*(1-fall)
    return mask[:,None]*result


def straighten(v,fields,mask):
    """A free panel must not inherit opposing inner-leg motion. Keep the
    width of each row and spread the vertical travel of the seat to the hem.
    Do this per slider so interpolation keeps the panel ordered.
    """
    z = v[:,2]
    top = (mask>.5)&(abs(z-65)<2)
    delta = np.zeros_like(fields)
    if top.any():
        fall = mask*np.clip((z-8)/18,0,1)*np.clip((69-z)/6,0,1)
        travel = fields[:,top,2].mean(axis=1)
        delta[:,:,0] = -fields[:,:,0]*fall
        delta[:,:,2] = (travel[:,None]*z/65-fields[:,:,2])*fall
    return delta


def solve(poses,drivers,goals,scale):
    coeff = np.array([[w.get(k,0.) for k in drivers] for w in poses])*scale
    pinv = np.linalg.solve(coeff.T@coeff+.1*np.eye(len(drivers)),coeff.T)
    fields = (pinv@goals.reshape(len(poses),-1)).reshape(len(drivers),-1,3)
    return fields*scale[:,None,None]


def propose(body,m,poses,posed,drivers,A):
    selection = regions(body,m)
    if not selection:
        return m,{}
    tail = drape_mask(m)
    band = side_band(m)
    drivers = sorted(drivers & m.morphs.keys())
    if not drivers:
        return m,{}
    counts = {}
    local,hang = [],[]
    for w,q in zip(poses,posed):
        p = m.pose(w)
        if tail is not None:
            shift = drape(m.vertices,p,q,tail)
            p += shift
            hang.append(shift)
        target,stats = targets(p,q,selection,A)
        if band is not None:
            push = side_clearance(body,q,p,band)
            if np.any(push):
                use = abs(push)>abs(target[:,0])
                target[use,0] = push[use]
                stats['side_band'] = int(use.sum())
        local.append(target)
        for key,num in stats.items():
            counts[key] = max(num,counts.get(key,0))
    if tail is None and not counts:
        return m,{}
    fields = np.array([dense(m,k) for k in drivers])
    goals = np.array(local)
    changed = np.max(abs(goals),axis=(0,2))>.01
    delta = np.zeros_like(fields)
    # Use only existing local motion. A skirt slider must not receive
    # a chest correction on a one-piece dress, or vice versa.
    upper = m.vertices[:,2]>85
    for zone in (upper,~upper):
        ids = changed & zone
        if not ids.any():
            continue
        scale = np.minimum(1.,np.linalg.norm(fields[:,ids],axis=2).max(axis=1)/.45)
        delta[:,ids] = solve(poses,drivers,goals[:,ids],scale)
    if tail is not None:
        counts['drape'] = int(np.count_nonzero(tail))
        x,y,z = body.vertices.T
        seat = (y<-8)&(z>55)&(z<79)&(abs(x)<11)
        scale = np.array([np.abs(dense(body,k)[seat,1]).max(initial=0) for k in drivers])
        delta += solve(poses,drivers,np.asarray(hang),np.minimum(scale,2.))
        delta += straighten(m.vertices,fields,tail)
    groups = seams(m.vertices)
    out = replace(m,morphs=m.morphs.copy())
    out.active = m.active.copy()
    for k,field,edit in zip(drivers,fields,delta):
        if not np.any(edit):
            continue
        for g in groups:
            edit[g] = edit[g].mean(0)
        out.morphs[k] = encode(field+edit)
    return out,counts
