"""Localized finishing pass for the Stage 3 pilot."""
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from assets import ROOT, fixture
from bodyslide import read_choices
from geometry import edges, lengths
from imperial import dense, encode, seams
from stage2_imperial import selections
from stage3 import SIDES, package, save_project, PREFIX as PREVIOUS

PREFIX = 'DV Stage 4 - '
GROUP = PREFIX+'Detail fit'
VOLUME = ('SSBBW UltKir body','SSBBW2 body','SSBBW3 body')
CONTROLS = {
    'Skirt': (*VOLUME,'AppleCheeks','ChubbyButt','Butt','BigButt'),
    'Robe': ('Belly','BigBelly','SSBBW3 body'),
    'T1-strap': SIDES,
    'T1-nips': SIDES,
}
SIGNATURES = {
    'Cloak-main': {'1ede1641a1218d58a0f8444c714ebb134660d1f06f1301d26df54b43c57cbdde',
                   'd481ba56b2b68bd67724af7a1b3fb3ab8d577950f10744c7d4182fa3359114d3'},
    'Skirt': {'4e8d0e9376c6c313f0d001e11c2df043a375fe3069ac99df5a609b809a47e96f',
              '6af5052b3eaf53c7da9c21078289f87b5836c014884307a24f3a06c4c7ce57e7'},
    'T1-strap': {'d4cf443a9467e7c0270d14210126126fc540afb5e6aba854674e655b9fe6420a'},
    'T1-nips': {'d0406d319af462037dd3481ced7eeb3b2979168e3355d54ab3acb8d3755267ec'},
    'Robe': {'ac4163289d855d1b88b723cc569bfb0c7af0a7e1ac9b4d8dd30d7fb64de58972'},
}


def skirt(v,d,key):
    """Carry the lower waistband along the two long edges of the rear panels."""
    x,y,z = v.T
    volume = key in VOLUME
    rear = np.exp(-(x/5)**2)*np.clip((6-abs(x))/2,0,1)*np.clip((-y-6)/3,0,1)
    rear *= np.clip((83-z)/5,0,1)*np.clip((z-63)/6,0,1)
    outward,lift = (2.65,1.5) if volume else ((.18,.09) if key in ('AppleCheeks','ChubbyButt') else (0,0))
    d[:,1] -= rear*outward
    d[:,2] += rear*lift*np.clip((z-70)/6,0,1)
    # 48 and 99 coincide. Preserve each side's rest offsets and taper into the band.
    for end in (49,98):
        ab = v[end]-v[48]
        t = np.clip((v-v[48])@ab/(ab@ab),0,1)[:,None]
        dist = np.linalg.norm(v-v[48]-t*ab,axis=1)
        blend = (np.clip((2.5-dist)/2.2,0,1)*(x*ab[0]>0))[:,None]
        target = d[48]+t*(d[end]-d[48])
        d += blend*(target-d)
        if volume:
            # Small overlap midway along the edge, zero at both attachments.
            d[:,2] -= .24*blend[:,0]*4*t[:,0]*(1-t[:,0])
    if volume:
        # Keep the coarse center pleat from folding across the midline.
        d[[35,85],0] *= .6
        d[[36,86,43,93],0] *= .55
    return d


def hem(v,d):
    x,y,z = v.T
    influence = np.exp(-((z-71.3)/3.35)**2-(x/7.2)**4)*np.clip(y/3,0,1)
    influence[influence<.001] = 0
    delta = np.tile([0.,.085,-.41],(len(v),1))
    delta[:,0] = .06*x
    return d+influence[:,None]*delta


def band(d,key):
    # Move each cross-section together. Leave the shared bridge at Stage 3.
    if key=='BVoreL':
        front,side = [12,13,21,24],[10,11,20,25]
    else:
        front,side = [60,61,69,71],[57,58,68,73]
    d[front,1] += 1.8
    d[side,1] += .72
    d[side,0] += np.sign(d[side,0])*.83
    return d


def collar(v,d):
    """Ease forward stretch at the two trim points and clear the upper fold."""
    x,y,z = v.T
    front = np.clip((y-3)/1.5,0,1)*np.clip((6-abs(x))/2.5,0,1)
    tip = front*np.clip((101.8-z)/1.7,0,1)
    fold = front*np.exp(-((z-102)/1.2)**2)
    d[:,1] -= .15*tip
    d[:,2] += .108*tip+.060*fold
    return d


def repair(cfg,body,cloth,controls=CONTROLS):
    result = cloth.copy()
    for name,m in cloth.items():
        if name not in controls:
            continue
        signature = hashlib.sha256(m.faces.astype('<i4').tobytes()+m.vertices.astype('<f4').tobytes())
        if signature.hexdigest() not in SIGNATURES[name]:
            raise ValueError('Unexpected pilot topology on '+name)
        updated = replace(m,morphs=m.morphs.copy())
        updated.active = m.active.copy()
        splits = seams(m.vertices)
        for key in controls[name]:
            if key not in m.morphs:
                raise ValueError((name,key))
            field = dense(m,key)
            if name=='Cloak-main':
                field = collar(m.vertices,field)
            elif name=='Skirt':
                field = skirt(m.vertices,field,key)
            elif name=='Robe':
                field = hem(m.vertices,field)
            elif name=='T1-strap':
                field = band(field,key)
            else:
                field[:,1] += np.clip(field[:,1]/10,0,1)*.4
            for g in splits:
                field[g] = field[g].mean(0)
            updated.morphs[key] = encode(field)
        result[name] = updated
    return result


def verify(before,after,controls=CONTROLS):
    limits = {'Robe':.46,'T1-nips':.41,'T1-strap':1.81,'Skirt':3.5,'Cloak-main':.20}
    checks = {}
    for m,n in zip(before,after,strict=True):
        if m.name not in controls:
            continue
        pairs = edges(m.faces)
        split = np.array([(g[0],i) for g in seams(m.vertices) for i in g[1:]],int).reshape(-1,2)
        for key in controls[m.name]:
            a,b = dense(m,key),dense(n,key)
            delta = np.linalg.norm(b-a,axis=1)
            if lengths(b,split).max(initial=0)>.0001 or delta.max()>limits[m.name]:
                raise ValueError((m.name,key,delta.max()))
            checks[m.name+'/'+key] = dict(edit=float(delta.max()),vertices=int((delta>1e-6).sum()),
                edge_before=float(lengths(a,pairs).max()),edge_after=float(lengths(b,pairs).max()))
    return checks


def build(source,out,collar_only=False):
    from functools import partial
    controls = {'Cloak-main': ('Breasts','BreastsNewSH')} if collar_only else CONTROLS
    prefix = 'DV Stage 4b - ' if collar_only else PREFIX
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes,projects = {},{}
    choices = read_choices(mods,hashes)
    entries = json.loads((source/'build.json').read_text())['projects']
    for label,item in entries.items():
        if collar_only and label=='Cassandra':
            continue
        parent = source.parent/item['source']
        if collar_only:
            if not item['output']['slider_set'].startswith(PREFIX):
                raise ValueError('Collar pass expects a Stage 4 build')
            parent = source.parent/json.loads((parent/'build.json').read_text())['projects'][label]['source']
        previous = json.loads((parent/'build.json').read_text())
        base = json.loads((source.parent/previous['source']/'build.json').read_text())['projects'][label]
        name = base['source']['slider_set']
        zaps = {**item['zaps'],**selections(choices,base),
                **choices.get(PREVIOUS+name,{}),**choices.get(PREFIX+name,{})}
        if collar_only:
            zaps.update(choices.get(prefix+name,{}))
        projects[label] = save_project(cfg,mods,out/'mod',source,item['output'],base,zaps,hashes,
                                       prefix,controls,partial(repair,controls=controls),
                                       partial(verify,controls=controls))
    package(out,prefix+'Imperial collar' if collar_only else GROUP,cfg,projects,hashes)


if __name__=='__main__':
    out = ROOT/'reports'/('stage4_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    build(Path(sys.argv[1]),out,collar_only='--collar' in sys.argv[2:])
