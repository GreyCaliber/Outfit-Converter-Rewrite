"""Run bounded groups of BodySlide projects, with isolated progress and tracebacks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree.ElementTree import ParseError


def run_group(job):
    dest,entries,prefix = job
    manifest = dest.with_suffix('.json')
    manifest.write_text(json.dumps(dict(outfits=entries),indent=2),encoding='utf8')
    env = dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with dest.with_suffix('.log').open('x',encoding='utf8') as log:
        result = subprocess.run([sys.executable,'-B',__file__,str(manifest),'--prefix',prefix,
                                 '--worker'],stdout=log,stderr=subprocess.STDOUT,env=env)
    print(dest.name,result.returncode,flush=True)
    return result.returncode


def group_path(root,index,entries,prefix):
    """Reuse only finished chunks. Keep interrupted attempts for diagnosis."""
    stem = f'group{index:03}'
    for attempt in range(1,1000):
        dest = root/(stem if attempt==1 else f'{stem}_try{attempt}')
        if not any(p.exists() for p in (dest,dest.with_suffix('.json'),dest.with_suffix('.log'))):
            return dest,False
        if not (dest/'triage.json').is_file() or not (dest/'inputs.json').is_file():
            continue
        from assets import fixture
        from pack_merge import collect,check_inputs
        try:
            projects,hashes,_ = collect([dest])
            items = [item for _,item in projects.values()]
            if [i['source'] for i in items]!=entries:
                continue
            if any(i['output']['slider_set']!=prefix+i['source']['slider_set'] for i in items):
                continue
            check_inputs(Path(fixture('inputs.json')['mods_root']),hashes,projects)
        except (OSError,ValueError,KeyError,ParseError):
            # An interrupted write can leave partial JSON, XML or project data.
            continue
        return dest,True
    raise ValueError(f'Too many attempts for {stem}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--prefix',required=True)
    parser.add_argument('--jobs',type=int,choices=range(1,5),default=2)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    opts = parser.parse_args()
    if not opts.prefix.strip() or any(ch in opts.prefix for ch in '<>:"/\\|?*'):
        parser.error('--prefix must be a nonempty Windows filename prefix')
    entries = json.loads(opts.manifest.read_text(encoding='utf-8-sig'))['outfits']
    if not entries:
        parser.error('No outfits in manifest')
    root = opts.manifest.with_suffix('')
    if opts.worker:
        from batch import run
        run(entries,root,brief=True,prefix=opts.prefix,split_sets=True,package_run=False)
        return
    root.mkdir(exist_ok=opts.resume)
    jobs,groups = [],[]
    for i in range(0,len(entries),8):
        chunk = entries[i:i+8]
        dest,done = group_path(root,i//8+1,chunk,opts.prefix)
        groups.append(dest.name)
        if not done:
            jobs.append((dest,chunk,opts.prefix))
    with ThreadPoolExecutor(max_workers=opts.jobs) as pool:
        failed = sum(code!=0 for code in pool.map(run_group,jobs))
    if failed:
        raise SystemExit(f'{failed} groups had errors. Check group logs and errors.json.')
    plan = dict(groups=groups,title=opts.prefix+'Preview',outfits=entries)
    (root/'plan.json').write_text(json.dumps(plan,indent=2))


if __name__=='__main__':
    main()
