#!/usr/bin/env python3
"""
Графический интерфейс для вычисления инвариантной меры на символическом образе.
Настройка системы как раньше: выбор шаблона/кастом, параметры области, h, nscan, число итераций.
После локализации строится поток (метод балансировки) и 3D-график распределения меры.
"""
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib import cm
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
import subprocess
from pathlib import Path
from typing import Callable, Iterable, List, Set, Tuple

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
            raise ValueError(f"Неверный формат константы: '{t}'")
        name, val = t.split("=", 1)
        consts[name.strip()] = float(val.strip().replace(",", "."))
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
    # построим списки исходящих/входящих
    out_list = [sorted(list(s)) for s in adj]
    in_list = [[] for _ in range(n)]
    for i, outs in enumerate(out_list):
        for j in outs:
            if 0 <= j < n:
                in_list[j].append(i)

    # проверка на пустой носитель
    if all(len(outs) == 0 for outs in out_list):
        return np.zeros((n, n)), np.zeros(n), {"converged": False, "iters": 0, "max_imbalance": None}

    r = np.ones(n)
    c = np.ones(n)
    eps = 1e-15
    converged = False
    max_imbalance = None

    for it in range(max_iters):
        # суммы по строкам/столбцам через множители r,c
        sum_out_c = np.array([sum(c[j] for j in outs) for outs in out_list])
        sum_in_r = np.array([sum(r[i] for i in ins) for ins in in_list])

        row = r * sum_out_c
        col = c * sum_in_r

        denom = row + col + eps
        imbalance_vec = np.abs(row - col) / denom
        max_imbalance = float(np.max(imbalance_vec)) if imbalance_vec.size else 0.0

        if max_imbalance < tol:
            converged = True
            break

        # обновляем множители
        factors = np.sqrt((col + eps) / (row + eps))
        r *= factors
        c /= factors

        # нормировка, чтобы значения не росли/не падали
        scale = np.mean(r) if np.mean(r) > 0 else 1.0
        r /= scale
        c *= scale

    # финальные суммы
    sum_out_c = np.array([sum(c[j] for j in outs) for outs in out_list])
    mu_vertices = r * sum_out_c
    total = mu_vertices.sum()
    if total > 0:
        mu_vertices /= total

    # матрицу потока возвращаем только для совместимости (не используется в GUI)
    flow_dummy = np.zeros((0, 0))
    return flow_dummy, mu_vertices, {"converged": converged, "iters": it + 1, "max_imbalance": max_imbalance}


# -----------------------
# Символический образ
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
# Локализация
# -----------------------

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
    iters = []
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
        iters.append({
            "iter": it,
            "nx": nx,
            "ny": ny,
            "h": h,
            "n_cells": n_cells,
            "n_edges": num_edges,
            "n_active": int(active.sum()),
            "active_mask": active.copy(),
        })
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
# GUI
# -----------------------

class MeasureApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Инвариантная мера на символическом образе")
        self.templates = {
            "Жюлиа": ("x*x - y*y + a", "2*x*y + b", "a=-0.5; b=-0.5"),
            "Икеда": (
                "d + a*(x*math.cos(0.4 - 6.0/(1+x*x+y*y)) - y*math.sin(0.4 - 6.0/(1+x*x+y*y)))",
                "b*(x*math.sin(0.4 - 6.0/(1+x*x+y*y)) + y*math.cos(0.4 - 6.0/(1+x*x+y*y)))",
                "d=2; a=-0.9; b=0.9",
            ),
            "Хенона": ("1 - a*x*x + y", "b*x", "a=1.4; b=0.3"),
            "custom": ("x*(a - x*x)", "b*y", "a=1.25; b=0.5"),
        }
        self.iters = None
        self.last_params = None
        self._adj_cache = None  # (iter_idx, adj_full, active_mask)
        self.fig = Figure(figsize=(6, 6))
        self.ax = self.fig.add_subplot(111, projection="3d")
        self._build_ui()
        self.apply_template("Жюлиа")

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=5)
        main.pack(fill=tk.BOTH, expand=True)
        params = ttk.LabelFrame(main, text="Параметры", padding=5)
        params.pack(side=tk.LEFT, fill=tk.Y)
        plot_frame = ttk.Frame(main)
        plot_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        ttk.Label(params, text="Шаблон:").grid(row=0, column=0, sticky="w")
        self.template_var = tk.StringVar()
        self.template_combo = ttk.Combobox(params, textvariable=self.template_var, state="readonly",
                                           values=list(self.templates.keys()), width=16)
        self.template_combo.grid(row=0, column=1, columnspan=3, sticky="we")
        self.template_combo.bind("<<ComboboxSelected>>", self.on_template)

        ttk.Label(params, text="x_{n+1} =").grid(row=1, column=0, sticky="w")
        self.fx_entry = ttk.Entry(params, width=40)
        self.fx_entry.grid(row=1, column=1, columnspan=3, sticky="we")
        ttk.Label(params, text="y_{n+1} =").grid(row=2, column=0, sticky="w")
        self.fy_entry = ttk.Entry(params, width=40)
        self.fy_entry.grid(row=2, column=1, columnspan=3, sticky="we")

        ttk.Label(params, text="Константы:").grid(row=3, column=0, sticky="w")
        self.const_entry = ttk.Entry(params, width=40)
        self.const_entry.grid(row=3, column=1, columnspan=3, sticky="we")

        ttk.Label(params, text="Область x0/x1:").grid(row=4, column=0, sticky="w")
        self.x0_entry = ttk.Entry(params, width=8); self.x0_entry.grid(row=4, column=1, sticky="we")
        self.x1_entry = ttk.Entry(params, width=8); self.x1_entry.grid(row=4, column=2, sticky="we")
        ttk.Label(params, text="y0/y1:").grid(row=5, column=0, sticky="w")
        self.y0_entry = ttk.Entry(params, width=8); self.y0_entry.grid(row=5, column=1, sticky="we")
        self.y1_entry = ttk.Entry(params, width=8); self.y1_entry.grid(row=5, column=2, sticky="we")

        ttk.Label(params, text="h:").grid(row=6, column=0, sticky="w")
        self.h_entry = ttk.Entry(params, width=8); self.h_entry.grid(row=6, column=1, sticky="we")
        ttk.Label(params, text="nscan:").grid(row=6, column=2, sticky="w")
        self.nscan_entry = ttk.Entry(params, width=8); self.nscan_entry.grid(row=6, column=3, sticky="we")
        ttk.Label(params, text="Итераций:").grid(row=7, column=0, sticky="w")
        self.iters_entry = ttk.Entry(params, width=8); self.iters_entry.grid(row=7, column=1, sticky="we")

        self.use_core_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(params, text="Использовать C++ ядро", variable=self.use_core_var).grid(
            row=8, column=0, columnspan=4, sticky="w"
        )

        self.run_button = ttk.Button(params, text="Вычислить меру", command=self.run_measure)
        self.run_button.grid(row=9, column=0, columnspan=4, pady=(8, 4), sticky="we")

        self.save_button = ttk.Button(params, text="Сохранить график", command=self.save_plot)
        self.save_button.grid(row=10, column=0, columnspan=4, sticky="we")

        self.status_var = tk.StringVar()
        ttk.Label(params, textvariable=self.status_var, wraplength=240, justify="left").grid(
            row=11, column=0, columnspan=4, sticky="we", pady=(6, 0)
        )

        for c in range(4):
            params.columnconfigure(c, weight=1)

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    # ------------------
    def apply_template(self, name: str):
        fx, fy, params = self.templates[name]
        self.fx_entry.delete(0, tk.END); self.fx_entry.insert(0, fx)
        self.fy_entry.delete(0, tk.END); self.fy_entry.insert(0, fy)
        self.const_entry.delete(0, tk.END); self.const_entry.insert(0, params)
        if name in ("Жюлиа", "Икеда", "Хенона"):
            self.use_core_var.set(True)
        else:
            self.use_core_var.set(False)

    def on_template(self, event=None):
        name = self.template_var.get()
        if name in self.templates:
            self.apply_template(name)

    # ------------------
    def run_measure(self):
        try:
            fx_expr = self.fx_entry.get().strip()
            fy_expr = self.fy_entry.get().strip()
            consts = parse_constants(self.const_entry.get()) if self.const_entry.get().strip() else {}
            x0 = float(self.x0_entry.get()); x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get()); y1 = float(self.y1_entry.get())
            h0 = float(self.h_entry.get()); n_scan = int(self.nscan_entry.get()); n_iters = int(self.iters_entry.get())
            template_name = self.template_var.get()
            if x1 <= x0 or y1 <= y0:
                raise ValueError("Неверные границы области")
            if h0 <= 0 or n_scan <= 0 or n_iters <= 0:
                raise ValueError("h, nscan, iters должны быть > 0")
            use_core = self.use_core_var.get() and CORE_PATH.exists()
            self.status_var.set("Локализация...")
            self.root.update_idletasks()

            iters = localization(template_name, fx_expr, fy_expr, consts, x0, x1, y0, y1, h0, n_scan, n_iters, use_core)
            if not iters or iters[-1]["n_active"] == 0:
                raise RuntimeError("Возвратные ячейки не найдены")
            last = iters[-1]
            self._adj_cache = None  # invalidate cache on new run
            active_mask = last["active_mask"]
            nx, ny, h = last["nx"], last["ny"], last["h"]
            active_indices = np.nonzero(active_mask)[0]
            m = len(active_indices)

            # полный граф на активных вершинах последней итерации (кешируем)
            if self._adj_cache and self._adj_cache[0] == last["iter"]:
                adj_full = self._adj_cache[1]
            else:
                if use_core:
                    try:
                        adj_full, _ = build_symbolic_image_core(template_name, consts, x0, y0, nx, ny, h, n_scan, active_mask)
                    except Exception:
                        adj_full, _ = build_symbolic_image_python(build_map_function(fx_expr, fy_expr, consts), x0, x1, y0, y1, nx, ny, h, n_scan, active_mask)
                else:
                    adj_full, _ = build_symbolic_image_python(build_map_function(fx_expr, fy_expr, consts), x0, x1, y0, y1, nx, ny, h, n_scan, active_mask)
                self._adj_cache = (last["iter"], adj_full, active_mask.copy())

            idx_map = {i: p for p, i in enumerate(active_indices)}
            adj_local: List[Set[int]] = [set() for _ in range(m)]
            for i in active_indices:
                ii = idx_map[i]
                for j in adj_full[i]:
                    if j in idx_map:
                        adj_local[ii].add(idx_map[j])

            _, mu, stats = balance_flow(adj_local)
            mu_sum = mu.sum(); mu_max = mu.max() if mu.size else 0.0

            self.status_var.set(
                f"Итерация {last['iter']}, вершин {m}, μ_sum={mu_sum:.6f}, μ_max={mu_max:.6f}\n"
                f"Балансировка: iters={stats['iters']}, max_imbalance={stats['max_imbalance']}, converged={stats['converged']}"
            )

            self.draw_measure(mu, active_indices, nx, ny, h, x0, x1, y0, y1, last)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self.status_var.set(f"Ошибка: {e}")

    # ------------------
    def draw_measure(
        self,
        mu: np.ndarray,
        active_indices: np.ndarray,
        nx: int,
        ny: int,
        h: float,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        iter_info: dict,
    ):
        # очищаем фигуру и создаём новый 3D-axes
        self.fig.clf()
        ax = self.fig.add_subplot(111, projection="3d")

        mu = np.asarray(mu, dtype=float)
        m = len(mu)
        if m == 0 or mu.sum() <= 0:
            self.canvas.draw()
            return

        # нормировка меры
        mu_sum = mu.sum()
        mu_max = mu.max()
        if mu_max <= 0:
            mu_max = 1.0

        # сколько точек рисовать всего (ограничиваем сверху,
        # чтобы не убить производительность)
        total_points = min(150_000, 500 * m)

        # распределяем количество точек по ячейкам пропорционально мере
        probs = mu / mu_sum
        counts = np.random.multinomial(total_points, probs)

        xs = []
        ys = []
        zs = []
        colors = []

        # масштаб по z — небольшой, чтобы картинка была «почти плоская»,
        # как на скриншоте
        xy_scale = max(x1 - x0, y1 - y0)
        z_scale = 0.15 * xy_scale

        for local_idx, npts in enumerate(counts):
            if npts == 0:
                continue

            glob = int(active_indices[local_idx])
            iy, ix = divmod(glob, nx)

            # границы ячейки
            cell_x0 = x0 + ix * h
            cell_y0 = y0 + iy * h

            # уровень меры в этой ячейке (для цвета и высоты)
            t = mu[local_idx] / mu_max  # в [0,1]

            # генерируем точки равномерно внутри ячейки
            rx = np.random.rand(npts)
            ry = np.random.rand(npts)

            x_pts = cell_x0 + rx * h
            y_pts = cell_y0 + ry * h

            # небольшая высота по z, зависящая от меры + лёгкий шум
            rz = np.random.rand(npts)  # чуть «размазываем» по z
            z_pts = t * z_scale * (0.5 + 0.5 * rz)

            xs.append(x_pts)
            ys.append(y_pts)
            zs.append(z_pts)

            # цвет: от красного (маленькая мера) к зелёному (большая мера)
            # t=0 -> красный, t=1 -> зелёный
            cell_color = (1.0 - t, t, 0.0, 0.8)
            colors.extend([cell_color] * npts)

        # склеиваем массивы и рисуем scatter
        xs = np.concatenate(xs) if xs else np.array([])
        ys = np.concatenate(ys) if ys else np.array([])
        zs = np.concatenate(zs) if zs else np.array([])

        if xs.size > 0:
            ax.scatter(xs, ys, zs, c=colors, marker=".", s=1, linewidths=0, alpha=0.9)

        # оформление как на «объёмной» картинке
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.set_zlabel("μ (условная высота)")
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)

        # делаем бокс пропорциональным, чтобы не было искажений
        ax.set_box_aspect((x1 - x0, y1 - y0, z_scale))

        # удобный ракурс
        ax.view_init(elev=25, azim=-60)

        ax.set_title("Инвариантная мера (облако точек)")

        self.canvas.draw()



    def save_plot(self):
        if not self.fig.axes:
            messagebox.showinfo("Информация", "Сначала вычислите меру")
            return
        file = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png"), ("All", "*.*")])
        if file:
            self.fig.savefig(file, dpi=150, bbox_inches="tight")
            messagebox.showinfo("Сохранено", f"График сохранён в {file}")


if __name__ == "__main__":
    root = tk.Tk()
    app = MeasureApp(root)
    # базовые значения
    app.x0_entry.insert(0, "-2.0"); app.x1_entry.insert(0, "2.0")
    app.y0_entry.insert(0, "-2.0"); app.y1_entry.insert(0, "2.0")
    app.h_entry.insert(0, "0.25"); app.nscan_entry.insert(0, "4"); app.iters_entry.insert(0, "4")
    root.mainloop()
