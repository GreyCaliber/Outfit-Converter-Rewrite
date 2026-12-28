"""Rest-space correspondence. No posed geometry or collision information is used."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix


def dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def closest(points, triangles):
    """Closest barycentric coordinates for paired point/triangle rows."""
    a, b, c = triangles.transpose(1, 0, 2)
    u, v, d = b-a, c-a, points-a
    n = np.cross(u, v)
    den = dot(n, n)
    valid = den > 1e-24
    den = np.where(valid, den, 1.)
    x = dot(np.cross(d, v), n)/den
    y = dot(np.cross(u, d), n)/den
    w = np.column_stack((1-x-y, x, y))
    diff = d - x[:, None]*u - y[:, None]*v
    best = np.where(valid & (w.min(axis=1) >= 0), dot(diff, diff), np.inf)
    # An outside projection must land on an edge. Degenerate faces also work.
    for i, j in ((0,1), (1,2), (2,0)):
        edge = triangles[:, j] - triangles[:, i]
        start = points - triangles[:, i]
        t = np.clip(dot(start,edge)/np.maximum(dot(edge,edge),1e-30), 0, 1)
        delta = start - t[:,None]*edge
        d2 = dot(delta, delta)
        take = d2 < best
        best[take] = d2[take]
        w[take] = 0
        w[take,i] = 1-t[take]
        w[take,j] = t[take]
    return best, w


def bind(surface, points, *, snap=0.):
    """Find the closest triangle with a conservative centroid-radius search.

    The nearest vertex supplies an upper bound. Use small batches for loose
    clothing, where a point may have many candidate triangles.
    """
    faces, v = surface.faces, surface.vertices
    tris = v[faces]
    centers = tris.mean(axis=1)
    radii = np.linalg.norm(tris-centers[:,None,:], axis=2).max(axis=1)
    tree = cKDTree(centers)
    upper, nearest = cKDTree(v).query(points)
    indices = np.repeat(nearest[:,None], 3, axis=1)
    weights = np.zeros(indices.shape, dtype=float)
    weights[:,0] = 1.
    todo = np.flatnonzero(upper > snap)
    limit = radii.max() + 1e-9
    for start in range(0, len(todo), 256):
        ids = todo[start:start+256]
        hits = tree.query_ball_point(points[ids], upper[ids]+limit, return_sorted=True)
        rows = np.repeat(ids, [len(h) for h in hits])
        cols = np.concatenate(hits).astype(int)
        keep = np.linalg.norm(points[rows]-centers[cols],axis=1) <= upper[rows]+radii[cols]+1e-9
        rows, cols = rows[keep], cols[keep]
        d2, w = closest(points[rows], tris[cols])
        order = np.lexsort((d2, rows))
        select = order[np.r_[True, np.diff(rows[order]) != 0]]
        if not np.array_equal(rows[select], ids):
            raise ValueError('Missing surface correspondence')
        indices[ids] = faces[cols[select]]
        weights[ids] = w[select]
    result = csr_matrix((weights.ravel(),indices.ravel(),np.arange(0,3*len(points)+1,3)),
                        shape=(len(points),len(v)))
    result.sum_duplicates()
    result.eliminate_zeros()
    return result
