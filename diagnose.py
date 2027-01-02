"""Independent read-only scan of the original pilot outfits."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from assets import ROOT, PILOT, fixture, project, weights
from bodyslide import read_choices
from geometry import Surface, edges, lengths, stretch


OUTFITS = {'Cassandra': 'DX Cassandra Frost Witch', 'Wench 4': 'Wench dress 4',
           'Nordic Carved': 'Nordic Carved'}


def load():
    cfg = fixture('inputs.json')
    mods = Path(cfg['mods_root'])
    fingerprints = {}
    choices = read_choices(mods, fingerprints)
    target, _ = project(cfg['reference'], mods, fingerprints)
    projects = {}
    for label, match in OUTFITS.items():
        entry, = [e for e in cfg['outfits'] if match in e['slider_set']]
        projects[label] = project(entry, mods, fingerprints, choices=choices.get(entry['slider_set']))
    for f in PILOT.glob('*.json'):
        fingerprints[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
    return cfg, target, projects, fingerprints


def grid(cfg):
    yield 'Rest', 0, 0, {}
    for case in cfg['cases']:
        if case['priority'] != 'primary':
            continue
        label = Path(case['profile']).stem.title()
        for actor in (0, 50, 100):
            for step in (0, *range(10, 101, 10), -50, -100):
                yield label, actor, step, weights(case, actor / 100, step / 100)


def scan(label, src, cloth, target_surface, w, topology):
    body = Surface(src.pose(w)[src.faces[src.active]])
    active = [m for m in cloth if m.active.any()]
    if not active:
        return {}
    positions = [m.pose(w) for m in active]
    faces = [m.faces[m.active] for m in active]
    tris = np.concatenate([v[f] for v, f in zip(positions, faces)])
    source = body.crossed(tris)
    target = target_surface.crossed(tris)
    offset = 0
    results = {}
    for m, v, f in zip(active, positions, faces):
        selected = slice(offset, offset + len(f))
        offset += len(f)
        a, b = source[selected], target[selected]
        hit = b >= 0
        new = hit & (a < 0)
        ids = np.flatnonzero(m.active)
        pairs, rest = topology[label, m.name]
        edge = stretch(pairs, rest, lengths(v, pairs))
        # Record how individual signed slider deltas move the two ends apart.
        i, j = edge['edge']
        axis = (v[j] - v[i]) / max(edge['posed'], 1e-12)
        contributions = {}
        for slider, rec in m.morphs.items():
            if slider in w:
                delta = (rec['xyz'][rec['idx'] == j].sum(0) -
                         rec['xyz'][rec['idx'] == i].sum(0))
                contributions[slider] = float((delta @ axis) * w[slider])
        edge['drivers'] = sorted(((k, round(x, 4)) for k, x in contributions.items()
                                  if abs(x) > 0.001), key=lambda kv: -abs(kv[1]))[:5]
        results[m.name] = dict(source=ids[a >= 0].tolist(), target=ids[hit].tolist(),
                               target_witness=b[hit].tolist(), added=int(new.sum()),
                               shared=int((hit & (a >= 0)).sum()), **edge)
    return results


def init_worker():
    global state
    cfg, target, projects, fingerprint = load()
    topology = {}
    for label, (_, cloth) in projects.items():
        for m in cloth:
            if m.active.any():
                pairs = edges(m.faces[m.active])
                topology[label, m.name] = pairs, lengths(m.vertices, pairs)
    state = target, projects, topology, fingerprint


def frame(item):
    label, actor, step, w = item
    target, projects, topology, fingerprint = state
    surface = Surface(target.pose(w)[target.faces])
    data = {key: scan(key, body, cloth, surface, w, topology)
            for key, (body, cloth) in projects.items()}
    return dict(profile=label, actor=actor, weight=step, outfits=data), fingerprint


def inventory(cfg, target, projects):
    requested = set().union(*(w.keys() for *_, w in grid(cfg)))
    supported = requested & target.morphs.keys()
    info = {}
    for label, (src, cloth) in projects.items():
        info[label] = dict(body=src.name, source_vertices=len(src.vertices),
                           absent_source=sorted(supported - src.morphs.keys()), pieces={})
        for m in cloth:
            info[label]['pieces'][m.name] = dict(
                vertices=len(m.vertices), triangles=len(m.faces), visible=int(m.active.sum()),
                zaps=m.zaps, morphs=sorted(requested & m.morphs.keys()),
                no_local_motion=sorted(supported - m.morphs.keys()))
    return dict(outfits=info, target_vertices=len(target.vertices),
                unmatched=sorted(requested - target.morphs.keys()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=3, choices=range(1, 9))
    parser.add_argument('--quick', action='store_true', help='Rest and actor 100 gain endpoints')
    args = parser.parse_args()
    start = time.monotonic()
    cfg, target, projects, fingerprint = load()
    out = ROOT / 'reports' / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True)
    print(out, flush=True)
    meta = inventory(cfg, target, projects)
    meta['sha256'] = fingerprint
    meta['quick'] = args.quick
    (out / 'inventory.json').write_text(json.dumps(meta, indent=2), encoding='utf8')
    items = [it for it in grid(cfg) if not args.quick or it[0] == 'Rest'
             or (it[1] == 100 and it[2] in (0, 100))]
    with ProcessPoolExecutor(args.workers, initializer=init_worker) as pool:
        with (out / 'frames.jsonl').open('x', encoding='utf8') as log:
            for n, (record, hashes) in enumerate(pool.map(frame, items), 1):
                if hashes != fingerprint:
                    raise RuntimeError('Inputs changed during scan')
                print(json.dumps(record, separators=(',', ':'), allow_nan=False), file=log, flush=True)
                if n % 10 == 0 or n == len(items):
                    print(f'{n}/{len(items)} poses in {time.monotonic()-start:.1f}s', flush=True)
    from report import render
    render(out)


if __name__ == '__main__':
    main()
