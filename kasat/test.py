#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import math
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import ast
from collections import defaultdict

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure


TEMPLATES = [
    {
        "name": "Жюлиа",
        "tau": "0",
        "fx": "x*x - y*y + a",
        "fy": "2*x*y + b",
        "params": "a=-0.5; b=-0.5",
    },
    {
        "name": "Икеда",
        "tau": "0.4 - 6/(1 + x*x + y*y)",
        "fx": "d + a*(x*cos(tau) - y*sin(tau))",
        "fy": "b*(x*sin(tau) + y*cos(tau))",
        "params": "d=2; a=-0.9; b=0.9",
    },
    {
        "name": "Хенона",
        "tau": "0",
        "fx": "1 - a*x*x + y",
        "fy": "b*x",
        "params": "a=1.4; b=0.3",
    },
    {
        "name": "custom",
        "tau": "0",
        "fx": "x*(a - x*x)",
        "fy": "b*y",
        "params": "a=1.25; b=0.5",
    },
]


# ============================================================
# Ikeda map (11.4) + Jacobian
# ============================================================

def ikeda_map(x, y, d=2.0, a=-0.9, b=0.9):
    r2 = x * x + y * y
    tau = 0.4 - 6.0 / (1.0 + r2)
    c = math.cos(tau)
    s = math.sin(tau)
    xn = d + a * (x * c - y * s)
    yn = b * (x * s + y * c)
    return xn, yn


def ikeda_jacobian(x, y, a=-0.9, b=0.9):
    r2 = x * x + y * y
    denom = 1.0 + r2
    tau = 0.4 - 6.0 / denom
    c = math.cos(tau)
    s = math.sin(tau)

    tx = 12.0 * x / (denom * denom)
    ty = 12.0 * y / (denom * denom)

    df1dx = a * (c - (x * s + y * c) * tx)
    df1dy = a * (-s - (x * s + y * c) * ty)

    df2dx = b * (s + (x * c - y * s) * tx)
    df2dy = b * (c + (x * c - y * s) * ty)

    return np.array([[df1dx, df1dy],
                     [df2dx, df2dy]], dtype=float)


# ============================================================
# SCC (Kosaraju) + chain-recurrent nodes
# ============================================================

def kosaraju_scc(n, edges):
    g = [[] for _ in range(n)]
    gr = [[] for _ in range(n)]
    for u, vs in edges.items():
        g[u].extend(vs)
        for v in vs:
            gr[v].append(u)

    visited = [False] * n
    order = []

    def dfs1(start):
        st = [(start, 0)]
        visited[start] = True
        while st:
            v, it = st[-1]
            if it < len(g[v]):
                to = g[v][it]
                st[-1] = (v, it + 1)
                if not visited[to]:
                    visited[to] = True
                    st.append((to, 0))
            else:
                order.append(v)
                st.pop()

    for i in range(n):
        if not visited[i]:
            dfs1(i)

    comp = [-1] * n
    comps = []

    def dfs2(start, cid):
        st = [start]
        comp[start] = cid
        nodes = []
        while st:
            v = st.pop()
            nodes.append(v)
            for to in gr[v]:
                if comp[to] == -1:
                    comp[to] = cid
                    st.append(to)
        return nodes

    cid = 0
    for v in reversed(order):
        if comp[v] == -1:
            nodes = dfs2(v, cid)
            comps.append(nodes)
            cid += 1

    return comp, comps


def recurrent_nodes_from_scc(n, edges, comps):
    has_self = [False] * n
    for u, vs in edges.items():
        for v in vs:
            if u == v:
                has_self[u] = True

    rec = np.zeros(n, dtype=bool)
    for nodes in comps:
        if len(nodes) > 1:
            rec[nodes] = True
        else:
            v = nodes[0]
            if has_self[v]:
                rec[v] = True
    return rec


# ============================================================
# Sampling offsets inside a cell
# ============================================================

def make_offsets(scan_points):
    p = int(max(1, round(math.sqrt(max(1, scan_points)))))
    xs = (np.arange(p) + 0.5) / p
    return [(float(a), float(b)) for a in xs for b in xs]


# ============================================================
# Ω localization on the plane (grid refinement)
# ============================================================

def build_edges_plane(active_mask, nx, ny, x0, x1, y0, y1, offsets, map_func):
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny

    def idx(ix, iy):
        return iy * nx + ix

    edges = {}
    ys, xs = np.where(active_mask)
    for iy, ix in zip(ys, xs):
        u = idx(ix, iy)
        out = set()

        cx0 = x0 + ix * dx
        cy0 = y0 + iy * dy

        for ox, oy in offsets:
            x = cx0 + ox * dx
            y = cy0 + oy * dy
            xn, yn = map_func(x, y)
            if x0 <= xn < x1 and y0 <= yn < y1:
                jx = int((xn - x0) / dx)
                jy = int((yn - y0) / dy)
                if 0 <= jx < nx and 0 <= jy < ny and active_mask[jy, jx]:
                    out.add(idx(jx, jy))

        edges[u] = list(out) if out else []
    return edges


def localize_plane(x0, x1, y0, y1, h, loc_iters, scan_points, map_func):
    nx = int(math.ceil((x1 - x0) / h))
    ny = int(math.ceil((y1 - y0) / h))
    nx = max(nx, 16)
    ny = max(ny, 16)

    active = np.ones((ny, nx), dtype=bool)
    offsets = make_offsets(scan_points)

    for lvl in range(loc_iters):
        edges = build_edges_plane(active, nx, ny, x0, x1, y0, y1, offsets, map_func)
        n = nx * ny
        _, comps = kosaraju_scc(n, edges)
        rec = recurrent_nodes_from_scc(n, edges, comps).reshape((ny, nx))
        active = rec

        if lvl != loc_iters - 1:
            active = np.repeat(np.repeat(active, 2, axis=0), 2, axis=1)
            nx *= 2
            ny *= 2

    edges = build_edges_plane(active, nx, ny, x0, x1, y0, y1, offsets, map_func)
    n = nx * ny
    _, comps = kosaraju_scc(n, edges)

    active_flat = active.reshape(-1)
    scc_nodes = []
    scc_sizes = []
    for nodes in comps:
        nodes_act = [v for v in nodes if active_flat[v]]
        if nodes_act:
            scc_nodes.append(nodes_act)
            scc_sizes.append(len(nodes_act))

    order = np.argsort(scc_sizes)[::-1]
    scc_nodes = [scc_nodes[i] for i in order]
    scc_sizes = [scc_sizes[i] for i in order]

    return active, nx, ny, scc_nodes, offsets


# ============================================================
# P^1 helpers
# ============================================================

_EPS = 1e-15


class _Dual:
    __slots__ = ("val", "dx", "dy")

    def __init__(self, val, dx=0.0, dy=0.0):
        self.val = float(val)
        self.dx = float(dx)
        self.dy = float(dy)

    def __add__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        return _Dual(self.val + other.val, self.dx + other.dx, self.dy + other.dy)

    __radd__ = __add__

    def __sub__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        return _Dual(self.val - other.val, self.dx - other.dx, self.dy - other.dy)

    def __rsub__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        return _Dual(other.val - self.val, other.dx - self.dx, other.dy - self.dy)

    def __mul__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        return _Dual(
            self.val * other.val,
            self.dx * other.val + self.val * other.dx,
            self.dy * other.val + self.val * other.dy,
        )

    __rmul__ = __mul__

    def __truediv__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        inv = 1.0 / other.val
        return _Dual(
            self.val * inv,
            (self.dx * other.val - self.val * other.dx) * inv * inv,
            (self.dy * other.val - self.val * other.dy) * inv * inv,
        )

    def __rtruediv__(self, other):
        other = other if isinstance(other, _Dual) else _Dual(other)
        return other.__truediv__(self)

    def __pow__(self, power):
        if isinstance(power, _Dual):
            raise ValueError("Степень должна быть числом (используйте ** с константой).")
        p = float(power)
        valp = self.val**p
        if abs(self.val) < _EPS and p < 1.0:
            return _Dual(valp, 0.0, 0.0)
        coef = p * (self.val ** (p - 1.0))
        return _Dual(valp, coef * self.dx, coef * self.dy)

    def __rpow__(self, base):
        raise ValueError("Выражение вида a**x не поддерживается (поменяйте местами).")

    def __neg__(self):
        return _Dual(-self.val, -self.dx, -self.dy)


def _dual_sin(z):
    if isinstance(z, _Dual):
        c = math.cos(z.val)
        return _Dual(math.sin(z.val), z.dx * c, z.dy * c)
    return math.sin(z)


def _dual_cos(z):
    if isinstance(z, _Dual):
        s = -math.sin(z.val)
        return _Dual(math.cos(z.val), z.dx * s, z.dy * s)
    return math.cos(z)


def _dual_tan(z):
    if isinstance(z, _Dual):
        c = math.cos(z.val)
        sec2 = 1.0 / (c * c)
        return _Dual(math.tan(z.val), z.dx * sec2, z.dy * sec2)
    return math.tan(z)


def _dual_exp(z):
    if isinstance(z, _Dual):
        e = math.exp(z.val)
        return _Dual(e, z.dx * e, z.dy * e)
    return math.exp(z)


def _dual_log(z):
    if isinstance(z, _Dual):
        inv = 1.0 / z.val
        return _Dual(math.log(z.val), z.dx * inv, z.dy * inv)
    return math.log(z)


def _dual_sqrt(z):
    if isinstance(z, _Dual):
        r = math.sqrt(z.val)
        inv2r = 0.5 / r if r > _EPS else 0.0
        return _Dual(r, z.dx * inv2r, z.dy * inv2r)
    return math.sqrt(z)


def _dual_abs(z):
    if isinstance(z, _Dual):
        if z.val > 0:
            return z
        if z.val < 0:
            return _Dual(-z.val, -z.dx, -z.dy)
        return _Dual(0.0, 0.0, 0.0)
    return abs(z)


def _normalize_expr_text(s):
    s = (s or "").strip()
    if not s:
        return s
    return (
        s.replace("−", "-")
        .replace("×", "*")
        .replace("∗", "*")
        .replace("·", "*")
        .replace("math.", "")
        .replace("÷", "/")
        .replace("^", "**")
        .replace("π", "pi")
    )


_ALLOWED_FUNCS = {
    "sin": _dual_sin,
    "cos": _dual_cos,
    "tan": _dual_tan,
    "exp": _dual_exp,
    "log": _dual_log,
    "sqrt": _dual_sqrt,
    "abs": _dual_abs,
}


def _compile_math_expr(expr, *, allowed_names):
    expr = _normalize_expr_text(expr)
    if not expr:
        raise ValueError("Пустое выражение.")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"Синтаксическая ошибка в выражении: {e.msg}") from e

    allowed_nodes = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.Mod,
        ast.USub,
        ast.UAdd,
        ast.Call,
        ast.Name,
        ast.Load,
        ast.Constant,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_nodes):
            raise ValueError(f"Недопустимая конструкция в выражении: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
                raise ValueError("Разрешены только функции: " + ", ".join(sorted(_ALLOWED_FUNCS)))
        if isinstance(node, ast.Name) and node.id not in allowed_names:
            raise ValueError(f"Неизвестное имя '{node.id}'. Разрешены: {', '.join(sorted(allowed_names))}")

    return compile(tree, "<expr>", "eval")


def _make_map_and_jacobian(expr_tau, expr_x, expr_y, constants):
    constants = dict(constants or {})
    norm_tau = _normalize_expr_text(expr_tau)
    norm_x = _normalize_expr_text(expr_x)
    norm_y = _normalize_expr_text(expr_y)

    default_tau = _normalize_expr_text("0.4 - 6/(1 + x*x + y*y)")
    default_x = _normalize_expr_text("d + a*(x*cos(tau) - y*sin(tau))")
    default_y = _normalize_expr_text("b*(x*sin(tau) + y*cos(tau))")

    if norm_tau == default_tau and norm_x == default_x and norm_y == default_y:
        d = float(constants.get("d", 2.0))
        a = float(constants.get("a", -0.9))
        b = float(constants.get("b", 0.9))

        def map_func(x, y):
            return ikeda_map(x, y, d=d, a=a, b=b)

        def jacobian_func(x, y):
            return ikeda_jacobian(x, y, a=a, b=b)

        return map_func, jacobian_func

    allowed_names = {"x", "y", "tau", "pi"} | set(constants.keys()) | set(_ALLOWED_FUNCS.keys())
    code_tau = _compile_math_expr(expr_tau, allowed_names=allowed_names)
    code_x = _compile_math_expr(expr_x, allowed_names=allowed_names)
    code_y = _compile_math_expr(expr_y, allowed_names=allowed_names)

    def _eval_all(x, y, use_dual):
        env = dict(_ALLOWED_FUNCS)
        env["pi"] = math.pi
        env.update(constants)
        if use_dual:
            env["x"] = _Dual(x, 1.0, 0.0)
            env["y"] = _Dual(y, 0.0, 1.0)
        else:
            env["x"] = float(x)
            env["y"] = float(y)
        tau = eval(code_tau, {"__builtins__": {}}, env)
        env["tau"] = tau
        xn = eval(code_x, {"__builtins__": {}}, env)
        yn = eval(code_y, {"__builtins__": {}}, env)
        return xn, yn

    def map_func(x, y):
        xn, yn = _eval_all(x, y, use_dual=False)
        return float(xn), float(yn)

    def jacobian_func(x, y):
        xn, yn = _eval_all(x, y, use_dual=True)
        if not isinstance(xn, _Dual) or not isinstance(yn, _Dual):
            raise ValueError("Уравнения должны зависеть от x,y (не только константы).")
        return np.array([[xn.dx, xn.dy], [yn.dx, yn.dy]], dtype=float)

    return map_func, jacobian_func


def normalize_direction(vx, vy):
    n = math.hypot(vx, vy)
    if n < _EPS:
        return 1.0, 0.0
    vx /= n
    vy /= n
    if (vx < -_EPS) or (abs(vx) <= _EPS and vy < 0.0):
        vx = -vx
        vy = -vy
    return vx, vy


def chart_coord_to_dir(chart_idx, coord):
    coord = max(-1.0, min(1.0, float(coord)))
    if chart_idx == 0:
        return normalize_direction(coord, 1.0)
    else:
        return normalize_direction(1.0, coord)


def dir_to_chart_coord(vx, vy):
    vx, vy = normalize_direction(vx, vy)
    if abs(vy) >= abs(vx):
        chart_idx = 0
        coord = (vx / vy) if abs(vy) > _EPS else 0.0
    else:
        chart_idx = 1
        coord = (vy / vx) if abs(vx) > _EPS else 0.0
    coord = max(-1.0, min(1.0, float(coord)))
    return chart_idx, coord


def bin_from_coord(coord, ndir):
    t = (coord + 1.0) * 0.5
    b = int(math.floor(t * ndir))
    return max(0, min(ndir - 1, b))


# ============================================================
# Bundle graph (FAST) with edge-support filtering + progress + cancel
# ============================================================

def build_bundle_graph_filtered_fast(
    base_mask, nx, ny, x0, x1, y0, y1,
    ndir, map_func, jacobian_func,
    samples_per_side=2,
    dir_samples_per_bin=3,
    min_target_fraction=0.20,
    progress_cb=None,
    cancel_event=None,
):
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny

    sample_offsets = [((i + 0.5) / samples_per_side, (j + 0.5) / samples_per_side)
                      for i in range(samples_per_side) for j in range(samples_per_side)]

    # предвычисляем направления для каждого (chart, bin, sdir)
    dirs = [[[] for _ in range(ndir)] for _ in range(2)]
    for chart_idx in (0, 1):
        for bin_idx in range(ndir):
            lst = []
            for sdir in range(dir_samples_per_bin):
                frac = (sdir + 0.5) / max(1, dir_samples_per_bin)
                coord = -1.0 + (bin_idx + frac) * (2.0 / ndir)
                vx, vy = chart_coord_to_dir(chart_idx, coord)
                lst.append((vx, vy))
            dirs[chart_idx][bin_idx] = lst

    def node_id(cell, chart_idx, bin_idx):
        return cell * (2 * ndir) + chart_idx * ndir + bin_idx

    def locate_base_cell(x, y):
        if not (x0 <= x < x1 and y0 <= y < y1):
            return -1
        jx = int((x - x0) / dx)
        jy = int((y - y0) / dy)
        if 0 <= jx < nx and 0 <= jy < ny and base_mask[jy, jx]:
            return jy * nx + jx
        return -1

    edges = {}

    ys, xs = np.where(base_mask)
    total_base = len(xs)
    if total_base == 0:
        return edges

    # чтобы не “дёргать” UI слишком часто
    tick_every = max(200, total_base // 200)

    for idx_cell, (iy, ix) in enumerate(zip(ys, xs)):
        if cancel_event is not None and cancel_event.is_set():
            break

        if progress_cb is not None and (idx_cell % tick_every == 0 or idx_cell == total_base - 1):
            progress_cb(idx_cell + 1, total_base)

        base_cell = iy * nx + ix
        ax = x0 + ix * dx
        ay = y0 + iy * dy

        for chart_idx in (0, 1):
            d_chart = dirs[chart_idx]
            for bin_idx in range(ndir):
                counts = {}
                valid = 0

                for (vx, vy) in d_chart[bin_idx]:
                    for ox, oy in sample_offsets:
                        x = ax + ox * dx
                        y = ay + oy * dy

                        xn, yn = map_func(x, y)
                        base_to = locate_base_cell(xn, yn)
                        if base_to < 0:
                            continue

                        J = jacobian_func(x, y)
                        j00 = float(J[0, 0]); j01 = float(J[0, 1])
                        j10 = float(J[1, 0]); j11 = float(J[1, 1])

                        w0 = j00 * vx + j01 * vy
                        w1 = j10 * vx + j11 * vy
                        if math.hypot(w0, w1) < 1e-14:
                            continue

                        valid += 1

                        chart_to, coord_to = dir_to_chart_coord(w0, w1)
                        bin_to = bin_from_coord(coord_to, ndir)
                        tid = node_id(base_to, chart_to, bin_to)
                        counts[tid] = counts.get(tid, 0) + 1

                if not counts:
                    continue

                # порог от реально валидных семплов (иначе можно “убить” ребра на границах)
                thr = max(1, int(math.ceil(min_target_fraction * max(1, valid))))
                targets = [t for (t, c) in counts.items() if c >= thr]
                if targets:
                    edges[node_id(base_cell, chart_idx, bin_idx)] = targets

    return edges


def occ_from_bundle_nodes(nodes, ndir):
    occ_alpha = np.zeros(ndir, dtype=bool)
    occ_beta = np.zeros(ndir, dtype=bool)
    for node in nodes:
        rem = node % (2 * ndir)
        chart = rem // ndir
        k = rem % ndir
        if chart == 0:
            occ_alpha[k] = True
        else:
            occ_beta[k] = True
    return occ_alpha, occ_beta


def compute_bundle_components_per_base_fast(
    base_masks, nx, ny, x0, x1, y0, y1,
    ndir, map_func, jacobian_func,
    samples_per_side=2,
    dir_samples_per_bin=3,
    min_target_fraction=0.20,
    limit_per_base=2,
    progress_cb=None,
    cancel_event=None,
):
    out_all = []

    for bi, mask in enumerate(base_masks):
        if cancel_event is not None and cancel_event.is_set():
            break

        def prog(i, n):
            if progress_cb is not None:
                progress_cb(bi, len(base_masks), i, n)

        g = build_bundle_graph_filtered_fast(
            mask, nx, ny, x0, x1, y0, y1,
            ndir, map_func, jacobian_func,
            samples_per_side=samples_per_side,
            dir_samples_per_bin=dir_samples_per_bin,
            min_target_fraction=min_target_fraction,
            progress_cb=prog,
            cancel_event=cancel_event,
        )

        node_set = set(g.keys())
        for outs in g.values():
            node_set.update(outs)

        if not node_set:
            out_all.append([])
            continue

        nodes_list = list(node_set)
        idmap = {node: idx for idx, node in enumerate(nodes_list)}

        g_sub = {idmap[u]: [] for u in nodes_list}
        for u, outs in g.items():
            uu = idmap[u]
            for v in outs:
                if v in idmap:
                    g_sub[uu].append(idmap[v])

        n = len(nodes_list)
        _, comps = kosaraju_scc(n, g_sub)
        rec_mask = recurrent_nodes_from_scc(n, g_sub, comps)

        comps_rec = []
        for comp in comps:
            if comp and any(rec_mask[idx] for idx in comp):
                comps_rec.append([nodes_list[idx] for idx in comp])

        # если не хватило рекуррентных компонент, добираем крупнейшие общие
        if len(comps_rec) < limit_per_base:
            comps_all = [[nodes_list[idx] for idx in comp] for comp in comps if comp]
            comps_all.sort(key=len, reverse=True)
            for comp in comps_all:
                if comp in comps_rec:
                    continue
                comps_rec.append(comp)
                if len(comps_rec) >= limit_per_base:
                    break

        # если всё ещё одна компонента, разделим по карте (alpha/beta)
        if len(comps_rec) == 1:
            comp0 = comps_rec[0]
            comp_alpha = [n for n in comp0 if (n % (2 * ndir)) < ndir]
            comp_beta = [n for n in comp0 if (n % (2 * ndir)) >= ndir]
            if comp_alpha and comp_beta:
                comps_rec = [comp_alpha, comp_beta]

        comps_rec.sort(key=len, reverse=True)

        comps_final = []
        for comp_nodes in comps_rec[:limit_per_base]:
            occ0, occ1 = occ_from_bundle_nodes(comp_nodes, ndir)
            comps_final.append((comp_nodes, len(comp_nodes), occ0, occ1))

        out_all.append(comps_final)

    return out_all


# ============================================================
# GUI
# ============================================================

class App(tk.Tk):
    _DEFAULT_MAX_BASE_COMPONENTS = 10
    _MAX_BUNDLE_COMPONENTS = 2

    def __init__(self):
        super().__init__()
        self.title("Икеда: Ω и P¹ (прогресс + стоп)")
        self.geometry("1280x720")

        self.data = None
        self._cancel_event = threading.Event()
        self._worker_alive = False

        self._build_ui()
        self._build_plot()

    @staticmethod
    def _parse_index_choice(s):
        s = (s or "").strip()
        if s == "Все" or s == "":
            return None
        head = s.split()[0]
        return int(head) - 1

    def _build_ui(self):
        root = ttk.Frame(self)
        root.pack(fill="both", expand=True)

        self.left = ttk.Frame(root, padding=10)
        self.left.pack(side="left", fill="y")

        self.right = ttk.Frame(root, padding=10)
        self.right.pack(side="right", fill="both", expand=True)

        # --- Params ---
        p = ttk.LabelFrame(self.left, text="Параметры", padding=10)
        p.pack(fill="x")

        template_names = [tpl["name"] for tpl in TEMPLATES]
        default_template = "Икеда" if "Икеда" in template_names else template_names[0]
        ttk.Label(p, text="Шаблон:").grid(row=0, column=0, sticky="w")
        self.template = tk.StringVar(value=default_template)
        self.template_cb = ttk.Combobox(p, textvariable=self.template, state="readonly", values=template_names)
        self.template_cb.grid(row=0, column=1, sticky="ew", padx=6)
        p.columnconfigure(1, weight=1)
        self.template_cb.bind("<<ComboboxSelected>>", lambda e: self.on_template_selected())

        # --- Equations ---
        eq = ttk.LabelFrame(self.left, text="Уравнения", padding=10)
        eq.pack(fill="x", pady=(10, 0))

        self.eq_tau = tk.StringVar(value="")
        self.eq_x = tk.StringVar(value="")
        self.eq_y = tk.StringVar(value="")

        ttk.Label(eq, text="τ(x,y) =").grid(row=0, column=0, sticky="nw")
        ttk.Entry(eq, textvariable=self.eq_tau).grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ttk.Label(eq, text="xₙ₊₁ =").grid(row=1, column=0, sticky="nw", pady=(6, 0))
        ttk.Entry(eq, textvariable=self.eq_x).grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        ttk.Label(eq, text="yₙ₊₁ =").grid(row=2, column=0, sticky="nw")
        ttk.Entry(eq, textvariable=self.eq_y).grid(row=2, column=1, sticky="ew", padx=(6, 0))
        eq.columnconfigure(1, weight=1)

        # --- Constants ---
        c = ttk.LabelFrame(self.left, text="Константы", padding=10)
        c.pack(fill="x", pady=(10, 0))
        self.params = tk.StringVar(value="d=2.0; a=-0.9; b=0.9")
        ttk.Entry(c, textvariable=self.params).pack(fill="x")

        # --- Domain ---
        a = ttk.LabelFrame(self.left, text="Область M", padding=10)
        a.pack(fill="x", pady=(10, 0))

        self.x0 = tk.DoubleVar(value=-1.1)
        self.x1 = tk.DoubleVar(value=3.4)
        self.y0 = tk.DoubleVar(value=-1.5)
        self.y1 = tk.DoubleVar(value=1.8)

        ttk.Label(a, text="x0").grid(row=0, column=0, sticky="w")
        ttk.Entry(a, textvariable=self.x0, width=8).grid(row=0, column=1, padx=6)
        ttk.Label(a, text="x1").grid(row=0, column=2, sticky="w")
        ttk.Entry(a, textvariable=self.x1, width=8).grid(row=0, column=3, padx=6)

        ttk.Label(a, text="y0").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(a, textvariable=self.y0, width=8).grid(row=1, column=1, padx=6, pady=(6, 0))
        ttk.Label(a, text="y1").grid(row=1, column=2, sticky="w", pady=(6, 0))
        ttk.Entry(a, textvariable=self.y1, width=8).grid(row=1, column=3, padx=6, pady=(6, 0))

        # --- Localization ---
        l = ttk.LabelFrame(self.left, text="Локализация", padding=10)
        l.pack(fill="x", pady=(10, 0))

        self.h = tk.DoubleVar(value=0.08)
        self.scan_pts = tk.IntVar(value=25)
        self.loc_iters = tk.IntVar(value=4)
        self.ndir = tk.IntVar(value=64)

        ttk.Label(l, text="h").grid(row=0, column=0, sticky="w")
        ttk.Entry(l, textvariable=self.h, width=8).grid(row=0, column=1, padx=6)
        ttk.Label(l, text="Скан/ячейку").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(l, textvariable=self.scan_pts, width=8).grid(row=1, column=1, padx=6, pady=(6, 0))
        ttk.Label(l, text="Итерации").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(l, textvariable=self.loc_iters, width=8).grid(row=2, column=1, padx=6, pady=(6, 0))
        ttk.Label(l, text="кол-во отрезков (P¹)").grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(l, textvariable=self.ndir, width=8).grid(row=3, column=1, padx=6, pady=(6, 0))

        # --- P1 graph params ---
        bpar = ttk.LabelFrame(self.left, text="P¹ граф (скорость/качество)", padding=10)
        bpar.pack(fill="x", pady=(10, 0))

        self.b_sps = tk.IntVar(value=2)        # samples_per_side
        self.b_dspb = tk.IntVar(value=3)       # dir_samples_per_bin
        self.b_thr = tk.DoubleVar(value=0.20)  # min_target_fraction

        ttk.Label(bpar, text="огран. отрезков").grid(row=0, column=0, sticky="w")
        ttk.Entry(bpar, textvariable=self.b_sps, width=8).grid(row=0, column=1, padx=6)
        ttk.Label(bpar, text="кол-во направлений").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(bpar, textvariable=self.b_dspb, width=8).grid(row=1, column=1, padx=6, pady=(6, 0))
        ttk.Label(bpar, text="коэф зашумления").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(bpar, textvariable=self.b_thr, width=8).grid(row=2, column=1, padx=6, pady=(6, 0))

        # --- Selection ---
        s = ttk.LabelFrame(self.left, text="Отображение", padding=10)
        s.pack(fill="x", pady=(10, 0))

        ttk.Label(s, text="Базовая компонента Ωᵢ:").grid(row=0, column=0, sticky="w")
        self.base_sel = tk.StringVar(value="Все")
        self.base_cb = ttk.Combobox(s, textvariable=self.base_sel, state="readonly", values=["Все"])
        self.base_cb.grid(row=0, column=1, sticky="ew", padx=6)

        ttk.Label(s, text="Компонента расслоения Ωᵢ(k):").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.bundle_sel = tk.StringVar(value="Все")
        self.bundle_cb = ttk.Combobox(s, textvariable=self.bundle_sel, state="readonly", values=["Все"])
        self.bundle_cb.grid(row=1, column=1, sticky="ew", padx=6, pady=(6, 0))
        s.columnconfigure(1, weight=1)

        self.base_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_bundle_list_and_redraw())
        self.bundle_cb.bind("<<ComboboxSelected>>", lambda e: self.redraw_only())

        # --- buttons ---
        btns = ttk.Frame(self.left)
        btns.pack(fill="x", pady=(12, 0))
        self.run_btn = ttk.Button(btns, text="Запустить", command=self.on_run)
        self.run_btn.pack(side="left", fill="x", expand=True)
        self.stop_btn = ttk.Button(btns, text="Остановить", command=self.on_stop, state="disabled")
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.status = ttk.Label(self.left, text="Готов.", foreground="#444")
        self.status.pack(fill="x", pady=(10, 0))
        self.stats = ttk.Label(self.left, text="", foreground="#444")
        self.stats.pack(fill="x")
        self.timing_label = ttk.Label(self.left, text="", foreground="#444")
        self.timing_label.pack(fill="x")

        self.on_template_selected()

    def on_template_selected(self):
        tpl_name = (self.template.get() or "").strip()
        tpl = next((t for t in TEMPLATES if t["name"] == tpl_name), None)
        if tpl:
            self.eq_tau.set(tpl.get("tau", "0"))
            self.eq_x.set(tpl.get("fx", ""))
            self.eq_y.set(tpl.get("fy", ""))
            self.params.set(tpl.get("params", ""))
        else:
            self.eq_tau.set("")
            self.eq_x.set("")
            self.eq_y.set("")

    def _build_plot(self):
        self.fig = Figure(figsize=(9, 6), dpi=100)
        self.ax_plane = self.fig.add_subplot(121)
        self.ax_p1a = self.fig.add_subplot(222)
        self.ax_p1b = self.fig.add_subplot(224)

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        self.fig.tight_layout()
        self.canvas.draw()

    def set_status(self, s):
        self.status.config(text=s)
        self.status.update_idletasks()

    def parse_params(self):
        txt = self.params.get().strip()
        constants = {"d": 2.0, "a": -0.9, "b": 0.9}
        if txt:
            parts = [p.strip() for p in txt.replace(",", ";").split(";") if p.strip()]
            for p in parts:
                if "=" not in p:
                    continue
                k, v = p.split("=", 1)
                k = k.strip()
                v = float(v.strip())
                if k:
                    constants[k] = v
        return constants

    def on_stop(self):
        self._cancel_event.set()
        self.set_status("Останавливаю вычисление...")

    def _plot_plane_component_points(self, comp_mask, nx, ny, x0, x1, y0, y1, color):
        ys, xs = np.where(comp_mask)
        if len(xs) == 0:
            return
        dx = (x1 - x0) / nx
        dy = (y1 - y0) / ny
        X = x0 + (xs + 0.5) * dx
        Y = y0 + (ys + 0.5) * dy
        self.ax_plane.plot(X, Y, linestyle="None", marker=".", markersize=2.0, color=color)

    def _plot_p1_segment(self, ax, occ_list=None, title=""):
        ax.clear()
        ax.set_title(title)
        ax.plot([-1, 1], [0, 0], linewidth=2.0)
        ax.set_xlim(-1.05, 1.05)
        ax.set_ylim(-1.0, 1.0)
        ax.set_yticks([])
        ax.grid(True, alpha=0.15)
        ax.set_xlabel("[-1, 1]")

        if occ_list is None:
            return

        for occ, color in occ_list:
            if occ is None:
                continue
            nd = len(occ)
            ts = np.linspace(-1.0, 1.0, nd, endpoint=False) + (1.0 / nd)
            xs = ts[occ]
            if xs.size > 0:
                ax.plot(xs, np.zeros_like(xs), linestyle="None", marker="|", markersize=14, color=color)

    def on_run(self):
        if self._worker_alive:
            return

        try:
            x0 = float(self.x0.get())
            x1 = float(self.x1.get())
            y0 = float(self.y0.get())
            y1 = float(self.y1.get())
            if not (x1 > x0 and y1 > y0):
                raise ValueError("Нужно x1>x0 и y1>y0")
            h = float(self.h.get())
            scan = int(self.scan_pts.get())
            iters = int(self.loc_iters.get())
            ndir = int(self.ndir.get())
            if iters < 1:
                raise ValueError("Итерации >= 1")
            if ndir < 16:
                raise ValueError("ndir >= 16 (лучше 64..128)")

            sps = int(self.b_sps.get())
            dspb = int(self.b_dspb.get())
            thr = float(self.b_thr.get())
            if sps < 1 or dspb < 1:
                raise ValueError("P¹: samples/side и dir/bin должны быть >= 1")
            if not (0.0 < thr <= 1.0):
                raise ValueError("P¹: thr fraction должно быть в (0,1]")

            constants = self.parse_params()
            map_func, jacobian_func = _make_map_and_jacobian(self.eq_tau.get(), self.eq_x.get(), self.eq_y.get(), constants)

        except Exception as e:
            messagebox.showerror("Ошибка параметров", str(e))
            return

        self._cancel_event.clear()
        self._worker_alive = True
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        self.set_status("Считаю Ω...")
        self.stats.config(text="")
        self.timing_label.config(text="")
        t0 = time.perf_counter()

        def worker():
            try:
                active, nx, ny, scc_nodes, _offsets = localize_plane(x0, x1, y0, y1, h, iters, scan, map_func)
                t_omega = time.perf_counter()

                total_cells = int(nx * ny)
                recurrent_cells = int(np.count_nonzero(active))

                max_base = self._DEFAULT_MAX_BASE_COMPONENTS
                base_masks = []
                base_sizes = []
                for i in range(min(max_base, len(scc_nodes))):
                    m = np.zeros(nx * ny, dtype=bool)
                    m[scc_nodes[i]] = True
                    base_masks.append(m.reshape((ny, nx)))
                    base_sizes.append(len(scc_nodes[i]))

                bundle_by_base = [[] for _ in base_masks]

                def progress_cb(bi, btot, i, n):
                    # обновление статуса через UI поток
                    def _u():
                        self.set_status(f"Считаю P¹: база {bi+1}/{btot}, ячейки {i}/{n} ...")
                    self.after(0, _u)

                if len(base_masks) >= 1 and (not self._cancel_event.is_set()):
                    self.after(0, lambda: self.set_status("Считаю Ωᵢ(k) в P¹ ..."))
                    bundle_by_base = compute_bundle_components_per_base_fast(
                        base_masks, nx, ny, x0, x1, y0, y1,
                        ndir, map_func, jacobian_func,
                        samples_per_side=sps,
                        dir_samples_per_bin=dspb,
                        min_target_fraction=thr,
                        limit_per_base=self._MAX_BUNDLE_COMPONENTS,
                        progress_cb=progress_cb,
                        cancel_event=self._cancel_event,
                    )

                t_end = time.perf_counter()

                if self._cancel_event.is_set():
                    def ui_cancel():
                        self.set_status("Остановлено.")
                        self.run_btn.config(state="normal")
                        self.stop_btn.config(state="disabled")
                        self._worker_alive = False
                    self.after(0, ui_cancel)
                    return

                self.data = {
                    "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                    "nx": nx, "ny": ny,
                    "total_cells": total_cells,
                    "recurrent_cells": recurrent_cells,
                    "base_masks": base_masks,
                    "base_sizes": base_sizes,
                    "bundle_by_base": bundle_by_base,
                    "ndir": ndir,
                    "timing": {
                        "omega_s": float(t_omega - t0),
                        "total_s": float(t_end - t0),
                    },
                }

                def ui_update():
                    sizes = self.data.get("base_sizes", [])
                    base_values = ["Все"] + [f"{i + 1} (|Ω|={sizes[i]})" for i in range(len(base_masks))]
                    self.base_cb["values"] = base_values if base_values else ["Все"]
                    if self.base_sel.get() not in self.base_cb["values"]:
                        self.base_sel.set("Все")

                    self._refresh_bundle_list_and_redraw(force=True)

                    omega_s = self.data["timing"]["omega_s"]
                    total_s = self.data["timing"]["total_s"]
                    self.stats.config(text=f"Ячеек: {total_cells}, возвратных: {recurrent_cells}")
                    self.timing_label.config(text=f"Время: Ω={omega_s:.2f}с, всего={total_s:.2f}с")
                    self.set_status(f"Готово. Сетка: {nx}x{ny}. База: {len(base_masks)} комп.")

                    self.run_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    self._worker_alive = False

                self.after(0, ui_update)

            except Exception as e:
                def ui_err():
                    dt = time.perf_counter() - t0
                    self.timing_label.config(text=f"Время до ошибки: {dt:.2f}с")
                    self.set_status("Ошибка.")
                    self.run_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    self._worker_alive = False
                    messagebox.showerror("Ошибка", f"{e}\n\nВремя до ошибки: {dt:.2f}с.")
                self.after(0, ui_err)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_bundle_list_and_redraw(self, force=False):
        if self.data is None:
            return
        sel = self.base_sel.get().strip()
        bundle_data = self.data.get("bundle_by_base", [])

        bi = self._parse_index_choice(sel)
        if bi is None:
            values = ["Все"]
        else:
            bundles = bundle_data[bi] if bi < len(bundle_data) else []
            values = ["Все"] + [f"{k + 1} (|Ω(k)|={bundles[k][1]})" for k in range(len(bundles))]

        self.bundle_cb["values"] = values
        if force or self.bundle_sel.get() not in values:
            self.bundle_sel.set("Все")

        self.redraw_only()

    def redraw_only(self):
        if self.data is None:
            return

        x0, x1, y0, y1 = self.data["x0"], self.data["x1"], self.data["y0"], self.data["y1"]
        nx, ny = self.data["nx"], self.data["ny"]
        base_masks = self.data["base_masks"]
        ndir = self.data["ndir"]
        bundle_data = self.data.get("bundle_by_base", [])

        self.ax_plane.clear()
        self.ax_plane.set_title("Ω: компоненты")
        self.ax_plane.set_xlabel("x")
        self.ax_plane.set_ylabel("y")
        self.ax_plane.grid(True, alpha=0.2)
        self.ax_plane.set_xlim(x0, x1)
        self.ax_plane.set_ylim(y0, y1)

        base_sel = self.base_sel.get().strip()
        bi = self._parse_index_choice(base_sel)
        palette = ["red", "blue", "green", "orange", "purple", "brown", "black"]

        if bi is None:
            for i, mask in enumerate(base_masks):
                self._plot_plane_component_points(mask, nx, ny, x0, x1, y0, y1, color=palette[i % len(palette)])
        else:
            if 0 <= bi < len(base_masks):
                self._plot_plane_component_points(base_masks[bi], nx, ny, x0, x1, y0, y1, color=palette[bi % len(palette)])

        def union_occ_for_bundles(bundles_local):
            oA = np.zeros(ndir, dtype=bool)
            oB = np.zeros(ndir, dtype=bool)
            for (_, _, oa, ob) in bundles_local:
                oA |= oa
                oB |= ob
            return oA, oB

        if bi is None:
            p1_alpha_list = []
            p1_beta_list = []
            for i in range(len(bundle_data)):
                bundles_i = bundle_data[i] if i < len(bundle_data) else []
                oa, ob = union_occ_for_bundles(bundles_i)
                p1_alpha_list.append((oa, palette[i % len(palette)]))
                p1_beta_list.append((ob, palette[i % len(palette)]))
            title_a = "P¹: карта v₂=1 (α=v₁/v₂ ∈ [-1,1]) — по всем Ωᵢ"
            title_b = "P¹: карта v₁=1 (β=v₂/v₁ ∈ [-1,1]) — по всем Ωᵢ"
        else:
            bundles = bundle_data[bi] if bi < len(bundle_data) else []
            color = palette[bi % len(palette)]

            sel = self.bundle_sel.get().strip()
            ksel = self._parse_index_choice(sel)
            if ksel is None or len(bundles) == 0:
                oa, ob = union_occ_for_bundles(bundles)
                title_a = f"P¹: v₂=1 (α) — Ω{bi+1}(все)"
                title_b = f"P¹: v₁=1 (β) — Ω{bi+1}(все)"
            else:
                k = max(0, min(ksel, len(bundles) - 1))
                (_, _, oa, ob) = bundles[k]
                title_a = f"P¹: v₂=1 (α) — Ω{bi+1}({k+1})"
                title_b = f"P¹: v₁=1 (β) — Ω{bi+1}({k+1})"

            p1_alpha_list = [(oa, color)]
            p1_beta_list = [(ob, color)]

        self._plot_p1_segment(self.ax_p1a, p1_alpha_list, title=title_a)
        self._plot_p1_segment(self.ax_p1b, p1_beta_list, title=title_b)

        self.fig.tight_layout()
        self.canvas.draw()


if __name__ == "__main__":
    App().mainloop()
