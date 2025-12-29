#!/usr/bin/env python3
"""
Инвариантная мера на символическом образе.
CLI-скрипт: строит символический образ (Python или C++ ядро), выполняет
несколько итераций локализации (оставляя только возвратные вершины),
балансирует поток (инвариантную меру) и рисует 3D-график распределения меры.
"""
import argparse
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Set, Tuple

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

CORE_PATH = Path(__file__).parent / "symbolic_core"

# -----------------------
# Парсинг констант
# -----------------------


def parse_constants(s: str):
    consts = {}
    import re
    tokens = re.split(r"[;]|\s+", s.strip())
    for t in tokens:
        if not t:
            continue
        if "=" not in t:
            raise ValueError(f"Неверный формат константы: {t}")
        name, val = t.split("=", 1)
        consts[name.strip()] = float(val.replace(",", "."))
    return consts


# -----------------------
# Построение функций
# -----------------------


def build_map_function(fx_expr: str, fy_expr: str, consts: dict) -> Callable[[float, float], Tuple[float, float]]:
    allowed_math = {name: getattr(math, name) for name in dir(math) if not name.startswith("_")}
    allowed_math["math"] = math

    fx_code = compile(fx_expr, "<fx>", "eval")
    fy_code = compile(fy_expr, "<fy>", "eval")

    def f(x: float, y: float):
        local = {"x": x, "y": y, **consts}
        x_next = eval(fx_code, {"__builtins__": None, **allowed_math}, local)
        y_next = eval(fy_code, {"__builtins__": None, **allowed_math}, local)
        return float(x_next), float(y_next)

    return f


# -----------------------
# SCC (Косарайю)
# -----------------------


def strongly_connected_components(adj: List[Iterable[int]]):
    n = len(adj)
    g = [sorted(nei) for nei in adj]

    visited = [False] * n
    order: List[int] = []

    for v in range(n):
        if visited[v]:
            continue
        stack = [(v, 0)]
        visited[v] = True
        while stack:
            cur, idx = stack[-1]
            if idx < len(g[cur]):
                to = g[cur][idx]
                stack[-1] = (cur, idx + 1)
                if not visited[to]:
                    visited[to] = True
                    stack.append((to, 0))
            else:
                stack.pop()
                order.append(cur)

    rev = [[] for _ in range(n)]
    for u in range(n):
        for v in g[u]:
            rev[v].append(u)
    for r in rev:
        r.sort()

    visited = [False] * n
    comps: List[List[int]] = []
    for v in reversed(order):
        if visited[v]:
            continue
        comp = []
        stack = [v]
        visited[v] = True
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for to in rev[cur]:
                if not visited[to]:
                    visited[to] = True
                    stack.append(to)
        comps.append(comp)
    return comps


def recurrent_vertices(adj: List[Set[int]]):
    sccs = strongly_connected_components(adj)
    rv = set()
    for comp in sccs:
        if len(comp) > 1:
            rv.update(comp)
        else:
            v = comp[0]
            if v in adj[v]:
                rv.add(v)
    return rv


# -----------------------
# Балансировка потока
# -----------------------


def balance_flow(adj: List[Set[int]], max_iters: int = 5000, tol: float = 1e-9):
    n = len(adj)
    if n == 0:
        return np.zeros((0, 0)), np.zeros(0), {"converged": True, "iters": 0, "max_imbalance": 0.0}

    support = np.zeros((n, n), dtype=float)
    for i, outs in enumerate(adj):
        for j in outs:
            if 0 <= j < n:
                support[i, j] = 1.0
    if support.sum() == 0:
        return support, np.zeros(n), {"converged": False, "iters": 0, "max_imbalance": None}

    x = support / support.sum()
    eps = 1e-15
    converged = False
    max_imbalance = None

    for it in range(max_iters):
        total = x.sum()
        if total > 0:
            x /= total

        max_imbalance = 0.0
        for i in range(n):
            row_sum = x[i, :].sum() - x[i, i]
            col_sum = x[:, i].sum() - x[i, i]
            denom = row_sum + col_sum + eps
            imbalance = abs(row_sum - col_sum) / denom
            max_imbalance = max(max_imbalance, imbalance)
            if row_sum <= eps or col_sum <= eps:
                continue
            factor_row = math.sqrt(col_sum / row_sum)
            factor_col = 1.0 / factor_row
            x[i, :] *= factor_row
            x[:, i] *= factor_col
        if max_imbalance < tol:
            converged = True
            break

    total = x.sum()
    if total > 0:
        x /= total
    mu_vertices = x.sum(axis=1)
    return x, mu_vertices, {"converged": converged, "iters": it + 1, "max_imbalance": max_imbalance}


# -----------------------
# Построение символического образа (Python) + C++ ядро
# -----------------------


def build_symbolic_image_python(
    f: Callable[[float, float], Tuple[float, float]],
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    nx: int,
    ny: int,
    h: float,
    n_scan: int,
    active_mask: np.ndarray,
):
    n_cells = nx * ny
    adj: List[Set[int]] = [set() for _ in range(n_cells)]
    num_edges = 0

    s = max(1, int(math.ceil(math.sqrt(max(1, n_scan)))))
    offsets = np.linspace(0.25, 0.75, s) * h

    def point_to_cell(px: float, py: float):
        if not (x0 <= px < x1 and y0 <= py < y1):
            return None
        ix = int((px - x0) / h)
        iy = int((py - y0) / h)
        if 0 <= ix < nx and 0 <= iy < ny:
            return iy * nx + ix
        return None

    active_indices = np.nonzero(active_mask)[0]
    for i in active_indices:
        iy, ix = divmod(int(i), nx)
        base_x = x0 + ix * h
        base_y = y0 + iy * h
        for dx in offsets:
            for dy in offsets:
                x = base_x + dx
                y = base_y + dy
                x_next, y_next = f(x, y)
                j = point_to_cell(x_next, y_next)
                if j is not None and j not in adj[i]:
                    adj[i].add(j)
                    num_edges += 1
    return adj, num_edges


def build_symbolic_image_core(
    template_name: str,
    consts: dict,
    x0: float,
    y0: float,
    nx: int,
    ny: int,
    h: float,
    n_scan: int,
    active_mask: np.ndarray,
):
    n_cells = nx * ny
    active_indices = np.nonzero(active_mask)[0]

    name_lower = template_name.lower()
    if "жюли" in name_lower or "julia" in name_lower:
        sys_name = "julia"
    elif "икед" in name_lower or "ikeda" in name_lower:
        sys_name = "ikeda"
    elif "хено" in name_lower or "henon" in name_lower:
        sys_name = "henon"
    else:
        raise ValueError("Шаблон не поддерживается C++ ядром")

    lines = [f"SYSTEM {sys_name}"]
    for k, v in consts.items():
        lines.append(f"PARAM {k} {v}")
    lines.append(f"X0 {x0}")
    lines.append(f"Y0 {y0}")
    lines.append(f"H {h}")
    lines.append(f"NX {nx}")
    lines.append(f"NY {ny}")
    lines.append(f"NSCAN {n_scan}")

    if len(active_indices) == n_cells:
        lines.append("ACTIVE all")
    else:
        lines.append(f"ACTIVE {len(active_indices)}")
        row = []
        for idx in active_indices:
            row.append(str(int(idx)))
            if len(row) >= 32:
                lines.append(" ".join(row))
                row = []
        if row:
            lines.append(" ".join(row))

    config = "\n".join(lines) + "\n"
    proc = subprocess.run([str(CORE_PATH)], input=config, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"symbolic_core error: {proc.stderr}")
    out_lines = proc.stdout.strip().splitlines()
    if not out_lines:
        raise RuntimeError("symbolic_core вернул пустой вывод")
    header = out_lines[0].split()
    if len(header) != 2 or header[0] != "EDGES":
        raise RuntimeError("Неверный формат вывода C++ ядра")
    m = int(header[1])
    adj: List[Set[int]] = [set() for _ in range(n_cells)]
    num_edges = 0
    for line in out_lines[1:1 + m]:
        if not line.strip():
            continue
        a, b = line.split()[:2]
        i = int(a)
        j = int(b)
        if 0 <= i < n_cells and 0 <= j < n_cells and j not in adj[i]:
            adj[i].add(j)
            num_edges += 1
    return adj, num_edges


# -----------------------
# Локализация (итерации)
# -----------------------


@dataclass
class Iteration:
    iter: int
    nx: int
    ny: int
    h: float
    n_cells: int
    n_edges: int
    n_active: int
    active_mask: np.ndarray



def localization(template_name: str, fx: str, fy: str, consts: dict, x0: float, x1: float, y0: float, y1: float,
                 h0: float, n_scan: int, n_iters: int, use_core: bool):
    width = x1 - x0
    height = y1 - y0
    nx = max(1, int(round(width / h0)))
    ny = max(1, int(round(height / h0)))
    h = min(width / nx, height / ny)

    n_cells = nx * ny
    active = np.ones(n_cells, dtype=bool)
    f = None
    iters: List[Iteration] = []

    for it in range(n_iters):
        adj = None
        num_edges = 0
        if use_core:
            try:
                adj, num_edges = build_symbolic_image_core(template_name, consts, x0, y0, nx, ny, h, n_scan, active)
            except Exception:
                use_core = False
        if adj is None:
            if f is None:
                f = build_map_function(fx, fy, consts)
            adj, num_edges = build_symbolic_image_python(f, x0, x1, y0, y1, nx, ny, h, n_scan, active)

        rv = recurrent_vertices(adj)
        new_active = np.zeros_like(active)
        for i in rv:
            if active[i]:
                new_active[i] = True
        active = new_active

        iters.append(Iteration(
            iter=it,
            nx=nx,
            ny=ny,
            h=h,
            n_cells=n_cells,
            n_edges=num_edges,
            n_active=int(active.sum()),
            active_mask=active.copy(),
        ))

        if active.sum() == 0 or it == n_iters - 1:
            break

        nx *= 2
        ny *= 2
        n_cells = nx * ny
        active_new = np.zeros(n_cells, dtype=bool)
        for i_f in range(n_cells):
            iy_f, ix_f = divmod(i_f, nx)
            iy_c = iy_f // 2
            ix_c = ix_f // 2
            i_c = iy_c * (nx // 2) + ix_c
            if active[i_c]:
                active_new[i_f] = True
        active = active_new
        h = h / 2.0

    return iters


# -----------------------
# Визуализация 3D меры
# -----------------------


def plot_measure_3d(mu: np.ndarray, active_indices: np.ndarray, nx: int, ny: int, h: float,
                    x0: float, x1: float, y0: float, y1: float, max_bars: int = 5000, title: str = ""):
    m = len(mu)
    order = np.argsort(-mu)
    if m > max_bars:
        order = order[:max_bars]
    mu_max = mu.max() if mu.size else 0.0
    norm = mu_max if mu_max > 0 else 1.0

    fig = plt.figure(figsize=(8, 6))
    ax = fig.add_subplot(111, projection="3d")

    xs = []
    ys = []
    zs = []
    dxs = []
    dys = []
    dzs = []
    colors = []

    for idx in order:
        glob = active_indices[idx]
        iy, ix = divmod(glob, nx)
        x_left = x0 + ix * h
        y_bottom = y0 + iy * h
        xs.append(x_left)
        ys.append(y_bottom)
        zs.append(0.0)
        dxs.append(h)
        dys.append(h)
        dzs.append(mu[idx])
        colors.append(cm.viridis(mu[idx] / norm))

    ax.bar3d(xs, ys, zs, dxs, dys, dzs, color=colors, shade=True)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_zlabel("μ")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    if title:
        ax.set_title(title)
    return fig


# -----------------------
# CLI
# -----------------------


def run_cli():
    tpl_fx = {
        "julia": ("x*x - y*y + a", "2*x*y + b", {"a": -0.5, "b": -0.5}),
        "ikeda": (
            "d + a*(x*math.cos(0.4 - 6.0/(1+x*x+y*y)) - y*math.sin(0.4 - 6.0/(1+x*x+y*y)))",
            "b*(x*math.sin(0.4 - 6.0/(1+x*x+y*y)) + y*math.cos(0.4 - 6.0/(1+x*x+y*y)))",
            {"d": 2.0, "a": -0.9, "b": 0.9},
        ),
        "henon": ("1 - a*x*x + y", "b*x", {"a": 1.4, "b": 0.3}),
    }

    p = argparse.ArgumentParser(description="Инвариантная мера на символическом образе")
    p.add_argument("template", choices=["julia", "ikeda", "henon", "custom"], help="Система")
    p.add_argument("--fx", type=str, help="x_{n+1}=", default=None)
    p.add_argument("--fy", type=str, help="y_{n+1}=", default=None)
    p.add_argument("--params", type=str, default="", help="Константы вида a=1; b=2")
    p.add_argument("--x0", type=float, default=-2.0)
    p.add_argument("--x1", type=float, default=2.0)
    p.add_argument("--y0", type=float, default=-2.0)
    p.add_argument("--y1", type=float, default=2.0)
    p.add_argument("--h", type=float, default=0.25)
    p.add_argument("--nscan", type=int, default=4, help="Скан-точек на ячейку")
    p.add_argument("--iters", type=int, default=4, help="Итераций локализации")
    p.add_argument("--no-core", action="store_true", help="Не использовать C++ ядро")
    p.add_argument("--max-bars", type=int, default=5000, help="Макс. столбиков на графике")
    p.add_argument("--save", type=str, default=None, help="Сохранить график в файл")
    args = p.parse_args()

    if args.template != "custom":
        fx_def, fy_def, params_def = tpl_fx[args.template]
        fx_expr = args.fx or fx_def
        fy_expr = args.fy or fy_def
        consts = params_def.copy()
        if args.params:
            consts.update(parse_constants(args.params))
    else:
        if not args.fx or not args.fy:
            p.error("Для custom укажите --fx и --fy")
        fx_expr = args.fx
        fy_expr = args.fy
        consts = parse_constants(args.params) if args.params else {}

    use_core = (not args.no_core) and CORE_PATH.exists()

    iters = localization(
        template_name=args.template,
        fx=fx_expr,
        fy=fy_expr,
        consts=consts,
        x0=args.x0,
        x1=args.x1,
        y0=args.y0,
        y1=args.y1,
        h0=args.h,
        n_scan=args.nscan,
        n_iters=args.iters,
        use_core=use_core,
    )

    if not iters:
        print("Локализация не дала активных ячеек", file=sys.stderr)
        sys.exit(1)

    last = iters[-1]
    active_indices = np.nonzero(last.active_mask)[0]
    m = len(active_indices)
    if m == 0:
        print("Нет активных ячеек", file=sys.stderr)
        sys.exit(1)

    # строим граф по активным вершинам последней итерации
    adj_full: List[Set[int]]
    num_edges_full: int
    if use_core:
        try:
            adj_full, num_edges_full = build_symbolic_image_core(
                args.template, consts, args.x0, args.y0, last.nx, last.ny, last.h, args.nscan, last.active_mask
            )
        except Exception:
            adj_full, num_edges_full = build_symbolic_image_python(
                build_map_function(fx_expr, fy_expr, consts),
                args.x0,
                args.x1,
                args.y0,
                args.y1,
                last.nx,
                last.ny,
                last.h,
                args.nscan,
                last.active_mask,
            )
    else:
        adj_full, num_edges_full = build_symbolic_image_python(
            build_map_function(fx_expr, fy_expr, consts),
            args.x0,
            args.x1,
            args.y0,
            args.y1,
            last.nx,
            last.ny,
            last.h,
            args.nscan,
            last.active_mask,
        )

    idx_map = {i: p for p, i in enumerate(active_indices)}
    adj_local = [set() for _ in range(m)]
    for i in active_indices:
        ii = idx_map[i]
        for j in adj_full[i]:
            if j in idx_map:
                adj_local[ii].add(idx_map[j])

    flow, mu_vertices, stats = balance_flow(adj_local)

    print(f"Итерация k={last.iter}, активных вершин {m}, рёбер (внутри) {sum(len(s) for s in adj_local)}")
    print(f"Балансировка: итераций {stats['iters']}, max дисбаланс {stats['max_imbalance']}, конвергенция {stats['converged']}")
    print(f"Сумма меры: {mu_vertices.sum():.6f}, max μ: {mu_vertices.max():.6f}")

    fig = plot_measure_3d(mu_vertices, active_indices, last.nx, last.ny, last.h, args.x0, args.x1, args.y0, args.y1,
                          max_bars=args.max_bars, title="Инвариантная мера")
    if args.save:
        fig.savefig(args.save, bbox_inches="tight", dpi=150)
        print(f"График сохранён в {args.save}")
    else:
        plt.show()


if __name__ == "__main__":
    run_cli()
