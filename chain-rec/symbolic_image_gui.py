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
    Строим функцию f(x,y) из строковых выражений.
    Используем compile+eval (чтобы не парсить строку каждый раз).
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


# ==========================
# Компоненты сильной связности (Косарайю, итеративно)
# ==========================

def strongly_connected_components(adj):
    """
    adj: список смежности (списки/множества соседей).
    Возвращает список компонент (список списков вершин).
    """
    n = len(adj)
    adj_list = [list(neighs) for neighs in adj]

    visited = [False] * n
    order = []

    # первая фаза: порядок выхода
    for v in range(n):
        if visited[v]:
            continue
        stack = [(v, 0)]
        visited[v] = True
        while stack:
            cur, idx = stack[-1]
            if idx < len(adj_list[cur]):
                w = adj_list[cur][idx]
                stack[-1] = (cur, idx + 1)
                if not visited[w]:
                    visited[w] = True
                    stack.append((w, 0))
            else:
                stack.pop()
                order.append(cur)

    # обратный граф
    rev_adj = [[] for _ in range(n)]
    for v in range(n):
        for w in adj_list[v]:
            rev_adj[w].append(v)

    # вторая фаза: обход обратного графа
    visited = [False] * n
    sccs = []

    for v in reversed(order):
        if visited[v]:
            continue
        comp = []
        stack = [v]
        visited[v] = True
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for w in rev_adj[cur]:
                if not visited[w]:
                    visited[w] = True
                    stack.append(w)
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


# ==========================
# Построение символического образа (Python-версия)
# ==========================

def build_symbolic_image_for_cover_python(f,
                                   x0, x1, y0, y1,
                                   nx, ny, h,
                                   n_scan,
                                   active_mask):
    """
    Чистый Python-вариант построения символического образа.

    f: функция (x,y)->(x',y')
    active_mask: bool-массив длиной nx*ny
    """
    n_cells = nx * ny
    adj = [set() for _ in range(n_cells)]
    num_edges = 0

    s = max(1, int(np.ceil(np.sqrt(max(1, n_scan)))))
    offsets = np.linspace(0.25, 0.75, s) * h

    def point_to_cell(px, py):
        if not (x0 <= px < x1 and y0 <= py < y1):
            return None
        ix = int((px - x0) / h)
        iy = int((py - y0) / h)
        if ix < 0 or ix >= nx or iy < 0 or iy >= ny:
            return None
        return iy * nx + ix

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


# ==========================
# Построение символического образа (через C++ ядро)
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
# Итерационный алгоритм локализации
# ==========================

def localization_process(template_name,
                         fx_expr, fy_expr, consts,
                         x0, x1, y0, y1,
                         h0,
                         n_scan,
                         n_iters):
    """
    Возвращает список итераций с информацией:
        iter, nx, ny, h, n_cells, n_edges, n_active, rects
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
            except Exception as e:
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
            "rects": rects
        }
        iters.append(iter_info)

        if it == n_iters - 1 or active.sum() == 0:
            break

        # измельчаем покрытие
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

    return iters


# ==========================
# GUI
# ==========================

class SymbolicImageApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Символический образ и локализация цепно-рекуррентного множества")

        self.templates = TEMPLATES
        self._build_ui()
        self.iters = None
        self.last_params = None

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

        # Кнопки
        self.run_button = ttk.Button(params_frame, text="Запустить локализацию", command=self.run_localization)
        self.run_button.grid(row=10, column=0, columnspan=4, pady=(10, 5), sticky="we")

        self.matrix_button = ttk.Button(params_frame, text="Показать матрицу переходов",
                                        command=self.show_transition_matrix)
        self.matrix_button.grid(row=11, column=0, columnspan=4, pady=(0, 5), sticky="we")

        # Выбор итерации
        ttk.Label(params_frame, text="Показать итерацию:").grid(row=12, column=0, sticky="w", pady=(10, 0))
        self.iter_var = tk.StringVar(value="последняя")
        self.iter_combo = ttk.Combobox(
            params_frame,
            textvariable=self.iter_var,
            state="readonly",
            values=["последняя"]
        )
        self.iter_combo.grid(row=12, column=1, columnspan=3, sticky="we", pady=(10, 0))
        self.iter_combo.bind("<<ComboboxSelected>>", self.update_plot_from_combo)

        # Статус
        self.status_var = tk.StringVar()
        self.status_label = ttk.Label(params_frame, textvariable=self.status_var, wraplength=260, justify="left")
        self.status_label.grid(row=13, column=0, columnspan=4, sticky="we", pady=(10, 0))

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

            if x1 <= x0 or y1 <= y0:
                raise ValueError("Должно быть x1 > x0 и y1 > y0.")
            if h0 <= 0:
                raise ValueError("h должно быть > 0.")
            if n_scan <= 0:
                raise ValueError("Число скан-точек должно быть > 0.")
            if n_iters <= 0:
                raise ValueError("Число итераций должно быть > 0.")

            self.status_var.set("Вычисление, подождите...")
            self.root.update_idletasks()

            t0 = time.perf_counter()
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
                "template_name": template_name,
                "fx_expr": fx_expr,
                "fy_expr": fy_expr,
                "consts": consts,
                "x0": x0, "x1": x1,
                "y0": y0, "y1": y1,
                "h0": h0,
                "n_scan": n_scan,
                "n_iters": len(iters),
                "elapsed": elapsed
            }

            iter_names = [f"итерация {info['iter']}" for info in iters]
            iter_names.append("последняя")
            self.iter_combo["values"] = iter_names
            self.iter_var.set("последняя")

            if iters:
                self.plot_iter(len(iters) - 1, x0, x1, y0, y1)
                last = iters[-1]
                msg = (f"Готово.\n"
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

    def update_plot_from_combo(self, event=None):
        if not self.iters:
            return

        try:
            choice = self.iter_var.get()
            x0 = float(self.x0_entry.get())
            x1 = float(self.x1_entry.get())
            y0 = float(self.y0_entry.get())
            y1 = float(self.y1_entry.get())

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

            self.plot_iter(idx, x0, x1, y0, y1)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    # --------------------------
    # Матрица переходов / списки смежности
    # --------------------------

    def show_transition_matrix(self):
        if not self.iters or not self.last_params:
            messagebox.showinfo("Информация", "Сначала запустите локализацию.")
            return

        try:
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
            if choice == "последняя":
                iter_info = self.iters[-1]
            else:
                k = int(choice.split()[-1])
                iter_info = self.iters[-1]
                for info in self.iters:
                    if info["iter"] == k:
                        iter_info = info
                        break

            nx = iter_info["nx"]
            ny = iter_info["ny"]
            h = iter_info["h"]
            rects = iter_info["rects"]
            k_iter = iter_info["iter"]

            n_cells = nx * ny
            active_mask = np.zeros(n_cells, dtype=bool)
            for (xl, xr, yb, yt) in rects:
                ix = int(round((xl - x0) / h))
                iy = int(round((yb - y0) / h))
                if 0 <= ix < nx and 0 <= iy < ny:
                    idx = iy * nx + ix
                    active_mask[idx] = True

            # пересчитываем символический образ для выбранной итерации
            use_core = template_name in ("Жюлиа", "Икеда", "Хенона")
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
                f = build_map_function(fx_expr, fy_expr, consts)
                adj, num_edges = build_symbolic_image_for_cover_python(
                    f,
                    x0, x1, y0, y1,
                    nx, ny, h,
                    n_scan,
                    active_mask
                )

            active_indices = [i for i in range(n_cells) if active_mask[i]]
            m = len(active_indices)
            idx_map = {i: p for p, i in enumerate(active_indices)}

            P = np.zeros((m, m), dtype=int)
            for i in active_indices:
                if i not in idx_map:
                    continue
                ii = idx_map[i]
                for j in adj[i]:
                    if j in idx_map:
                        jj = idx_map[j]
                        P[ii, jj] = 1

            adjacency_lists = []
            for i in active_indices:
                outs = [j for j in adj[i] if j in idx_map]
                line = f"S({i+1}): " + " ".join(str(j+1) for j in sorted(outs))
                adjacency_lists.append(line)

            win = tk.Toplevel(self.root)
            win.title("Матрица переходов и списки смежности")

            info_label = ttk.Label(
                win,
                text=(
                    f"Итерация k = {k_iter}\n"
                    f"Размер сетки: {nx} x {ny}, всего ячеек: {n_cells}\n"
                    f"Возвратных ячеек (вершин графа): {m}\n"
                    f"Рёбер (по этим вершинам): {num_edges}\n"
                    f"Время локализации: {elapsed:.3f} с"
                ),
                justify="left"
            )
            info_label.pack(anchor="w", padx=5, pady=5)

            frame_text = ttk.Frame(win)
            frame_text.pack(fill=tk.BOTH, expand=True)

            text = tk.Text(frame_text, wrap="none", width=120, height=40, font=("Consolas", 9))
            text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            scroll_y = ttk.Scrollbar(frame_text, orient="vertical", command=text.yview)
            scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
            text.configure(yscrollcommand=scroll_y.set)

            text.insert(tk.END, "=== Матрица переходов P по возвратным ячейкам P_k ===\n")
            text.insert(tk.END, f"Число вершин m = {m}\n")
            text.insert(tk.END, "Вершины (строки/столбцы) соответствуют глобальным ячейкам:\n")
            text.insert(
                tk.END,
                " ".join(str(i + 1) for i in active_indices) + "\n\n"
            )

            if m == 0:
                text.insert(tk.END, "(Пустое множество P_k)\n\n")
            elif m > 80:
                text.insert(
                    tk.END,
                    "(Матрица слишком большая для вывода (m > 80), см. списки смежности ниже)\n\n"
                )
            else:
                for row in range(m):
                    row_vals = " ".join(str(P[row, col]) for col in range(m))
                    text.insert(tk.END, row_vals + "\n")
                text.insert(tk.END, "\n")

            text.insert(tk.END, "=== Списки смежности S(u) по активным вершинам (глобальная нумерация ячеек) ===\n")
            for line in adjacency_lists:
                text.insert(tk.END, line + "\n")

            text.configure(state="disabled")

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


if __name__ == "__main__":
    root = tk.Tk()
    app = SymbolicImageApp(root)
    root.mainloop()
