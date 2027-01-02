"""Local support for fabric that sinks between the bust and abdomen."""
from dataclasses import replace

import numpy as np

from geometry import edges
from imperial import dense, encode, seams
from layers import surface


def front(vertices,faces,grid):
    if not len(grid):
        return np.empty(0)
    # Cull only in screen space so occluding folds are retained.
    x,z = vertices[:,0],vertices[:,2]
    left,right = grid[:,0].min(),grid[:,0].max()
    low,high = grid[:,2].min(),grid[:,2].max()
    keep = ~((x[faces]<left).all(1)|(x[faces]>right).all(1)|
             (z[faces]<low).all(1)|(z[faces]>high).all(1))
    return surface(vertices,faces[keep],grid,2)[0]


def panel(parts):
    """Require one unzapped panel spanning the neutral upper abdomen."""
    candidates = []
    for m in parts.values():
        x,y,z = m.vertices.T
        near = (abs(x)<8)&(y>3)&(z>78)&(z<97)
        if near[m.faces[m.active]].any():
            candidates.append(m)
    if len(candidates)!=1:
        return None
    m = candidates[0]
    if (not m.active.all() or m.vertices[:,2].max()<100 or
            not {'Breasts','BreastGravity2'}<=m.morphs.keys()):
        return None
    x,z = np.mgrid[-5:5:.4,81:91:.4]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    if np.mean(front(m.vertices,m.faces,grid)>3)<.96:
        return None
    return m


def measure(body,m,w,angle,step=.45):
    """Fit only shallow breakthroughs, but score all exposed skin including gaps."""
    c,s = np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
    rotation = np.array([[1,0,0],[0,c,s],[0,-s,c]])
    x,z = np.mgrid[-8:8:step,51:115:step]
    grid = np.c_[x.ravel(),np.zeros(x.size),z.ravel()]
    skin = front(body.pose(w)@rotation,body.faces[body.active],grid)
    y = skin*c+grid[:,2]*s
    height = grid[:,2]*c-skin*s
    good = (height>66)&(height<99)&(y>4)
    grid,skin = grid[good],skin[good]
    if not len(grid):
        return m.faces[:0],skin,0,lambda n:0
    cover,index = surface(m.pose(w)@rotation,m.faces,grid,2)
    gap = skin-cover
    exposed = (gap>0)|np.isnan(cover)
    contact = (gap>0)&(gap<8)
    faces = m.faces[index[contact]]
    centers = m.vertices[faces].mean(1)
    local = (centers[:,1]>4)&(centers[:,2]>78)&(centers[:,2]<95)
    def score(n):
        h = front(n.pose(w)@rotation,n.faces,grid)
        return int(np.count_nonzero((skin>h)|np.isnan(h)))
    return faces[local],gap[contact][local],int(exposed.sum()),score


def fit_underbust(body,parts,sweep,tests,average,guard):
    """Keep the neutral neckline, hem and rear fixed while supporting the front."""
    m = panel(parts)
    if m is None or not sweep:
        return parts,{}
    # Growth checks use full Plus as their base. Project the regular edit
    # onto a pair of sliders whose net displacement there is zero.
    base = sweep[-1]
    gravity = base.get('BreastGravity2',0)
    if gravity<=0:
        return parts,{}
    ratio = base.get('Breasts',0)/gravity
    if not 0<ratio<=1.5:
        return parts,{}
    amount = np.zeros(len(m.vertices))
    views = []
    hits = 0
    for w in sweep:
        gain = w.get('Breasts',0)-ratio*w.get('BreastGravity2',0)
        faces,gap,count,score = measure(body,m,w,27)
        views.append((count,score))
        if gain<.05:
            continue
        hits += len(faces)
        np.maximum.at(amount,faces,np.minimum(1.35,(gap+.35)/gain)[:,None])
    if hits<60:
        return parts,{}
    A = average(m.vertices,edges(m.faces))
    for _ in range(3):
        amount = np.maximum(amount,A@amount)
    for _ in range(4):
        amount = .5*(amount+A@amount)
    x,y,z = m.vertices.T
    amount *= np.clip((10-abs(x))/5,0,1)*np.clip((y-2)/3,0,1)
    amount *= np.clip((z-73)/7,0,1)*np.clip((99-z)/6,0,1)
    groups = seams(m.vertices)
    # Pin open edges, after welding coincident UV splits for this test only.
    weld = np.arange(len(amount))
    for group in groups:
        weld[group] = group[0]
    f = weld[m.faces]
    pairs = np.sort(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
    unique,counts = np.unique(pairs,axis=0,return_counts=True)
    amount[np.isin(weld,unique[counts==1])] = 0.
    for group in groups:
        amount[group] = amount[group].mean()
    # Follow the underside of the bust. Forward motion alone can expose
    # the stomach as the fabric rotates on high-gain presets.
    delta = amount[:,None]*np.array([0.,.4,-.85])
    changes = m.morphs.copy()
    for key,scale in [('Breasts',1.),('BreastGravity2',-ratio)]:
        changes[key] = encode(dense(m,key)+scale*delta)
    trial = replace(m,morphs=changes)
    moved,info = guard(m,trial,tests+[(f'underbust/{i}',w) for i,w in enumerate(sweep)])
    if info['fallback'] or info['regular']['strength']<.8:
        return parts,{}
    if np.max(np.abs(moved.pose(base)-m.pose(base)))>1e-4:
        return parts,{}
    scores = [[count,score(moved)] for count,score in views]
    reduction = sum(a-b for a,b in scores)
    if reduction<.2*hits or any(b>a+4 for a,b in scores):
        return parts,{}
    checks = {}
    for angle in (0,43):
        rows = []
        for w in sweep:
            _,_,before,score = measure(body,m,w,angle,.55)
            rows.append([before,score(moved)])
        if sum(a-b for a,b in rows)<0 or any(b>a+5 for a,b in rows):
            return parts,{}
        checks[str(angle)] = rows
    return {**parts,m.name:moved},{m.name:dict(guard=info,scores=scores,contacts=hits,
                                               checks=checks,gravity_ratio=ratio)}
