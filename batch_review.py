"""Local triage list and optional interactive comparisons of two completed runs."""
import argparse
from collections import Counter
from html import escape
import json
from geometry import stress_pose
from pathlib import Path
from assets import ROOT, fixture, pose_defaults, project, source_identity, weights
from cassandra import pack
from shared_fit import review_findings
from stage1 import files


def peaks(path):
    """One pass over the saved views. Keep stress peaks separate."""
    highest = [(0.,'',''),(0.,'','')]
    for pose,views in json.loads(path.read_text()).items():
        stress = int(stress_pose(pose))
        for angle,versions in views.items():
            parts = list(versions['fit'].values())
            area = sum(p['area'] for p in parts)
            percent = 100*sum(p['near'] for p in parts)/max(1,area)
            if percent>highest[stress][0]:
                piece = max(versions['fit'],key=lambda k:versions['fit'][k]['near'])
                highest[stress] = percent,pose+' · '+angle,piece
    return highest


def worst_case(path):
    return peaks(path)[0][:2]


def inspection(item):
    views = set()
    for entry in item['fit'].values():
        if 'upper_bands' in entry:
            views.add('Upper strap from above')
        if 'overhang' in entry:
            views.add('Waist panel from below')
        if 'rear_waist' in entry:
            views.add('Waistband from above and behind')
        if 'rear_belt' in entry:
            views.add('Stacked waist straps at low and high weight')
        if 'inner_band' in entry:
            views.add('Tucked waistband under the outer layer')
        for axis,trial in entry.get('layers',{}).items():
            if trial['accepted']:
                views.add('Collar from above' if axis=='3' else 'Hip layers from the side')
        contacts = entry.get('exterior',{}).get('contacts',{})
        if 'side_band' in contacts:
            views.add('Side strap')
        if 'drape' in contacts:
            views.add('Hem from the side')
    return sorted(views)


def viewer(out,source,item,baseline,file,inputs):
    if source_identity(item['source'])!=source_identity(baseline['source']):
        raise ValueError('Transfer inputs differ')
    changed = item['zaps']!=baseline['zaps'] or item['visible']!=baseline['visible']
    # Explicitly override even the hidden linked zaps in the old OSP.
    node,_ = files(out/'mod',item['output'])
    choices = {s.get('name'):float(s.get('big','0'))>0 for s in node.findall('Slider')
               if s.get('zap')=='true'}
    groups = []
    for root,meta in ((source,baseline),(out,item)):
        body,garments = project(meta['output'],root/'mod',{},choices=choices)
        groups.append({m.name:m for m in garments})
    cfg = fixture('inputs.json')
    if body is None or item['source'].get('partial_source'):
        # The fitting reference is external and must never be written into the accessory.
        from stage1 import convert_body
        hashes = {}
        reference,_ = project(cfg['reference'],Path(cfg['mods_root']),hashes)
        entry = item['source'].get('partial_source') or item['source']['body_source']
        original,_ = project(entry,Path(cfg['mods_root']),hashes)
        if any(inputs.get(key)!=value for key,value in hashes.items()):
            raise ValueError('Standalone body reference changed since conversion')
        body = convert_body(reference,original)
        item = {**item,'shapes':{**item['shapes'],body.name:dict(double=False)}}
    defaults = pose_defaults(node)
    poses = [weights(c,a,t,defaults) for c in cfg['cases'] for a in (0,1) for t in (0,1)]
    poses += [weights(c,a,-1,defaults) for c in cfg['cases'][:2] for a in (0,1)]
    parts = []
    colors = [[96,159,225],[66,193,183],[223,171,82],[172,141,230],[126,195,224]]
    for i,name in enumerate([body.name,*item['visible']]):
        models = [body] if not i else [g[name] for g in groups]
        m = models[0]
        if i and not (m.faces[m.active]==models[1].faces[models[1].active]).all():
            raise ValueError('Visible triangles differ')
        frames = [[pack(p.pose(w)) for w in poses] for p in models]
        parts.append(dict(name=name if i else 'Body',rgb=colors[i%len(colors)],frames=frames,
                          faces=pack(m.faces[m.active],'<u2'),active=None,rest=pack(m.vertices),
                          zaps=m.zaps,double=item['shapes'][name]['double']))
    template = (ROOT/'stage1_view.html').read_text(encoding='utf8')
    template = template.replace('Cassandra uses a binary texture cutout.','Texture transparency is omitted.')
    data = dict(parts=parts,batch=' · '.join(inspection(item)+item['flags']) or 'Check coverage from multiple angles.',
                previous='fit' in baseline,strap=any('bridge' in r for r in item['fit'].values()))
    if changed:
        data['batch'] = 'Previous zap selections differed. Both views use the current choices. '+data['batch']
    data = json.dumps(data,separators=(',',':')).replace('<',r'\u003c')
    html = template.replace('OUTFIT',escape(item['source']['slider_set'])).replace('/*MODEL*/',data)
    file.write_text(html,encoding='utf8')


def build(out,source=None,views=None):
    report = json.loads((out/'build.json').read_text())
    if views is not None and (not source or any(i<1 or i>len(report['projects']) for i in views)):
        raise ValueError('Viewer IDs require a comparison run and valid project numbers')
    if source:
        transfer = json.loads((source/'build.json').read_text())
        def sources(data):
            return {k:v for k,v in data['inputs'].items() if not k.endswith('/BuildSelection.xml')}
        # BodySlide can rewrite its global selections between runs. Compare
        # each project's effective selections in viewer() instead.
        if sources(transfer)!=sources(report):
            raise ValueError('Inputs differ')
    rows = []
    for i,(name,item) in enumerate(report['projects'].items(),1):
        if source and (views is None or i in views):
            file = out/f'project{i}.html'
            viewer(out,source,item,transfer['projects'][name],file,report['inputs'])
            link = f'<a href="{file.name}">{escape(name)}</a>'
        else:
            link = escape(name)
        metrics = item['review']
        flags,notes = review_findings(item,out/item['review_file'])
        info = inspection(item)+notes
        for r in item['fit'].values():
            band = r.get('bridge',{})
            if band and 'skipped' not in band:
                scores = band['front_percent'].values()
                info.append('Strap · minimum front visibility %.1f%% → %.1f%%' %
                            tuple(map(min,zip(*scores))))
        if 'layer_review' in item:
            lr = item['layer_review']
            info.append(f"Layer order · mean {lr['mean']['transfer']:.2f}% → {lr['mean']['fit']:.2f}%, "
                        f"worst {lr['worst']['pose']} {lr['worst']['view']} ({lr['worst']['fit']:.1f}%)")
        peak,pose = worst_case(out/item['review_file'])
        status = '<br>'.join(map(escape,flags)) or 'Spot check'
        if info:
            status += '<details><summary>Info</summary>'+('<br>'.join(map(escape,info)))+'</details>'
        if 'geometry_file' in item:
            status += '<details><summary>Geometry peaks</summary>'
            status += f'<a href="{escape(item["geometry_file"])}">Per-pose measurements</a>'
            for group,events in item['geometry'].items():
                for key,event in events.items():
                    value = event['value']
                    size = f'{value:.3f}u' if key in ('edge','seam') else str(value)
                    status += '<br>'+escape(f"{group} · {key} {size} · {event['piece']} · {event['pose']}")
            status += '</details>'
        if 'review_deep' in item and item['review_deep']:
            deep_parts = ', '.join(f'{k} {v[2]:+.2f} pp' for k,v in sorted(item['review_deep'].items()))
            status += '<details><summary>Deep occlusion (reporting only)</summary>'
            status += escape(deep_parts)
            status += '</details>'
        if 'pass_diagnostics' in item and item['pass_diagnostics']:
            diag_parts = '; '.join(f"{k}: {v.get('reason','')}" for k,v in sorted(item['pass_diagnostics'].items()) if v.get('reason'))
            if diag_parts:
                status += '<details><summary>Pass diagnostics</summary>'
                status += escape(diag_parts)
                status += '</details>'
        cells = ''.join(f'<td>{metrics[key][0]:.2f} → <b>{metrics[key][2]:.2f}</b></td>'
                        for key in ('preset','loss','growth'))
        row = f'<tr><td>#{i} · {link}</td>{cells}<td>{status}</td></tr>'
        rows.append((bool(flags),0. if item.get('body_state')=='hidden' else peak,row))
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Batch review</title><style>
body{font:16px/1.5 Segoe UI,sans-serif;background:#edf2f5;color:#173247;margin:4% auto;width:92%;max-width:1280px}
h1{letter-spacing:-1px}a,b{color:#11665d}table{background:white;width:100%;border-collapse:collapse}
th,td{text-align:left;padding:14px;border-bottom:1px solid #c8d5de}th{background:#173247;color:white}
td:nth-child(n+2){white-space:nowrap}td:last-child{white-space:normal;color:#875411}
details{font-size:14px;color:#415866}summary{color:#11665d;cursor:pointer;font-weight:600}
p{max-width:84ch}input{padding:9px;width:24em;border:1px solid #bccfda;border-radius:4px;margin-bottom:14px}
</style><h1>Batch review</h1>
<p>Each pair shows transfer → shared fit. Lower percentages mean less projected garment area covered by skin within two mesh units. Check the silhouette as well. Buried pieces can score well.</p>
<p>Strap visibility compares the center section before and after the strap pass across full-gain presets. Higher is better. These front views check skin occlusion at any depth. Open a project for the saved comparison when available.</p>
<p>Review flags come first, then higher single-view scores. Outfits are flagged only when the fit is worse than transfer, unfitted, or out of layer order (more than 5% or 2 pp worse than transfer). Armors whose active plugins hide the body in game skip skin flags. High scores that did not worsen and process notes appear under Info. A change in one view is measured in percentage points (pp).</p>
<p>Growth labels use fractions of 100%. Preset labels list the profile index starting at zero, actor weight and gain. For growth checks, use PlusOnBaphomet at full weight and gain in BodySlide. The offline previews cover preset blends only.</p>
<p>Geometry details are advisory. Peaks show edge excess beyond the allowance and seam gap increases in mesh units, or counts of newly folded and stretched triangles for a single piece and pose. Stress covers growth above 100% and combination checks. Check exposure before deciding whether to change a fit.</p>
<p>Deep occlusion deltas (skin more than 2 mesh units in front of garment) are reporting-only and never trigger corrections or review queue entries.</p>
<input aria-label="Filter projects" placeholder="Filter projects or flags" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())">
<table><thead><tr><th>Project</th><th>Presets (%)</th><th>Loss (%)</th><th>Growth (%)</th><th>Review</th></tr></thead><tbody>"""
    html += ''.join(r for _,_,r in sorted(rows,reverse=True))
    (out/'index.html').write_text(html+'</tbody></table></html>',encoding='utf8')


def triage(item,path):
    """Rank actionable signals separately from visual reminders."""
    reasons,_ = review_findings(item,path)
    fixes = []
    for name,detail in item['fit'].items():
        for kind,events in [('upper strap',detail.get('upper_bands',[])),
                            ('overhang',[detail['overhang']] if 'overhang' in detail else [])]:
            for event in events:
                if event['accepted']:
                    fixes.append(kind)
    (peak,pose,piece),(extreme,stress,stress_piece) = peaks(path)
    extra = f'{stress} {extreme:.1f}% ({stress_piece})' if extreme>5 and item.get('body_state')!='hidden' else None
    return reasons,fixes,peak,extra


def reason_group(reason):
    if reason.startswith('Layer order '):
        return 'Layer order'
    if reason.startswith('growth/'):
        return reason.split('/')[1]
    if reason.startswith(('preset/','loss/')):
        return reason.split('/')[0]
    if reason.startswith(('Inspect ','preset ','growth ')):
        return reason.split()[0]
    return reason.split(' (')[0]


def brief(out,limit=5,select=None):
    """Keep the console bounded and the full review queue on disk."""
    path = out/'build.json'
    projects = (json.loads(path.read_text())['projects'] if path.exists()
                else json.loads((out/'progress.json').read_text()))
    errors = json.loads((out/'errors.json').read_text())
    rows,fixes,groups = [],Counter(),Counter()
    alpha = 0
    states = Counter()
    for i,(name,item) in enumerate(projects.items(),1):
        if 'review' not in item:
            raise ValueError('Brief review requires a fitted run')
        reasons,edits,peak,stress = triage(item,out/item['review_file'])
        _,notes = review_findings(item,out/item['review_file'])
        has_alpha = 'Texture transparency not scored' in notes or 'Texture transparency not scored' in item.get('flags',())
        alpha += has_alpha
        state = item.get('body_state','unknown')
        states[state] += 1
        fixes.update(edits)
        groups.update(sorted({reason_group(r) for r in reasons}))
        rows.append(dict(id=i,name=name,reasons=reasons,notes=notes,repairs=edits,peak=round(peak,3),
                         stress=stress,alpha=has_alpha,body_state=state))
        if 'layer_review' in item:
            rows[-1]['layer_review'] = item['layer_review']
        if 'geometry' in item:
            rows[-1].update(geometry=item['geometry'],geometry_file=item['geometry_file'])
        if 'review_deep' in item:
            rows[-1]['deep_delta'] = item['review_deep']
        if 'pass_diagnostics' in item:
            rows[-1]['pass_diagnostics'] = item['pass_diagnostics']
    queue = sorted((r for r in rows if r['reasons']),key=lambda r:-r['peak'])
    (out/'triage.json').write_text(json.dumps(dict(errors=errors,projects=rows),indent=2))
    selected = [r['id'] for r in queue] if select is None else list(dict.fromkeys(select))
    if any(i<1 or i>len(rows) for i in selected):
        raise ValueError('Unknown project number')
    manifest = out/('review_queue.json' if select is None else 'selected.json')
    entries = [projects[rows[i-1]['name']]['source'] for i in selected]
    manifest.write_text(json.dumps(dict(outfits=entries),indent=2))
    stress_only = sum(bool(r['stress']) and not r['reasons'] for r in rows)
    unused_note = f" | {states['unused']} unused" if states['unused'] else ''
    print(f'{len(rows)} fitted | {len(errors)} errors | {len(queue)} review | {stress_only} stress only | {alpha} with unscored alpha{unused_note}')
    if fixes:
        print('Local repairs  '+', '.join(f'{k} {n}' for k,n in fixes.most_common()))
    if groups:
        print('Review groups  '+', '.join(f'{k} {n}' for k,n in groups.most_common(6)))
    for name,err in list(errors.items())[:limit]:
        print(f'ERROR {name[:80]}  {err[:120]}')
    for r in queue[:max(0,limit-len(errors))]:
        print(f"#{r['id']} {r['name'][:80]}  {' | '.join(r['reasons'][:3])[:150]}")
    if select is not None:
        print(f'{len(entries)} selected in {manifest.name}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('source',type=Path,nargs='?')
    parser.add_argument('--brief',action='store_true')
    parser.add_argument('--limit',type=int,default=5)
    parser.add_argument('--select',type=int,nargs='+')
    parser.add_argument('--views',type=int,nargs='+',help='Build comparison viewers only for these IDs')
    args = parser.parse_args()
    if args.brief or args.select:
        if args.limit<0 or args.source or args.views:
            parser.error('Brief mode requires a nonnegative limit and only one run')
        brief(args.out,args.limit,args.select)
    else:
        build(args.out,args.source,args.views)
