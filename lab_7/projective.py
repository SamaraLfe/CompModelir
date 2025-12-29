
# projective.py - generalized projective (P^{n-1}) covering graph and SCC
import numpy as np
import sys
from itertools import product

# Optional fast path for n=3 using C core
try:
    from core import map_points as _map_points_3d
    _HAS_CORE_3D = True
except Exception:
    _HAS_CORE_3D = False

def _cell_centers_1d(depth: int):
    m = 2**depth
    h = 2.0/m
    xs = -1.0 + h*(0.5 + np.arange(m))
    return xs, h, m

def _flatten_index(idxs, m):
    val = 0
    for t in idxs:
        val = val*m + int(t)
    return val

def _unflatten_index(val, m, dim):
    out = [0]*dim
    for k in range(dim-1, -1, -1):
        out[k] = val % m
        val //= m
    return tuple(out)

def build_graph(A, depth: int = 5, samples_per_axis: int = 2):
    # Build covering graph for A*: P^{n-1} -> P^{n-1} using uniform grid in each chart.
    # For n=3 uses a C fast-path; otherwise uses NumPy/Python.
    # Returns: edges(list[set]), m, xs (1D centers), n (size), dim (n-1)
    A = np.asarray(A, dtype=np.float64)
    if A.ndim != 2 or A.shape[0] != A.shape[1]:
        raise ValueError("A must be a square matrix")
    n = A.shape[0]
    dim = n - 1
    xs, h, m = _cell_centers_1d(depth)
    s = int(samples_per_axis)
    if s <= 1:
        sample_offsets = np.array([0.0])
    else:
        sample_offsets = np.linspace(-0.5, 0.5, s) * (2.0/m)

    n_nodes = n * (m**dim)
    edges = [set() for _ in range(n_nodes)]

    def chart_base(c):
        return c * (m**dim)

    # Fast path for n=3
    if n == 3 and _HAS_CORE_3D:
        charts, uu, vv, src_nodes = [], [], [], []
        for c in range(3):
            for i in range(m):
                for j in range(m):
                    u0, v0 = xs[i], xs[j]
                    U = (u0 + sample_offsets[:,None]).repeat(s, axis=1).ravel()
                    V = (v0 + sample_offsets[None,:]).repeat(s, axis=0).ravel()
                    charts.append(np.full(U.shape, c, dtype=np.int32))
                    uu.append(U); vv.append(V)
                    nid = chart_base(c) + (i*m + j)
                    src_nodes.append(np.full(U.shape, nid, dtype=np.int64))
        charts = np.concatenate(charts)
        uu = np.concatenate(uu); vv = np.concatenate(vv)
        src_nodes = np.concatenate(src_nodes)
        out_ch, out_u, out_v = _map_points_3d(A.reshape(9), charts, uu, vv)
        ii = np.floor((out_u + 1.0) * 0.5 * m).astype(int)
        jj = np.floor((out_v + 1.0) * 0.5 * m).astype(int)
        ii = np.clip(ii,0,m-1); jj = np.clip(jj,0,m-1)
        tgt_nodes = out_ch.astype(np.int64) * (m*m) + ii.astype(np.int64)*m + jj.astype(np.int64)
        for s_n, t_n in zip(src_nodes, tgt_nodes):
            edges[int(s_n)].add(int(t_n))
        return edges, m, xs, n, dim

    # General path for arbitrary n
    others = [tuple(k for k in range(n) if k != c) for c in range(n)]
    for c in range(n):
        base_c = chart_base(c)
        for idxs in product(range(m), repeat=dim):
            center = np.array([xs[t] for t in idxs], dtype=np.float64)
            src_node = base_c + _flatten_index(idxs, m)
            for offs in product(sample_offsets, repeat=dim):
                loc = center + np.array(offs)
                w = np.empty(n, dtype=np.float64)
                w[c] = 1.0
                w[list(others[c])] = loc
                W = A @ w
                oc = int(np.argmax(np.abs(W)))
                denom = W[oc]
                if denom == 0.0:
                    oc = c; loc_out = np.zeros(dim, dtype=np.float64)
                else:
                    loc_out = W[list(others[oc])] / denom
                    np.clip(loc_out, -1.0, 1.0, out=loc_out)
                tgt_idxs = tuple(int(np.clip(np.floor((val+1.0)*0.5*m), 0, m-1)) for val in loc_out)
                tgt_node = chart_base(oc) + _flatten_index(tgt_idxs, m)
                edges[src_node].add(int(tgt_node))
    return edges, m, xs, n, dim

def strongly_connected_components(edges):
    # Tarjan's algorithm
    n = len(edges)
    sys.setrecursionlimit(max(10000, n+10))
    index = 0
    indices = [-1]*n
    lowlink = [0]*n
    onstack = [False]*n
    S = []
    result = []
    def strongconnect(v):
        nonlocal index
        indices[v] = index; lowlink[v] = index; index += 1
        S.append(v); onstack[v] = True
        for w in edges[v]:
            if indices[w] == -1:
                strongconnect(w); lowlink[v] = min(lowlink[v], lowlink[w])
            elif onstack[w]:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp = []
            while True:
                w = S.pop(); onstack[w] = False
                comp.append(w)
                if w == v: break
            result.append(comp)
    for v in range(n):
        if indices[v] == -1:
            strongconnect(v)
    return result

def chain_recurrent_nodes(edges):
    sccs = strongly_connected_components(edges)
    cr_nodes = set()
    for comp in sccs:
        if len(comp) >= 2:
            cr_nodes.update(comp)
        elif len(comp) == 1:
            v = comp[0]
            if v in edges[v]: cr_nodes.add(v)
    return cr_nodes

def nodes_by_chart(cr_nodes, m, n, dim):
    res = {c:[] for c in range(n)}
    for node in cr_nodes:
        c = node // (m**dim)
        rem = node % (m**dim)
        res[c].append(_unflatten_index(rem, m, dim))
    return res
