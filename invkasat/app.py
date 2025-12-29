import math
import time
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib import cm

# -------------------------
# Шаблоны динамических систем
# -------------------------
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


# -------------------------
# Парсинг и построение функций
# -------------------------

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
    2D карта: (x, y) -> (x', y')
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


def numerical_jacobian(f, x: float, y: float, eps: float):
    """
    Численный Якобиан Df(x,y) с центральной разностью.
    """
    dx = eps
    dy = eps
    fx1, fy1 = f(x + dx, y)
    fx2, fy2 = f(x - dx, y)
    gx1, gy1 = f(x, y + dy)
    gx2, gy2 = f(x, y - dy)

    dfdx = ((fx1 - fx2) / (2 * dx), (fy1 - fy2) / (2 * dx))
    dfdy = ((gx1 - gx2) / (2 * dy), (gy1 - gy2) / (2 * dy))
    return np.array(
        [
            [dfdx[0], dfdy[0]],
            [dfdx[1], dfdy[1]],
        ],
        dtype=float,
    )


# -------------------------
# Работа с графами
# -------------------------

def strongly_connected_components(adj):
    """
    Поиск компонент сильной связности (Косарайю).
    adj: список списков/множеств, вершины 0..n-1.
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


# -------------------------
# Проективные координаты (P^1)
# -------------------------

def dir_vector(chart: int, alpha: float):
    """
    chart=0: v=(alpha,1), chart=1: v=(1,alpha)
    """
    if chart == 0:
        return np.array([alpha, 1.0], dtype=float)
    return np.array([1.0, alpha], dtype=float)


def vector_to_chart(v):
    """
    Возвращает (chart, coord) для ненулевого вектора v из R^2.
    Если вектор нулевой, возвращает (None, None).
    """
    vx, vy = float(v[0]), float(v[1])
    if vx == 0.0 and vy == 0.0:
        return None, None
    if abs(vy) >= abs(vx):
        denom = vy
        coord = 0.0 if denom == 0.0 else vx / denom
        return 0, coord
    denom = vx
    coord = 0.0 if denom == 0.0 else vy / denom
    return 1, coord


def encode_idx(chart: int, ix: int, iy: int, ia: int, nx: int, ny: int, na: int):
    return chart * (nx * ny * na) + iy * (nx * na) + ix * na + ia


def decode_idx(idx: int, nx: int, ny: int, na: int):
    block = nx * ny * na
    chart = idx // block
    rest = idx % block
    iy = rest // (nx * na)
    rest2 = rest % (nx * na)
    ix = rest2 // na
    ia = rest2 % na
    return chart, ix, iy, ia


# -------------------------
# Построение символического образа на R^2 x P^1
# -------------------------

def build_symbolic_image_projective(f,
                                    jac_func,
                                    x0, x1, y0, y1,
                                    nx, ny, na,
                                    hx, hy, ha,
                                    n_scan,
                                    active_mask):
    n_cells = 2 * nx * ny * na
    adj = [set() for _ in range(n_cells)]

    s = max(2, int(round(n_scan ** (1 / 3))))  # число точек по каждой оси в ячейке
    offset_x = np.linspace(0.0, 1.0, s, dtype=float) * hx
    offset_y = np.linspace(0.0, 1.0, s, dtype=float) * hy
    offset_a = np.linspace(0.0, 1.0, s, dtype=float) * ha

    def base_cells(px, py):
        epsx = 1e-12 * max(1.0, hx)
        epsy = 1e-12 * max(1.0, hy)
        if not (x0 - epsx <= px <= x1 + epsx and y0 - epsy <= py <= y1 + epsy):
            return []
        cells_x = set()
        cells_y = set()

        tx = (px - x0) / hx
        if px >= x1 - epsx:
            cells_x.add(nx - 1)
        elif px <= x0 + epsx:
            cells_x.add(0)
        else:
            k = int(math.floor(tx))
            frac = tx - k
            cells_x.add(k)
            if frac <= epsx and k - 1 >= 0:
                cells_x.add(k - 1)

        ty = (py - y0) / hy
        if py >= y1 - epsy:
            cells_y.add(ny - 1)
        elif py <= y0 + epsy:
            cells_y.add(0)
        else:
            k = int(math.floor(ty))
            frac = ty - k
            cells_y.add(k)
            if frac <= epsy and k - 1 >= 0:
                cells_y.add(k - 1)

        return [(ix, iy) for iy in cells_y for ix in cells_x]

    def dir_cells(val):
        eps = 1e-12 * max(1.0, ha)
        if val < -1.0 - eps or val > 1.0 + eps:
            return []
        if val >= 1.0 - eps:
            return [na - 1]
        if val <= -1.0 + eps:
            return [0]
        t = (val + 1.0) / ha
        k = int(math.floor(t))
        cells = {k}
        if abs(t - k) <= eps and k - 1 >= 0:
            cells.add(k - 1)
        cells = {c for c in cells if 0 <= c < na}
        return list(cells)

    active_indices = np.nonzero(active_mask)[0]

    for idx in active_indices:
        chart, ix, iy, ia = decode_idx(int(idx), nx, ny, na)
        base_x = x0 + ix * hx
        base_y = y0 + iy * hy
        base_a = -1.0 + ia * ha

        for dx in offset_x:
            for dy in offset_y:
                for da in offset_a:
                    x = base_x + dx
                    y = base_y + dy
                    alpha = base_a + da
                    v = dir_vector(chart, alpha)

                    x_next, y_next = f(x, y)
                    J = jac_func(x, y)
                    w = J @ v
                    chart2, alpha2 = vector_to_chart(w)
                    if chart2 is None:
                        continue
                    alpha2 = float(np.clip(alpha2, -1.0, 1.0))

                    for (ix2, iy2) in base_cells(x_next, y_next):
                        for ia2 in dir_cells(alpha2):
                            j = encode_idx(chart2, ix2, iy2, ia2, nx, ny, na)
                            adj[idx].add(j)

    return adj


def localization_projective(f,
                            jac_func,
                            x0, x1, y0, y1,
                            h0,
                            n_dir0,
                            n_scan,
                            n_iters):
    width = x1 - x0
    height = y1 - y0
    nx = max(1, int(round(width / h0)))
    ny = max(1, int(round(height / h0)))
    nx = max(nx, 1)
    ny = max(ny, 1)
    hx = width / nx
    hy = height / ny

    na = max(1, int(n_dir0))
    ha = 2.0 / na

    n_cells = 2 * nx * ny * na
    active = np.ones(n_cells, dtype=bool)
    last_adj = None

    for it in range(n_iters):
        adj = build_symbolic_image_projective(
            f, jac_func,
            x0, x1, y0, y1,
            nx, ny, na,
            hx, hy, ha,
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
        ny_new = ny * 2
        na_new = na * 2
        n_cells_new = 2 * nx_new * ny_new * na_new
        active_new = np.zeros(n_cells_new, dtype=bool)

        for idx_new in range(n_cells_new):
            chart, ix_new, iy_new, ia_new = decode_idx(idx_new, nx_new, ny_new, na_new)
            ix_old = ix_new // 2
            iy_old = iy_new // 2
            ia_old = ia_new // 2
            old_idx = encode_idx(chart, ix_old, iy_old, ia_old, nx, ny, na)
            if active[old_idx]:
                active_new[idx_new] = True

        nx, ny, na = nx_new, ny_new, na_new
        hx = hx / 2.0
        hy = hy / 2.0
        ha = ha / 2.0
        active = active_new

    rects = []
    for idx in range(len(active)):
        if not active[idx]:
            continue
        chart, ix, iy, ia = decode_idx(idx, nx, ny, na)
        xl = x0 + ix * hx
        xr = xl + hx
        yb = y0 + iy * hy
        yt = yb + hy
        rects.append((chart, ix, iy, ia, xl, xr, yb, yt))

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
        "na": na,
        "hx": hx,
        "hy": hy,
        "ha": ha,
        "active_mask": active,
        "rects": rects,
        "adj_active": adj_active,
        "cell_indices": active_indices,
    }


# -------------------------
# GUI
# -------------------------

class InvariantApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Инвариантное разложение касательного пространства (R^2 x P^1)")
        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(main, padding=(0, 0, 10, 0))
        left.pack(side=tk.LEFT, fill=tk.Y)
        right = ttk.Frame(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # шаблон
        template_frame = ttk.LabelFrame(left, text="Шаблон системы", padding=6)
        template_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(template_frame, text="Выбор:").grid(row=0, column=0, sticky="w")
        self.template_var = tk.StringVar(value=TEMPLATES[0]["name"])
        self.template_combo = ttk.Combobox(
            template_frame,
            textvariable=self.template_var,
            state="readonly",
            values=[t["name"] for t in TEMPLATES],
            width=26,
        )
        self.template_combo.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.template_combo.bind("<<ComboboxSelected>>", self.on_template_selected)
        template_frame.columnconfigure(1, weight=1)

        # уравнения
        eq_frame = ttk.LabelFrame(left, text="Карта", padding=6)
        eq_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(eq_frame, text="x_{n+1} =").grid(row=0, column=0, sticky="w")
        self.fx_entry = ttk.Entry(eq_frame, width=38)
        self.fx_entry.grid(row=0, column=1, sticky="we")
        self.fx_entry.insert(0, TEMPLATES[0]["fx"])
        ttk.Label(eq_frame, text="y_{n+1} =").grid(row=1, column=0, sticky="w")
        self.fy_entry = ttk.Entry(eq_frame, width=38)
        self.fy_entry.grid(row=1, column=1, sticky="we")
        self.fy_entry.insert(0, TEMPLATES[0]["fy"])
        ttk.Label(eq_frame, text="Константы:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.const_entry = ttk.Entry(eq_frame, width=38)
        self.const_entry.grid(row=2, column=1, sticky="we", pady=(6, 0))
        self.const_entry.insert(0, TEMPLATES[0]["params"])
        for i in range(2):
            eq_frame.columnconfigure(i, weight=1)

        # область
        dom = ttk.LabelFrame(left, text="Область M", padding=6)
        dom.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(dom, text="x0=").grid(row=0, column=0, sticky="e")
        self.x0_entry = ttk.Entry(dom, width=8)
        self.x0_entry.grid(row=0, column=1, sticky="we")
        self.x0_entry.insert(0, "-1.1")
        ttk.Label(dom, text="x1=").grid(row=0, column=2, sticky="e")
        self.x1_entry = ttk.Entry(dom, width=8)
        self.x1_entry.grid(row=0, column=3, sticky="we")
        self.x1_entry.insert(0, "3.4")
        ttk.Label(dom, text="y0=").grid(row=1, column=0, sticky="e")
        self.y0_entry = ttk.Entry(dom, width=8)
        self.y0_entry.grid(row=1, column=1, sticky="we")
        self.y0_entry.insert(0, "-1.5")
        ttk.Label(dom, text="y1=").grid(row=1, column=2, sticky="e")
        self.y1_entry = ttk.Entry(dom, width=8)
        self.y1_entry.grid(row=1, column=3, sticky="we")
        self.y1_entry.insert(0, "1.8")
        for i in range(4):
            dom.columnconfigure(i, weight=1)

        # параметры разбиения
        grid_frame = ttk.LabelFrame(left, text="Разбиение", padding=6)
        grid_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(grid_frame, text="h (по x,y)").grid(row=0, column=0, sticky="w")
        self.h_entry = ttk.Entry(grid_frame, width=8)
        self.h_entry.grid(row=0, column=1, sticky="we")
        self.h_entry.insert(0, "0.25")
        ttk.Label(grid_frame, text="P^1 сегментов/карту").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.ndir_entry = ttk.Entry(grid_frame, width=8)
        self.ndir_entry.grid(row=0, column=3, sticky="we")
        self.ndir_entry.insert(0, "8")
        ttk.Label(grid_frame, text="Скан-точек/ячейку ≈").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.nscan_entry = ttk.Entry(grid_frame, width=8)
        self.nscan_entry.grid(row=1, column=1, sticky="we", pady=(6, 0))
        self.nscan_entry.insert(0, "8")
        ttk.Label(grid_frame, text="Итераций локализации").grid(row=1, column=2, sticky="w", padx=(6, 0))
        self.iters_entry = ttk.Entry(grid_frame, width=8)
        self.iters_entry.grid(row=1, column=3, sticky="we", pady=(6, 0))
        self.iters_entry.insert(0, "4")
        ttk.Label(grid_frame, text="eps Якобиана").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.eps_entry = ttk.Entry(grid_frame, width=8)
        self.eps_entry.grid(row=2, column=1, sticky="we", pady=(6, 0))
        self.eps_entry.insert(0, "1e-6")
        for i in range(4):
            grid_frame.columnconfigure(i, weight=1)

        # кнопки
        btns = ttk.Frame(left, padding=(0, 6, 0, 6))
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="Вычислить", command=self.run).pack(side="left", expand=True, fill=tk.X, padx=2)
        ttk.Button(btns, text="Очистить", command=self.clear_plot).pack(side="left", expand=True, fill=tk.X, padx=2)

        # статус
        info = ttk.LabelFrame(left, text="Результаты", padding=6)
        info.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Готово.")
        ttk.Label(info, textvariable=self.status_var, wraplength=260, justify="left").pack(anchor="w")

        # правая часть — график
        self.fig = Figure(figsize=(8, 6))
        self.ax = self.fig.add_subplot(111)
        self.ax.set_aspect("equal", "box")
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.on_template_selected()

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

    def clear_plot(self):
        self.ax.clear()
        self.ax.set_title("Локализация P^1-расслоения")
        self.ax.set_aspect("equal", "box")
        self.canvas.draw()
        self.status_var.set("Готово.")

    # --------------------------
    # Расчёт
    # --------------------------
    def run(self):
        try:
            fx_expr = self.fx_entry.get().strip()
            fy_expr = self.fy_entry.get().strip()
            consts = parse_constants(self.const_entry.get()) if self.const_entry.get().strip() else {}
            x0 = float(self.x0_entry.get())
            x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get())
            y1 = float(self.y1_entry.get())
            h0 = float(self.h_entry.get())
            n_dir0 = int(self.ndir_entry.get())
            n_scan = int(self.nscan_entry.get())
            n_iters = int(self.iters_entry.get())
            eps = float(self.eps_entry.get())

            if x1 <= x0 or y1 <= y0:
                raise ValueError("Должно выполняться x1>x0 и y1>y0.")
            if h0 <= 0 or n_dir0 <= 0:
                raise ValueError("h и число сегментов должны быть > 0.")
            if n_scan <= 0 or n_iters <= 0:
                raise ValueError("Число скан-точек и итераций должно быть > 0.")
            if not fx_expr or not fy_expr:
                raise ValueError("Задайте оба выражения x_{n+1}, y_{n+1}.")

            f = build_map_function(fx_expr, fy_expr, consts)
            jac_func = lambda xx, yy: numerical_jacobian(f, xx, yy, eps)

            t0 = time.perf_counter()
            loc = localization_projective(
                f, jac_func,
                x0, x1, y0, y1,
                h0,
                n_dir0,
                n_scan,
                n_iters
            )
            elapsed = time.perf_counter() - t0

            active_indices = loc["cell_indices"]
            if len(active_indices) == 0:
                self.status_var.set(f"Возвратных ячеек нет. Время {elapsed:.3f} с.")
                self.clear_plot()
                return

            adj = loc["adj_active"]
            if adj is None:
                self.status_var.set("Граф не построен.")
                return

            sccs = strongly_connected_components(adj)
            comps = []
            for comp in sccs:
                if len(comp) == 1 and comp[0] not in adj[comp[0]]:
                    continue
                comps.append(comp)

            if not comps:
                self.status_var.set(f"Компоненты не найдены. Время {elapsed:.3f} с.")
                self.clear_plot()
                return

            # отображаем покрытие на базовой плоскости
            nx, ny = loc["nx"], loc["ny"]
            hx, hy = loc["hx"], loc["hy"]

            base_components = {}
            for comp_id, comp in enumerate(comps):
                for v in comp:
                    old_idx = active_indices[v]
                    chart, ix, iy, _ = decode_idx(int(old_idx), nx, ny, loc["na"])
                    key = (ix, iy)
                    base_components.setdefault(key, set()).add(comp_id)

            self.ax.clear()
            self.ax.set_xlim(x0, x1)
            self.ax.set_ylim(y0, y1)
            self.ax.set_aspect("equal", "box")
            palette = cm.get_cmap("tab20", len(comps) + 1)

            for (ix, iy), comp_set in base_components.items():
                xl = x0 + ix * hx
                xr = xl + hx
                yb = y0 + iy * hy
                yt = yb + hy
                if len(comp_set) == 1:
                    cid = list(comp_set)[0]
                    color = palette(cid % palette.N)
                else:
                    color = (0.2, 0.2, 0.2, 0.8)
                self.ax.add_patch(
                    Rectangle(
                        (xl, yb),
                        xr - xl,
                        yt - yb,
                        facecolor=color,
                        edgecolor="black",
                        linewidth=0.3,
                        alpha=0.9,
                    )
                )

            self.ax.set_title("Проекция цепно-рекуррентных компонент на M")
            self.ax.set_xlabel("x")
            self.ax.set_ylabel("y")
            self.canvas.draw()

            total_cells = loc["nx"] * loc["ny"] * loc["na"] * 2
            msg_lines = [
                f"Время: {elapsed:.3f} с",
                f"Ячеек всего: {total_cells}, возвратных: {len(active_indices)}",
                f"Компонент: {len(comps)}",
                "Цвета — разные компоненты P^1-расслоения (несколько → серый).",
            ]
            self.status_var.set("\n".join(msg_lines))
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self.status_var.set(f"Ошибка: {e}")


def main():
    root = tk.Tk()
    app = InvariantApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
