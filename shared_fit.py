"""Geometry-only shared garment fit. No project names or vertex layouts."""
from dataclasses import replace
import json
import subprocess

import numpy as np
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree

from assets import ROOT, weights
from cassandra import pack
from geometry import edges, lengths
from imperial import dense, encode, seams, skin_surface, correction
from stage3 import GIANT, PREY, SIDES

GROWTH = (GIANT,PREY,*SIDES)
LOCKED = {'CBPC','NeckSeam','WristSize','AnkleSize','Giant belly up','SSBBW WGBelly',*GROWTH}
VIEWS = dict(front=(0,0),back=(180,0),side=(85,0),quarter=(-45,8),below=(32,-30))


def calibration(cfg):
    poses = []
    for c in cfg['cases'][:4]:
        for a,g in ((0,0),(1,0),(1,.5),(1,1)):
            w = weights(c,a,g)
            if w not in poses:
                poses.append(w)
    return poses


def checks(cfg):
    for i,c in enumerate(cfg['cases']):
        for a,g in ((1,1),(.5,.75),(1,0)):
            yield f'preset/{i}/{a}/{g}',weights(c,a,g)
        if c['mode']=='add_winterweight' and c['priority']=='primary':
            yield f'loss/{i}',weights(c,.5,-1)
    for key in GROWTH:
        for t in (.4,1.,1.5):
            yield f'growth/{key}/{t}',{**weights(cfg['cases'][3],1,1),key:t}


def clamp(v,limit):
    return v*np.minimum(1.,limit/np.maximum(1e-12,np.linalg.norm(v,axis=-1,keepdims=True)))


def average(v,pairs):
    """Bounded degree. Join nearby layers and mesh edges, independent of UV splits."""
    n = len(v)
    d,i = cKDTree(v).query(v,k=min(12,n))
    a,b = pairs.T
    scale = np.clip(np.median(lengths(v,pairs)),.45,1.2)
    src = np.r_[a,b,np.repeat(np.arange(n),i.shape[1])]
    dst = np.r_[b,a,i.ravel()]
    coeff = np.r_[np.tile(1/(1+(lengths(v,pairs)/scale)**2),2),np.exp(-.5*(d.ravel()/scale)**2)]
    A = coo_matrix((coeff,(src,dst)),shape=(n,n)).tocsr()
    return A.multiply(1/A.sum(axis=1).A).tocsr()


def local_goal(m,w,surface,A,faces,near):
    p = m.pose(w)
    motion = p-m.vertices
    # Broaden isolated displacement jumps without smoothing the rest mesh.
    goal = p+clamp(A@motion-motion,2.)*.68
    for _ in range(3):
        push = correction(surface,goal,.32)
        corners = goal[faces]
        centers = corners.mean(axis=1)
        need = correction(surface,centers,.32)
        # A long face may cross the skin even with both endpoints outside.
        spread = np.zeros_like(p)
        count = np.zeros(len(p))
        for col in faces.T:
            np.add.at(spread,col,need)
            np.add.at(count,col,1.)
        step = .55*push+.65*spread/np.maximum(1,count[:,None])
        goal += .8*(A@step)+.2*step
    return near*clamp(goal-p,3.)


def fit_piece(m,poses,surfaces,rest_tree,body_keys):
    faces = m.faces[m.active]
    pairs = edges(faces)
    A = average(m.vertices,pairs)
    groups = seams(m.vertices)
    distance = rest_tree.query(m.vertices)[0]
    near = np.clip((6-distance)/3,0,1)[:,None]
    used = np.zeros(len(distance),bool)
    used[faces] = True
    near[~used] = 0
    result = replace(m,morphs=m.morphs.copy())
    result.active = m.active.copy()

    def store(key,field):
        for g in groups:
            field[g] = field[g].mean(0)
        result.morphs[key] = encode(field)

    # Only use shared, active body sliders. No outfit-specific or zap drivers.
    drivers = sorted((set().union(*poses)&body_keys&m.morphs.keys())-LOCKED)
    if drivers and near.any():
        coeff = np.array([[w.get(k,0.) for k in drivers] for w in poses])
        solve = np.linalg.solve(coeff.T@coeff+.5*np.eye(len(drivers)),coeff.T)
        targets = np.array([local_goal(m,w,s,A,faces,near).ravel() for w,s in zip(poses,surfaces)])
        residual = (solve@targets).reshape(len(drivers),-1,3)
        for k,r in zip(drivers,residual):
            field = dense(m,k)
            # Do not recruit unrelated body motion to correct a remote contact.
            support = np.clip(A@np.linalg.norm(field,axis=1)/.18,0,1)[:,None]
            store(k,field+clamp(.75*r+.25*(A@r),.48)*support)

    for k in GROWTH:
        if k not in m.morphs:
            continue
        field = dense(m,k)
        diff = A@field-field
        edit = near*(.075*field+.46*diff)
        candidate = field+clamp(edit,4.)
        if lengths(candidate,pairs).max() <= 1.08*lengths(field,pairs).max():
            store(k,candidate)
    return result


def guard(m,n,tests):
    pairs = edges(m.faces[m.active])
    rest = lengths(m.vertices,pairs)
    split = np.array([(g[0],i) for g in seams(m.vertices) for i in g[1:]],int).reshape(-1,2)
    peak,local = 0.,0.
    reason = None
    for label,w in tests:
        p,q = m.pose(w),n.pose(w)
        if not np.isfinite(q).all() or lengths(q,split).max(initial=0) > lengths(p,split).max(initial=0)+.0001:
            return m,dict(fallback='seam or nonfinite at '+label)
        before,after = [np.maximum(0,lengths(v,pairs)-2*rest) for v in (p,q)]
        peak = max(peak,float(after.max()-before.max()))
        local = max(local,float(np.max(after-before)))
        if after.max()>before.max()*1.12+.5 or np.max(after-before)>3.0:
            reason = reason or 'edge growth at '+label
    return (m if reason else n),dict(fallback=reason,peak_increase=peak,local_increase=local)


def fit(cfg,baseline,visible):
    body = baseline[0]
    poses = calibration(cfg)
    surfaces = [skin_surface(body,w) for w in poses]
    rest_tree = cKDTree(body.vertices)
    tests = list(checks(cfg))
    output,log = [body],{}
    for m in baseline[1:]:
        if m.name not in visible:
            output.append(m)
            continue
        n = fit_piece(m,poses,surfaces,rest_tree,body.morphs.keys())
        selected,stats = guard(m,n,tests)
        output.append(selected)
        log[m.name] = stats
    return output,log


def review(cfg,baseline,output,item,path):
    body = baseline[0]
    parts = [m for m in baseline[1:] if m.name in item['visible']]
    if not parts:
        raise ValueError('No visible garments')
    shapes = item['shapes']
    pieces = [dict(name=m.name,faces=pack(m.faces[m.active],'<u2'),double=shapes[m.name]['double'])
              for m in parts]
    summary = {}
    raw = {}
    cases = list(checks(cfg))
    for start in range(0,len(cases),10):
        frames = {}
        for label,w in cases[start:start+10]:
            variants = {k:{m.name:pack(m.pose(w)) for m in group[1:] if m.name in item['visible']}
                        for k,group in [('transfer',baseline),('fit',output)]}
            frames[label] = dict(body=pack(body.pose(w)),garments=variants)
        job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
                   size=384,span=192,views=VIEWS)
        raw.update(json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                                     input=json.dumps(job).encode())))
    path.with_suffix('.json').write_text(json.dumps(raw))
    for label,views in raw.items():
        category = label.split('/')[0]
        for view,row in views.items():
            values = []
            for version in ('transfer','fit'):
                entries = list(row[version].values())
                area = sum(r['area'] for r in entries)
                values.extend([100*sum(r[k] for r in entries)/max(1,area) for k in ('near','visible')])
            summary.setdefault(category,[]).append(values)
    return {k:np.mean(rows,axis=0).round(3).tolist() for k,rows in summary.items()}
