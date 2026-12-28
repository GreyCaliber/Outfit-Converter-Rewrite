"""Fit narrow front connectors from the movement of both attachment points."""
from dataclasses import replace
import json
import subprocess

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from assets import ROOT
from cassandra import pack
from geometry import edges, lengths
from imperial import dense, encode, seams


def anchors(body,sides):
    """Use paired reference morphs as landmarks, independent of body indexing."""
    tips = []
    for key in sides:
        dy = dense(body,key)[:,1]
        if dy.max(initial=0)<=0:
            return
        tips.append(body.vertices[dy>=.98*dy.max()].mean(0))
    left,right = sorted(tips,key=lambda p:p[0])
    if left[0]<0<right[0]:
        return (right[0]-left[0])/2,*(.5*(left+right))[1:]


def islands(v,faces,active):
    pairs = np.vstack((edges(faces),active[cKDTree(v[active]).query_pairs(.002,output_type='ndarray')]))
    graph = coo_matrix((np.ones(len(pairs)),pairs.T),shape=(len(v),len(v)))
    return connected_components(graph,directed=False)[1]


def detect(m,frame):
    """Find a narrow central band with support on both sides of the chest.

    All search widths are relative to the rest half-span. Use only unzapped
    triangles and weld UV splits for connectivity, never for export.
    """
    if frame is None:
        return
    r,depth,h = frame
    v = m.vertices
    x,y,z = v.T
    faces = m.faces[m.active]
    used = np.zeros(len(x),bool)
    used[faces] = True
    front = used & (y>.77*depth) & (abs(z-h)<r)
    center = front & (abs(x)<.18*r)
    if not center.any():
        return
    mid = .5*(z[center].min()+z[center].max())
    if abs(mid-h)>.48*r or np.ptp(z[center])>.53*r or y[center].min()<.89*depth:
        return
    active = np.flatnonzero(used)
    label = islands(v,faces,active)
    island = np.isin(label,np.unique(label[center]))
    if min(-x[island].min(),x[island].max())<.5*r:
        return
    span = min(r,abs(x[island]).max())
    end = []
    for sign in (-1,1):
        eligible = front & (sign*x>=.94*span) & (sign*x<1.45*r)
        d = np.linalg.norm(v-[span*sign,depth,mid],axis=1)
        if not eligible.any() or d[eligible].min()>.5*r:
            return
        end.append(np.flatnonzero(eligible & (d<=d[eligible].min()+.06*r)))
    # Keep split rings, ties and trim on the same deformation as the band.
    ids = np.flatnonzero(island & front & (abs(x)<=span))
    u = np.clip((1-abs(x[ids])/span)/.58,0,1)
    if abs(x[island]).max()<=r:
        u[:] = 1
    fade = (u*u*(3-2*u))[:,None]
    return ids,end,fade


def bridge(m,region,drivers,sides):
    """Interpolate slider displacements across the band, preserving rest detail."""
    ids,(a,b),fade = region
    x = m.vertices[:,0]
    l,h = x[a].mean(),x[b].mean()
    t = ((x[ids]-l)/(h-l))[:,None]
    out = replace(m,morphs=m.morphs.copy())
    out.active = m.active.copy()
    mask = np.zeros(len(x),bool)
    mask[ids] = True
    groups = [g for g in seams(m.vertices) if mask[g].any()]
    z = m.vertices[:,2]
    cross = np.r_[a,b]
    dz = z[cross]-z[cross].mean()
    # A coarse band with one center column must clear both curved sides
    # using only two long straight segments.
    pairs = edges(m.faces[m.active])
    gap = np.max(lengths(m.vertices,pairs[mask[pairs].any(1)]))
    arc = .025+.085*np.clip(gap/(h-l)*3-.6,0,1)
    for k in sorted(m.morphs.keys() & drivers):
        f = dense(m,k)
        if not np.any(f[cross]):
            continue
        left,right = f[a].mean(0),f[b].mean(0)
        target = (1-t)*left+t*right
        # A one-sided expansion can overtake the midpoint. Bow the span
        # forward, with zero lift at either anchor.
        target[:,1] *= 1+(arc+(.46 if k in sides else 0))*4*t[:,0]*(1-t[:,0])
        # Fit vertical stretch from the end sections with a ridge penalty
        # so a nearly flat row can't amplify small errors in height.
        target[:,2] += (z[ids]-z[cross].mean())*(dz@f[cross,2])/(dz@dz+1.)
        f[ids] += fade*(target-f[ids])
        for g in groups:
            f[g] = f[g].mean(0)
        out.morphs[k] = encode(f)
    return out


def unsafe(m,n,tests):
    pairs = edges(m.faces[m.active])
    rest = lengths(m.vertices,pairs)
    splits = np.array([(g[0],j) for g in seams(m.vertices) for j in g[1:]],int).reshape(-1,2)
    for label,w in tests:
        p,q = m.pose(w),n.pose(w)
        if not np.isfinite(q).all() or np.any(lengths(q,splits)>lengths(p,splits)+.0001):
            return 'seam or nonfinite at '+label
        before,after = lengths(p,pairs),lengths(q,pairs)
        # Redistributing length between long segments is intentional. Limit
        # each edge relative to its rest size as well as the worst extension.
        if (np.any(after>before+2.5*rest+2.) or
                (after-2*rest).max()>(before-2*rest).max()+.5):
            return 'edge growth at '+label


def visibility(body,m,n,region,tests):
    """Fraction of projected connector pixels in front of the skin at any depth."""
    ids,_,fade = region
    faces = m.faces[m.active]
    sample = faces[np.isin(faces,ids[fade[:,0]>.7]).any(1)]
    pieces = [dict(name='band',faces=pack(sample,'<u2'),double=True)]
    frames = {label:dict(body=pack(body.pose(w)),
                         garments={k:dict(band=pack(part.pose(w)))
                                   for k,part in [('before',m),('after',n)]})
              for label,w in tests}
    job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
               size=640,span=116,views={'front':[0,0]})
    result = json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                               input=json.dumps(job).encode()))
    scores = {}
    for label,row in result.items():
        samples = [row['front'][key]['band'] for key in ('before','after')]
        if min(s['area'] for s in samples)<24:
            return {}
        scores[label] = [round(100*s['visible']/s['area'],2) for s in samples]
    return scores


def repair(body,m,frame,drivers,sides,tests):
    region = detect(m,frame)
    if region is None:
        return m,None
    n = bridge(m,region,drivers,sides)
    reason = unsafe(m,n,tests)
    if reason:
        return m,dict(skipped=reason)
    primary = [(label,w) for label,w in tests if label.startswith('preset/') and label.endswith('/1/1')]
    scores = visibility(body,m,n,region,primary)
    change = [b-a for a,b in scores.values()]
    info = dict(front_percent=scores)
    if not change or min(change)<-2 or max(change)<5 or np.mean(change)<=0:
        return m,dict(info,skipped='insufficient visibility improvement')
    return n,info
