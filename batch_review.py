"""Local triage list and optional interactive comparisons of two completed runs."""
from html import escape
import json
from pathlib import Path
import sys
from assets import ROOT, fixture, project, weights
from cassandra import pack
from stage1 import files


def worst_case(path):
    highest = (0.,'')
    for pose,views in json.loads(path.read_text()).items():
        for angle,versions in views.items():
            parts = list(versions['fit'].values())
            area = sum(p['area'] for p in parts)
            percent = 100*sum(p['near'] for p in parts)/max(1,area)
            if percent>highest[0]:
                highest = percent,pose+' · '+angle
    return highest


def inspection(item):
    views = set()
    for entry in item['fit'].values():
        if 'rear_waist' in entry:
            views.add('Waistband from above and behind')
        if 'rear_belt' in entry:
            views.add('Stacked waist straps at low and high weight')
        for axis,trial in entry.get('layers',{}).items():
            if trial['accepted']:
                views.add('Collar from above' if axis=='3' else 'Hip layers from the side')
        contacts = entry.get('exterior',{}).get('contacts',{})
        if 'side_band' in contacts:
            views.add('Side strap')
        if 'drape' in contacts:
            views.add('Hem from the side')
    return sorted(views)


def viewer(out,source,item,baseline,file):
    if item['source']!=baseline['source']:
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
    poses = [weights(c,a,t) for c in cfg['cases'] for a in (0,1) for t in (0,1)]
    poses += [weights(c,a,-1) for c in cfg['cases'][:2] for a in (0,1)]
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


def build(out,source=None):
    report = json.loads((out/'build.json').read_text())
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
        if source:
            file = out/f'project{i}.html'
            viewer(out,source,item,transfer['projects'][name],file)
            link = f'<a href="{file.name}">{escape(name)}</a>'
        else:
            link = escape(name)
        metrics = item['review']
        flags = inspection(item)+item['flags']
        for r in item['fit'].values():
            band = r.get('bridge',{})
            if band and 'skipped' not in band:
                scores = band['front_percent'].values()
                flags.append('Strap · minimum front visibility %.1f%% → %.1f%%' %
                             tuple(map(min,zip(*scores))))
        if metrics['preset'][2]>1:
            flags.append('Preset coverage')
        if metrics['growth'][2]>5:
            flags.append('Growth coverage')
        peak,pose = worst_case(out/item['review_file'])
        if peak>5:
            flags.append(f'Peak {peak:.1f}% · {pose}')
        status = '<br>'.join(map(escape,flags)) or 'Spot check'
        cells = ''.join(f'<td>{metrics[key][0]:.2f} → <b>{metrics[key][2]:.2f}</b></td>'
                        for key in ('preset','loss','growth'))
        row = f'<tr><td>{link}</td>{cells}<td>{status}</td></tr>'
        rows.append((bool(flags),peak,row))
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Batch review</title><style>
body{font:16px/1.5 Segoe UI,sans-serif;background:#edf2f5;color:#173247;margin:4% auto;width:92%;max-width:1280px}
h1{letter-spacing:-1px}a,b{color:#11665d}table{background:white;width:100%;border-collapse:collapse}
th,td{text-align:left;padding:14px;border-bottom:1px solid #c8d5de}th{background:#173247;color:white}
td:nth-child(n+2){white-space:nowrap}td:last-child{white-space:normal;color:#875411}
p{max-width:84ch}input{padding:9px;width:24em;border:1px solid #bccfda;border-radius:4px;margin-bottom:14px}
</style><h1>Batch review</h1>
<p>Each pair shows transfer → shared fit. Lower percentages mean less projected garment area covered by skin within two mesh units. Check the silhouette as well. Buried pieces can score well.</p>
<p>Strap visibility compares the center section before and after the strap pass across full-gain presets. Higher is better. These front views check skin occlusion at any depth. Open a project for the saved comparison when available.</p>
<p>Review flags come first, then higher single-view scores. Inspect preset averages above 1% and growth averages or individual views above 5%. A change in one view is measured in percentage points (pp).</p>
<p>Growth labels use fractions of 100%. Preset labels list the profile index starting at zero, actor weight and gain. For growth checks, use PlusOnBaphomet at full weight and gain in BodySlide. The offline previews cover preset blends only.</p>
<input aria-label="Filter projects" placeholder="Filter projects or flags" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())">
<table><thead><tr><th>Project</th><th>Presets (%)</th><th>Loss (%)</th><th>Growth (%)</th><th>Review</th></tr></thead><tbody>"""
    html += ''.join(r for _,_,r in sorted(rows,reverse=True))
    (out/'index.html').write_text(html+'</tbody></table></html>',encoding='utf8')


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
