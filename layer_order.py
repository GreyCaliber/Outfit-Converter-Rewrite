"""Keep garment layers in their rest order by sharing the correction of the layer underneath."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.spatial import cKDTree

from cassandra import pack
from geometry import edges
from imperial import dense, encode, seams, skin_surface
from panels import limit_edges

NEAR_LIMIT = .1
VIEWS = dict(front=(0,0),back=(180,0),side=(85,0),opposite=(-85,0),quarter=(-45,8))


def closest(p,t):
    """Barycentric coordinates of the closest point to p[n] on triangle t[n]."""
    dot = lambda a,b: np.einsum('ij,ij->i',a,b)
    ab,ac,ap = t[:,1]-t[:,0],t[:,2]-t[:,0],p-t[:,0]
    d00,d01,d11,d20,d21 = dot(ab,ab),dot(ab,ac),dot(ac,ac),dot(ap,ab),dot(ap,ac)
    area = np.maximum(1e-12,d00*d11-d01*d01)
    v,w = (d11*d20-d01*d21)/area,(d00*d21-d01*d20)/area
    bary = np.c_[1-v-w,v,w]
    outside = (bary<0).any(1)
    best = np.full(len(p),np.inf)
    for i,j in ((0,1),(1,2),(2,0)):
        edge = t[:,j]-t[:,i]
        s = np.clip(dot(p-t[:,i],edge)/np.maximum(1e-12,dot(edge,edge)),0,1)
        gap = np.linalg.norm(p-t[:,i]-s[:,None]*edge,axis=1)
        use = outside&(gap<best)
        best[use] = gap[use]
        row = np.zeros((len(p),3))
        row[:,i],row[:,j] = 1-s,s
        bary[use] = row[use]
    return bary


def link(points,normals,m,reach=4.,k=6):
    """Nearest face of m at rest. A positive gap means m lies beneath the point."""
    faces = m.faces[m.active]
    tri = m.vertices[faces]
    tree = cKDTree(np.r_[tri.mean(1),tri.reshape(-1,3)])
    owner = np.r_[np.arange(len(faces)),np.repeat(np.arange(len(faces)),3)]
    near = owner[tree.query(points,k=min(k,len(owner)))[1]]
    best = np.full(len(points),np.inf)
    face = np.zeros(len(points),int)
    bary = np.zeros((len(points),3))
    for col in near.T:
        b = closest(points,tri[col])
        d = np.linalg.norm((b[:,:,None]*tri[col]).sum(1)-points,axis=1)
        use = d<best
        best[use],face[use],bary[use] = d[use],col[use],b[use]
    offset = points-(bary[:,:,None]*tri[face]).sum(1)
    gap = np.einsum('ij,ij->i',offset,normals)
    side = np.linalg.norm(offset-gap[:,None]*normals,axis=1)
    return faces[face],bary,gap,(best<reach)&(side<np.maximum(.6,.6*abs(gap)))


def outward(body,v):
    tree,n = skin_surface(body,{})
    x = n[tree.query(v,k=4)[1]].sum(1)
    return x/np.maximum(1e-9,np.linalg.norm(x,axis=1))[:,None]


def score(body,rest,versions,tests,double):
    """Mean percent of visible cloth area that is near skin or out of rest order, per version."""
    names = list(rest)
    job = dict(span=192,views=VIEWS,bodyFaces=pack(body.faces[body.active],'<u2'),
               pieces=[dict(faces=pack(rest[n].faces[rest[n].active],'<u2'),rest=pack(rest[n].vertices),
                            double=n in double) for n in names],
               frames={label:dict(body=pack(body.pose(w)),g={k:[pack(p[n].pose(w)) for n in names]
                       for k,p in versions.items()}) for label,w in tests})
    raw = json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('layer_order.cjs'))],input=json.dumps(job).encode()))
    rows = [view for views in raw.values() for view in views.values()]
    return {k:tuple(float(np.mean([100*r[k][q]/max(1,r[k]['tot']) for r in rows])) for q in ('near','inv'))
            for k in versions}


def follow_layers(body,originals,parts,fixed,locked,tests,average,guard,double):
    """Give an outer layer the same ordinary corrections as the layer beneath it, where that helps."""
    parts = dict(parts)
    names = list(parts)
    if len(names)<2:
        return parts,{}
    rest = {n:originals[n] for n in names}
    links,depth,out = {},dict.fromkeys(names,0),{}
    for o in names:
        normals = out[o] = outward(body,rest[o].vertices)
        for i in names:
            if i==o:
                continue
            links[o,i] = link(rest[o].vertices,normals,rest[i])
            _,_,gap,ok = links[o,i]
            above,below = np.sum(ok&(gap>.03)&(gap<4)),np.sum(ok&(gap<-.03)&(gap>-4))
            depth[o] += int(above>below)-int(below>above)
    poses = [(label,w) for label,w in tests if label.startswith('loss') or
             (label.startswith('preset') and label.rsplit('/',1)[-1]=='1')]
    log = {}
    for o in sorted(names,key=depth.get):
        if o in fixed:
            continue
        m,b = parts[o],rest[o]
        used = np.zeros(len(b.vertices),bool)
        used[b.faces[b.active]] = True
        under = [i for i in names if i!=o]
        pick,gaps = np.full(len(used),-1),np.full(len(used),np.inf)
        for j,i in enumerate(under):
            _,_,gap,ok = links[o,i]
            use = ok&used&(gap>.03)&(gap<4)&(gap<gaps)
            pick[use],gaps[use] = j,gap[use]
        linked = pick>=0
        if linked.sum()<12:
            continue
        keys = sorted(k for k in b.morphs if k not in locked and any(
            parts[n].morphs.get(k) is not rest[n].morphs.get(k) for n in names))
        A,groups = average(b.vertices,edges(b.faces[b.active])),seams(b.vertices)
        blend = np.where(linked,np.clip((4-np.where(linked,gaps,4))/1.5,0,1),0)
        blend = np.minimum(1,np.maximum(blend,A@blend))
        for g in groups:
            blend[g] = blend[g].mean()
        trials = [replace(m,morphs=m.morphs.copy()) for _ in range(2)]
        for n in trials:
            n.active = m.active.copy()
        for k in keys:
            own = dense(m,k)-dense(b,k)
            shared = np.zeros_like(own)
            for j,i in enumerate(under):
                use = pick==j
                if use.any() and k in rest[i].morphs:
                    f,bary,_,_ = links[o,i]
                    delta = dense(parts[i],k)-dense(rest[i],k)
                    shared[use] = (bary[use][:,:,None]*delta[f[use]]).sum(1)
            # Continue the shared correction smoothly past the covered area.
            have = linked.astype(float)
            for _ in range(3):
                total = A@have
                fill = (A@(shared*have[:,None]))/np.maximum(1e-6,total)[:,None]
                new = (have==0)&(total>1e-3)
                shared[new],have[new] = fill[new],1
            change = blend[:,None]*(shared-own)
            # The second candidate never pulls a layer back towards the skin.
            inward = np.minimum(0,np.einsum('ij,ij->i',change,out[o]))[:,None]*out[o]
            for n,step in zip(trials,(change,change-inward)):
                edit = own+step
                for g in groups:
                    edit[g] = edit[g].mean(0)
                n.morphs[k] = encode(dense(b,k)+edit)
        versions,guards = dict(before=parts),{}
        for label,n in zip(('match','lift'),trials):
            n,guards[label] = guard(m,limit_edges(b,m,n,tests,A,groups),tests)
            if n is not m:
                versions[label] = {**parts,o:n}
        entry = dict(linked=int(linked.sum()),kept=None)
        if len(versions)>1:
            s = score(body,rest,versions,poses,double)
            entry['scores'] = {k:list(v) for k,v in s.items()}
            base = s['before']
            good = [k for k in s if k!='before' and sum(s[k])<sum(base)-.01 and
                    s[k][0]-base[0]<=max(NEAR_LIMIT,.1*(base[1]-s[k][1]))]
            if good:
                entry['kept'] = min(good,key=lambda k:sum(s[k]))
                entry['guard'] = guards[entry['kept']]
                parts = versions[entry['kept']]
        log[o] = entry
    return parts,log


def review_order(body,rest,fitted,poses,double,*,body_shown=True):
    """Score rest-order inversions for transfer vs. fit on ordinary poses."""
    if len(rest)<2 or not poses:
        return None
    names = list(rest)
    job = dict(span=192,views=VIEWS,bodyShown=body_shown,
               bodyFaces=pack(body.faces[body.active],'<u2'),
               pieces=[dict(faces=pack(rest[n].faces[rest[n].active],'<u2'),
                            rest=pack(rest[n].vertices),double=n in double) for n in names],
               frames={label:dict(body=pack(body.pose(w)),
                                  g={k:[pack(g[n].pose(w)) for n in names]
                                     for k,g in (('transfer',rest),('fit',fitted))})
                       for label,w in poses})
    raw = json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('layer_order.cjs'))],
                                             input=json.dumps(job).encode()))
    rows = []
    for pose,views in raw.items():
        for view,r in views.items():
            t = 100*r['transfer']['inv']/max(1,r['transfer']['tot'])
            f = 100*r['fit']['inv']/max(1,r['fit']['tot'])
            rows.append(dict(pose=pose,view=view,transfer=round(t,3),fit=round(f,3),delta=round(f-t,3)))
    if not rows:
        return None
    worst = max(rows,key=lambda x:(x['fit'],x['delta']))
    worst_delta = max(rows,key=lambda x:(x['delta'],x['fit']))
    return dict(
        body_shown=body_shown,
        mean=dict(transfer=round(float(np.mean([x['transfer'] for x in rows])),3),
                  fit=round(float(np.mean([x['fit'] for x in rows])),3)),
        worst=worst,
        worst_delta=worst_delta,
    )
