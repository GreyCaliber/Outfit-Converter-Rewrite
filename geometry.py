"""Static triangle crossings and edge extension. All lengths are in NIF units."""
import hashlib
from itertools import chain
import numpy as np
from scipy.spatial import cKDTree


def _boxes(tri):
    low, high = tri.min(axis=1), tri.max(axis=1)
    mid = (low + high) * 0.5
    return mid, (high - low) * 0.5


def _buckets(half):
    # Separate large panels from small triangles so one long edge cannot
    # inflate the search radius of an entire garment.
    bins = np.ceil(np.log2(np.maximum(half.max(axis=1), 0.25)))
    for b in np.unique(bins):
        yield np.flatnonzero(bins == b), 2.0 ** b


def _signed(tri, plane):
    normal = np.cross(plane[:, 1] - plane[:, 0], plane[:, 2] - plane[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-20)
    return np.einsum('ijk,ik->ij', tri - plane[:, :1], normal), normal


def _interval(tri, distance, axis):
    # Rotate the single odd-sign vertex into slot zero. Both incident
    # edges intersect the other plane. Project their cuts on the shared line.
    pos = distance > 0
    odd = np.where(pos.sum(axis=1) == 1, pos.argmax(1), pos.argmin(1))
    cols = (odd[:, None] + np.arange(3)) % 3
    d = np.take_along_axis(distance, cols, axis=1)
    x = np.take_along_axis(np.einsum('ijk,ik->ij', tri, axis), cols, axis=1)
    cut = x[:, :1] + (x[:, 1:] - x[:, :1]) * d[:, :1] / (d[:, :1] - d[:, 1:])
    return cut.min(1), cut.max(1)


def proper_crossings(a, b, eps=1e-6):
    """Test corresponding pairs. Exclude touches, coplanar overlap and zero area."""
    da, nb = _signed(a, b)
    db, na = _signed(b, a)
    mask = ((da.min(1) < -eps) & (da.max(1) > eps) &
            (db.min(1) < -eps) & (db.max(1) > eps))
    if mask.any():
        direction = np.cross(na[mask], nb[mask])
        direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-20)
        left, right = _interval(a[mask], da[mask], direction)
        lo, hi = _interval(b[mask], db[mask], direction)
        mask[mask] = np.minimum(right, hi) - np.maximum(left, lo) > eps
    return mask


class Surface:
    def __init__(self, triangles):
        self.tri = triangles
        self.mid, self.half = _boxes(triangles)
        self.groups = [(idx, radius, cKDTree(self.mid[idx]))
                       for idx, radius in _buckets(self.half)]

    def crossed(self, cloth):
        """Return one body face witness per crossed garment triangle, else -1."""
        witness = np.full(len(cloth), -1, dtype=np.int32)
        mid, half = _boxes(cloth)
        for group, radius in _buckets(half):
            for ids, bound, tree in self.groups:
                active = group[witness[group] < 0]
                if not len(active):
                    break
                neighbors = tree.query_ball_point(mid[active], radius + bound, p=np.inf,
                                                  return_sorted=True)
                counts = np.fromiter(map(len, neighbors), dtype=int, count=len(active))
                if not counts.any():
                    continue
                a = np.repeat(active, counts)
                b = ids[np.fromiter(chain.from_iterable(neighbors), dtype=int, count=len(a))]
                keep = (np.abs(mid[a] - self.mid[b]) <= half[a] + self.half[b]).all(axis=1)
                a, b = a[keep], b[keep]
                if len(a):
                    hit = proper_crossings(cloth[a], self.tri[b])
                    witness[a[hit]] = b[hit]
        return witness


def edges(faces):
    pairs = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    return np.unique(np.sort(pairs, axis=1), axis=0)


def lengths(vertices, pairs):
    return np.linalg.norm(vertices[pairs[:, 0]] - vertices[pairs[:, 1]], axis=1)


def stretch(pairs, rest, posed):
    # Rank by excess over double rest length. Very short edges otherwise
    # dominate the ratios even when the absolute change is imperceptible.
    score = posed - 2 * rest
    i = int(np.argmax(score))
    return dict(edge=pairs[i].tolist(), rest=float(rest[i]), posed=float(posed[i]),
                excess=float(score[i]), flagged=int(np.count_nonzero(score > 1.0)))


def edge_budget(rest, prev_lengths, base_lengths=None):
    """Return (ref_excess, ref_peak, cap_lengths) shared by limit_edges() and guard().

    When base_lengths is supplied, anchors allowances to the tighter of the
    original transfer and previously accepted fit so successive passes cannot
    compound edge budgets or silently undo earlier tension relief, while
    preserving legitimate deformation required by extreme body sizes.
    """
    prev_excess = np.maximum(0.0, prev_lengths - 2.0 * rest)
    if base_lengths is not None:
        base_excess = np.maximum(0.0, base_lengths - 2.0 * rest)
        ref_excess = np.minimum(base_excess, prev_excess)
        ref_peak = min(float(base_excess.max(initial=0.0)), float(prev_excess.max(initial=0.0)))
    else:
        ref_excess = prev_excess
        ref_peak = float(prev_excess.max(initial=0.0))
    cap = 2.0 * rest + np.minimum(ref_excess + 3.0, ref_peak * 1.12 + 0.5)
    return ref_excess, ref_peak, cap


def seam_pairs(groups):
    """Flatten coincident seam groups into pairwise index links for element-wise checks."""
    return np.array([(g[0], i) for g in groups for i in g[1:]], int).reshape(-1, 2)


def field_fingerprint(*deltas, decimals=3):
    """Deterministic digest of quantized displacement fields (direction + distribution sensitive)."""
    h = hashlib.blake2b(digest_size=16)
    for d in deltas:
        arr = np.ascontiguousarray(np.round(np.asarray(d, dtype=np.float64), decimals), dtype=np.float32)
        arr[arr == 0.0] = 0.0
        h.update(str(arr.shape).encode('ascii'))
        h.update(arr.tobytes())
    return h.digest()


def stress_pose(label):
    """Combined growth and single sliders above 100% are stress checks."""
    return label.startswith('growth_combo/') or (
        label.startswith('growth/') and float(label.rsplit('/', 1)[1]) > 1)
