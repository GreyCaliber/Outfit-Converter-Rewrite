"""Advisory comparisons of serialized garments with their uncorrected transfer."""
import json

import numpy as np

from geometry import edges, lengths
from imperial import seams


def dot(a,b):
    return np.einsum('ij,ij->i',a,b)


def frame(v,faces):
    a,b,c = v[faces].transpose(1,0,2)
    x,y = b-a,c-a
    normal = np.cross(x,y)
    area2 = np.linalg.norm(normal,axis=1)
    return dot(x,x),dot(y,y),dot(x,y),area2,normal/np.maximum(area2[:,None],1e-12)


def neighbors(faces):
    """Only manifold edges with exactly two incident triangles."""
    pairs = np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]])
    _,idx,count = np.unique(np.sort(pairs,axis=1),axis=0,return_inverse=True,return_counts=True)
    order = np.argsort(idx.ravel())
    end = np.cumsum(count)[count==2]
    return order[end-2]%len(faces),order[end-1]%len(faces)


def distortion(rest,posed,adjacent):
    xx,yy,xy,area,n = rest
    uu,vv,uv,size,m = posed
    valid = area>.04
    # For the squared stretch matrix C, the principal stretch ratio r >= 1
    # satisfies r + 1/r = trace(C)/sqrt(det(C)). At r=4 this is 4.25.
    # Cross-multiply to avoid inverting narrow triangles. Include collapse.
    stretch = valid & ((yy*uu+xx*vv-2*xy*uv>4.25*area*size) | (size<1e-12))
    a,b = adjacent
    crease = valid[a]&valid[b]&(dot(n[a],n[b])>.35)&(dot(m[a],m[b])<-.173648)
    fold = np.zeros(len(area),bool)
    fold[a[crease]] = fold[b[crease]] = True
    return fold,stretch


def compare_piece(base,saved,tests):
    """Use original face/vertex IDs. Keep per-pose counts and one witness."""
    ids = np.flatnonzero(base.active)
    if not len(ids):
        return {}
    faces = base.faces[ids]
    pairs = edges(faces)
    rest = lengths(base.vertices,pairs)
    used = np.unique(faces)
    splits = np.array([(used[g[0]],used[j]) for g in seams(base.vertices[used])
                       for j in g[1:]],int).reshape(-1,2)
    neutral = frame(base.vertices,faces)
    adjacent = neighbors(faces)
    rows = {}
    for label,w in tests:
        a,b = base.pose(w),saved.pose(w)
        pre,post = [np.maximum(0,lengths(v,pairs)-2*rest) for v in (a,b)]
        # Same local and global excess allowances as shared_fit.guard,
        # now relative to transfer across the entire sequence of edits.
        over = post-np.minimum(pre+3.,pre.max()*1.12+.5)
        gap = lengths(b,splits)-lengths(a,splits)
        row = {}
        for key,values,links in [('edge',over,pairs),('seam',gap,splits)]:
            if values.max(initial=0)>.0001:
                j = values.argmax()
                row[key] = dict(count=int((values>.0001).sum()),vertices=links[j].tolist(),
                                increase=float(values[j]))
        orig,final = [distortion(neutral,frame(v,faces),adjacent) for v in (a,b)]
        for key,old,new in zip(('fold','stretch'),orig,final):
            added = ids[new & ~old]
            if len(added):
                row[key] = dict(count=len(added),face=int(added[0]),
                                before=int(old.sum()),after=int(new.sum()))
        if row:
            rows[label] = row
    return rows


def report(baseline,output,tests,views,path):
    """Save witnesses outside build.json and keep only peaks in batch summaries."""
    details,peaks = {},{'normal':{},'stress':{}}
    saved = {m.name:m for m in output}
    for m in baseline:
        rows = compare_piece(m,saved[m.name],tests)
        if not rows:
            continue
        details[m.name] = rows
        for label,row in rows.items():
            stress = label.startswith('growth/') and float(label.rsplit('/',1)[1])>1
            group = peaks['stress' if stress else 'normal']
            for key,event in row.items():
                value = event.get('increase',event['count'])
                if value>group.get(key,{}).get('value',0):
                    group[key] = dict(piece=m.name,pose=label,value=value)
            # Visibility describes the whole piece, not the flagged triangle.
            row['views'] = {angle:{v:data[v][m.name] for v in ('transfer','fit')}
                            for angle,data in views[label].items()}
    path.write_text(json.dumps(details,allow_nan=False))
    return peaks
