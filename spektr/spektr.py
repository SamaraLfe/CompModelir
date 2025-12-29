import math
import time
import subprocess
import os
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

# путь к собранному C++-ядру
CORE_PATH = "./symbolic_core"

# Шаблоны систем для C-ядер
TEMPLATES = [
    {
        "name": "Жюлиа",
        "fx": "x*x - y*y + a",
        "fy": "2*x*y + b",
        "params": "a=-0.5; b=-0.5",
    },
    {
        "name": "Икеда",
        "fx": "d + a*(x*math.cos(0.4 - 6.0/(1+x*x+y*y)) - y*math.sin(0.4 - 6.0/(1+x*x+y*y)))",
        "fy": "b*(x*math.sin(0.4 - 6.0/(1+x*x+y*y)) + y*math.cos(0.4 - 6.0/(1+x*x+y*y)))",
        "params": "d=2; a=-0.9; b=0.9",
    },
    {
        "name": "Хенона",
        "fx": "1 - a*x*x + y",
        "fy": "b*x",
        "params": "a=1.4; b=0.3",
    },
    {
        "name": "custom",
        "fx": "x*(a - x*x)",
        "fy": "b*y",
        "params": "a=1.25; b=0.5",
    },
]


# =====================================
# Парсинг констант и построение функций
# =====================================


def parse_constants(s: str):
    """
    "a=-0.5; b=1.2 c=3" -> {"a": -0.5, "b": 1.2, "c": 3.0}
    """
    consts = {}
    import re

    tokens = re.split(r"[;]|\s+", s.strip())
    for t in tokens:
        if not t:
            continue
        if "=" not in t:
            raise ValueError(f"Неверный формат константы: '{t}', ожидается имя=значение")
        name, val = t.split("=", 1)
        name = name.strip()
        val = val.strip().replace(",", ".")
        consts[name] = float(val)
    return consts


def build_map_function(fx_expr: str, fy_expr: str, consts: dict):
    """
    2D: (x,y) -> (x',y')
    """
    allowed_math = {name: getattr(math, name) for name in dir(math) if not name.startswith("_")}
    allowed_math["math"] = math

    fx_code = compile(fx_expr, "<fx_expr>", "eval")
    fy_code = compile(fy_expr, "<fy_expr>", "eval")

    def f(x: float, y: float):
        local_vars = {"x": x, "y": y}
        local_vars.update(consts)
        x_next = eval(fx_code, {"__builtins__": None, **allowed_math}, local_vars)
        y_next = eval(fy_code, {"__builtins__": None, **allowed_math}, local_vars)
        return float(x_next), float(y_next)

    return f


def build_1d_map_function(fx_expr: str, consts: dict):
    """
    Одномерная карта: x_{n+1} = F(x_n).
    """
    allowed_math = {name: getattr(math, name) for name in dir(math) if not name.startswith("_")}
    allowed_math["math"] = math
    fx_code = compile(fx_expr, "<fx1d_expr>", "eval")

    def f(x: float, y: float = 0.0):
        local_vars = {"x": x}
        local_vars.update(consts)
        x_next = eval(fx_code, {"__builtins__": None, **allowed_math}, local_vars)
        return float(x_next), 0.0

    return f


def build_phi_function(phi_expr: str, consts: dict, is_1d: bool):
    allowed_math = {name: getattr(math, name) for name in dir(math) if not name.startswith("_")}
    allowed_math["math"] = math
    phi_code = compile(phi_expr, "<phi_expr>", "eval")

    def phi(x: float, y: float = 0.0):
        local_vars = {"x": x, "y": y}
        local_vars.update(consts)
        return float(eval(phi_code, {"__builtins__": None, **allowed_math}, local_vars))

    return phi


# =====================================
# Граф: SCC, возвратные, средние циклы
# =====================================


def strongly_connected_components(adj):
    """
    Поиск компонент сильной связности (Косарайю).
    adj: список списков/множеств, вершины 0..n-1.

    Возвращает список компонент, каждая компонента — список вершин (старые номера).
    """
    n = len(adj)
    g = [list(nei) for nei in adj]

    visited = [False] * n
    order = []

    for start in range(n):
        if visited[start]:
            continue
        stack = [(start, 0)]
        visited[start] = True
        while stack:
            v, idx = stack[-1]
            if idx < len(g[v]):
                to = g[v][idx]
                stack[-1] = (v, idx + 1)
                if not visited[to]:
                    visited[to] = True
                    stack.append((to, 0))
            else:
                stack.pop()
                order.append(v)

    # транспонированный граф
    gr = [[] for _ in range(n)]
    for u in range(n):
        for v in g[u]:
            gr[v].append(u)

    visited = [False] * n
    sccs = []

    for start in reversed(order):
        if visited[start]:
            continue
        comp = []
        stack = [start]
        visited[start] = True
        while stack:
            v = stack.pop()
            comp.append(v)
            for to in gr[v]:
                if not visited[to]:
                    visited[to] = True
                    stack.append(to)
        sccs.append(comp)

    return sccs


def recurrent_vertices(adj):
    sccs = strongly_connected_components(adj)
    recurrent = set()
    for comp in sccs:
        if len(comp) > 1:
            recurrent.update(comp)
        else:
            v = comp[0]
            if v in adj[v]:
                recurrent.add(v)
    return recurrent


def karp_mean_cycle_bounds(adj, weights):
    """
    Находит минимальное и максимальное среднее значение на циклах.
    adj: список смежности (итерируемый по исходящим вершинам)
    weights: вес ребра u->v = weights[u] (зависит только от источника).
    """
    n = len(adj)
    incoming = [[] for _ in range(n)]
    for u in range(n):
        for v in adj[u]:
            incoming[v].append(u)

    def solve(for_max: bool):
        # Используем вариант алгоритма Карпа: mu = min_v max_{0<=k<n-1} (d[n][v]-d[k][v])/(n-k)
        # Для max берём веса со знаком минус и инвертируем знак результата.
        sign = -1.0 if for_max else 1.0
        w = [sign * weights[i] for i in range(n)]
        INF = 1e30
        dp = [[INF] * n for _ in range(n + 1)]
        for v in range(n):
            dp[0][v] = 0.0

        for k in range(1, n + 1):
            for v in range(n):
                best = INF
                for u in incoming[v]:
                    cand = dp[k - 1][u] + w[u]
                    if cand < best:
                        best = cand
                dp[k][v] = best

        mu = None
        for v in range(n):
            if all(dp[k][v] >= INF * 0.5 for k in range(n + 1)):
                continue
            max_avg = -INF
            for k in range(n):
                if dp[k][v] >= INF * 0.5:
                    continue
                if n == k:
                    continue
                avg = (dp[n][v] - dp[k][v]) / (n - k)
                if avg > max_avg:
                    max_avg = avg
            if max_avg <= -INF * 0.5:
                continue
            if mu is None or max_avg < mu:
                mu = max_avg

        if mu is None:
            return None
        return -mu if for_max else mu

    mu_min = solve(for_max=False)
    mu_max = solve(for_max=True) if mu_min is not None else None
    return mu_min, mu_max


# =====================================
# Построение символического образа (Python)
# =====================================


def build_symbolic_image_for_cover_python(f, x0, x1, y0, y1, nx, ny, h, n_scan, active_mask):
    n_cells = nx * ny
    adj = [set() for _ in range(n_cells)]

    s = max(2, int(np.ceil(np.sqrt(max(1, n_scan)))))  # минимум 2, чтобы захватить границы
    offsets = np.linspace(0.0, 1.0, s, dtype=float) * h

    def point_to_cells(px, py):
        eps = 1e-12 * max(1.0, h)
        if not (x0 - eps <= px <= x1 + eps and y0 - eps <= py <= y1 + eps):
            return set()

        cells_x = set()
        cells_y = set()

        t_x = (px - x0) / h
        if px >= x1 - eps:
            cells_x.add(nx - 1)
        elif px <= x0 + eps:
            cells_x.add(0)
        else:
            k = int(math.floor(t_x))
            frac = t_x - k
            cells_x.add(k)
            if frac <= eps and k - 1 >= 0:
                cells_x.add(k - 1)

        t_y = (py - y0) / h
        if py >= y1 - eps:
            cells_y.add(ny - 1)
        elif py <= y0 + eps:
            cells_y.add(0)
        else:
            k = int(math.floor(t_y))
            frac = t_y - k
            cells_y.add(k)
            if frac <= eps and k - 1 >= 0:
                cells_y.add(k - 1)

        res = set()
        for iy in cells_y:
            for ix in cells_x:
                if 0 <= ix < nx and 0 <= iy < ny:
                    res.add(iy * nx + ix)
        return res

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
                targets = point_to_cells(x_next, y_next)
                for j in targets:
                    adj[i].add(j)

    return adj


def _build_edges_chunk(args):
    """
    Вспомогательная функция для параллельного расчёта рёбер (Python-режим).
    """
    fx_expr, fy_expr, consts, x0, y0, nx, ny, h, n_scan, indices = args
    f = build_map_function(fx_expr, fy_expr, consts)
    s = max(2, int(np.ceil(np.sqrt(max(1, n_scan)))))
    offsets = np.linspace(0.0, 1.0, s, dtype=float) * h

    def point_to_cells(px, py):
        eps = 1e-12 * max(1.0, h)
        if not (x0 - eps <= px <= x0 + nx * h + eps and y0 - eps <= py <= y0 + ny * h + eps):
            return []
        cells_x = set()
        cells_y = set()
        t_x = (px - x0) / h
        if px >= x0 + nx * h - eps:
            cells_x.add(nx - 1)
        elif px <= x0 + eps:
            cells_x.add(0)
        else:
            k = int(math.floor(t_x))
            frac = t_x - k
            cells_x.add(k)
            if frac <= eps and k - 1 >= 0:
                cells_x.add(k - 1)
        t_y = (py - y0) / h
        if py >= y0 + ny * h - eps:
            cells_y.add(ny - 1)
        elif py <= y0 + eps:
            cells_y.add(0)
        else:
            k = int(math.floor(t_y))
            frac = t_y - k
            cells_y.add(k)
            if frac <= eps and k - 1 >= 0:
                cells_y.add(k - 1)
        res = []
        for iy in cells_y:
            base = iy * nx
            for ix in cells_x:
                res.append(base + ix)
        return res

    edges = []
    for i in indices:
        iy, ix = divmod(int(i), nx)
        base_x = x0 + ix * h
        base_y = y0 + iy * h
        neigh = set()
        for dx in offsets:
            for dy in offsets:
                x = base_x + dx
                y = base_y + dy
                x_next, y_next = f(x, y)
                for j in point_to_cells(x_next, y_next):
                    neigh.add(j)
        edges.append((i, neigh))
    return edges


def build_symbolic_image_for_cover_1d(f, x0, x1, nx, h, n_scan, active_mask):
    n_cells = nx
    adj = [set() for _ in range(n_cells)]

    s = max(2, int(np.ceil(np.sqrt(max(1, n_scan)))))  # минимум 2
    offsets = np.linspace(0.0, 1.0, s) * h

    def point_to_cells(px):
        eps = 1e-12 * max(1.0, h)
        if not (x0 - eps <= px <= x1 + eps):
            return set()
        if px >= x1 - eps:
            return {nx - 1}
        if px <= x0 + eps:
            return {0}
        t = (px - x0) / h
        k = int(math.floor(t))
        frac = t - k
        cells = {k}
        if frac <= eps and k - 1 >= 0:
            cells.add(k - 1)
        return cells

    active_indices = np.nonzero(active_mask)[0]

    for i in active_indices:
        base_x = x0 + i * h
        for dx in offsets:
            x = base_x + dx
            x_next, _ = f(x, 0.0)
            targets = point_to_cells(x_next)
            for j in targets:
                adj[i].add(j)

    return adj


def build_symbolic_image_for_cover_core(f_name, consts, x0, y0, nx, ny, h, n_scan, active_mask):
    """
    Быстрый вариант через C++ ядро для известных систем (Жюлиа/Икеда/Хенона).
    """
    n_cells = nx * ny
    active_indices = np.nonzero(active_mask)[0]

    name_lower = f_name.lower()
    if "жюли" in name_lower or "julia" in name_lower:
        sys_name = "julia"
    elif "икед" in name_lower or "ikeda" in name_lower:
        sys_name = "ikeda"
    elif "хено" in name_lower or "henon" in name_lower:
        sys_name = "henon"
    else:
        raise ValueError("Шаблон не поддерживается C++ ядром (используйте Python-режим)")

    lines = []
    lines.append(f"SYSTEM {sys_name}")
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

    config_str = "\n".join(lines) + "\n"

    proc = subprocess.run(
        [CORE_PATH],
        input=config_str,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"symbolic_core error: {proc.stderr}")

    out_lines = proc.stdout.strip().splitlines()
    if not out_lines:
        raise RuntimeError("symbolic_core вернул пустой вывод")

    header = out_lines[0].split()
    if len(header) != 2 or header[0] != "EDGES":
        raise RuntimeError("Неверный формат вывода C++ ядра (ожидается 'EDGES m')")

    m = int(header[1])
    adj = [set() for _ in range(n_cells)]

    for line in out_lines[1:1 + m]:
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2:
            continue
        i = int(parts[0])
        j = int(parts[1])
        if 0 <= i < n_cells and 0 <= j < n_cells:
            adj[i].add(j)

    return adj


# =====================================
# Итерационный процесс локализации
# =====================================


def localization_process(f,
                         x0, x1, y0, y1,
                         h0,
                         n_scan,
                         n_iters,
                         use_core=False,
                         core_name="",
                         consts=None,
                         fx_expr=None,
                         fy_expr=None):
    width = x1 - x0
    height = y1 - y0

    nx = max(1, int(round(width / h0)))
    ny = max(1, int(round(height / h0)))

    hx = width / nx
    hy = height / ny
    h = min(hx, hy)

    n_cells = nx * ny
    active = np.ones(n_cells, dtype=bool)
    last_adj = None

    for it in range(n_iters):
        if use_core:
            try:
                adj = build_symbolic_image_for_cover_core(
                    core_name, consts=consts or {},
                    x0=x0, y0=y0,
                    nx=nx, ny=ny, h=h,
                    n_scan=n_scan,
                    active_mask=active
                )
            except Exception:
                # Параллельный Python-режим при большой сетке
                active_indices = np.nonzero(active)[0]
                if fx_expr and fy_expr and len(active_indices) > 8000:
                    from concurrent.futures import ProcessPoolExecutor
                    chunks = np.array_split(active_indices, max(1, os.cpu_count() or 2))
                    adj = [set() for _ in range(nx * ny)]
                    with ProcessPoolExecutor() as pool:
                        args = [
                            (fx_expr, fy_expr, consts or {}, x0, y0, nx, ny, h, n_scan, chunk.tolist())
                            for chunk in chunks if len(chunk) > 0
                        ]
                        for res in pool.map(_build_edges_chunk, args):
                            for i, neigh in res:
                                adj[i].update(neigh)
                else:
                    adj = build_symbolic_image_for_cover_python(
                        f,
                        x0, x1, y0, y1,
                        nx, ny, h,
                        n_scan,
                        active
                    )
        else:
            adj = build_symbolic_image_for_cover_python(
                f,
                x0, x1, y0, y1,
                nx, ny, h,
                n_scan,
                active
            )
        last_adj = adj
        rv = recurrent_vertices(adj)
        new_active = np.zeros_like(active)
        for i in rv:
            if active[i]:
                new_active[i] = True
        active = new_active

        if active.sum() == 0 or it == n_iters - 1:
            break

        # измельчаем покрытие (по обеим осям)
        nx_new = nx * 2
        ny_new = ny * 2
        n_cells_new = nx_new * ny_new
        active_new = np.zeros(n_cells_new, dtype=bool)

        for i_f in range(n_cells_new):
            iy_f, ix_f = divmod(i_f, nx_new)
            iy_c = iy_f // 2
            ix_c = ix_f // 2
            i_c = iy_c * nx + ix_c
            if active[i_c]:
                active_new[i_f] = True

        nx, ny, n_cells = nx_new, ny_new, n_cells_new
        active = active_new
        h = h / 2.0

    rects = []
    for i in range(n_cells):
        if active[i]:
            iy, ix = divmod(i, nx)
            x_left = x0 + ix * h
            y_bottom = y0 + iy * h
            rects.append((x_left, x_left + h, y_bottom, y_bottom + h))

    active_indices = np.nonzero(active)[0]
    adj_active = None
    if last_adj is not None and len(active_indices) > 0:
        idx_map = {old: i for i, old in enumerate(active_indices)}
        adj_active = [set() for _ in active_indices]
        for old_u in active_indices:
            new_u = idx_map[old_u]
            for old_v in last_adj[old_u]:
                if old_v in idx_map:
                    adj_active[new_u].add(idx_map[old_v])

    return {
        "nx": nx,
        "ny": ny,
        "h": h,
        "active_mask": active,
        "rects": rects,
        "adj_active": adj_active,
        "cell_indices": active_indices,
    }


def localization_process_1d(f,
                            x0, x1,
                            h0,
                            n_scan,
                            n_iters):
    width = x1 - x0
    nx = max(1, int(round(width / h0)))
    h = width / nx
    ny = 1
    n_cells = nx

    active = np.ones(n_cells, dtype=bool)
    last_adj = None

    for it in range(n_iters):
        adj = build_symbolic_image_for_cover_1d(
            f,
            x0, x1,
            nx, h,
            n_scan,
            active
        )
        last_adj = adj
        rv = recurrent_vertices(adj)
        new_active = np.zeros_like(active)
        for i in rv:
            if active[i]:
                new_active[i] = True
        active = new_active

        if active.sum() == 0 or it == n_iters - 1:
            break

        nx_new = nx * 2
        n_cells_new = nx_new
        active_new = np.zeros(n_cells_new, dtype=bool)
        for i_f in range(n_cells_new):
            i_c = i_f // 2
            if active[i_c]:
                active_new[i_f] = True
        nx, n_cells = nx_new, n_cells_new
        active = active_new
        h = h / 2.0

    rects = []
    for i in range(n_cells):
        if active[i]:
            x_left = x0 + i * h
            rects.append((x_left, x_left + h, -0.05, 0.05))

    active_indices = np.nonzero(active)[0]
    adj_active = None
    if last_adj is not None and len(active_indices) > 0:
        idx_map = {old: i for i, old in enumerate(active_indices)}
        adj_active = [set() for _ in active_indices]
        for old_u in active_indices:
            new_u = idx_map[old_u]
            for old_v in last_adj[old_u]:
                if old_v in idx_map:
                    adj_active[new_u].add(idx_map[old_v])

    return {
        "nx": nx,
        "ny": ny,
        "h": h,
        "active_mask": active,
        "rects": rects,
        "adj_active": adj_active,
        "cell_indices": active_indices,
    }


# =====================================
# GUI
# =====================================


class SpectrumApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Спектр усреднения на символическом образе")

        self.is_1d_var = tk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=6)
        main_frame.pack(fill=tk.BOTH, expand=True)

        params_frame = ttk.LabelFrame(main_frame, text="Параметры", padding=6)
        params_frame.pack(side=tk.LEFT, fill=tk.Y)

        plot_frame = ttk.Frame(main_frame)
        plot_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # шаблон
        ttk.Label(params_frame, text="Шаблон:").grid(row=0, column=0, sticky="w")
        self.template_var = tk.StringVar(value=TEMPLATES[0]["name"])
        self.template_combo = ttk.Combobox(
            params_frame,
            textvariable=self.template_var,
            state="readonly",
            values=[t["name"] for t in TEMPLATES],
            width=20,
        )
        self.template_combo.grid(row=0, column=1, columnspan=3, sticky="we")
        self.template_combo.bind("<<ComboboxSelected>>", self.on_template_selected)

        # уравнения
        ttk.Label(params_frame, text="x_{n+1} =").grid(row=1, column=0, sticky="w")
        self.fx_entry = ttk.Entry(params_frame, width=36)
        self.fx_entry.grid(row=1, column=1, columnspan=3, sticky="we")
        self.fx_entry.insert(0, TEMPLATES[0]["fx"])

        ttk.Label(params_frame, text="y_{n+1} =").grid(row=2, column=0, sticky="w")
        self.fy_entry = ttk.Entry(params_frame, width=36)
        self.fy_entry.grid(row=2, column=1, columnspan=3, sticky="we")
        self.fy_entry.insert(0, TEMPLATES[0]["fy"])

        # phi
        ttk.Label(params_frame, text="ϕ(x,y) =").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.phi_entry = ttk.Entry(params_frame, width=36)
        self.phi_entry.grid(row=3, column=1, columnspan=3, sticky="we", pady=(8, 0))
        self.phi_entry.insert(0, "x")

        ttk.Label(params_frame, text="Константы:").grid(row=4, column=0, sticky="w")
        self.const_entry = ttk.Entry(params_frame, width=36)
        self.const_entry.grid(row=4, column=1, columnspan=3, sticky="we")
        self.const_entry.insert(0, TEMPLATES[0]["params"])

        # область
        ttk.Label(params_frame, text="Область M").grid(row=5, column=0, sticky="w", pady=(8, 0))
        ttk.Label(params_frame, text="x0=").grid(row=6, column=0, sticky="e")
        self.x0_entry = ttk.Entry(params_frame, width=8)
        self.x0_entry.grid(row=6, column=1, sticky="we")
        self.x0_entry.insert(0, "-2.0")
        ttk.Label(params_frame, text="x1=").grid(row=6, column=2, sticky="e")
        self.x1_entry = ttk.Entry(params_frame, width=8)
        self.x1_entry.grid(row=6, column=3, sticky="we")
        self.x1_entry.insert(0, "2.0")

        ttk.Label(params_frame, text="y0=").grid(row=7, column=0, sticky="e")
        self.y0_entry = ttk.Entry(params_frame, width=8)
        self.y0_entry.grid(row=7, column=1, sticky="we")
        self.y0_entry.insert(0, "-2.0")
        ttk.Label(params_frame, text="y1=").grid(row=7, column=2, sticky="e")
        self.y1_entry = ttk.Entry(params_frame, width=8)
        self.y1_entry.grid(row=7, column=3, sticky="we")
        self.y1_entry.insert(0, "2.0")

        # дискретизация
        ttk.Label(params_frame, text="h =").grid(row=8, column=0, sticky="w", pady=(8, 0))
        self.h_entry = ttk.Entry(params_frame, width=8)
        self.h_entry.grid(row=8, column=1, sticky="we", pady=(8, 0))
        self.h_entry.insert(0, "0.25")

        ttk.Label(params_frame, text="Скан-точек/ячейку ≈").grid(row=9, column=0, sticky="w")
        self.nscan_entry = ttk.Entry(params_frame, width=8)
        self.nscan_entry.grid(row=9, column=1, sticky="we")
        self.nscan_entry.insert(0, "4")

        ttk.Label(params_frame, text="Итераций локализации =").grid(row=10, column=0, sticky="w")
        self.iters_entry = ttk.Entry(params_frame, width=8)
        self.iters_entry.grid(row=10, column=1, sticky="we")
        self.iters_entry.insert(0, "4")

        self.dim1d_check = ttk.Checkbutton(
            params_frame,
            text="Одномерный режим (только x, игнорировать y)",
            variable=self.is_1d_var
        )
        self.dim1d_check.grid(row=11, column=0, columnspan=4, sticky="w", pady=(6, 0))

        self.run_btn = ttk.Button(params_frame, text="Вычислить спектр", command=self.run)
        self.run_btn.grid(row=12, column=0, columnspan=4, sticky="we", pady=(12, 6))

        self.status_var = tk.StringVar()
        self.status_label = ttk.Label(params_frame, textvariable=self.status_var, wraplength=260, justify="left")
        self.status_label.grid(row=13, column=0, columnspan=4, sticky="we", pady=(8, 0))

        for i in range(4):
            params_frame.columnconfigure(i, weight=1)

        # графика
        self.fig = Figure(figsize=(6, 6))
        self.ax = self.fig.add_subplot(111)
        self.ax.set_aspect("equal", "box")
        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def on_template_selected(self, event=None):
        name = self.template_var.get()
        for t in TEMPLATES:
            if t["name"] == name:
                self.fx_entry.delete(0, tk.END)
                self.fx_entry.insert(0, t["fx"])
                self.fy_entry.delete(0, tk.END)
                self.fy_entry.insert(0, t["fy"])
                self.const_entry.delete(0, tk.END)
                self.const_entry.insert(0, t["params"])
                break

    # --------------------------
    # Основной расчёт
    # --------------------------

    def run(self):
        try:
            fx_expr = self.fx_entry.get().strip()
            fy_expr = self.fy_entry.get().strip()
            phi_expr = self.phi_entry.get().strip()
            const_str = self.const_entry.get().strip()
            consts = parse_constants(const_str) if const_str else {}
            template_name = self.template_var.get()

            x0 = float(self.x0_entry.get())
            x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get())
            y1 = float(self.y1_entry.get())
            h0 = float(self.h_entry.get())
            n_scan = int(self.nscan_entry.get())
            n_iters = int(self.iters_entry.get())
            is_1d = self.is_1d_var.get()

            if x1 <= x0:
                raise ValueError("Должно быть x1 > x0.")
            if not is_1d and y1 <= y0:
                raise ValueError("Для двумерного режима нужно y1 > y0.")
            if h0 <= 0:
                raise ValueError("h должно быть > 0.")
            if n_scan <= 0 or n_iters <= 0:
                raise ValueError("Число скан-точек и итераций должно быть > 0.")
            if not fx_expr:
                raise ValueError("Задайте выражение для x_{n+1}.")
            if not is_1d and not fy_expr:
                raise ValueError("Задайте выражение для y_{n+1}.")
            if not phi_expr:
                raise ValueError("Задайте выражение для ϕ.")

            t0 = time.perf_counter()

            use_core = (template_name in ("Жюлиа", "Икеда", "Хенона")) and (not is_1d)

            if is_1d:
                f = build_1d_map_function(fx_expr, consts)
                phi = build_phi_function(phi_expr, consts, is_1d=True)
                loc = localization_process_1d(f, x0, x1, h0, n_scan, n_iters)
                nx, ny, h = loc["nx"], loc["ny"], loc["h"]
                active = loc["active_mask"]
                rects = loc["rects"]
                adj_active = loc["adj_active"]
                cell_indices = loc["cell_indices"]
            else:
                f = build_map_function(fx_expr, fy_expr, consts)
                phi = build_phi_function(phi_expr, consts, is_1d=False)
                loc = localization_process(
                    f, x0, x1, y0, y1, h0, n_scan, n_iters,
                    use_core=use_core,
                    core_name=template_name,
                    consts=consts,
                    fx_expr=fx_expr,
                    fy_expr=fy_expr
                )
                nx, ny, h = loc["nx"], loc["ny"], loc["h"]
                active = loc["active_mask"]
                rects = loc["rects"]
                adj_active = loc["adj_active"]
                cell_indices = loc["cell_indices"]

            active_indices = cell_indices
            if len(active_indices) == 0:
                messagebox.showinfo("Информация", "Возвратные ячейки не найдены.")
                self.status_var.set("Пустое множество возвратных ячеек.")
                self.ax.clear()
                self.canvas.draw()
                return

            adj = adj_active
            if adj is None:
                messagebox.showinfo("Информация", "Граф не построен.")
                self.status_var.set("Граф не построен.")
                return

            weights = []
            for old_i in active_indices:
                if is_1d:
                    x_left = x0 + old_i * h
                    xc = x_left + h * 0.5
                    val = phi(xc, 0.0)
                else:
                    iy, ix = divmod(int(old_i), nx)
                    xl = x0 + ix * h
                    yb = y0 + iy * h
                    xc = xl + h * 0.5
                    yc = yb + h * 0.5
                    val = phi(xc, yc)
                weights.append(val)

            sccs = strongly_connected_components(adj)
            intervals = []
            components_info = []
            for comp in sccs:
                if len(comp) == 1 and comp[0] not in adj[comp[0]]:
                    continue
                sub_idx = {v: i for i, v in enumerate(comp)}
                sub_adj = [set() for _ in comp]
                sub_weights = []
                for v in comp:
                    sub_weights.append(weights[v])
                for v in comp:
                    for to in adj[v]:
                        if to in sub_idx:
                            sub_adj[sub_idx[v]].add(sub_idx[to])
                mu_min, mu_max = karp_mean_cycle_bounds(sub_adj, sub_weights)
                if mu_min is None or mu_max is None:
                    continue
                intervals.append({"comp": comp, "min": mu_min, "max": mu_max})
                components_info.append(comp)

            intervals.sort(key=lambda x: x["min"])
            components_info = [c for _, c in sorted(zip(intervals, components_info), key=lambda t: t[0]["min"])]

            # Визуализация
            self.ax.clear()
            self.ax.set_aspect("equal", "box")

            if is_1d:
                ys = (-0.05, 0.05)
            else:
                ys = (y0, y1)

            # нормируем phi для цветов
            vals_arr = np.array(weights)
            vmin, vmax = float(vals_arr.min()), float(vals_arr.max())
            span = vmax - vmin if vmax != vmin else 1.0

            def color_for(val):
                t = (val - vmin) / span
                # простая голубой-красный шкала
                return (t, 1, 1)

            for old_i, val in zip(active_indices, weights):
                if is_1d:
                    xl, xr, yb, yt = x0 + old_i * h, x0 + (old_i + 1) * h, ys[0], ys[1]
                else:
                    iy, ix = divmod(int(old_i), nx)
                    xl = x0 + ix * h
                    xr = xl + h
                    yb = y0 + iy * h
                    yt = yb + h
                self.ax.add_patch(
                    Rectangle(
                        (xl, yb),
                        xr - xl,
                        yt - yb,
                        facecolor=color_for(val),
                        alpha=0.8,
                        edgecolor="black",
                        linewidth=0.3,
                    )
                )

            self.ax.set_xlim(x0, x1)
            self.ax.set_ylim(*ys)
            #self.ax.set_title("Возвратные ячейки, цвет — значение ϕ")
            self.canvas.draw()

            elapsed = time.perf_counter() - t0

            total_cells = nx * ny
            rec_cells = len(active_indices)

            def format_comp_cells(comp, limit=10):
                cells = [str(active_indices[i]) for i in comp[:limit]]
                more = len(comp) - limit
                if more > 0:
                    cells.append(f"... (+{more})")
                return "[" + ", ".join(cells) + "]"

            if not intervals:
                self.status_var.set(
                    f"Циклы не найдены. Время {elapsed:.3f} с. Ячеек: {total_cells}, возвратных: {rec_cells}."
                )
                messagebox.showinfo("Информация", "Циклы не найдены.")
                return

            msg_lines = [
                f"Спектр усреднения (по компонентам), время {elapsed:.3f} с",
                f"Всего ячеек: {total_cells}, возвратных: {rec_cells}",
            ]
            for i, it in enumerate(intervals, start=1):
                msg_lines.append(f"{i}. [{it['min']:.6g}, {it['max']:.6g}]")
            msg_lines.append("Компоненты (ячейки в активной нумерации):")
            for i, comp in enumerate(components_info, start=1):
                msg_lines.append(f"{i}: {format_comp_cells(comp)}")
            self.status_var.set("\n".join(msg_lines))

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self.status_var.set(f"Ошибка: {e}")


def main():
    root = tk.Tk()
    app = SpectrumApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
