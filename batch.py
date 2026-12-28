"""Batch conversion and conservative shared fitting for BodySlide slider sets."""
from datetime import datetime
from dataclasses import replace
import json
from pathlib import Path
import sys
import time

import numpy as np

from assets import ROOT, NifFile, fixture, project
from bodyslide import read_choices
from imperial import export
from stage1 import audit, convert, files
from stage3 import package

PREFIX = 'DV Batch 7 - '


def zap_state(node,selected):
    """Apply changes from OSP defaults once per link. Explicit child choices win."""
    defaults = {s.get('name'):float(s.get('big','0'))>0 for s in node.findall('Slider')
                if s.get('zap')=='true'}
    result = {k:v for k,v in selected.items() if k in defaults}
    for s in node.findall('Slider'):
        name = s.get('name')
        if name not in result or name not in selected or result[name]==defaults[name]:
            continue
        for child in s.get('zaptoggles','').split(';'):
            if child in defaults and child not in selected:
                result[child] = not result.get(child,defaults[child])
    return result


def prepare(mods,ref,defaults,choices,entry,hashes):
    name = entry['slider_set']
    node,nif = files(mods,entry)
    selected = {}
    for prefix in ('','Rewrite - ','DV Stage 1 - ','DV Stage 2 - ','DV Stage 3 - ',
                   'DV Stage 4 - ','DV Stage 4b - ','DV Batch 1 - ','DV Batch 2 - ',
                   'DV Batch 3 - ','DV Batch 4 - ','DV Batch 5 - ','DV Batch 6 - ',PREFIX):
        selected.update(choices.get(prefix+name,{}))
    zaps = zap_state(node,selected)
    original,parts = project(entry,mods,hashes,choices=zaps,invalid_rows={})
    changed = {s.get('name'):defaults[s.get('name')] for s in node.findall('Slider')
               if s.get('name') in original.morphs and s.get('name') in defaults
               and defaults[s.get('name')] != (s.get('small'),s.get('big'))}
    with NifFile(str(nif)) as nf:
        shapes = {s.name:s for s in nf.shapes}
        meta = {s.get('target'):dict(hidden=bool(shapes[s.text].flags&1),
                double=bool(shapes[s.text].shader.properties.Shader_Flags_2&16),
                alpha=bool(shapes[s.text].alpha_property)) for s in node.findall('Shape')}
    # Coincident alternate physics bodies share reference motion but retain their zaps.
    copies = {m.name for m in parts if np.array_equal(m.vertices,original.vertices)
              and np.array_equal(m.faces,original.faces)}
    cloth = [m for m in parts if m.name not in copies and not meta[m.name]['hidden']]
    result,stats,_,_ = convert(ref,original,cloth)
    body = result[0]
    converted = {m.name:m for m in result[1:]}
    for m in parts:
        if m.name in copies:
            other = replace(m,morphs={**m.morphs,**{k:body.morphs[k] for k in ref.morphs}})
            other.active = m.active.copy()
            converted[m.name] = other
    baseline = [body]+[converted.get(m.name,m) for m in parts]
    visible = [m.name for m in cloth if m.active.any()]
    return baseline,dict(source=entry,defaults=changed,zaps=zaps,visible=visible,shapes=meta,
                         alternate_bodies=sorted(copies),transfer=stats)


def run(entries,out,transfer_only=False,brief=False):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes,projects,errors = {},{},{}
    choices = read_choices(mods,hashes)
    ref,_ = project(cfg['reference'],mods,hashes)
    defaults = {s.get('name'):(s.get('small'),s.get('big'))
                for s in files(mods,cfg['reference'])[0].findall('Slider')}
    out.mkdir(parents=True,exist_ok=False)
    for number,entry in enumerate(entries,1):
        start = time.monotonic()
        name = entry['slider_set']
        work = out/str(number)
        if not brief:
            print(number,name,flush=True)
        try:
            if name in projects:
                raise ValueError('Duplicate slider set name')
            baseline,item = prepare(mods,ref,defaults,choices,entry,hashes)
            meshes = baseline
            if not transfer_only:
                from shared_fit import fit
                meshes,item['fit'] = fit(cfg,baseline,item['visible'])
            saved,repairs = export(entry,mods,work,meshes,prefix=PREFIX,
                                   zap_defaults=item['zaps'],defaults=item['defaults'])
            body,parts = audit(mods,entry,work,saved,item['zaps'],meshes)
            if not transfer_only:
                from shared_fit import review, flags
                item['review_file'] = f'review{number}.json'
                item['review'] = review(cfg,baseline,[body,*parts],item,out/item['review_file'])
                item['flags'] = flags(item,out/item['review_file'])
            # Publish a project only after its export passes readback. Never merge
            # colliding files from two sets with the same OSP or ShapeData folder.
            dest = out/'mod'
            paths = [(f,dest/f.relative_to(work)) for f in work.rglob('*') if f.is_file()]
            if any(target.exists() for _,target in paths):
                raise ValueError('Duplicate output file')
            for _,target in paths:
                target.parent.mkdir(parents=True,exist_ok=True)
            for f,target in paths:
                f.rename(target)
            item.update(output=saved,discarded_invalid_rows=repairs,seconds=round(time.monotonic()-start,2))
            projects[name] = item
            if not brief:
                print('saved',len(item['visible']),item['seconds'],item.get('review',{}),flush=True)
        except Exception as exc:
            import traceback
            if brief:
                (out/f'error{number}.txt').write_text(traceback.format_exc(),encoding='utf8')
            else:
                traceback.print_exc()
            errors[name] = repr(exc)
        (out/'errors.json').write_text(json.dumps(errors,indent=2))
        (out/'progress.json').write_text(json.dumps(projects,indent=2,allow_nan=False))
    if projects and not errors:
        package(out,PREFIX+'Preview',cfg,projects,hashes)
    if brief and not transfer_only and entries:
        from batch_review import brief as summarize
        summarize(out)
    if errors:
        raise RuntimeError(f'{len(errors)} projects failed, see errors.json')


if __name__=='__main__':
    out = ROOT/'reports'/('batch_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    print(out,flush=True)
    entries = fixture('inputs.json')['outfits']
    if len(sys.argv)>1 and not sys.argv[1].startswith('--'):
        entries = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))['outfits']
    run(entries,out,'--transfer' in sys.argv,'--brief' in sys.argv)
