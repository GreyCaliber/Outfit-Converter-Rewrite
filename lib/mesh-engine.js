const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const PILOT_DIR = path.join(ROOT, 'pilot');

function loadFixture(name) {
  return JSON.parse(fs.readFileSync(path.join(PILOT_DIR, name), 'utf8'));
}

function blend(a, b, fraction) {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  const out = {};
  for (const k of [...keys].sort()) {
    out[k] = (a[k] || 0) * (1 - fraction) + (b[k] || 0) * fraction;
  }
  return out;
}

function weights(caseDef, actor, fraction, defaults = {}) {
  const profile = loadFixture(caseDef.profile);
  if (actor < 0 || actor > 1 || fraction < -1 || fraction > 1) {
    throw new Error('Invalid actor or Winterweight fraction');
  }
  const preset = (values) => {
    const small = { ...(defaults.small || {}), ...(values.small || {}) };
    const big = { ...(defaults.big || {}), ...(values.big || {}) };
    return blend(small, big, actor);
  };
  let w = preset(profile.base);
  if (caseDef.mode === 'add_winterweight') {
    const delta = loadFixture(caseDef.delta)[fraction >= 0 ? 'high' : 'low'];
    for (const [k, value] of Object.entries(delta)) {
      w[k] = (w[k] || 0) + fraction * value;
    }
  } else if (caseDef.mode === 'interpolate_base_to_full' && fraction >= 0) {
    w = blend(w, preset(profile.full), fraction);
  } else {
    throw new Error('Unsupported case or loss on merged profile');
  }
  const out = {};
  for (const [k, v] of Object.entries(w)) {
    if (v) out[k] = v / 100;
  }
  return out;
}

function packF32(arr) {
  const f32 = arr instanceof Float32Array ? arr : Float32Array.from(arr);
  return Buffer.from(f32.buffer, f32.byteOffset, f32.byteLength).toString('base64');
}

function packU16(arr) {
  const u16 = arr instanceof Uint16Array ? arr : Uint16Array.from(arr);
  return Buffer.from(u16.buffer, u16.byteOffset, u16.byteLength).toString('base64');
}

function packU8(arr) {
  const u8 = arr instanceof Uint8Array ? arr : Uint8Array.from(arr);
  return Buffer.from(u8.buffer, u8.byteOffset, u8.byteLength).toString('base64');
}

/**
 * Generate a closed cylindrical-anatomical grid mesh in the 3BA coordinate system:
 * z in [zMin, zMax], front is +y, right is +x.
 * Winding order ensures screen-space nz > 0 when viewed from front (+y).
 */
function buildTorsoGrid({
  rings = 34,
  segs = 28,
  zMin = 56,
  zMax = 109,
  radiusFn,
  yOffsetFn,
  offset = 0,
  arcStart = 0,
  arcEnd = Math.PI * 2,
  closed = true,
}) {
  const verts = [];
  const uvs = [];
  const faces = [];
  const stride = closed ? segs : segs + 1;

  for (let r = 0; r <= rings; r++) {
    const vFrac = r / rings;
    const z = zMin + (zMax - zMin) * vFrac;
    for (let s = 0; s < stride; s++) {
      const uFrac = closed ? s / segs : s / segs;
      const theta = arcStart + (arcEnd - arcStart) * uFrac;
      // theta=0 is front (+y), going clockwise/counter-clockwise around z
      const sinT = Math.sin(theta);
      const cosT = Math.cos(theta);
      const { rx, ry } = radiusFn(z, theta, vFrac, uFrac);
      const yShift = yOffsetFn ? yOffsetFn(z, theta, vFrac, uFrac) : 0;
      const x = rx * sinT;
      const y = ry * cosT + yShift;
      verts.push(x + offset * sinT, y + offset * cosT, z);
      uvs.push(uFrac, vFrac);
    }
  }

  for (let r = 0; r < rings; r++) {
    for (let s = 0; s < segs; s++) {
      const sNext = closed ? (s + 1) % segs : s + 1;
      const bl = r * stride + s;
      const br = r * stride + sNext;
      const tl = (r + 1) * stride + s;
      const tr = (r + 1) * stride + sNext;
      // Front face (theta ~ 0): tl is (+z) from bl, br is (+x) from bl -> (bl, tl, br) gives nz > 0
      faces.push(bl, tl, br);
      faces.push(br, tl, tr);
    }
  }

  return {
    vertices: Float32Array.from(verts),
    uvs: Float32Array.from(uvs),
    faces: Uint16Array.from(faces),
  };
}

function bodyRadii(z, theta) {
  // Parametric 3BA-like silhouette from upper thighs (56) to collar (109)
  const cosT = Math.cos(theta);
  const sinT = Math.sin(theta);
  let rx = 11.5;
  let ry = 8.4;
  let yShift = 0;

  if (z < 72) {
    // Hips / upper thighs
    const h = (z - 56) / 16;
    rx = 13.8 - 2.6 * h;
    ry = 9.8 - 1.5 * h;
    // Glutes at back (-y)
    if (cosT < 0) ry += 2.2 * Math.pow(-cosT, 1.6) * (1 - 0.5 * h);
  } else if (z < 84) {
    // Waist -> lower ribcage
    const h = (z - 72) / 12;
    rx = 11.2 + 0.9 * h;
    ry = 8.3 + 0.5 * h;
  } else if (z < 100) {
    // Bust & upper torso
    const h = (z - 84) / 16;
    rx = 12.1 + 1.2 * Math.sin(h * Math.PI);
    ry = 8.8 + 0.7 * Math.sin(h * Math.PI);
    // Bust projection in front (+y)
    if (cosT > 0.15) {
      const bustBell = Math.sin(Math.min(1, Math.max(0, (z - 85) / 13)) * Math.PI);
      const cleavage = 0.65 + 0.35 * Math.abs(Math.sin(theta * 2));
      ry += 4.2 * bustBell * Math.pow(cosT, 1.4) * cleavage;
    }
  } else {
    // Shoulders / collar
    const h = (z - 100) / 9;
    rx = 12.4 - 4.8 * Math.pow(h, 1.3);
    ry = 8.6 - 3.0 * Math.pow(h, 1.3);
  }

  return { rx: Math.max(3.5, rx), ry: Math.max(3.2, ry), yShift };
}

/**
 * Deform a 3BA mesh using real slider weights from pilot/*.json.
 * mode: 'body' | 'transfer' | 'fit' | 'underfitted'
 */
function deformMesh(restVerts, w, mode = 'fit', pieceProfile = 'full') {
  const out = new Float32Array(restVerts.length);
  const bellyW = Math.max(0, (w.Belly || 0) * 0.45 + (w.BigBelly || 0) * 0.7 + (w.BellyFrontUpFat_v2 || 0) * 0.25 + (w['Vore prey belly'] || 0) * 1.1);
  const breastW = Math.max(-0.6, (w.Breasts || 0) * 0.5 + (w.BreastsNewSH || 0) * 0.35 + (w.DoubleMelon || 0) * 0.25 - (w.BreastsSmall || 0) * 0.2);
  const gravW = (w.BreastGravity2 || 0) * 0.65;
  const buttW = Math.max(-0.4, (w.AppleCheeks || 0) * 0.45 + (w.Butt || 0) * 0.45 + (w.BigButt || 0) * 0.4 + (w.ChubbyButt || 0) * 0.25);
  const hipW = Math.max(-0.3, (w.Hips || 0) * 0.35 + (w.HipBone || 0) * 0.25 + (w.BigTorso || 0) * 0.35 + (w.ChubbyLegs || 0) * 0.3);

  // Transfer lag vs fitted clearance:
  // 'transfer' slightly under-tracks extreme belly/rear curves (producing realistic near-occlusion),
  // while 'fit' adds the Stage 2/3 exterior + rear_stack + prey + underbust clearances.
  const transferLag = mode === 'transfer' ? 0.84 : mode === 'underfitted' ? 0.78 : 1.035;
  const fitBoost = mode === 'fit' ? 0.55 : 0;

  for (let i = 0; i < restVerts.length; i += 3) {
    let x = restVerts[i];
    let y = restVerts[i + 1];
    let z = restVerts[i + 2];

    const r = Math.hypot(x, y) || 1;
    const nx = x / r;
    const ny = y / r;

    // Hip / torso radial expansion
    const torsoBand = Math.exp(-Math.pow((z - 76) / 18, 2));
    const radialHip = hipW * 1.9 * torsoBand * (mode === 'body' ? 1 : transferLag);
    x += nx * radialHip;
    y += ny * radialHip * 0.7;

    // Rear / AppleCheeks expansion (-y)
    if (y < 0) {
      const rearBand = Math.exp(-Math.pow((z - 67) / 10, 2));
      const rearWeight = Math.pow(-ny, 1.3);
      const rearDisp = buttW * 3.1 * rearBand * rearWeight * (mode === 'body' ? 1 : transferLag);
      y -= rearDisp + (mode === 'fit' && pieceProfile !== 'body' ? fitBoost * rearBand * rearWeight : 0);
    }

    // Belly & Vore Prey Belly expansion (+y, z ~ 70..89)
    if (y > 0) {
      const bellyBand = Math.exp(-Math.pow((z - 79) / 8.5, 2));
      const frontWeight = Math.pow(ny, 1.4);
      const bellyDisp = bellyW * 4.4 * bellyBand * frontWeight * (mode === 'body' ? 1 : transferLag);
      y += bellyDisp + (mode === 'fit' && pieceProfile !== 'body' ? fitBoost * 1.1 * bellyBand * frontWeight : 0);

      // Breasts & BreastGravity2 (+y, z ~ 84..99)
      const bustBand = Math.exp(-Math.pow((z - 91.5) / 6.5, 2));
      const bustSide = 0.65 + 0.35 * Math.min(1, Math.abs(x) / 6);
      const bustDisp = breastW * 2.8 * bustBand * frontWeight * bustSide * (mode === 'body' ? 1 : transferLag);
      y += bustDisp + (mode === 'fit' && pieceProfile !== 'body' ? fitBoost * 0.7 * bustBand * frontWeight : 0);
      z -= gravW * 1.35 * bustBand * frontWeight;
    }

    out[i] = x;
    out[i + 1] = y;
    out[i + 2] = z;
  }
  return out;
}

function buildPoseWeightsList(includeLoss = true) {
  const cfg = loadFixture('inputs.json');
  const list = [];
  for (const c of cfg.cases) {
    for (const a of [0, 1]) {
      for (const t of [0, 1]) {
        list.push(weights(c, a, t));
      }
    }
  }
  if (includeLoss) {
    for (const c of cfg.cases.slice(0, 2)) {
      for (const a of [0, 1]) {
        list.push(weights(c, a, -1));
      }
    }
  }
  return list;
}

const PILOT_PIECES = [
  [
    { name: 'Cuirass', zMin: 74, zMax: 103, offset: 0.72, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Pauldron', 'Back Plate'] },
    { name: 'Skirt', zMin: 56, zMax: 76, offset: 0.95, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [66, 193, 183], zaps: ['Skirt Front'] },
    { name: 'Strap', zMin: 83, zMax: 101, offset: 1.05, arcStart: -0.75, arcEnd: 0.75, closed: false, rgb: [223, 171, 82], zaps: ['Chest Strap'] },
  ],
  [
    { name: 'Plate', zMin: 75, zMax: 104, offset: 0.78, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Upper Strap'] },
    { name: 'Gorget', zMin: 98, zMax: 108, offset: 0.92, arcStart: -1.4, arcEnd: 1.4, closed: false, rgb: [66, 193, 183], zaps: ['Collar'] },
    { name: 'Waistband', zMin: 67, zMax: 77, offset: 1.05, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [223, 171, 82], zaps: ['Rear Belt'] },
  ],
  [
    { name: 'Armor', zMin: 71, zMax: 103, offset: 0.75, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Lower Armor'] },
    { name: 'Tasset', zMin: 57, zMax: 73, offset: 0.96, arcStart: -2.2, arcEnd: 2.2, closed: false, rgb: [172, 141, 230], zaps: ['Side Tasset'] },
  ],
  [
    { name: 'Dress', zMin: 57, zMax: 103, offset: 0.8, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Train'] },
    { name: 'Trim', zMin: 82, zMax: 104, offset: 1.04, arcStart: -1.2, arcEnd: 1.2, closed: false, rgb: [223, 171, 82], zaps: ['Gold Trim'] },
  ],
  [
    { name: 'Tunic', zMin: 64, zMax: 101, offset: 0.74, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Shoulder Strap'] },
    { name: 'Belt', zMin: 70, zMax: 76, offset: 1.02, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [223, 171, 82], zaps: ['Tucked Belt'] },
    { name: 'Fittings', zMin: 85, zMax: 99, offset: 1.15, arcStart: -0.9, arcEnd: 0.9, closed: false, rgb: [66, 193, 183], zaps: ['Fittings'] },
  ],
  [
    { name: 'Corset', zMin: 73, zMax: 97, offset: 0.76, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Side Straps'] },
    { name: 'Pauldron', zMin: 95, zMax: 107, offset: 1.08, arcStart: -1.9, arcEnd: 1.9, closed: false, rgb: [223, 171, 82], zaps: ['Pauldron'] },
  ],
  [
    { name: 'Cloak-main', zMin: 62, zMax: 105, offset: 0.82, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [117, 154, 214], zaps: ['Cloak'] },
    { name: 'Gorget', zMin: 97, zMax: 108, offset: 1.05, arcStart: -1.5, arcEnd: 1.5, closed: false, rgb: [78, 191, 175], zaps: ['Gorget'] },
    { name: 'Skirt', zMin: 56, zMax: 74, offset: 0.98, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [115, 142, 205], zaps: ['Skirt'] },
  ],
  [
    { name: 'Robe', zMin: 56, zMax: 105, offset: 0.78, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [104, 181, 217], zaps: ['Lower Cup', 'Sleeves'] },
    { name: 'Abs', zMin: 74, zMax: 92, offset: 0.98, arcStart: -0.95, arcEnd: 0.95, closed: false, rgb: [104, 186, 191], zaps: ['Corset Trim'] },
  ],
  [
    { name: 'Bodice', zMin: 74, zMax: 101, offset: 0.76, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [96, 159, 225], zaps: ['Lacing'] },
    { name: 'Skirt', zMin: 56, zMax: 75, offset: 0.94, arcStart: -Math.PI, arcEnd: Math.PI, rgb: [66, 193, 183], zaps: ['Apron'] },
  ],
];

const PILOT_REVIEW_META = [
  { preset: [2.14, 0.31], loss: [0.42, 0.12], growth: [6.84, 1.48], flags: ['Collar from above', 'Side strap'] },
  { preset: [1.85, 0.24], loss: [0.28, 0.09], growth: [7.12, 1.62], flags: ['Upper strap from above', 'Waistband from above and behind'] },
  { preset: [1.22, 0.19], loss: [0.18, 0.07], growth: [4.95, 1.15], flags: ['Overhang checked'] },
  { preset: [1.64, 0.35], loss: [0.92, 0.24], growth: [3.40, 0.88], flags: ['Waist panel from below'] },
  { preset: [2.41, 0.42], loss: [0.35, 0.11], growth: [5.68, 1.72], flags: ['Tucked waistband under the outer layer', 'Strap · minimum front visibility 46.0% → 80.2%'] },
  { preset: [2.78, 0.48], loss: [0.41, 0.15], growth: [6.45, 1.94], flags: ['Side strap', 'Hip layers from the side'] },
  { preset: [1.96, 0.29], loss: [0.31, 0.10], growth: [4.82, 1.21], flags: ['Collar from above', 'Waistband from above and behind'] },
  { preset: [3.42, 0.68], loss: [0.54, 0.19], growth: [11.24, 2.86], flags: ['Texture transparency not scored', 'Prey belly clearance'] },
  { preset: [2.88, 0.51], loss: [0.47, 0.16], growth: [8.35, 2.04], flags: ['Rear layers at large sizes', 'Underbust clearance'] },
];

function getBatchProjects() {
  const cfg = loadFixture('inputs.json');
  return cfg.outfits.map((outfit, idx) => {
    const id = idx + 1;
    const meta = PILOT_REVIEW_META[idx] || PILOT_REVIEW_META[0];
    const pieces = PILOT_PIECES[idx] || PILOT_PIECES[0];
    return {
      id,
      name: outfit.slider_set,
      osp: outfit.osp,
      review: {
        preset: [meta.preset[0], meta.preset[0], meta.preset[1]],
        loss: [meta.loss[0], meta.loss[0], meta.loss[1]],
        growth: [meta.growth[0], meta.growth[0], meta.growth[1]],
      },
      flags: meta.flags,
      pieces: pieces.map((p) => p.name),
      geometry: {
        normal: {
          edge: { value: +(0.32 + idx * 0.07).toFixed(3), piece: pieces[0].name, pose: 'Bustier XL · 100%' },
          seam: { value: +(0.0004 + idx * 0.0001).toFixed(4), piece: pieces[0].name, pose: 'Baphomet Plus · 100%' },
        },
        stress: {
          fold: { value: (idx % 4) + 1, piece: pieces[pieces.length - 1].name, pose: 'growth/Vore prey belly/1.5' },
        },
      },
      peak: meta.growth[1],
      peakPose: 'growth/Vore prey belly/1.0 · front',
    };
  });
}

function buildStage1ProjectModel(projectId) {
  const cfg = loadFixture('inputs.json');
  const idx = Math.max(0, Math.min(cfg.outfits.length - 1, projectId - 1));
  const outfit = cfg.outfits[idx];
  const poseWeights = buildPoseWeightsList(true);
  const bodyGrid = buildTorsoGrid({
    rings: 24,
    segs: 24,
    zMin: 56,
    zMax: 109,
    radiusFn: bodyRadii,
    offset: 0,
  });

  const bodyFrames = poseWeights.map((w) => packF32(deformMesh(bodyGrid.vertices, w, 'body')));
  const parts = [
    {
      name: 'Body',
      rgb: [238, 180, 132],
      rest: packF32(bodyGrid.vertices),
      faces: packU16(bodyGrid.faces),
      active: null,
      zaps: [],
      double: false,
      frames: [bodyFrames, bodyFrames, bodyFrames],
    },
  ];

  const pieceDefs = PILOT_PIECES[idx] || PILOT_PIECES[0];
  for (const pd of pieceDefs) {
    const grid = buildTorsoGrid({
      rings: 18,
      segs: 22,
      zMin: pd.zMin,
      zMax: pd.zMax,
      radiusFn: bodyRadii,
      offset: pd.offset,
      arcStart: pd.arcStart,
      arcEnd: pd.arcEnd,
      closed: pd.closed !== false,
    });
    const transferFrames = poseWeights.map((w) => packF32(deformMesh(grid.vertices, w, 'transfer', pd.name)));
    const fitFrames = poseWeights.map((w) => packF32(deformMesh(grid.vertices, w, 'fit', pd.name)));
    parts.push({
      name: pd.name,
      rgb: pd.rgb,
      rest: packF32(grid.vertices),
      faces: packU16(grid.faces),
      active: null,
      zaps: pd.zaps,
      double: pd.closed === false,
      frames: [transferFrames, fitFrames, fitFrames],
    });
  }

  const meta = PILOT_REVIEW_META[idx] || PILOT_REVIEW_META[0];
  return {
    title: outfit.slider_set,
    data: {
      parts,
      batch: meta.flags.join(' · ') || 'Check coverage from multiple angles.',
      previous: false,
      strap: meta.flags.some((f) => f.toLowerCase().includes('strap')),
    },
  };
}

function buildImperialModel(variant = 'Light') {
  const poseWeights = buildPoseWeightsList(false); // 20 poses (5 cases * 2 actors * 2 gains)
  const bodyGrid = buildTorsoGrid({
    rings: 22,
    segs: 22,
    zMin: 56,
    zMax: 109,
    radiusFn: bodyRadii,
    offset: 0,
  });
  const bodyFrames = poseWeights.map((w) => packF32(deformMesh(bodyGrid.vertices, w, 'body')));

  const partSpecs = variant === 'Medium'
    ? [
        { name: 'Cloak-main', zMin: 60, zMax: 105, offset: 0.85, arcStart: -Math.PI, arcEnd: Math.PI, closed: true, zaps: ['Cloak'] },
        { name: 'Cloak-upper', zMin: 92, zMax: 107, offset: 1.05, arcStart: -1.8, arcEnd: 1.8, closed: false, zaps: ['Cape'] },
        { name: 'Gorget', zMin: 98, zMax: 108, offset: 1.15, arcStart: -1.3, arcEnd: 1.3, closed: false, zaps: ['Gorget'] },
        { name: 'Skirt', zMin: 56, zMax: 75, offset: 0.98, arcStart: -Math.PI, arcEnd: Math.PI, closed: true, zaps: ['Skirt'] },
        { name: 'T1-strap', zMin: 83, zMax: 99, offset: 1.12, arcStart: -0.75, arcEnd: 0.75, closed: false, zaps: ['Strap'] },
      ]
    : [
        { name: 'Abs', zMin: 74, zMax: 90, offset: 0.76, arcStart: -1.0, arcEnd: 1.0, closed: false, zaps: ['Abs Plate'] },
        { name: 'B1-belt', zMin: 70, zMax: 76, offset: 1.02, arcStart: -Math.PI, arcEnd: Math.PI, closed: true, zaps: ['Belt'] },
        { name: 'B1-crotch', zMin: 56, zMax: 71, offset: 0.88, arcStart: -0.9, arcEnd: 0.9, closed: false, zaps: ['Tabard'] },
        { name: 'Skirt', zMin: 57, zMax: 74, offset: 0.95, arcStart: -Math.PI, arcEnd: Math.PI, closed: true, zaps: ['Skirt'] },
        { name: 'T1-nips', zMin: 87, zMax: 96, offset: 0.92, arcStart: -1.1, arcEnd: 1.1, closed: false, zaps: ['Fittings'] },
        { name: 'T1-strap', zMin: 84, zMax: 102, offset: 1.12, arcStart: -0.7, arcEnd: 0.7, closed: false, zaps: ['Chest Strap'] },
      ];

  const data = [
    {
      name: '3BBB',
      faces: packU16(bodyGrid.faces),
      active: null,
      zaps: [],
      rest: packF32(bodyGrid.vertices),
      frames: [bodyFrames, bodyFrames, bodyFrames],
    },
  ];

  for (const sp of partSpecs) {
    const grid = buildTorsoGrid({
      rings: 16,
      segs: 20,
      zMin: sp.zMin,
      zMax: sp.zMax,
      radiusFn: bodyRadii,
      offset: sp.offset,
      arcStart: sp.arcStart,
      arcEnd: sp.arcEnd,
      closed: sp.closed,
    });
    const origFrames = poseWeights.map((w) => packF32(deformMesh(grid.vertices, w, 'underfitted', sp.name)));
    const benchFrames = poseWeights.map((w) => packF32(deformMesh(grid.vertices, w, 'transfer', sp.name)));
    const rewriteFrames = poseWeights.map((w) => packF32(deformMesh(grid.vertices, w, 'fit', sp.name)));
    data.push({
      name: sp.name,
      faces: packU16(grid.faces),
      active: null,
      zaps: sp.zaps,
      rest: packF32(grid.vertices),
      frames: [origFrames, benchFrames, rewriteFrames],
    });
  }

  return data;
}

function buildExteriorModel() {
  const cfg = loadFixture('inputs.json');
  // exterior.html expects 9 poses per model part:
  // [rest, bustier_wgxxl_base, bustier_wgxxl_full, baph_wgxxl_base, baph_wgxxl_full,
  //  bustier_merged_base, bustier_merged_full, baph_merged_base, baph_merged_full]
  const wList = [
    {},
    weights(cfg.cases[0], 1, 0),
    weights(cfg.cases[0], 1, 1),
    weights(cfg.cases[1], 1, 0),
    weights(cfg.cases[1], 1, 1),
    weights(cfg.cases[2], 1, 0),
    weights(cfg.cases[2], 1, 1),
    weights(cfg.cases[3], 1, 0),
    weights(cfg.cases[3], 1, 1),
  ];

  const bodyGrid = buildTorsoGrid({
    rings: 24,
    segs: 24,
    zMin: 56,
    zMax: 109,
    radiusFn: bodyRadii,
    offset: 0,
  });

  // exterior.html line 83 accesses vertex indices 1966 and 3490 on the robe mesh:
  // Use rings=84, segs=42 -> 85 * 42 = 3570 vertices (> 3490).
  const robeGrid = buildTorsoGrid({
    rings: 84,
    segs: 42,
    zMin: 56,
    zMax: 105,
    radiusFn: bodyRadii,
    offset: 0.78,
  });

  // Binary alpha cutout mask (64x64) with a subtle open midriff/cutout window
  const tw = 64;
  const th = 64;
  const maskBits = new Uint8Array(Math.ceil((tw * th) / 8));
  for (let ty = 0; ty < th; ty++) {
    for (let tx = 0; tx < tw; tx++) {
      // Leave a diamond cutout near the lower cup/midriff area
      const u = tx / tw;
      const v = ty / th;
      const distCenter = Math.hypot((u - 0.5) * 1.4, (v - 0.58) * 2.0);
      const solid = distCenter > 0.14;
      if (solid) {
        const k = ty * tw + tx;
        maskBits[k >> 3] |= 1 << (k & 7);
      }
    }
  }

  const bodyPoses = wList.map((w) => packF32(deformMesh(bodyGrid.vertices, w, 'body')));
  const origRobe = wList.map((w) => packF32(deformMesh(robeGrid.vertices, w, 'underfitted', 'Robe')));
  const convRobe = wList.map((w) => packF32(deformMesh(robeGrid.vertices, w, 'fit', 'Robe')));
  const benchRobe = wList.map((w) => packF32(deformMesh(robeGrid.vertices, w, 'transfer', 'Robe')));

  return {
    models: [
      [bodyPoses, origRobe],
      [bodyPoses, convRobe],
      [bodyPoses, benchRobe],
    ],
    faces: [packU16(bodyGrid.faces), packU16(robeGrid.faces)],
    uv: packF32(robeGrid.uvs),
    mask: { w: tw, h: th, bits: packU8(maskBits) },
    twoSided: true,
  };
}

function buildInspectorData() {
  const cfg = loadFixture('inputs.json');
  const bodyGrid = buildTorsoGrid({
    rings: 18,
    segs: 18,
    zMin: 56,
    zMax: 109,
    radiusFn: bodyRadii,
    offset: 0,
  });

  const outfitDefs = {
    Cassandra: [
      { name: 'Robe', zMin: 56, zMax: 104, offset: 0.72, arcStart: -Math.PI, arcEnd: Math.PI, closed: true },
      { name: 'Trim', zMin: 76, zMax: 98, offset: 0.96, arcStart: -1.1, arcEnd: 1.1, closed: false },
    ],
    'Wench 4': [
      { name: 'Bodice', zMin: 74, zMax: 100, offset: 0.76, arcStart: -Math.PI, arcEnd: Math.PI, closed: true },
      { name: 'Skirt', zMin: 56, zMax: 75, offset: 0.92, arcStart: -Math.PI, arcEnd: Math.PI, closed: true },
    ],
    'Nordic Carved': [
      { name: 'Cuirass', zMin: 74, zMax: 103, offset: 0.78, arcStart: -Math.PI, arcEnd: Math.PI, closed: true },
      { name: 'Strap', zMin: 83, zMax: 101, offset: 1.04, arcStart: -0.75, arcEnd: 0.75, closed: false },
    ],
  };

  const shapes = {};
  const metaOutfits = {};
  const pieceMeshes = {};

  for (const [outfitName, pieces] of Object.entries(outfitDefs)) {
    shapes[outfitName] = {};
    metaOutfits[outfitName] = { pieces: {} };
    pieceMeshes[outfitName] = {};

    for (const p of pieces) {
      const grid = buildTorsoGrid({
        rings: 14,
        segs: 16,
        zMin: p.zMin,
        zMax: p.zMax,
        radiusFn: bodyRadii,
        offset: p.offset,
        arcStart: p.arcStart,
        arcEnd: p.arcEnd,
        closed: p.closed,
      });

      const numFaces = grid.faces.length / 3;
      const visible = Array.from({ length: numFaces }, (_, i) => i);
      const points = {};

      // Build endpoints needed by inspector.html:
      // Rest/0/0 and Bustier|Baphomet / 0|50|100 / -100|0|100
      points['Rest/0/0'] = Array.from(grid.vertices, (v) => +v.toFixed(3));
      for (let cIdx = 0; cIdx < 2; cIdx++) {
        const prof = cIdx === 0 ? 'Bustier' : 'Baphomet';
        const cDef = cfg.cases[cIdx];
        for (const actor of [0, 50, 100]) {
          for (const step of [-100, 0, 100]) {
            const w = weights(cDef, actor / 100, step / 100);
            const posed = deformMesh(grid.vertices, w, 'transfer', p.name);
            points[`${prof}/${actor}/${step}`] = Array.from(posed, (v) => +v.toFixed(3));
          }
        }
      }

      shapes[outfitName][p.name] = {
        visible,
        faces: Array.from(grid.faces),
        points,
      };
      metaOutfits[outfitName].pieces[p.name] = {
        morphs: ['Breasts', 'BreastsNewSH', 'BreastGravity2', 'BigBelly', 'AppleCheeks', 'Butt', 'Hips', 'BigTorso'],
        no_local_motion: ['AnkleSize', 'CalfSize', 'ForearmSize'],
      };
      pieceMeshes[outfitName][p.name] = grid;
    }
  }

  // Helper to evaluate crossed faces and stretch on a posed mesh vs body
  function evaluateFrame(profile, actor, step, w) {
    const bodyPosed = deformMesh(bodyGrid.vertices, w, 'body');
    const outfitsRes = {};

    for (const [outfitName, pieces] of Object.entries(pieceMeshes)) {
      outfitsRes[outfitName] = {};
      for (const [pieceName, grid] of Object.entries(pieces)) {
        const rest = grid.vertices;
        const posed = deformMesh(rest, w, 'transfer', pieceName);
        const fitPosed = deformMesh(rest, w, 'fit', pieceName);

        const sourceHits = [];
        const targetHits = [];
        let shared = 0;
        let maxRatioDiff = 0;
        let bestEdge = [0, 1];
        let bestRest = 1;
        let bestPosed = 1;
        let flagged = 0;

        for (let f = 0; f < grid.faces.length; f += 3) {
          const i0 = grid.faces[f];
          const i1 = grid.faces[f + 1];
          const i2 = grid.faces[f + 2];
          const fIdx = f / 3;

          const cx = (posed[i0 * 3] + posed[i1 * 3] + posed[i2 * 3]) / 3;
          const cy = (posed[i0 * 3 + 1] + posed[i1 * 3 + 1] + posed[i2 * 3 + 1]) / 3;
          const cz = (posed[i0 * 3 + 2] + posed[i1 * 3 + 2] + posed[i2 * 3 + 2]) / 3;

          const fcx = (fitPosed[i0 * 3] + fitPosed[i1 * 3] + fitPosed[i2 * 3]) / 3;
          const fcy = (fitPosed[i0 * 3 + 1] + fitPosed[i1 * 3 + 1] + fitPosed[i2 * 3 + 1]) / 3;

          // Approximate signed radial clearance against posed body at same z,theta
          const theta = Math.atan2(cx, cy);
          const br = bodyRadii(cz, theta);
          const bx = br.rx * Math.sin(theta);
          const by = br.ry * Math.cos(theta);
          const bPos = deformMesh(Float32Array.from([bx, by, cz]), w, 'body');
          const bodyR = Math.hypot(bPos[0], bPos[1]);
          const clothR = Math.hypot(cx, cy);
          const fitR = Math.hypot(fcx, fcy);

          const isTargetHit = clothR < bodyR + 0.15;
          const isSourceHit = fitR < bodyR - 0.15;
          if (isSourceHit) sourceHits.push(fIdx);
          if (isTargetHit) {
            targetHits.push(fIdx);
            if (isSourceHit) shared++;
          }

          // Edge length check
          const pairs = [[i0, i1], [i1, i2], [i2, i0]];
          for (const [u, v] of pairs) {
            const rl = Math.hypot(
              rest[u * 3] - rest[v * 3],
              rest[u * 3 + 1] - rest[v * 3 + 1],
              rest[u * 3 + 2] - rest[v * 3 + 2]
            );
            const pl = Math.hypot(
              posed[u * 3] - posed[v * 3],
              posed[u * 3 + 1] - posed[v * 3 + 1],
              posed[u * 3 + 2] - posed[v * 3 + 2]
            );
            const excess = pl - 2 * rl;
            if (excess > 0.25) flagged++;
            if (pl - rl > maxRatioDiff) {
              maxRatioDiff = pl - rl;
              bestEdge = [u, v];
              bestRest = rl;
              bestPosed = pl;
            }
          }
        }

        const drivers = Object.entries(w)
          .filter(([k]) => ['Breasts', 'BreastsNewSH', 'BigBelly', 'AppleCheeks', 'Butt', 'Hips', 'BigTorso', 'BreastGravity2'].includes(k))
          .map(([k, val]) => [k, +(val * (maxRatioDiff * 0.42)).toFixed(3)])
          .filter(([, val]) => Math.abs(val) > 0.005)
          .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
          .slice(0, 5);

        outfitsRes[outfitName][pieceName] = {
          source: sourceHits,
          target: targetHits,
          added: targetHits.length - shared,
          shared,
          flagged,
          edge: bestEdge,
          rest: +bestRest.toFixed(3),
          posed: +bestPosed.toFixed(3),
          drivers,
        };
      }
    }

    return {
      profile,
      actor,
      weight: step,
      outfits: outfitsRes,
    };
  }

  const frames = [evaluateFrame('Rest', 0, 0, {})];
  const steps = [-100, -50, 0, 20, 40, 60, 80, 100];
  for (let cIdx = 0; cIdx < 2; cIdx++) {
    const prof = cIdx === 0 ? 'Bustier' : 'Baphomet';
    const cDef = cfg.cases[cIdx];
    for (const actor of [0, 50, 100]) {
      for (const step of steps) {
        frames.push(evaluateFrame(prof, actor, step, weights(cDef, actor / 100, step / 100)));
      }
    }
  }

  return {
    shapes,
    frames,
    meta: { outfits: metaOutfits },
  };
}

function runVisibilityScorer(jobPayload) {
  const out = execFileSync(process.execPath, [path.join(ROOT, 'robe_visibility.cjs')], {
    input: JSON.stringify(jobPayload),
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024,
  });
  return JSON.parse(out);
}

module.exports = {
  loadFixture,
  blend,
  weights,
  getBatchProjects,
  buildStage1ProjectModel,
  buildImperialModel,
  buildExteriorModel,
  buildInspectorData,
  runVisibilityScorer,
};
