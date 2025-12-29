import math
import time
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
import subprocess

# путь к собранному C++-ядру
CORE_PATH = "./symbolic_core"


# ==========================
# Шаблоны динамических систем
# ==========================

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


# ==========================
# Парсинг констант
# ==========================

def parse_constants(s: str):
    """
    "a=-0.5; b=1.2 c=3" -> {"a": -0.5, "b": 1.2, "c": 3.0}
    """
    consts = {}
    import re
    tokens = re.split(r'[;]|\s+', s.strip())
    for t in tokens:
        if not t:
            continue
        if '=' not in t:
            raise ValueError(f"Неверный формат константы: '{t}', ожидается имя=значение")
        name, val = t.split('=', 1)
        name = name.strip()
        val = val.strip().replace(',', '.')
        consts[name] = float(val)
    return consts


# ==========================
# Построение f(x,y)
# ==========================

def build_map_function(fx_expr: str, fy_expr: str, consts: dict):
    """
    2D: (x,y) -> (x',y')
    """
    allowed_math = {
        name: getattr(math, name)
        for name in dir(math)
        if not name.startswith("_")
    }
    allowed_math["math"] = math

    fx_code = compile(fx_expr, "<fx_expr>", "eval")
    fy_code = compile(fy_expr, "<fy_expr>", "eval")

    def f(x: float, y: float):
        local_vars = {"x": x, "y": y}
        local_vars.update(consts)
        x_next = eval(
            fx_code,
            {"__builtins__": None, **allowed_math},
            local_vars
        )
        y_next = eval(
            fy_code,
            {"__builtins__": None, **allowed_math},
            local_vars
        )
        return float(x_next), float(y_next)

    return f


def build_1d_map_function(fx_expr: str, consts: dict):
    """
    Одномерная карта: x_{n+1} = F(x_n).
    Возвращаем (F(x), 0.0), чтобы использовать тот же код построения графа.
    """
    allowed_math = {
        name: getattr(math, name)
        for name in dir(math)
        if not name.startswith("_")
    }
    allowed_math["math"] = math

    fx_code = compile(fx_expr, "<fx1d_expr>", "eval")

    def f(x: float, y: float = 0.0):
        local_vars = {"x": x}
        local_vars.update(consts)
        x_next = eval(
            fx_code,
            {"__builtins__": None, **allowed_math},
            local_vars
        )
        return float(x_next), 0.0

    return f


# ==========================
# Компоненты сильной связности (Косарайю, итеративно)
# ==========================

def strongly_connected_components(adj):
    """
    Поиск компонент сильной связности (Косарайю).
    adj: список списков/множеств, вершины 0..n-1.

    Возвращает список компонентов, каждая компонента — список вершин (старые номера).
    Порядок компонентов согласован с теоремой 6.2: по сути, это топологический порядок
    графа конденсации (источники могут быть не единственными, так что порядок частично
    неопределён, но всегда корректен).
    """
    n = len(adj)
    g = [sorted(nei) for nei in adj]

    # ---------- 1. DFS по исходному графу, собираем порядок по времени выхода ----------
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
                order.append(v)  # "время выхода" — добавляем в конец

    # ---------- 2. Строим транспонированный граф ----------
    gr = [[] for _ in range(n)]
    for u in range(n):
        for v in g[u]:
            gr[v].append(u)
    for u in range(n):
        gr[u].sort()

    # ---------- 3. Обход по транспонированному графу в порядке убывания времени выхода ----------
    visited = [False] * n
    sccs = []

    for start in reversed(order):  # убывание времени выхода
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
    """
    Возвращает множество возвратных вершин (компоненты сильной связности).
    """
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




def canonical_sort_graph(adj):
    """
    Каноническая сортировка ориентированного графа в смысле теоремы 6.1 / алгоритма 6.6.

    adj: список смежности (list[Iterable[int]]) для вершин 0..m-1.

    Возвращает:
      perm      – массив размера m: new = perm[old]
      inv_perm  – массив размера m: old = inv_perm[new]
      blocks    – список диагональных блоков, каждый блок – список новых индексов
      adj_canon – список смежности в канонической нумерации (new-номера)
    """
    n = len(adj)
    adj_list = [sorted(nei) for nei in adj]

    # --- 1. Компоненты сильной связности в каноническом порядке (по убыванию времени выхода) ---
    sccs = strongly_connected_components(adj_list)

    # --- 2. Строим новую нумерацию: нумеруем компоненты по порядку, сохраняем порядок обхода внутри ---
    perm = [-1] * n        # old -> new
    inv_perm = [-1] * n    # new -> old
    blocks = []            # список блоков (в терминах НОВЫХ номеров)

    cur = 0
    for comp in sccs:
        block_new_indices = []
        for old_v in comp:
            new_v = cur
            perm[old_v] = new_v
            inv_perm[new_v] = old_v
            block_new_indices.append(new_v)
            cur += 1
        blocks.append(block_new_indices)

    # sanity check
    assert all(p >= 0 for p in perm), "canonical_sort_graph: не пронумеровали какую-то вершину"
    assert all(o >= 0 for o in inv_perm), "canonical_sort_graph: inv_perm заполнен не полностью"

    # --- 3. Перестраиваем список смежности в новой нумерации ---
    adj_canon = [set() for _ in range(n)]
    for old_u in range(n):
        new_u = perm[old_u]
        for old_v in adj_list[old_u]:
            new_v = perm[old_v]
            adj_canon[new_u].add(new_v)

    return perm, inv_perm, blocks, adj_canon



# ==========================
# Построение символического образа (Python-версия, 2D)
# ==========================

def build_symbolic_image_for_cover_python(f,
                                   x0, x1, y0, y1,
                                   nx, ny, h,
                                   n_scan,
                                   active_mask):
    """
    Чистый Python-вариант построения символического образа (2D).

    f: функция (x,y)->(x',y')
    active_mask: bool-массив длиной nx*ny
    """
    n_cells = nx * ny
    adj = [set() for _ in range(n_cells)]
    num_edges = 0

    s = max(2, int(np.ceil(np.sqrt(max(1, n_scan)))))  # берём минимум 2, чтобы захватить границы
    offsets = np.linspace(0.0, 1.0, s) * h  # включаем границы ячейки

    def point_to_cells(px, py):
        """
        Возвращает множество индексов ячеек, которым принадлежит точка на сетке.
        Границы принадлежат обеим соседним ячейкам.
        """
        eps = 1e-12 * max(1.0, h)
        if not (x0 - eps <= px <= x1 + eps and y0 - eps <= py <= y1 + eps):
            return set()

        cells_x = set()
        cells_y = set()

        # --- x ---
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

        # --- y ---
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
                    if j not in adj[i]:
                        adj[i].add(j)
                        num_edges += 1

    return adj, num_edges


# ==========================
# Построение символического образа (1D)
# ==========================

def build_symbolic_image_for_cover_1d(f,
                                      x0, x1,
                                      nx, h,
                                      n_scan,
                                      active_mask):
    """
    Одномерный символический образ: разбиваем [x0, x1] на nx интервалов.
    """
    n_cells = nx
    adj = [set() for _ in range(n_cells)]
    num_edges = 0

    s = max(2, int(np.ceil(np.sqrt(max(1, n_scan)))))  # минимум 2 для включения границ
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
                if j not in adj[i]:
                    adj[i].add(j)
                    num_edges += 1

    return adj, num_edges


# ==========================
# Построение символического образа (через C++ ядро, 2D)
# ==========================

def build_symbolic_image_for_cover_core(template_name, consts,
                                        x0, y0,
                                        nx, ny, h,
                                        n_scan,
                                        active_mask):
    """
    Вызывает внешнее C++ ядро symbolic_core для построения списка рёбер.
    Возвращает adj (списки смежности) и число рёбер.
    """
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
    num_edges = 0

    for line in out_lines[1:1 + m]:
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2:
            continue
        i = int(parts[0])
        j = int(parts[1])
        if 0 <= i < n_cells and 0 <= j < n_cells:
            if j not in adj[i]:
                adj[i].add(j)
                num_edges += 1

    return adj, num_edges


# ==========================
# Итерационный алгоритм локализации (2D)
# ==========================

def localization_process(template_name,
                         fx_expr, fy_expr, consts,
                         x0, x1, y0, y1,
                         h0,
                         n_scan,
                         n_iters):
    """
    Возвращает список итераций с информацией:
        iter, nx, ny, h, n_cells, n_edges, n_active, rects, active_mask
    (2D-случай)
    """
    width = x1 - x0
    height = y1 - y0

    nx = max(1, int(round(width / h0)))
    ny = max(1, int(round(height / h0)))

    hx = width / nx
    hy = height / ny
    h = min(hx, hy)

    n_cells = nx * ny
    active = np.ones(n_cells, dtype=bool)

    iters = []
    f = None

    for it in range(n_iters):
        # пробуем C++ ядро, при ошибке падаем в Python
        use_core = template_name in ("Жюлиа", "Икеда", "Хенона")
        adj = None
        num_edges = 0

        if use_core:
            try:
                adj, num_edges = build_symbolic_image_for_cover_core(
                    template_name, consts,
                    x0, y0,
                    nx, ny, h,
                    n_scan,
                    active
                )
            except Exception:
                # Фоллбэк: чистый Python
                use_core = False

        if not use_core:
            if f is None:
                f = build_map_function(fx_expr, fy_expr, consts)
            adj, num_edges = build_symbolic_image_for_cover_python(
                f,
                x0, x1, y0, y1,
                nx, ny, h,
                n_scan,
                active
            )

        # выделяем возвратные вершины
        rv = recurrent_vertices(adj)

        new_active = np.zeros_like(active)
        for i in rv:
            if active[i]:
                new_active[i] = True
        active = new_active

        rects = []
        for i in range(n_cells):
            if active[i]:
                # разложение индекса i по сетке nx × ny
                iy, ix = divmod(i, nx)
                x_left = x0 + ix * h
                y_bottom = y0 + iy * h
                rects.append((x_left, x_left + h, y_bottom, y_bottom + h))



        iter_info = {
            "iter": it,
            "nx": nx,
            "ny": ny,
            "h": h,
            "n_cells": n_cells,
            "n_edges": num_edges,
            "n_active": int(active.sum()),
            "rects": rects,
            "active_mask": active.copy(),
        }
        iters.append(iter_info)

        if it == n_iters - 1 or active.sum() == 0:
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

    # построим компактное представление графа для последней итерации (только по возвратным)
    if iters:
        last = iters[-1]
        active_indices = np.nonzero(last["active_mask"])[0]
        if len(active_indices) > 0:
            # восстановим последний adj для активных
            adj_full = build_symbolic_image_for_cover_python(
                f if f is not None else build_map_function(fx_expr, fy_expr, consts),
                x0, x1, y0, y1,
                last["nx"], last["ny"], last["h"],
                n_scan,
                last["active_mask"]
            )
            idx_map = {old: i for i, old in enumerate(active_indices)}
            adj_active = [set() for _ in active_indices]
            for old_u in active_indices:
                new_u = idx_map[old_u]
                for old_v in adj_full[old_u]:
                    if old_v in idx_map:
                        adj_active[new_u].add(idx_map[old_v])
            last["cell_indices"] = active_indices
            last["adj_active"] = adj_active

    return iters


# ==========================
# Итерационный алгоритм локализации (1D)
# ==========================

def localization_process_1d(fx_expr, consts,
                            x0, x1,
                            h0,
                            n_scan,
                            n_iters):
    """
    Одномерный вариант: покрытие отрезка [x0, x1] интервалами длины h.
    """
    width = x1 - x0
    nx = max(1, int(round(width / h0)))
    h = width / nx
    ny = 1
    n_cells = nx

    active = np.ones(n_cells, dtype=bool)
    iters = []
    f = build_1d_map_function(fx_expr, consts)

    for it in range(n_iters):
        adj, num_edges = build_symbolic_image_for_cover_1d(
            f,
            x0, x1,
            nx, h,
            n_scan,
            active
        )

        rv = recurrent_vertices(adj)

        new_active = np.zeros_like(active)
        for i in rv:
            if active[i]:
                new_active[i] = True
        active = new_active

        rects = []
        for i in range(n_cells):
            if active[i]:
                x_left = x0 + i * h
                y_bottom = -0.05
                rects.append((x_left, x_left + h, y_bottom, y_bottom + 0.1))

        iter_info = {
            "iter": it,
            "nx": nx,
            "ny": ny,
            "h": h,
            "n_cells": n_cells,
            "n_edges": num_edges,
            "n_active": int(active.sum()),
            "rects": rects,
            "active_mask": active.copy(),
        }
        iters.append(iter_info)

        if it == n_iters - 1 or active.sum() == 0:
            break

        # измельчаем покрытие только по x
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

    if iters:
        last = iters[-1]
        active_indices = np.nonzero(last["active_mask"])[0]
        if len(active_indices) > 0:
            adj_full = build_symbolic_image_for_cover_1d(
                f,
                x0, x1,
                last["nx"], last["h"],
                n_scan,
                last["active_mask"]
            )
            idx_map = {old: i for i, old in enumerate(active_indices)}
            adj_active = [set() for _ in active_indices]
            for old_u in active_indices:
                new_u = idx_map[old_u]
                for old_v in adj_full[old_u]:
                    if old_v in idx_map:
                        adj_active[new_u].add(idx_map[old_v])
            last["cell_indices"] = active_indices
            last["adj_active"] = adj_active

    return iters


# ==========================
# GUI
# ==========================

class SymbolicImageApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Символический образ и локализация цепно-рекуррентного множества")

        self.templates = TEMPLATES
        self.iters = None
        self.last_params = None
        self.last_attractor_data = None

        # флаг "одномерный режим"
        self.is_1d_var = tk.BooleanVar(value=False)
        self.show_filtration_var = tk.BooleanVar(value=False)
        self.show_basin_var = tk.BooleanVar(value=True)

        self._build_ui()

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=5)
        main_frame.pack(fill=tk.BOTH, expand=True)

        params_frame = ttk.LabelFrame(main_frame, text="Параметры", padding=5)
        params_frame.pack(side=tk.LEFT, fill=tk.Y)

        plot_frame = ttk.Frame(main_frame)
        plot_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Шаблон
        ttk.Label(params_frame, text="Шаблон:").grid(row=0, column=0, sticky="w")
        self.template_var = tk.StringVar()
        template_names = [t["name"] for t in self.templates]
        self.template_combo = ttk.Combobox(
            params_frame,
            textvariable=self.template_var,
            state="readonly",
            values=template_names,
            width=15
        )
        self.template_combo.grid(row=0, column=1, columnspan=3, sticky="we")
        self.template_combo.bind("<<ComboboxSelected>>", self.on_template_selected)

        # Уравнения
        ttk.Label(params_frame, text="x_{n+1} =").grid(row=1, column=0, sticky="w")
        self.fx_entry = ttk.Entry(params_frame, width=38)
        self.fx_entry.grid(row=1, column=1, columnspan=3, sticky="we")

        ttk.Label(params_frame, text="y_{n+1} =").grid(row=2, column=0, sticky="w")
        self.fy_entry = ttk.Entry(params_frame, width=38)
        self.fy_entry.grid(row=2, column=1, columnspan=3, sticky="we")

        # Константы
        ttk.Label(params_frame, text="Константы:").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        self.const_entry = ttk.Entry(params_frame, width=38)
        self.const_entry.grid(row=3, column=1, columnspan=3, sticky="we", pady=(8, 0))

        # Область M
        ttk.Label(params_frame, text="Область M").grid(row=4, column=0, sticky="w", pady=(8, 0))

        ttk.Label(params_frame, text="x0 =").grid(row=5, column=0, sticky="e")
        self.x0_entry = ttk.Entry(params_frame, width=8)
        self.x0_entry.grid(row=5, column=1, sticky="we")
        self.x0_entry.insert(0, "-2.0")

        ttk.Label(params_frame, text="x1 =").grid(row=5, column=2, sticky="e")
        self.x1_entry = ttk.Entry(params_frame, width=8)
        self.x1_entry.grid(row=5, column=3, sticky="we")
        self.x1_entry.insert(0, "2.0")

        ttk.Label(params_frame, text="y0 =").grid(row=6, column=0, sticky="e")
        self.y0_entry = ttk.Entry(params_frame, width=8)
        self.y0_entry.grid(row=6, column=1, sticky="we")
        self.y0_entry.insert(0, "-2.0")

        ttk.Label(params_frame, text="y1 =").grid(row=6, column=2, sticky="e")
        self.y1_entry = ttk.Entry(params_frame, width=8)
        self.y1_entry.grid(row=6, column=3, sticky="we")
        self.y1_entry.insert(0, "2.0")

        # Дискретизация и итерации
        ttk.Label(params_frame, text="Сторона ячейки h =").grid(row=7, column=0, sticky="w", pady=(8, 0))
        self.h_entry = ttk.Entry(params_frame, width=8)
        self.h_entry.grid(row=7, column=1, sticky="we", pady=(8, 0))
        self.h_entry.insert(0, "0.25")

        ttk.Label(params_frame, text="Скан-точек на ячейку ≈").grid(row=8, column=0, sticky="w")
        self.nscan_entry = ttk.Entry(params_frame, width=8)
        self.nscan_entry.grid(row=8, column=1, sticky="we")
        self.nscan_entry.insert(0, "4")

        ttk.Label(params_frame, text="Число итераций =").grid(row=9, column=0, sticky="w")
        self.iters_entry = ttk.Entry(params_frame, width=8)
        self.iters_entry.grid(row=9, column=1, sticky="we")
        self.iters_entry.insert(0, "5")

        # Флаг "1D"
        self.dim1d_check = ttk.Checkbutton(
            params_frame,
            text="Одномерное уравнение (использовать только x)",
            variable=self.is_1d_var
        )
        self.dim1d_check.grid(row=10, column=0, columnspan=4, sticky="w", pady=(5, 0))

        # Кнопки
        self.run_button = ttk.Button(params_frame, text="Запустить локализацию", command=self.run_localization)
        self.run_button.grid(row=11, column=0, columnspan=4, pady=(10, 5), sticky="we")

        self.matrix_button = ttk.Button(params_frame, text="Показать матрицу переходов",
                                        command=self.show_transition_matrix)
        self.matrix_button.grid(row=12, column=0, columnspan=4, pady=(0, 5), sticky="we")

        self.attractor_button = ttk.Button(
            params_frame,
            text="Вычислить аттрактор и область притяжения",
            command=self.compute_attractors
        )
        self.attractor_button.grid(row=13, column=0, columnspan=4, pady=(0, 5), sticky="we")

        self.filtration_check = ttk.Checkbutton(
            params_frame,
            text="Показывать всю фильтрацию",
            variable=self.show_filtration_var,
            command=self.show_attractor_overlay
        )
        self.filtration_check.grid(row=14, column=0, columnspan=4, sticky="w", pady=(0, 0))

        self.basin_check = ttk.Checkbutton(
            params_frame,
            text="Показывать область притяжения",
            variable=self.show_basin_var,
            command=self.show_attractor_overlay
        )
        self.basin_check.grid(row=15, column=0, columnspan=4, sticky="w", pady=(0, 5))

        # Выбор итерации
        ttk.Label(params_frame, text="Показать итерацию:").grid(row=16, column=0, sticky="w", pady=(10, 0))
        self.iter_var = tk.StringVar(value="последняя")
        self.iter_combo = ttk.Combobox(
            params_frame,
            textvariable=self.iter_var,
            state="readonly",
            values=["последняя"]
        )
        self.iter_combo.grid(row=16, column=1, columnspan=3, sticky="we", pady=(10, 0))
        self.iter_combo.bind("<<ComboboxSelected>>", self.update_plot_from_combo)

        # Статус
        self.status_var = tk.StringVar()
        self.status_label = ttk.Label(params_frame, textvariable=self.status_var, wraplength=260, justify="left")
        self.status_label.grid(row=17, column=0, columnspan=4, sticky="we", pady=(10, 0))

        for i in range(4):
            params_frame.columnconfigure(i, weight=1)

        # Поле для графики
        self.fig = Figure(figsize=(6, 6))
        self.ax = self.fig.add_subplot(111)
        self.ax.set_aspect("equal", "box")

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Установить шаблон по умолчанию
        self.template_var.set(self.templates[0]["name"])
        self.apply_template(self.templates[0])

    # --------------------------
    # Шаблоны
    # --------------------------

    def apply_template(self, tpl):
        self.fx_entry.delete(0, tk.END)
        self.fx_entry.insert(0, tpl["fx"])

        self.fy_entry.delete(0, tk.END)
        self.fy_entry.insert(0, tpl["fy"])

        self.const_entry.delete(0, tk.END)
        self.const_entry.insert(0, tpl["params"])

    def on_template_selected(self, event=None):
        name = self.template_var.get()
        for t in self.templates:
            if t["name"] == name:
                self.apply_template(t)
                break

    # --------------------------
    # Запуск локализации
    # --------------------------

    def run_localization(self):
        try:
            fx_expr = self.fx_entry.get().strip()
            fy_expr = self.fy_entry.get().strip()
            const_str = self.const_entry.get().strip()

            consts = parse_constants(const_str) if const_str else {}

            x0 = float(self.x0_entry.get())
            x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get())
            y1 = float(self.y1_entry.get())
            h0 = float(self.h_entry.get())
            n_scan = int(self.nscan_entry.get())
            n_iters = int(self.iters_entry.get())
            template_name = self.template_var.get()
            is_1d = self.is_1d_var.get()

            if x1 <= x0:
                raise ValueError("Должно быть x1 > x0.")
            if not is_1d and y1 <= y0:
                raise ValueError("Для двумерного режима нужно y1 > y0.")
            if h0 <= 0:
                raise ValueError("h должно быть > 0.")
            if n_scan <= 0:
                raise ValueError("Число скан-точек должно быть > 0.")
            if n_iters <= 0:
                raise ValueError("Число итераций должно быть > 0.")

            if is_1d:
                if not fx_expr:
                    raise ValueError("Для одномерного режима задайте выражение для x_{n+1}.")
            else:
                if not fx_expr or not fy_expr:
                    raise ValueError("Для двумерного режима задайте x_{n+1} и y_{n+1}.")

            self.status_var.set("Вычисление, подождите...")
            self.root.update_idletasks()

            t0 = time.perf_counter()
            if is_1d:
                iters = localization_process_1d(
                    fx_expr, consts,
                    x0, x1,
                    h0,
                    n_scan,
                    n_iters
                )
            else:
                iters = localization_process(
                    template_name,
                    fx_expr, fy_expr, consts,
                    x0, x1, y0, y1,
                    h0,
                    n_scan,
                    n_iters
                )
            elapsed = time.perf_counter() - t0

            self.iters = iters
            self.last_params = {
                "mode": "1D" if is_1d else "2D",
                "template_name": template_name,
                "fx_expr": fx_expr,
                "fy_expr": fy_expr,
                "consts": consts,
                "x0": x0, "x1": x1,
                "y0": y0, "y1": y1,
                "h0": h0,
                "n_scan": n_scan,
                "n_iters": len(iters),
                "elapsed": elapsed,
            }

            iter_names = [f"итерация {info['iter']}" for info in iters]
            iter_names.append("последняя")
            self.iter_combo["values"] = iter_names
            self.iter_var.set("последняя")

            if iters:
                if is_1d:
                    self.plot_iter(len(iters) - 1, x0, x1, -0.1, 0.1)
                else:
                    self.plot_iter(len(iters) - 1, x0, x1, y0, y1)

                last = iters[-1]
                msg = (f"Готово.\n"
                       f"Режим: {'1D' if is_1d else '2D'}\n"
                       f"Итераций: {len(iters)}\n"
                       f"Последняя: k={last['iter']}, "
                       f"активных ячеек: {last['n_active']}, "
                       f"h ≈ {last['h']:.5f}\n"
                       f"Время работы: {elapsed:.3f} с")
            else:
                msg = f"Готово, но возвратные ячейки не найдены.\nВремя работы: {elapsed:.3f} с"

            self.status_var.set(msg)

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self.status_var.set(f"Ошибка: {e}")
            self.last_attractor_data = None

    # --------------------------
    # Отрисовка итерации
    # --------------------------

    def plot_iter(self, iter_index, x0, x1, y0, y1):
        self.ax.clear()
        self.ax.set_aspect("equal", "box")

        if not self.iters:
            self.ax.set_xlim(x0, x1)
            self.ax.set_ylim(y0, y1)
            self.canvas.draw()
            return

        iter_info = self.iters[iter_index]
        rects = iter_info["rects"]

        for (xl, xr, yb, yt) in rects:
            w = xr - xl
            h = yt - yb
            self.ax.add_patch(Rectangle((xl, yb), w, h, fill=True, alpha=0.6))

        self.ax.set_xlim(x0, x1)
        self.ax.set_ylim(y0, y1)
        self.canvas.draw()

        if self.last_attractor_data:
            self.show_attractor_overlay()

    def update_plot_from_combo(self, event=None):
        if not self.iters:
            return

        try:
            choice = self.iter_var.get()
            x0 = float(self.x0_entry.get())
            x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get())
            y1 = float(self.y1_entry.get())

            if self.last_params and self.last_params.get("mode") == "1D":
                y0_plot, y1_plot = -0.05, 0.05
            else:
                y0_plot, y1_plot = y0, y1

            if choice == "последняя":
                idx = len(self.iters) - 1
            else:
                k = int(choice.split()[-1])
                idx = None
                for i, info in enumerate(self.iters):
                    if info["iter"] == k:
                        idx = i
                        break
                if idx is None:
                    idx = len(self.iters) - 1

            self.plot_iter(idx, x0, x1, y0_plot, y1_plot)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    # --------------------------
    # Пересчёт графа для выбранной итерации
    # --------------------------

    def _compute_graph_data(self):
        if not self.iters or not self.last_params:
            raise ValueError("Сначала запустите локализацию.")

        mode = self.last_params.get("mode", "2D")
        template_name = self.last_params["template_name"]
        fx_expr = self.last_params["fx_expr"]
        fy_expr = self.last_params["fy_expr"]
        consts = self.last_params["consts"]
        x0 = self.last_params["x0"]
        x1 = self.last_params["x1"]
        y0 = self.last_params["y0"]
        y1 = self.last_params["y1"]
        n_scan = self.last_params["n_scan"]
        elapsed = self.last_params["elapsed"]

        choice = self.iter_var.get()
        iter_info = self.iters[-1]
        if choice != "последняя":
            try:
                k = int(choice.split()[-1])
                for info in self.iters:
                    if info["iter"] == k:
                        iter_info = info
                        break
            except Exception:
                iter_info = self.iters[-1]

        nx = iter_info["nx"]
        ny = iter_info["ny"]
        h = iter_info["h"]
        k_iter = iter_info["iter"]

        # попробуем использовать кешированный граф последней итерации (по возвратным)
        if "adj_active" in iter_info and "cell_indices" in iter_info:
            cell_indices = list(iter_info["cell_indices"])
            adj = iter_info["adj_active"]
            n_cells = len(cell_indices)
            num_edges = sum(len(s) for s in adj)
            # матрица и сортировка в пространстве "активных"
            P = np.zeros((n_cells, n_cells), dtype=int)
            for i in range(n_cells):
                for j in adj[i]:
                    if 0 <= j < n_cells:
                        P[i, j] = 1
            recurrent_cells_local = sorted(recurrent_vertices(adj)) if n_cells > 0 else []
            recurrent_cells = [cell_indices[i] for i in recurrent_cells_local]
            if n_cells > 0:
                perm, inv_perm_local, blocks, adj_canon = canonical_sort_graph(adj)
                inv_perm = [cell_indices[idx] for idx in inv_perm_local]
                P_canon = np.zeros((n_cells, n_cells), dtype=int)
                for u in range(n_cells):
                    for v in adj_canon[u]:
                        P_canon[u, v] = 1
            else:
                perm = []
                inv_perm = []
                blocks = []
                adj_canon = []
                P_canon = np.zeros((0, 0), dtype=int)
            blocks = blocks if n_cells > 0 else []
        else:
            n_cells = iter_info["n_cells"]
            active_mask = np.ones(n_cells, dtype=bool)

            use_core = False
            if mode != "1D" and template_name in ("Жюлиа", "Икеда", "Хенона"):
                use_core = True

            if use_core:
                try:
                    adj, num_edges = build_symbolic_image_for_cover_core(
                        template_name, consts,
                        x0, y0,
                        nx, ny, h,
                        n_scan,
                        active_mask
                    )
                except Exception:
                    use_core = False

            if not use_core:
                if mode == "1D":
                    f = build_1d_map_function(fx_expr, consts)
                    adj, num_edges = build_symbolic_image_for_cover_1d(
                        f,
                        x0, x1,
                        nx, h,
                        n_scan,
                        active_mask
                    )
                else:
                    f = build_map_function(fx_expr, fy_expr, consts)
                    adj, num_edges = build_symbolic_image_for_cover_python(
                        f,
                        x0, x1, y0, y1,
                        nx, ny, h,
                        n_scan,
                        active_mask
                    )

            m = n_cells
            P = np.zeros((m, m), dtype=int)
            for i in range(m):
                for j in adj[i]:
                    if 0 <= j < m:
                        P[i, j] = 1
            recurrent_cells = sorted(recurrent_vertices(adj)) if m > 0 else []

            if m > 0:
                perm, inv_perm, blocks, adj_canon = canonical_sort_graph(adj)
                P_canon = np.zeros((m, m), dtype=int)
                for u in range(m):
                    for v in adj_canon[u]:
                        P_canon[u, v] = 1
            else:
                perm = []
                inv_perm = []
                blocks = []
                adj_canon = []
                P_canon = np.zeros((0, 0), dtype=int)

        return {
            "mode": mode,
            "template_name": template_name,
            "fx_expr": fx_expr,
            "fy_expr": fy_expr,
            "consts": consts,
            "x0": x0,
            "x1": x1,
            "y0": y0,
            "y1": y1,
            "n_scan": n_scan,
            "elapsed": elapsed,
            "iter_info": iter_info,
            "nx": nx,
            "ny": ny,
            "h": h,
            "k_iter": k_iter,
            "n_cells": n_cells,
            "adj": adj,
            "num_edges": num_edges,
            "P": P,
            "recurrent_cells": recurrent_cells,
            "perm": perm,
            "inv_perm": inv_perm,
            "blocks": blocks,
            "adj_canon": adj_canon,
            "P_canon": P_canon,
            "block_graph": None,  # заполнится при вычислении аттракторов
        }

    # --------------------------
    # Матрица переходов / списки смежности
    # --------------------------

    def show_transition_matrix(self):
        if not self.iters or not self.last_params:
            messagebox.showinfo("Информация", "Сначала запустите локализацию.")
            return

        try:
            data = self._compute_graph_data()
            mode = data["mode"]
            nx = data["nx"]
            ny = data["ny"]
            h = data["h"]
            k_iter = data["k_iter"]
            n_cells = data["n_cells"]
            num_edges = data["num_edges"]
            elapsed = data["elapsed"]
            P = data["P"]
            P_canon = data["P_canon"]
            perm = data["perm"]
            inv_perm = data["inv_perm"]
            blocks = data["blocks"]
            adj_canon = data["adj_canon"]
            recurrent_cells = data["recurrent_cells"]
            m = n_cells

            # --- окно вывода ---
            win = tk.Toplevel(self.root)
            win.title("Матрица переходов и каноническая сортировка")

            info_label = ttk.Label(
                win,
                text=(
                    f"Режим: {mode}\n"
                    f"Итерация k = {k_iter}\n"
                    f"Размер сетки: {nx} x {ny}, всего ячеек (вершин графа): {m}\n"
                    f"Рёбер: {num_edges}\n"
                    f"Время локализации: {elapsed:.3f} с"
                ),
                justify="left"
            )
            info_label.pack(anchor="w", padx=5, pady=5)

            frame_text = ttk.Frame(win)
            frame_text.pack(fill=tk.BOTH, expand=True)

            text = tk.Text(frame_text, wrap="none", width=160, height=45, font=("Consolas", 9))
            text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            scroll_y = ttk.Scrollbar(frame_text, orient="vertical", command=text.yview)
            scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
            text.configure(yscrollcommand=scroll_y.set)

            def print_matrix(matrix, block_ranges=None, max_dim=300, base_index=1):
                """
                block_ranges: список (start, end) для диагональных блоков в текущей нумерации.
                Для строк, входящих в блок, рисуем вертикальные черты на границах блока
                и пунктир выше/ниже блока.
                """
                block_ranges = block_ranges or []
                size = matrix.shape[0]
                show = min(size, max_dim)
                cell_width = max(2, len(str(base_index + show - 1)))
                row_label_width = max(3, len(str(base_index + show - 1)))

                header_parts = [f"{base_index + col:>{cell_width}}" for col in range(show)]
                header = " ".join(header_parts)
                indent = " " * (row_label_width + 1)
                text.insert(tk.END, indent + header + "\n")

                line_len = row_label_width + 1 + len(header)

                def build_row_strings(row_idx):
                    parts = []
                    mask_parts = []
                    for col in range(show):
                        in_block = False
                        bar_left = ""
                        bar_right = ""
                        for start, end in block_ranges:
                            if start <= row_idx <= end and start <= col <= end:
                                in_block = True
                                if col == start:
                                    bar_left = "|"
                                if col == end:
                                    bar_right = "|"
                                break
                        val = f"{matrix[row_idx, col]:>{cell_width}}"
                        parts.append(f"{bar_left}{val}{bar_right}")
                        if in_block:
                            mask_parts.append("".join("|" if ch == "|" else "-" for ch in parts[-1]))
                        else:
                            mask_parts.append(" " * len(parts[-1]))
                    row_str = " ".join(parts)
                    mask_str = " ".join(mask_parts)
                    return row_str, mask_str

                block_starts = {start for start, _ in block_ranges}
                block_ends = {end for _, end in block_ranges}

                for row in range(show):
                    row_str, mask_str = build_row_strings(row)

                    if row in block_starts:
                        text.insert(tk.END, " " * (row_label_width + 1) + mask_str + "\n")

                    text.insert(tk.END, f"{base_index + row:>{row_label_width}} {row_str}\n")

                    if row in block_ends:
                        text.insert(tk.END, " " * (row_label_width + 1) + mask_str + "\n")
                text.insert(tk.END, "\n")

                if size > show:
                    text.insert(
                        tk.END,
                        f"(Показаны только первые {show} строк/столбцов из {size})\n\n"
                    )

            # --- полная матрица P с номерами строк (с 1) ---
            text.insert(tk.END, "=== Полная матрица переходов P (по всем ячейкам текущей сетки) ===\n")
            text.insert(tk.END, f"Число вершин m = {m}\n")
            if recurrent_cells:
                text.insert(
                    tk.END,
                    "Возвратные ячейки (глобальные индексы, 1-based): "
                    + " ".join(str(idx + 1) for idx in recurrent_cells) + "\n"
                )
            text.insert(
                tk.END,
                "Локальные вершины 1..m соответствуют глобальным ячейкам M(1..m):\n"
            )
            text.insert(
                tk.END,
                " ".join(f"{i+1}:M({i+1})" for i in range(m)) + "\n\n"
            )

            if m == 0:
                text.insert(tk.END, "(Пустой граф)\n\n")
            else:
                print_matrix(P, max_dim=300, base_index=1)

            # --- полная каноническая матрица P^canon ---
            text.insert(tk.END, "=== Каноническая матрица переходов P^canon ===\n")
            if m == 0:
                text.insert(tk.END, "(Пустой граф)\n\n")
            else:
                text.insert(tk.END, "Новые номера вершин 1..m и их соответствие:\n")
                text.insert(
                    tk.END,
                    " ".join(
                        f"{new+1}:old={inv_perm[new]+1},M({inv_perm[new]+1})"
                        for new in range(m)
                    ) + "\n\n"
                )

                # диапазоны блоков по максимальным подряд идущим 1 на диагонали
                block_ranges = []
                i = 0
                while i < m:
                    if P_canon[i, i] == 1:
                        start = i
                        while i + 1 < m and P_canon[i + 1, i + 1] == 1:
                            i += 1
                        end = i
                        block_ranges.append((start, end))
                    i += 1

                print_matrix(P_canon, block_ranges=block_ranges, max_dim=300, base_index=1)

            # --- блоки (компоненты сильной связности) ---
            text.insert(tk.END, "=== Диагональные блоки (компоненты сильной связности) ===\n")
            for bi, block in enumerate(blocks):
                # block содержит новые индексы вершин, переводим в старые через inv_perm
                old_indices = [inv_perm[new] for new in block]
                global_cells = [idx + 1 for idx in old_indices]
                new_disp = [new + 1 for new in block]
                header = f"Блок {bi+1}: новые вершины {new_disp}, глобальные ячейки {global_cells}"
                text.insert(tk.END, header + "\n")

            # --- списки смежности в канонической нумерации ---
            text.insert(tk.END, "\n=== Списки смежности S^canon(u) ===\n")
            for u in range(m):
                outs = sorted(adj_canon[u]) if m > 0 else []
                # старый индекс вершины, соответствующей новому номеру u
                old = inv_perm[u] if m > 0 else None
                glob = old + 1 if m > 0 else None

                # u и old тоже делаем 1-based в выводе
                outs_disp = [v + 1 for v in outs]
                line = (
                    f"S^canon({u+1} | old={old+1 if old is not None else 'None'}, "
                    f"M({glob})): " + " ".join(str(v) for v in outs_disp)
                )
                text.insert(tk.END, line + "\n")

            text.configure(state="disabled")


        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


    # --------------------------
    # Аттракторы и области притяжения
    # --------------------------

    def show_attractor_overlay(self):
        if not self.last_attractor_data or not self.iters:
            return

        data = self.last_attractor_data
        x0 = data["x0"]
        x1 = data["x1"]
        y0 = data["y0"]
        y1 = data["y1"]
        nx = data["nx"]
        ny = data["ny"]
        h = data["h"]
        mode = data["mode"]
        layers = data["layers"]
        attractor_cells = data.get("attractor_cells", [])
        basin_cells = data.get("basin_cells", [])

        self.ax.clear()
        self.ax.set_aspect("equal", "box")

        def cell_rect(idx):
            if mode == "1D":
                x_left = x0 + idx * h
                return (x_left, x_left + h, -0.05, 0.05)
            iy, ix = divmod(idx, nx)
            xl = x0 + ix * h
            yb = y0 + iy * h
            return (xl, xl + h, yb, yb + h)

        # палитра для уровней фильтрации B_k
        palette = [
            "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
            "#8c564b", "#e377c2", "#17becf", "#bcbd22", "#7f7f7f"
        ]
        draw_all = self.show_filtration_var.get()
        draw_basin = self.show_basin_var.get()

        if not layers:
            self.ax.set_xlim(x0, x1)
            if mode == "1D":
                self.ax.set_ylim(-0.1, 0.1)
            else:
                self.ax.set_ylim(y0, y1)
            self.canvas.draw()
            return

        # фильтрация: рисуем от больших множеств к малым, чтобы аттрактор оказался сверху
        if draw_all:
            layers_to_draw = layers
            ordered = list(reversed(layers_to_draw))  # от большего к меньшему
            denom = max(1, len(ordered) - 1)
            for idx_layer, layer in enumerate(ordered):
                color = palette[idx_layer % len(palette)]
                alpha = 0.12 + 0.22 * (idx_layer / denom)
                edge_color = "black"
                for idx in layer["cells"]:
                    xl, xr, yb, yt = cell_rect(idx)
                    self.ax.add_patch(
                        Rectangle(
                            (xl, yb),
                            xr - xl,
                            yt - yb,
                            facecolor=color,
                            alpha=alpha,
                            edgecolor=edge_color,
                            linewidth=0.35,
                        )
                    )

        # область притяжения для минимального B_1 (аттрактора)
        basin_color = "#ffb347"
        if draw_basin and basin_cells:
            for idx in basin_cells:
                xl, xr, yb, yt = cell_rect(idx)
                self.ax.add_patch(
                    Rectangle(
                        (xl, yb),
                        xr - xl,
                        yt - yb,
                        facecolor=basin_color,
                        alpha=0.22,
                        edgecolor="black",
                        linewidth=0.25,
                    )
                )

        # сам аттрактор (минимальный слой)
        attractor_color = "#d62728"
        for idx in attractor_cells:
            xl, xr, yb, yt = cell_rect(idx)
            self.ax.add_patch(
                Rectangle(
                    (xl, yb),
                    xr - xl,
                    yt - yb,
                    facecolor=attractor_color,
                    alpha=0.7,
                    edgecolor="black",
                    linewidth=0.6,
                )
            )

        self.ax.set_xlim(x0, x1)
        if mode == "1D":
            self.ax.set_ylim(-0.1, 0.1)
        else:
            self.ax.set_ylim(y0, y1)

        title = "Аттрактор и область притяжения"
        if draw_all:
            title += " + фильтрация B_k"
        elif not draw_basin:
            title += " (без области притяжения)"
        self.ax.set_title(title)
        self.canvas.draw()

    # --------------------------
    # Аттракторы и области притяжения
    # --------------------------

    def compute_attractors(self):
        if not self.iters or not self.last_params:
            messagebox.showinfo("Информация", "Сначала запустите локализацию.")
            return

        try:
            data = self._compute_graph_data()
            adj = data["adj"]
            n = data["n_cells"]
            mode = data["mode"]
            k_iter = data["k_iter"]
            nx = data["nx"]
            ny = data["ny"]
            h = data["h"]
            x0 = data["x0"]
            x1 = data["x1"]
            y0 = data["y0"]
            y1 = data["y1"]
            elapsed = data["elapsed"]
            blocks = data["blocks"]
            adj_canon = data["adj_canon"]
            perm = data["perm"]
            inv_perm = data["inv_perm"]

            if n == 0:
                messagebox.showinfo("Информация", "Граф пуст — аттракторы не определены.")
                return

            # --- фильтрация на символическом образе по теореме 4.7 ---
            # Берём классы эквивалентности в канонической нумерации и строим множества B_k.
            block_is_recurrent = []
            for block in blocks:
                if len(block) > 1:
                    block_is_recurrent.append(True)
                else:
                    v = block[0]
                    block_is_recurrent.append(v in adj_canon[v])

            rec_blocks = [b for b, is_rec in zip(blocks, block_is_recurrent) if is_rec]
            if not rec_blocks:
                self.last_attractor_data = None
                self.status_var.set("Возвратные вершины не найдены — фильтрация не построена.")
                messagebox.showinfo("Информация", "Возвратные вершины не найдены — фильтрация пуста.")
                return

            rec_starts = sorted(min(b) for b in rec_blocks)
            if 0 not in rec_starts:
                rec_starts.insert(0, 0)
            # B_1 соответствует самому "глубокому" блоку (последнему в порядке нумерации)
            filtration_layers = []
            for level, start in enumerate(reversed(rec_starts), start=1):
                cells_new = list(range(start, n))
                cells_old = [inv_perm[i] for i in cells_new]
                filtration_layers.append({
                    "level": level,
                    "start_index": start,
                    "cells": cells_old,
                })

            # область притяжения для минимального слоя (аттрактор)
            attractor_cells = set(filtration_layers[0]["cells"])
            rev_adj = [[] for _ in range(n)]
            for u in range(n):
                for v in adj[u]:
                    rev_adj[v].append(u)
            basin_cells = set(attractor_cells)
            queue = list(attractor_cells)
            while queue:
                v = queue.pop()
                for prev in rev_adj[v]:
                    if prev not in basin_cells:
                        basin_cells.add(prev)
                        queue.append(prev)

            self.last_attractor_data = {
                "layers": filtration_layers,
                "attractor_cells": sorted(attractor_cells),
                "basin_cells": sorted(basin_cells),
                "mode": mode,
                "nx": nx,
                "ny": ny,
                "h": h,
                "x0": x0,
                "x1": x1,
                "y0": y0,
                "y1": y1,
            }

            status_msg = (
                f"Фильтрация построена: уровней {len(filtration_layers)} "
                f"(итерация k={k_iter}, сетка {nx}x{ny}, вершин {n}). "
                f"Отображение: {'вся фильтрация' if self.show_filtration_var.get() else 'только аттрактор'}"
                f"{' с областью притяжения' if self.show_basin_var.get() else ''}."
            )
            self.status_var.set(status_msg)
            self.show_attractor_overlay()

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))



if __name__ == "__main__":
    root = tk.Tk()
    app = SymbolicImageApp(root)
    root.mainloop()
