"""Batch conversion and conservative shared fitting for BodySlide slider sets."""
from datetime import datetime
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np

from assets import ROOT, NifFile, fixture, pose_defaults, project
from bodyslide import read_choices
from imperial import export
from stage1 import audit, convert, convert_body, files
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


def ground_plane(m):
    """Wide, flat simulation floors below the feet are not wearable fabric."""
    x,y,z = m.vertices.T
    return z.max()<4 and np.ptp(z)<.01 and np.ptp(x)>80 and np.ptp(y)>80


def prepare(mods,ref,defaults,choices,entry,hashes,*,external=None,project_prefix=PREFIX,fragments=None):
    name = entry['slider_set']
    node,nif = files(mods,entry)
    selected = {}
    for prefix in ('','Rewrite - ','DV Stage 1 - ','DV Stage 2 - ','DV Stage 3 - ',
                   'DV Stage 4 - ','DV Stage 4b - ','DV Batch 1 - ','DV Batch 2 - ',
                   'DV Batch 3 - ','DV Batch 4 - ','DV Batch 5 - ','DV Batch 6 - ',PREFIX,project_prefix):
        selected.update(choices.get(prefix+name,{}))
    zaps = zap_state(node,selected)
    recovered = {}
    original,parts = project(entry,mods,hashes,choices=zaps,invalid_rows={},external=external,
                             recovered=recovered)
    if 'recovered_osds' in entry and entry['recovered_osds']!=recovered:
        raise ValueError('External provider changed after discovery. Scan the source again.')
    if original is None:
        original,_ = project(entry['body_source'],mods,hashes,external=external)
        if original is None:
            raise ValueError('Standalone pieces require an original body reference')
    embedded = original
    if entry.get('partial_source'):
        if entry.get('body_source') or fragments is None:
            raise ValueError('Partial fitting requires an embedded body')
        fragments.append(convert_body(ref,embedded))
        original,_ = project(entry['partial_source'],mods,hashes,external=external)
    changed = {s.get('name'):defaults[s.get('name')] for s in node.findall('Slider')
               if s.get('name') in original.morphs and s.get('name') in defaults
               and defaults[s.get('name')] != (s.get('small'),s.get('big'))}
    with NifFile(str(nif)) as nf:
        shapes = {s.name:s for s in nf.shapes}
        meta = {s.get('target'):dict(hidden=bool(shapes[s.text].flags&1),
                double=bool(shapes[s.text].shader.properties.Shader_Flags_2&16),
                alpha=bool(shapes[s.text].alpha_property)) for s in node.findall('Shape')}
    # Coincident alternate physics bodies share reference motion but retain their zaps.
    copies = {m.name for m in parts if np.array_equal(m.vertices,embedded.vertices)
              and np.array_equal(m.faces,embedded.faces)}
    native = set(entry.get('native_parts',()))
    if native and (not entry.get('body_source') or not native<={m.name for m in parts}):
        raise ValueError('Native hand or foot targets changed')
    cloth = [m for m in parts if m.name not in (copies|native) and not meta[m.name]['hidden']
             and not ground_plane(m)]
    if not cloth:
        raise ValueError('No wearable pieces')
    result,stats,_,_ = convert(ref,original,cloth,standalone=bool(entry.get('body_source')))
    body = fragments[0] if fragments else result[0]
    converted = {m.name:m for m in result[1:]}
    for m in parts:
        if m.name in copies:
            other = replace(m,morphs={**m.morphs,**{k:body.morphs[k] for k in ref.morphs}})
            other.active = m.active.copy()
            converted[m.name] = other
    baseline = [result[0]]+[converted.get(m.name,m) for m in parts]
    visible = [m.name for m in cloth if m.active.any()]
    return baseline,dict(source=entry,defaults=changed,zaps=zaps,visible=visible,shapes=meta,
                         recovered_osds=recovered,
                         pose_defaults=pose_defaults(node,changed),
                         alternate_bodies=sorted(copies),transfer=stats)


def run(entries,out,transfer_only=False,brief=False,*,prefix=PREFIX,split_sets=False,package_run=True):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    hashes,projects,errors = {},{},{}
    choices = read_choices(mods,hashes)
    ref,_ = project(cfg['reference'],mods,hashes)
    defaults = {s.get('name'):(s.get('small'),s.get('big'))
                for s in files(mods,cfg['reference'])[0].findall('Slider')}
    armor_lookup = None
    if not transfer_only and any(e.get('body_source') and not e.get('partial_source') for e in entries):
        from body_visibility import load_armor_table
        armor_lookup = load_armor_table(mods.parent)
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
            # Pin each external provider through fitting, export and readback.
            external = {}
            fragments = []
            baseline,item = prepare(mods,ref,defaults,choices,entry,hashes,external=external,
                                    project_prefix=prefix,fragments=fragments)
            meshes = baseline
            if not transfer_only:
                from shared_fit import fit
                transparent = {k for k,v in item['shapes'].items() if v['alpha']}
                double = {k for k,v in item['shapes'].items() if v['double']}
                pass_diagnostics = {}
                meshes,item['fit'] = fit(cfg,baseline,item['visible'],item['pose_defaults'],
                                         transparent=transparent,double=double,calves=entry.get('calf_fit',False),
                                         accessories=entry.get('accessory_fit',False),
                                         tunic=entry.get('tunic_fit',False),diagnostics=pass_diagnostics)
                if pass_diagnostics:
                    item['pass_diagnostics'] = pass_diagnostics
            serialized = fragments+meshes[1:] if fragments else meshes
            written = meshes[1:] if entry.get('body_source') else serialized
            saved,repairs = export(entry,mods,work,written,prefix=prefix,split_sets=split_sets,
                                   zap_defaults=item['zaps'],defaults=item['defaults'],external=external)
            body,parts = audit(mods,entry,work,saved,item['zaps'],serialized,external=external)
            if fragments:
                body = meshes[0]
            item['external_osds'] = {rel.as_posix():path.relative_to(mods.parent).as_posix()
                                     for rel,path in external.items()}
            out_node = files(work,saved)[0]
            if pose_defaults(out_node) != item['pose_defaults']:
                raise ValueError('Exported slider defaults differ from offline poses')
            if not transfer_only:
                from body_visibility import body_state
                from shared_fit import review, flags
                mesh_path = f"{out_node.findtext('OutputPath','')}/{out_node.findtext('OutputFile','')}"
                item['body_state'] = body_state(entry,mesh_path,armor_lookup)
                item['review_file'] = f'review{number}.json'
                item['review'] = review(cfg,baseline,[body,*parts],item,out/item['review_file'])
                item['flags'] = flags(item,out/item['review_file'])
            # Publish a project only after its export passes readback. Never merge
            # colliding files from two sets with the same OSP or ShapeData folder.
            dest = out/'mod'
            paths = [(f,dest/f.relative_to(work)) for f in work.rglob('*') if f.is_file()]
            if any(target.exists() for _,target in paths):
                raise ValueError('Duplicate output file')
            if not package_run:
                item['asset_hashes'] = {f.relative_to(work).as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
                                        for f,_ in paths}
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
    if projects and not errors and package_run:
        package(out,prefix+'Preview',cfg,projects,hashes)
    elif not package_run:
        (out/'inputs.json').write_text(json.dumps(hashes,indent=2))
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
