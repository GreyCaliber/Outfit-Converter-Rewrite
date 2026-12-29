"""Merge completed pack_run groups after checking sources and output collisions."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from assets import fixture, source_identity, external_osd, MissingProvider
from bodyslide import selection_file, SELECTION
from batch_review import brief, build
from stage1 import files
from stage3 import package


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def check_inputs(mods,hashes,projects):
    if (mods.parent/'ModOrganizer.ini').is_file():
        selection = selection_file(mods)
        recorded = [k for k in hashes if k.endswith('/'+SELECTION.as_posix())]
        if recorded!=([selection.relative_to(mods.parent).as_posix()] if selection else []):
            raise ValueError('Active BuildSelection provider changed since conversion')
        providers = {(rel,key,item.get('recovered_osds',{}).get(rel)) for _,item in projects.values()
                     for rel,key in item.get('external_osds',{}).items()}
        for rel,key,recovered in providers:
            try:
                current = external_osd(mods,rel)
            except MissingProvider:
                if recovered==key and (mods.parent/key).relative_to(mods).as_posix() in hashes:
                    continue
                raise
            if recovered or current!=mods.parent/key:
                raise ValueError(f'Active external OSD provider changed for {rel}')
    for key,digest in hashes.items():
        path = mods/key
        if not path.exists():
            path = mods.parent/key
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Source changed since conversion: {key}')


def project_files(group,item):
    root = group/'mod'
    output = item['output']
    node,nif = files(root,output)
    osds = {d.text.split('\\')[0] for d in node.findall('Slider/Data') if d.get('local')=='true'}
    if len(osds)!=1:
        raise ValueError(f'Expected one local OSD for {output["slider_set"]}')
    assets = {}
    for path in (root/output['osp'],nif,nif.parent/osds.pop()):
        rel = path.relative_to(root)
        if '..' in rel.parts or not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing or invalid project asset {path}')
        assets[rel] = path
    if 'asset_hashes' in item:
        actual = {k.as_posix():hashlib.sha256(v.read_bytes()).hexdigest() for k,v in assets.items()}
        if actual!=item['asset_hashes']:
            raise ValueError(f'Project assets changed in {group}: {output["slider_set"]}')
    for key in ('review_file','geometry_file'):
        report = group/item[key]
        if report.parent!=group or not report.is_file() or not report.stat().st_size:
            raise ValueError(f'Missing or invalid report {report}')
    target = (Path(node.findtext('OutputPath'))/node.findtext('OutputFile')).as_posix().casefold()
    return target,assets


def collect(groups):
    projects,hashes,paths,targets = {},{},{},{}
    names = set()
    for group in groups:
        errors = read(group/'errors.json')
        if errors:
            raise ValueError(f'{group} has failed projects: {list(errors)}')
        for key,digest in read(group/'inputs.json').items():
            if hashes.setdefault(key,digest)!=digest:
                raise ValueError(f'Inconsistent source versions for {key}')
        for name,item in read(group/'progress.json').items():
            key = item['output']['slider_set'].casefold()
            if name in projects or key in names:
                raise ValueError(f'Duplicate project {name}')
            names.add(key)
            path,assets = project_files(group,item)
            variant = item['source'].get('variant_output')
            if variant is not None and variant!=path:
                raise ValueError(f'Variant destination changed for {name}')
            if path in targets:
                previous = projects[targets[path]][1]['source']
                if variant!=path or previous.get('variant_output')!=path:
                    raise ValueError(f'Game output conflict between {targets[path]} and {name}')
            targets[path] = name
            projects[name] = group,item
            for relative,asset in assets.items():
                if relative in paths:
                    raise ValueError(f'Duplicate package asset {relative}')
                paths[relative] = asset
    return projects,hashes,paths


def apply_rerun(sources,hashes,paths,group):
    """Apply one group in plan order. Later passes can refine an earlier fit."""
    replacements,inputs,assets = collect([group])
    for key,digest in inputs.items():
        if hashes.get(key)!=digest:
            raise ValueError(f'Rerun used a different input: {key}')
    def identity(item):
        return source_identity(item['source']),item['output'],item['zaps'],item.get('external_osds',{})
    for name,(_,item) in replacements.items():
        if name not in sources or identity(item)!=identity(sources[name][1]):
            raise ValueError(f'Incompatible rerun for {name}')
        target,files_new = project_files(group,item)
        prior,files_old = project_files(*sources[name])
        if target!=prior or files_new.keys()!=files_old.keys():
            raise ValueError(f'Rerun changed output paths for {name}')
    sources.update(replacements)
    paths.update(assets)


def merge(groups,out,title,expected,reruns=()):
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    sources,hashes,paths = collect(groups)
    for group in reruns:
        apply_rerun(sources,hashes,paths,group)
    if len(sources)!=len(expected) or len(expected)!=len({e['slider_set'] for e in expected}):
        raise ValueError('Unexpected project count')
    check_inputs(mods,hashes,sources)
    projects = {}
    for entry in expected:
        name = entry['slider_set']
        group,item = sources[name]
        if item['source']!=entry:
            raise ValueError(f'Source entry changed for {name}')
        projects[name] = item
    out.mkdir()
    for i,(name,item) in enumerate(projects.items(),1):
        group = sources[name][0]
        for kind in ('review','geometry'):
            key = kind+'_file'
            new = f'{kind}{i}.json'
            shutil.copyfile(group/item[key],out/new)
            item[key] = new
    for relative,path in paths.items():
        dest = out/'mod'/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,dest)
    (out/'errors.json').write_text('{}')
    package(out,title,cfg,projects,hashes)
    brief(out)
    build(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    groups = [args.plan.parent/g for g in plan['groups']]
    reruns = [args.plan.parent/g for g in plan.get('reruns',[])]
    merge(groups,args.out,plan['title'],plan['outfits'],reruns)
