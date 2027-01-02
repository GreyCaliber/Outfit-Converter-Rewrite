"""Check and clear the visible garment stack on a growing 3BA belly."""
from dataclasses import replace
import json
import subprocess

import numpy as np

from assets import ROOT
from cassandra import pack
from geometry import edges
from panels import limit_edges
from imperial import dense, encode, seams
from stage3 import PREY


def measure(body, parts, double, base, levels, views, proposed=None):
    pieces = [dict(name=k, faces=pack(m.faces[m.active], '<u2'), double=k in double)
              for k,m in parts.items()]
    groups = {'old':parts}
    if proposed is not None:
        groups['new'] = proposed
    frames = {}
    for t in levels:
        pose = {**base,PREY:t}
        garments = {label:{k:pack(m.pose(pose)) for k,m in group.items()}
                    for label,group in groups.items()}
        frames[str(t)] = dict(body=pack(body.pose(pose)),garments=garments)
    job = dict(body=pack(body.faces[body.active],'<u2'),frames=frames,pieces=pieces,
               size=320,span=224,views=views,belly=dict(minY=22,depth=8))
    return json.loads(subprocess.check_output(['node',str(ROOT/'robe_visibility.cjs')],
                                              input=json.dumps(job).encode()))


def relax(delta, pairs):
    """Spread large differences across adjacent vertices on sparse panels."""
    a,b = pairs.T
    for _ in range(24):
        diff = delta[a]-delta[b]
        norm = np.linalg.norm(diff,axis=1)
        bad = norm>1.2
        if not bad.any():
            break
        change = np.zeros_like(delta)
        shift = diff[bad]*(.7*(1-1.2/norm[bad]))[:,None]
        np.add.at(change,a[bad],-shift)
        np.add.at(change,b[bad],shift)
        counts = np.bincount(pairs[bad].ravel(),minlength=len(delta))
        delta += change/np.maximum(1,counts)[:,None]


def expand(m, base, severe, leading, buried):
    field = dense(m,PREY)
    p = m.pose({**base,PREY:1.})
    motion = np.linalg.norm(field,axis=1,keepdims=True)
    if severe:
        # Long triangles can cut through the skin even with clear vertices.
        # Give small supporting layers less room than buried outer panels.
        u = np.clip((p[:,1:2]-6)/40,0,1)
        factor = .09 if leading else .07 if buried else .04
        delta = factor*(p-[0,5,52])*u*(2-u)*np.clip((motion-2)/16,0,1)
        delta *= np.minimum(1,5.8/np.maximum(1e-9,np.linalg.norm(delta,axis=1,keepdims=True)))
        relax(delta,edges(m.faces))
        if leading:
            q = p+delta
            u = np.clip((q[:,1:2]-6)/26,0,1)
            delta += .042*(q-[0,37,48])*u*u*(3-2*u)*np.clip((87-q[:,2:3])/14,0,1)
    else:
        delta = .037*(p-[0,33,50])*np.clip((p[:,1:2]-8)/26,0,1)*np.clip((motion-4)/20,0,1)
    # Bound even rigid translations that the edge guard cannot detect.
    delta *= np.minimum(1,8./np.maximum(1e-9,np.linalg.norm(delta,axis=1,keepdims=True)))
    fixed = (motion[:,0]<1e-6)|(p[:,1]<6)
    delta[fixed] = 0
    for group in seams(m.vertices):
        delta[group] = 0 if fixed[group].any() else delta[group].mean(0)
    return replace(m,morphs={**m.morphs,PREY:encode(field+delta)})


def totals(views, variant, key):
    return {name:sum(row[variant][name][key] for row in views.values())
            for name in next(iter(views.values()))[variant]}


def compare(scores):
    """Reject losing visible coverage or shifting a problem to another angle."""
    summary = {}
    for level,views in scores.items():
        counts = [sum(totals(views,g,'blocked').values()) for g in ('old','new')]
        summary[level] = counts
        for row in views.values():
            def total(group,key):
                return sum(piece[key] for piece in row[group].values())
            tolerance = max(12,.005*total('old','area'))
            if (total('new','blocked')>total('old','blocked')+tolerance
                    or total('new','near')>total('old','near')+tolerance
                    or total('new','visible')<total('old','visible')-tolerance):
                return None
        if counts[1]>counts[0]+20:
            return None
    before,after = summary['1.0']
    return summary if before>=150 and after<.55*before else None


def fit_prey(body, parts, base, tests, views, double, transparent, guard, average, *,
             diagnostics=None):
    """Fit only existing Prey records, committing the visible stack together."""
    def skip(reason):
        if diagnostics is not None:
            diagnostics['reason'] = reason
        return parts,{}

    if PREY not in body.morphs or not body.active.any():
        return skip('missing body Prey morph or inactive body')
    moving = []
    for k,m in parts.items():
        if PREY not in m.morphs:
            continue
        if np.count_nonzero(np.linalg.norm(dense(m,PREY),axis=1)>30)<10:
            continue
        if not m.active.any() or not m.active.all():
            return skip(f'partially zapped moving piece {k}')
        moving.append(k)
    if not moving or len(moving)>8 or all(k in transparent for k in moving):
        return skip('no eligible moving stack')
    skin = body.pose({**base,PREY:1.})
    if skin[body.faces[body.active],1].max()<45:
        return skip('belly expansion below threshold')
    angles = {**views,'opposite':(-85,0)}
    old = measure(body,parts,double,base,[1.],angles)['1.0']
    hits = totals(old,'old','blocked')
    area = totals(old,'old','covered')
    lead = max(moving,key=hits.get)
    if hits[lead]<max(150,.035*area[lead]) or area[lead]<2000:
        return skip('insufficient blocked samples on leading piece')
    severe = hits[lead]>.3*area[lead] and hits[lead]>6000
    checks = [(label,w) for label,w in tests if w.get(PREY)]
    last_reason = 'comparison rejected'
    for scale in (1.,.7,.5):
        output,log = parts.copy(),{}
        failed = False
        for k in moving:
            m = parts[k]
            trial = expand(m,base,severe,k==lead,hits[k]>100)
            if scale<1.:
                orig_field = dense(m,PREY)
                scaled = orig_field+scale*(dense(trial,PREY)-orig_field)
                trial = replace(m,morphs={**m.morphs,PREY:encode(scaled)})
            if severe:
                trial = limit_edges(m,m,trial,checks,average(m.vertices,edges(m.faces)),seams(m.vertices))
                if trial is m:
                    last_reason = f'edge limit failed on {k}'
                    failed = True
                    break
            n,info = guard(m,trial,checks)
            if info['fallback'] or info['growth']['strength']<.4:
                last_reason = info['fallback'] or f'growth strength below 0.4 on {k}'
                failed = True
                break
            output[k] = n
            log[k] = dict(guard=info)
        if failed:
            # Skip redundant fallback scales if the guard rejected a second layer
            # outright with no partial growth strength available.
            if scale==1. and 'seam' in last_reason:
                break
            continue
        scores = measure(body,parts,double,base,[.4,1.,1.5],angles,output)
        result = compare(scores)
        if result:
            log[lead].update(blocked=result,severe=severe,attempt=f'scale/{scale}')
            if any(k in transparent for k in moving):
                log[lead]['alpha_unscored'] = True
            return output,log
        last_reason = f'compare rejected at scale {scale}'
    return skip(last_reason)
