"""Geometry-only shared garment fit. No project names or vertex layouts."""
from dataclasses import replace
import json
import subprocess

import numpy as np
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree

from assets import ROOT, weights
from bridge import anchors, repair
from cassandra import pack
from exterior import propose
from layers import (belly_front, cover_rear, fit_belts, fit_fittings, fit_layers,
                    fit_rear_stack, fit_waist, restore_inner_bands)
from local_fit import straighten, tuck
from panels import fit_calves, fit_panel, accessory_fit
from prey_fit import fit_prey
from underbust import fit_underbust
from geometry import edges, lengths
from imperial import dense, encode, seams, skin_surface, correction
from stage3 import GIANT, PREY, SIDES

GROWTH = (GIANT,PREY,*SIDES)
LOCKED = {'CBPC','NeckSeam','WristSize','AnkleSize','Giant belly up','SSBBW WGBelly',*GROWTH}
VIEWS = dict(front=(0,0),back=(180,0),side=(85,0),quarter=(-45,8),below=(32,-30))


def calibration(cfg,defaults):
    poses = []
    for c in cfg['cases'][:4]:
        for a,g in ((0,0),(1,0),(1,.5),(1,1)):
            w = weights(c,a,g,defaults)
            if w not in poses:
                poses.append(w)
    return poses


def checks(cfg,defaults):
    for i,c in enumerate(cfg['cases']):
        for a,g in ((1,1),(.5,.75),(1,0)):
            yield f'preset/{i}/{a}/{g}',weights(c,a,g,defaults)
        if c['mode']=='add_winterweight' and c['priority']=='primary':
            yield f'loss/{i}',weights(c,.5,-1,defaults)
    for key in GROWTH:
        for t in (.4,1.,1.5):
            yield f'growth/{key}/{t}',{**weights(cfg['cases'][3],1,1,defaults),key:t}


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


def panel_push(surface,v,faces):
    """Sample the interiors of broad panels. Every supported corner shares
    the strongest local push so a long edge can clear curved skin."""
    corners = v[faces]
    center = corners.mean(axis=1)
    radius = np.linalg.norm(corners-center[:,None],axis=2).max(axis=1)
    large = radius>3.
    support = faces[large]
    if not len(support):
        return np.zeros_like(v)
    xyz = corners[large]
    mid = center[large]
    points = np.concatenate([mid[:,None,:],(xyz+mid[:,None,:])*.5,
                             (xyz+np.roll(xyz,1,axis=1))*.5],axis=1)
    margin = np.repeat(.5+np.clip((radius[large]-3)*.065,0,.65),points.shape[1])
    pushes = correction(surface,points.reshape(-1,3),margin).reshape(points.shape)
    size = np.sum(pushes**2,axis=2)
    carry = pushes[np.arange(len(xyz)),size.argmax(axis=1)]
    maximum,minimum = np.zeros_like(v),np.zeros_like(v)
    for col in support.T:
        np.maximum.at(maximum,col,carry)
        np.minimum.at(minimum,col,carry)
    return clamp(maximum+minimum,1.2)


def local_goal(m,w,surface,A,faces,near):
    p = m.pose(w)
    motion = p-m.vertices
    # Broaden isolated displacement jumps without smoothing the rest mesh.
    goal = p+clamp(A@motion-motion,2.)*.68
    for _ in range(6):
        push = correction(surface,goal,.56)
        corners = goal[faces]
        centers = corners.mean(axis=1)
        need = correction(surface,centers,.56)
        # A long face may cross the skin even with both endpoints outside.
        spread = np.zeros_like(p)
        count = np.zeros(len(p))
        for col in faces.T:
            np.add.at(spread,col,need)
            np.add.at(count,col,1.)
        step = .55*push+.65*spread/np.maximum(1,count[:,None])
        goal += .8*(A@step)+.2*step
    for _ in range(5):
        step = panel_push(surface,goal,faces)
        if not np.any(step):
            break
        goal += .55*(A@step)+.45*step
    delta = goal-p
    return near*clamp(.6*delta+.4*(A@(A@delta)),7.5)


def smooth_jumps(fields,pairs,coeff):
    """Diffuse only edits that make neighboring vertices move far apart."""
    # Find the edges that need work across the calibration set. Apply the same
    # averaging to each driver's correction to keep the result linear in game.
    for _ in range(4):
        poses = (coeff@fields.reshape(len(fields),-1)).reshape(len(coeff),-1,3)
        peak = np.maximum.reduce([lengths(d,pairs) for d in poses])
        high = peak>1.8
        if not high.any():
            break
        a,b = pairs[high].T
        step = (fields[:,b]-fields[:,a])*(.5*(1-1.8/peak[high]))[None,:,None]
        count = np.bincount(np.r_[a,b],minlength=fields.shape[1])
        for x,delta in zip(fields,step):
            np.add.at(x,a,delta/count[a,None])
            np.add.at(x,b,-delta/count[b,None])
    return fields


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
        solve = np.linalg.solve(coeff.T@coeff+.2*np.eye(len(drivers)),coeff.T)
        targets = np.array([local_goal(m,w,s,A,faces,near).ravel() for w,s in zip(poses,surfaces)])
        fields = np.array([dense(m,k) for k in drivers])
        support = np.clip((A@np.linalg.norm(fields,axis=2).T).T/.12,0,1)[:,:,None]
        changes = np.zeros_like(fields)
        # Redistribute residuals only to drivers with motion at this location.
        for _ in range(3):
            missing = targets-coeff@changes.reshape(len(drivers),-1)
            changes += (solve@missing).reshape(fields.shape)*support
            changes = clamp(changes,.65)
        changes = smooth_jumps(np.array([A@r for r in changes]),pairs,coeff)
        for k,field,r in zip(drivers,fields,changes):
            store(k,field+r)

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
    """Scale regular and growth edits separately. Edge length is convex in
    the edit strength, so linear interpolation bounds the intermediate length.
    """
    pairs = edges(m.faces[m.active])
    rest = lengths(m.vertices,pairs)
    split = np.array([(g[0],i) for g in seams(m.vertices) for i in g[1:]],int).reshape(-1,2)
    posed = [(label,w,m.pose(w)) for label,w in tests]
    accepted = replace(m,morphs=m.morphs.copy())
    accepted.active = m.active.copy()
    info = {}
    for phase in ('regular','growth'):
        changed = {k:r for k,r in n.morphs.items() if r is not m.morphs[k] and
                   (k in GROWTH)==(phase=='growth')}
        if not changed:
            continue
        strength = 1.
        reason = None
        trial = replace(accepted,morphs={**accepted.morphs,**changed})
        for label,w,p in posed:
            if not changed.keys() & w.keys():
                continue
            before = np.maximum(0,lengths(p,pairs)-2*rest)
            cap = 2*rest+np.minimum(before+3.,before.max()*1.12+.5)
            end = lengths(trial.pose(w),pairs)
            over = end>cap
            if over.any():
                start = lengths(accepted.pose(w),pairs)
                fraction = float(np.min((cap[over]-start[over])/(end[over]-start[over])))
                if fraction<strength:
                    strength,reason = max(0.,fraction*.995),label
        for k in changed:
            if strength>0:
                a = dense(m,k)
                accepted.morphs[k] = encode(a+strength*(dense(n,k)-a))
        info[phase] = dict(strength=strength,limited_by=reason)
    peak,local = 0.,0.
    for label,w,p in posed:
        q = accepted.pose(w)
        if not np.isfinite(q).all() or lengths(q,split).max(initial=0) > lengths(p,split).max(initial=0)+.0001:
            return m,dict(fallback='seam or nonfinite at '+label)
        before,after = [np.maximum(0,lengths(v,pairs)-2*rest) for v in (p,q)]
        peak = max(peak,float(after.max()-before.max()))
        local = max(local,float(np.max(after-before)))
        if after.max()>before.max()*1.12+.5001 or np.max(after-before)>3.0001:
            return m,dict(fallback='edge growth at '+label)
    return accepted,dict(fallback=None,peak_increase=peak,local_increase=local,**info)


def fit(cfg,baseline,visible,defaults,*,transparent=(),double=(),calves=False,accessories=False,
        tunic=False):
    body = baseline[0]
    poses = calibration(cfg,defaults)
    surfaces = [skin_surface(body,w) for w in poses]
    rest_tree = cKDTree(body.vertices)
    tests = list(checks(cfg,defaults))
    frame = anchors(body,SIDES)
    drivers = ((set().union(*poses)-LOCKED)|set(SIDES)) & body.morphs.keys()
    posed = [tree.data for tree,_ in surfaces]
    output,log = [body],{}
    for m in baseline[1:]:
        if m.name not in visible:
            output.append(m)
            continue
        n = fit_piece(m,poses,surfaces,rest_tree,body.morphs.keys())
        selected,stats = guard(m,n,tests)
        if not stats['fallback']:
            selected,band = repair(body,selected,frame,drivers,SIDES,tests)
            if band:
                stats['bridge'] = band
            A = average(m.vertices,edges(m.faces[m.active]))
            candidate,contacts = propose(body,selected,poses,posed,drivers-set(SIDES),A)
            if contacts:
                selected,limit = guard(selected,candidate,tests)
                stats['exterior'] = dict(contacts=contacts,guard=limit)
        output.append(selected)
        log[m.name] = stats
    layered,details = fit_layers(body,{m.name:m for m in output[1:] if m.name in visible
                                      and not log[m.name]['fallback']},
                                poses,drivers-set(SIDES),tests,average,guard)
    for name,info in details.items():
        log[name]['layers'] = info
    layered,waist = fit_waist(body,layered,poses,drivers-set(SIDES),tests,average,guard)
    for name,info in waist.items():
        log[name]['rear_waist'] = info
    sweep = [weights(c,a,1,defaults) for c in cfg['cases'][:4] for a in (.25,.5,.75)]
    layered,belts = fit_belts(body,layered,poses,drivers-set(SIDES),tests,guard,sweep)
    for name,info in belts.items():
        log[name]['rear_belt'] = info
    primary = [(f'preset/{i}/1/1',weights(c,1,1,defaults)) for i,c in enumerate(cfg['cases'][:4])]
    for name,m in layered.items():
        layered[name],bands = straighten(body,m,frame,drivers-set(SIDES),tests,primary)
        if bands:
            log[name]['upper_bands'] = bands
    layered,spots = tuck(body,layered,poses,drivers-set(SIDES),tests,guard,average)
    for name,info in spots.items():
        log[name]['overhang'] = info
    layered,restored = restore_inner_bands({m.name:m for m in baseline[1:]},layered,
                                         poses+[w for _,w in tests],transparent)
    for name,info in restored.items():
        log[name] = dict(fallback=None,inner_band=info)
    for name,m in layered.items():
        band = log[name].get('bridge')
        if band and 'skipped' not in band:
            layered,fittings = fit_fittings(m,layered,frame,poses,drivers-set(SIDES),
                                          tests,guard,transparent)
            for key,info in fittings.items():
                log[key]['fitting'] = info
    base = weights(cfg['cases'][3],1,1,defaults)
    if tunic:
        layered,details = cover_rear(layered,poses,drivers-set(SIDES),tests,average,guard,transparent)
        for name,detail in details.items():
            log[name]['outer_tunic'] = detail
            layered[name],front = belly_front(body,layered[name],PREY,base,tests,average,guard)
            if front:
                log[name]['belly_front'] = front
    if calves:
        for name,m in layered.items():
            layered[name],detail = fit_calves(body,m,poses,drivers-set(SIDES),tests,VIEWS,
                                            name in double,average,guard)
            if detail:
                log[name]['calves'] = detail
    if accessories:
        original = {m.name:m for m in baseline[1:]}
        for name,m in layered.items():
            layered[name],detail = accessory_fit(body,original[name],m,poses,drivers-set(SIDES),
                                                tests,VIEWS,name in double,average,guard)
            if detail:
                log[name]['accessory'] = detail
    for original in baseline[1:]:
        name = original.name
        if name not in layered or name in transparent or 'inner_band' in log[name]:
            continue
        layered[name],panel = fit_panel(body,original,layered[name],layered,base,poses,
                                       drivers-set(SIDES),tests,VIEWS,name in double,average,guard)
        if panel:
            log[name]['panel'] = panel
    if len(layered)>=2 and not any('inner_band' in info or info.get('fallback')
                                   for info in log.values()):
        winter = weights(cfg['cases'][2],1,1,defaults)
        layered,details = fit_rear_stack(layered,winter,base,tests,average,guard)
        for name,detail in details.items():
            log[name]['rear_stack'] = detail
    if layered and not any(info.get('fallback') or 'inner_band' in info
                           or 'belly_front' in info or 'panel' in info for info in log.values()):
        layered,details = fit_prey(body,layered,base,tests,VIEWS,double,transparent,guard,average)
        for name,detail in details.items():
            log[name]['prey_clearance'] = detail
    if layered and not any(info.get('fallback') or 'inner_band' in info for info in log.values()):
        bust_poses = [w for i in (2,3) for w in (*sweep[3*i:3*i+3],primary[i][1])]
        layered,details = fit_underbust(body,layered,bust_poses,tests,average,guard)
        for name,detail in details.items():
            log[name]['underbust'] = detail
    return [body]+[layered.get(m.name,m) for m in output[1:]],log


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
    cases = list(checks(cfg,item['pose_defaults']))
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
    from geometry_review import report
    item['geometry_file'] = 'geometry'+path.stem.removeprefix('review')+'.json'
    item['geometry'] = report(parts,output[1:],cases,raw,path.with_name(item['geometry_file']))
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


def flags(item,path):
    """Triage only. Never treat low projected clipping as proof of a good fit."""
    reasons = []
    if any(item['shapes'][k]['alpha'] for k in item['visible']):
        reasons.append('Texture transparency not scored')
    if any(r.get('fallback') for r in item['fit'].values()):
        reasons.append('Unfitted piece')
    if any('skipped' in r.get('bridge',{}) for r in item['fit'].values()):
        reasons.append('Inspect center strap')
    if any(r.get('exterior',{}).get('guard',{}).get('fallback') for r in item['fit'].values()):
        reasons.append('Exterior correction skipped')
    if any(r.get('regular',{}).get('strength',1)<.5 for r in item['fit'].values()):
        reasons.append('Limited ordinary fit')
    for category,(old,coverage,new,visible) in item['review'].items():
        if new>old+.1 or visible<coverage-.5:
            reasons.append('Average regression on '+category)
    worst = (0.,'')
    for pose,row in json.loads(path.read_text()).items():
        for view,variants in row.items():
            def ratio(key,metric):
                pieces = list(variants[key].values())
                return 100*sum(v[metric] for v in pieces)/max(1,sum(v['area'] for v in pieces))
            loss = max(ratio('transfer','visible')-ratio('fit','visible'),
                       ratio('fit','near')-ratio('transfer','near'))
            worst = max(worst,(loss,pose+' '+view))
    if worst[0]>2:
        reasons.append(f'Inspect {worst[1]} ({worst[0]:.1f} pp)')
    return reasons
