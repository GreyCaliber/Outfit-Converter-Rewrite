"""Discover original BodySlide sets, build isolated packs, and enable verified mods."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree
from assets import ROOT, fixture, project, clean_data, NifFile
from pack_merge import merge, read

BS = Path('CalienteTools/BodySlide')
PREFIX = '[NoDelete] DV '
FULL = dict(osp=(Path('CBBE 3BA')/BS/'SliderSets/SE 3BBB Amazing.osp').as_posix(),
            slider_set='CBBE 3BBB Body Amazing',target='3BA')
MARKER = 'dv-rewrite.json'
FIRST_PERSON = 'First-person project, keep original'
EXTREMITY_ONLY = 'Hand or foot only'


def coverage(vertices,reference):
    """Test physical coverage before zaps, independent of vertex numbering."""
    dist = cKDTree(vertices).query(reference)[0]
    if np.mean(cKDTree(reference).query(vertices)[0]>3) > .05:
        raise ValueError('Body does not align with the reference')
    if np.mean(dist>3) < .03 and np.ptp(vertices[:,2])>90:
        return 'full'
    return 'partial'


def component(name):
    if not name or name in ('.','..') or re.search(r'[<>:"/\\|?*\x00-\x1f]',name) or name.endswith((' ','.')):
        raise ValueError(f'Invalid filename {name!r}')
    return name


def native_parts(node,parts):
    """Identify embedded extremities in otherwise standalone glove/boot sets."""
    labels = {s.get('target'):s.text or '' for s in node.findall('Shape')}
    keep = []
    for m in parts:
        label = labels[m.name]
        if not re.search('hand|feet|foot',label,re.I):
            continue
        x,_,z = m.vertices.T
        if re.search('hand',label,re.I):
            local = abs(x).min()>19 and 50<z.min() and z.max()<81
        else:
            local = abs(x).max()<25 and -25<z.min() and z.max()<16
        if local:
            keep.append(m.name)
        elif re.search('hands?|feet',label,re.I):
            raise ValueError('Unrecognized hand or foot geometry')
    if keep and len(keep)==len(parts):
        raise ValueError(EXTREMITY_ONLY)
    return keep


def body_labels(node,parts,ref,source):
    """Recognize cloth named 'body' without treating a skin fragment as armor."""
    labels = {s.get('target'):s.text for s in node.findall('Shape')}
    candidates = [m for m in parts if 'body' in labels[m.name].casefold()]
    if not candidates:
        return []
    keep = []
    tree = cKDTree(ref.vertices)
    with NifFile(str(source)) as nif:
        shapes = {sh.name:sh for sh in nif.shapes}
        for m in candidates:
            label = labels[m.name]
            texture = (shapes[label].shader.textures.get('Diffuse') or '').lower()
            if not texture and label.lower().startswith('virtual'):
                keep.append(m.name)
                continue
            if (not texture or re.search('femalebody|malebody|skin|naked',texture)
                    or np.mean(tree.query(m.vertices)[0]<.03)>.25):
                raise ValueError(f'Unconfirmed embedded body: {label}')
    return keep


def classify(mods,osp,node,ref):
    name = node.attrib['name']
    if re.search(r'1st(?:[ _-]*p|$|[\W_])|first[ _-]*person',
                 ' '.join([name,node.findtext('OutputPath',''),node.findtext('OutputFile','')]),re.I):
        raise ValueError(FIRST_PERSON)
    if re.search(r'himbo|bhunp|unpb|(?:^|\W)ube\b',name,re.I):
        raise ValueError('Unsupported body family')
    entry = dict(osp=osp.relative_to(mods).as_posix(),slider_set=name)
    shapes = node.findall('Shape')
    bodies = [s for s in shapes if s.get('target') in ('3BA','3BBB','CBBE','BaseShapeHR','BaseShape')
              or s.text in ('CBBE','3BA','3BBB')]
    if len(bodies)>1:
        raise ValueError('Ambiguous body targets')
    if not bodies:
        if not re.search('3ba|3bbb|cbbe',name+' '+entry['osp'],re.I):
            raise ValueError('No identifiable compatible body source')
        if len(shapes)==1 and re.fullmatch('hands?|feet|foot',shapes[0].text or '',re.I):
            raise ValueError(EXTREMITY_ONLY)
        entry['body_source'] = FULL
    else:
        target = bodies[0].attrib['target']
        if target not in ('3BA','3BBB'):
            entry['body_target'] = target
    nif = component(node.findtext('SourceFile'))
    folder = Path(node.findtext('DataFolder'))
    if folder.anchor or not folder.parts:
        raise ValueError('Expected a relative ShapeData folder')
    for part in folder.parts:
        component(part)
    removed = clean_data(node)
    if removed:
        entry['empty_data'] = removed
    data = node.findall('Slider/Data')
    if any(not d.text or '\\' not in d.text for d in data):
        raise ValueError('Missing or incomplete slider data reference')
    local = {component(d.text.split('\\')[0]) for d in data if d.get('local')=='true'}
    if len(local)!=1:
        raise ValueError(f'Expected one local OSD, found {len(local)}')
    osd, = local
    if not nif.lower().endswith('.nif') or not osd.lower().endswith('.osd'):
        raise ValueError('Unsupported ShapeData files')
    path = Path(node.findtext('OutputPath'))/component(node.findtext('OutputFile'))
    if path.anchor or '..' in path.parts:
        raise ValueError('Invalid game destination')
    recovered = {}
    body,parts = project(entry,mods,{},invalid_rows={},recovered=recovered)
    if recovered:
        entry['recovered_osds'] = recovered
    if not parts:
        raise ValueError('Body only')
    if body is None:
        keep = native_parts(node,parts)
        keep.extend(body_labels(node,parts,ref,osp.parents[1]/'ShapeData'/folder/nif))
        if len(keep)==len(parts):
            raise ValueError('No wearable parts')
        if keep:
            entry['native_parts'] = keep
    if body is not None and coverage(body.vertices,ref.vertices)=='partial':
        if entry.get('body_target') and not re.search('cbbe',name+' '+str(bodies[0].text),re.I):
            raise ValueError('Cannot identify partial body family')
        entry['partial_source'] = FULL
    return entry,(name.casefold(),path.as_posix().casefold(),nif.casefold(),
                  (folder.name+'/'+osd).casefold(),(folder.name+'/'+nif).casefold())


def discover(mods,source,ref):
    folder = source/BS/'SliderSets'
    if source.parent!=mods or source.name.casefold().startswith(PREFIX.casefold()) or (source/MARKER).exists():
        raise ValueError('Choose an original mod folder directly under '+str(mods))
    found,skipped = [],[]
    for osp in sorted(folder.glob('*.osp')):
        try:
            nodes = ET.parse(osp).findall('SliderSet')
            if not nodes:
                raise ValueError('No SliderSet')
        except Exception as exc:
            skipped.append([osp.name,str(exc)])
            continue
        for node in nodes:
            try:
                found.append(classify(mods,osp,node,ref))
            except Exception as exc:
                skipped.append([node.get('name',osp.name),str(exc)])
    names = Counter(keys[0] for _,keys in found)
    unique = []
    for entry,keys in found:
        if names[keys[0]]>1:
            skipped.append([entry['slider_set'],'Duplicate BodySlide project name'])
        else:
            unique.append((entry,keys))
    counts = Counter((i,key) for _,keys in unique for i,key in enumerate(keys))
    entries = []
    for entry,keys in unique:
        if counts[1,keys[1]]>1:
            entry['variant_output'] = keys[1]
        if counts[2,keys[2]]>1:
            entry['unique_osp'] = True
        if any(counts[i,keys[i]]>1 for i in (3,4)):
            entry['unique_folder'] = True
        entries.append(entry)
    return entries,skipped


def profile(mods):
    ini = (mods.parent/'ModOrganizer.ini').read_text(encoding='utf-8-sig')
    match = re.search(r'^selected_profile=@ByteArray\((.+)\)\s*$',ini,re.M)
    if not match:
        raise ValueError('Cannot resolve active MO2 profile')
    return mods.parent/'profiles'/component(match[1])/'modlist.txt'


def enabled(blob,name):
    encoding = 'utf-8-sig' if blob.startswith(b'\xef\xbb\xbf') else 'utf-8'
    lines = blob.decode(encoding).splitlines(keepends=True)
    rows = [s for s in lines if not (s[:1] in ('+','-','*') and s[1:].rstrip('\r\n').casefold()==name.casefold())]
    i = next((i for i,s in enumerate(rows) if s.startswith(('+','-','*'))),len(rows))
    newline = '\r\n' if b'\r\n' in blob else '\n'
    if i and not rows[i-1].endswith('\n'):
        rows[i-1] += newline
    rows.insert(i,'+'+name+newline)
    return ''.join(rows).encode(encoding)


def running():
    tasklist = Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
    result = subprocess.check_output([str(tasklist),'/FI','IMAGENAME eq ModOrganizer.exe','/FO','CSV','/NH'])
    return b'modorganizer.exe' in result.lower()


def hashes(folder):
    return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob('*') if p.is_file()}


def install(mods,source,ready,modlist):
    name = component(PREFIX+source.name.removeprefix('[NoDelete] '))
    dest = mods/name
    if dest.exists():
        if dest.is_symlink() or dest.resolve()!=dest or not (dest/MARKER).is_file():
            raise ValueError(f'Existing mod is not managed by Rewrite: {dest}')
        previous = read(dest/MARKER)
        actual = hashes(dest)
        actual.pop(MARKER)
        actual.pop('meta.ini',None)
        if previous['source']!=source.name or actual!=previous['files']:
            raise ValueError('Existing output changed. Keeping your files intact.')
    if running():
        raise ValueError('Close MO2 and drop the report folder onto Convert Outfits.bat to install')
    before = modlist.read_bytes()
    backup = ready/'modlist.before.txt'
    backup.write_bytes(before)
    manifest = hashes(ready/'mod')
    if dest.exists() and not previous['files'].keys()<=manifest.keys():
        raise ValueError('Update would remove previous projects. Existing mod was preserved.')
    if not manifest or any((mods.parent/'overwrite'/p).is_file() for p in manifest):
        raise ValueError('Empty package or Overwrite conflict')
    with tempfile.TemporaryDirectory(dir=mods.parent,prefix='dv-stage-') as temp:
        stage = Path(temp)/'package'
        shutil.copytree(ready/'mod',stage)
        if hashes(stage)!=manifest:
            raise ValueError('Staged files changed')
        (stage/MARKER).write_text(json.dumps(dict(source=source.name,files=manifest),indent=2))
        if (dest/'meta.ini').is_file():
            shutil.copy2(dest/'meta.ini',stage/'meta.ini')
        pending = Path(temp)/'modlist.txt'
        pending.write_bytes(enabled(before,name))
        if running() or profile(mods)!=modlist or modlist.read_bytes()!=before:
            raise ValueError('MO2 state changed during installation')
        old = ready/'previous-mod'
        replaced = dest.exists()
        if replaced:
            dest.rename(old)
        moved = False
        try:
            stage.rename(dest)
            moved = True
            os.replace(pending,modlist)
        except BaseException:
            if moved:
                dest.rename(stage)
            if replaced:
                old.rename(dest)
            raise
    print('Enabled above Overwrite:',name,flush=True)


def report_scan(run,source,entries,skipped):
    (run/'skipped.json').write_text(json.dumps(skipped,indent=2))
    issues = [[name,reason] for name,reason in skipped if reason not in (FIRST_PERSON,EXTREMITY_ONLY)]
    (run/'issues.json').write_text(json.dumps(issues,indent=2))
    repairs = {e['slider_set']:{k:e[k] for k in ('empty_data','recovered_osds') if e.get(k)}
               for e in entries if e.get('empty_data') or e.get('recovered_osds')}
    (run/'repairs.json').write_text(json.dumps(repairs,indent=2))
    print(f'{source.name} | {len(entries)} eligible | {len(skipped)-len(issues)} keep original | '
          f'{len(issues)} need attention | {len(repairs)} automatic repairs',flush=True)
    for name,reason in issues[:5]:
        print('  Skip',name,reason,flush=True)


def convert_folder(mods,source,ref,options,run):
    entries,skipped = discover(mods,source,ref)
    report_scan(run,source,entries,skipped)
    if not entries:
        if skipped and all(reason in (FIRST_PERSON,EXTREMITY_ONLY) for _,reason in skipped):
            print('Only original first-person or extremity projects. Nothing to install.')
            return
        raise ValueError('No eligible projects. See skipped.json and check the mod folder.')
    manifest = run/'pack.json'
    prefix = 'DV '+hashlib.sha256(source.name.casefold().encode()).hexdigest()[:8]+' - '
    variants = {}
    for entry in entries:
        if 'variant_output' in entry:
            variants.setdefault(entry['variant_output'],[]).append(prefix+entry['slider_set'])
    (run/'variants.json').write_text(json.dumps(variants,indent=2))
    if variants:
        print(f'{len(variants)} shared outputs. Choose one project per output in BodySlide. See variants.json.',flush=True)
    if options.resume_run:
        if read(manifest)!=dict(source=source.name,outfits=entries):
            raise ValueError('Source or project selection changed. Start a fresh run.')
    else:
        manifest.write_text(json.dumps(dict(source=source.name,outfits=entries),indent=2))
    if options.scan:
        return
    order = profile(mods)
    command = [sys.executable,'-B',str(ROOT/'pack_run.py'),str(manifest),'--prefix',prefix,
               '--jobs',str(options.jobs)]
    subprocess.run(command+(['--resume'] if options.resume_run else []),check=True)
    groups = [run/'pack'/g for g in read(run/'pack/plan.json')['groups']]
    ready = run/('ready_'+datetime.now().strftime('%H%M%S_%f'))
    title = 'DV '+source.name.removeprefix('[NoDelete] ')
    merge(groups,ready,title,entries)
    print('Review:',ready/'index.html',flush=True)
    if not options.offline:
        install(mods,source,ready,order)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='*',type=Path)
    parser.add_argument('--scan',action='store_true',help='Only discover projects')
    parser.add_argument('--offline',action='store_true',help='Build without installing')
    parser.add_argument('--resume-run',type=Path,help='Resume one previous drop report folder')
    parser.add_argument('--jobs',type=int,choices=range(1,5),default=2)
    opts = parser.parse_args()
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root']).resolve()
    if len(opts.folders)==1 and not opts.resume_run:
        candidate = opts.folders[0].resolve()
        if candidate.parent==ROOT/'reports' and candidate.name.startswith('drop_'):
            opts.resume_run = candidate
            opts.folders = []
    if opts.resume_run:
        run = opts.resume_run.resolve()
        if opts.folders or run.parent!=ROOT/'reports' or not run.name.startswith('drop_'):
            parser.error('Resume requires only one drop report directory')
        opts.folders = [mods/component(read(run/'pack.json')['source'])]
    if not opts.folders:
        parser.error('Drag one or more original MO2 mod folders onto Convert Outfits.bat')
    ref,_ = project(cfg['reference'],mods,{})
    failed = 0
    for source in dict.fromkeys(p.resolve() for p in opts.folders):
        if not opts.resume_run:
            run = ROOT/'reports'/datetime.now().strftime('drop_%Y%m%d_%H%M%S_%f')
            run.mkdir(parents=True)
        print('Report:',run,flush=True)
        try:
            convert_folder(mods,source,ref,opts,run)
        except Exception as exc:
            import traceback
            (run/'failure.txt').write_text(traceback.format_exc(),encoding='utf8')
            print('FAILED:',source,exc,flush=True)
            failed += 1
    if failed:
        raise SystemExit(f'{failed} mod(s) failed. See the individual report directories.')


if __name__=='__main__':
    main()
