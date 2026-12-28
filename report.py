"""Render an offline garment inspection page from a completed diagnostic scan."""
import json
from pathlib import Path
import sys
from diagnose import load, grid
from assets import ROOT


def render(out):
    meta = json.loads((out / 'inventory.json').read_text(encoding='utf8'))
    frames = [json.loads(line) for line in (out / 'frames.jsonl').read_text().splitlines()]
    cfg, _, projects, fingerprint = load()
    if fingerprint != meta['sha256']:
        raise ValueError('Scan inputs changed')
    if len(frames) != (5 if meta['quick'] else len(list(grid(cfg)))):
        raise ValueError('Incomplete scan')
    poses = {(p, a, t): w for p, a, t, w in grid(cfg)}
    shapes = {}
    for label, (_, cloth) in projects.items():
        shapes[label] = {}
        for m in cloth:
            if not m.active.any():
                continue
            points = {}
            for frame in frames:
                key = frame['profile'], frame['actor'], frame['weight']
                if key[2] in (-100, 0, 100):
                    points['/'.join(map(str, key))] = m.pose(poses[key]).round(5).ravel().tolist()
                frame['outfits'][label][m.name].pop('target_witness')
            shapes[label][m.name] = dict(faces=m.faces.ravel().tolist(), points=points,
                                         visible=m.active.nonzero()[0].tolist())
    payload = json.dumps(dict(shapes=shapes, frames=frames, meta=meta),
                         separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
    template = (ROOT / 'inspector.html').read_text(encoding='utf8')
    (out / 'index.html').write_text(template.replace('/*DATA*/', payload), encoding='utf8')
    print(out / 'index.html')


if __name__ == '__main__':
    render(Path(sys.argv[1]))
