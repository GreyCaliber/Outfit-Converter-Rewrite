const fs = require('node:fs');
const path = require('node:path');
const express = require('express');
const {
  loadFixture,
  weights,
  getBatchProjects,
  buildStage1ProjectModel,
  buildImperialModel,
  buildExteriorModel,
  buildInspectorData,
  runVisibilityScorer,
} = require('./lib/mesh-engine');

const app = express();
const PORT = Number(process.env.PORT) || 3000;
const HOST = process.env.HOST || '0.0.0.0';
const ROOT = __dirname;

app.use(express.json({ limit: '10mb' }));

const htmlCache = new Map();

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function readTemplate(filename) {
  return fs.readFileSync(path.join(ROOT, filename), 'utf8');
}

function renderBatchIndex() {
  if (htmlCache.has('index')) return htmlCache.get('index');

  const projects = getBatchProjects();
  const rows = projects
    .slice()
    .sort((a, b) => b.peak - a.peak)
    .map((p) => {
      const link = `<a href="/project${p.id}.html">${escapeHtml(p.name)}</a>`;
      const cells = ['preset', 'loss', 'growth']
        .map((key) => `<td>${p.review[key][0].toFixed(2)} &rarr; <b>${p.review[key][2].toFixed(2)}</b></td>`)
        .join('');
      const flags = [...p.flags];
      if (p.review.preset[2] > 1) flags.push('Preset coverage');
      if (p.review.growth[2] > 5) flags.push('Growth coverage');
      if (p.peak > 5) flags.push(`Peak ${p.peak.toFixed(1)}% &middot; ${escapeHtml(p.peakPose)}`);
      let status = flags.map(escapeHtml).join('<br>') || 'Spot check';

      status += '<details><summary>Geometry peaks</summary>';
      status += `<a href="/api/projects/${p.id}">Per-pose measurements</a>`;
      for (const [group, events] of Object.entries(p.geometry)) {
        for (const [key, ev] of Object.entries(events)) {
          const size = key === 'edge' || key === 'seam' ? `${ev.value.toFixed(key === 'seam' ? 4 : 3)}u` : String(ev.value);
          status += `<br>${escapeHtml(`${group} · ${key} ${size} · ${ev.piece} · ${ev.pose}`)}`;
        }
      }
      status += '</details>';
      return `<tr><td>#${p.id} &middot; ${link}</td>${cells}<td>${status}</td></tr>`;
    })
    .join('');

  const html = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Batch review · Devourment 3BA</title><style>
body{font:16px/1.5 "Segoe UI",sans-serif;background:#edf2f5;color:#173247;margin:4% auto;width:92%;max-width:1280px}
h1{letter-spacing:-1px;margin-bottom:6px}a,b{color:#11665d}table{background:white;width:100%;border-collapse:collapse}
th,td{text-align:left;padding:14px;border-bottom:1px solid #c8d5de}th{background:#173247;color:white}
td:nth-child(n+2){white-space:nowrap}td:last-child{white-space:normal;color:#875411}
details{font-size:14px;color:#415866}summary{color:#11665d;cursor:pointer;font-weight:600}
p{max-width:84ch}input{padding:9px;width:24em;max-width:100%;border:1px solid #bccfda;border-radius:4px;margin-bottom:14px}
.nav-links{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0 20px}
.nav-links a{text-decoration:none;background:white;border:1px solid #bccfda;border-radius:6px;padding:7px 12px;font-size:14px;font-weight:600}
.nav-links a:hover{background:#13687b;color:white}
</style><h1>Batch review</h1>
<div class="nav-links">
  <a href="/inspector.html">Garment inspector</a>
  <a href="/Light.html">Imperial Light</a>
  <a href="/Medium.html">Imperial Medium</a>
  <a href="/exterior.html">Cassandra exterior fit</a>
</div>
<p>Each pair shows transfer &rarr; shared fit. Lower percentages mean less projected garment area covered by skin within two mesh units. Check the silhouette as well. Buried pieces can score well.</p>
<p>Strap visibility compares the center section before and after the strap pass across full-gain presets. Higher is better. These front views check skin occlusion at any depth. Open a project for the saved comparison when available.</p>
<p>Review flags come first, then higher single-view scores. Inspect preset averages above 1% and growth averages or individual views above 5%. A change in one view is measured in percentage points (pp).</p>
<p>Growth labels use fractions of 100%. Preset labels list the profile index starting at zero, actor weight and gain. For growth checks, use PlusOnBaphomet at full weight and gain in BodySlide. The offline previews cover preset blends only.</p>
<p>Geometry details are advisory. Peaks show edge excess beyond the allowance and seam gap increases in mesh units, or counts of newly folded and stretched triangles for a single piece and pose. Stress covers growth above 100%. Check exposure before deciding whether to change a fit.</p>
<input aria-label="Filter projects" placeholder="Filter projects or flags" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())">
<table><thead><tr><th>Project</th><th>Presets (%)</th><th>Loss (%)</th><th>Growth (%)</th><th>Review</th></tr></thead><tbody>${rows}</tbody></table></html>`;

  htmlCache.set('index', html);
  return html;
}

function renderStage1Project(id) {
  const key = `project-${id}`;
  if (htmlCache.has(key)) return htmlCache.get(key);
  const { title, data } = buildStage1ProjectModel(id);
  const json = JSON.stringify(data).replace(/</g, '\\u003c');
  const html = readTemplate('stage1_view.html')
    .replace('OUTFIT', escapeHtml(title))
    .replace('/*MODEL*/', json);
  htmlCache.set(key, html);
  return html;
}

function renderImperial(variant) {
  const key = `imperial-${variant}`;
  if (htmlCache.has(key)) return htmlCache.get(key);
  const data = buildImperialModel(variant);
  const json = JSON.stringify(data).replace(/</g, '\\u003c');
  const html = readTemplate('imperial_view.html')
    .replace('/*DATA*/', json)
    .replace(/ARMOR/g, escapeHtml(variant));
  htmlCache.set(key, html);
  return html;
}

function renderExterior() {
  if (htmlCache.has('exterior')) return htmlCache.get('exterior');
  const data = buildExteriorModel();
  const json = JSON.stringify(data).replace(/</g, '\\u003c');
  const html = readTemplate('exterior.html').replace('/*MODEL*/', json);
  htmlCache.set('exterior', html);
  return html;
}

function renderInspector() {
  if (htmlCache.has('inspector')) return htmlCache.get('inspector');
  const data = buildInspectorData();
  const json = JSON.stringify(data).replace(/</g, '\\u003c');
  const html = readTemplate('inspector.html').replace('/*DATA*/', json);
  htmlCache.set('inspector', html);
  return html;
}

// Primary UI routes
app.get(['/', '/index.html'], (_req, res) => {
  res.type('html').send(renderBatchIndex());
});

app.get(['/project:id.html', '/project/:id'], (req, res) => {
  const id = Number(req.params.id);
  if (!Number.isInteger(id) || id < 1 || id > 9) {
    return res.status(404).send('Project not found');
  }
  res.type('html').send(renderStage1Project(id));
});

app.get(['/Light.html', '/imperial/Light'], (_req, res) => {
  res.type('html').send(renderImperial('Light'));
});

app.get(['/Medium.html', '/imperial/Medium'], (_req, res) => {
  res.type('html').send(renderImperial('Medium'));
});

app.get(['/exterior.html', '/exterior', '/Cassandra.html', '/cassandra/index.html'], (_req, res) => {
  res.type('html').send(renderExterior());
});

app.get(['/inspector.html', '/inspector'], (_req, res) => {
  res.type('html').send(renderInspector());
});

// REST API routes
app.get('/api/pilot', (_req, res) => {
  const inputs = loadFixture('inputs.json');
  const cases = inputs.cases.map((c, index) => ({
    index,
    ...c,
    fullWeights: weights(c, 1, 1),
  }));
  res.json({
    reference: inputs.reference,
    preset_compat_groups: inputs.preset_compat_groups,
    outfits: inputs.outfits,
    cases,
  });
});

app.get('/api/review', (_req, res) => {
  const projects = getBatchProjects();
  res.json({
    errors: {},
    projects,
  });
});

app.get('/api/projects/:id', (req, res) => {
  const id = Number(req.params.id);
  const projects = getBatchProjects();
  const item = projects.find((p) => p.id === id);
  if (!item) {
    return res.status(404).json({ error: 'Project not found' });
  }
  res.json(item);
});

app.post('/api/visibility', (req, res) => {
  try {
    const payload = req.body;
    if (!payload || !payload.body || !payload.frames || !payload.views || !payload.size) {
      return res.status(400).json({ error: 'Expected visibility scorer job payload { size, body, views, frames }' });
    }
    const scores = runVisibilityScorer(payload);
    res.json(scores);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/convert', (_req, res) => {
  res.status(501).json({
    error: 'Not yet migrated: Windows NiflyDLL.dll and local MO2 BodySlide mods directory are unavailable in Linux container',
  });
});

app.listen(PORT, HOST, () => {
  console.log(`Devourment 3BA Garment Inspection listening on http://${HOST}:${PORT}`);
});
