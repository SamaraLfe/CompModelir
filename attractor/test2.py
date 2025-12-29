import math
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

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


# ======================
# Вспомогательные функции
# ======================

def parse_params(param_str: str):
    params = {}
    s = param_str.replace(",", ";")
    for part in s.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, val = part.split("=", 1)
        name = name.strip()
        val = val.strip().replace(",", ".")
        try:
            params[name] = float(val)
        except ValueError:
            pass
    return params


def make_1d_func(expr: str, params):
    code = compile(expr, "<fx>", "eval")
    def f(x):
        local = {"x": x, "math": math}
        local.update(params)
        return eval(code, {"__builtins__": {}}, local)
    return f


def make_2d_func(expr_fx: str, expr_fy: str, params):
    code_fx = compile(expr_fx, "<fx>", "eval")
    code_fy = compile(expr_fy, "<fy>", "eval")
    def F(x, y):
        local = {"x": x, "y": y, "math": math}
        local.update(params)
        fx = eval(code_fx, {"__builtins__": {}}, local)
        fy = eval(code_fy, {"__builtins__": {}}, local)
        return fx, fy
    return F


# ======================
# Локализация 1D и 2D (ускоренная)
# ======================

def localize_1d(expr, param_str, x0, x1, h, scan, n_iter):
    params = parse_params(param_str)
    f = make_1d_func(expr, params)

    nx = int(math.ceil((x1 - x0) / h))
    edges = [set() for _ in range(nx)]

    # предвычислим смещения внутри ячейки
    offs = [(s + 0.5) / scan * h for s in range(scan)]

    for i in range(nx):
        left = x0 + i * h
        ei = edges[i]
        for off in offs:
            x = left + off
            cur = i
            xv = x
            for _ in range(n_iter):
                xv = f(xv)
                if xv < x0 or xv > x1:
                    break
                j = int((xv - x0) / h)
                if 0 <= j < nx:
                    edges[cur].add(j)
                    cur = j
                else:
                    break

    return edges, nx


def localize_2d(expr_fx, expr_fy, param_str, x0, x1, y0, y1, h, scan, n_iter):
    params = parse_params(param_str)
    F = make_2d_func(expr_fx, expr_fy, params)

    nx = int(math.ceil((x1 - x0) / h))
    ny = int(math.ceil((y1 - y0) / h))
    N = nx * ny

    edges = [set() for _ in range(N)]

    # предвычислим смещения (scan×scan)
    offs = [(s + 0.5) / scan * h for s in range(scan)]
    # чуть быстрее, чем двойные циклы по sx,sy каждый раз:
    sample_offsets = [(ox, oy) for ox in offs for oy in offs]

    # локальные ссылки для скорости
    _x0, _x1, _y0, _y1 = x0, x1, y0, y1
    _h = h
    _nx = nx

    def idx_of(xx, yy):
        jx = int((xx - _x0) / _h)
        jy = int((yy - _y0) / _h)
        return jy * _nx + jx

    # быстрый путь для малых n_iter
    for iy in range(ny):
        bottom = y0 + iy * h
        row_base = iy * nx
        for ix in range(nx):
            left = x0 + ix * h
            cell_idx = row_base + ix
            ecell = edges[cell_idx]

            for ox, oy in sample_offsets:
                xv = left + ox
                yv = bottom + oy

                cur = cell_idx

                if n_iter == 1:
                    xv, yv = F(xv, yv)
                    if _x0 <= xv <= _x1 and _y0 <= yv <= _y1:
                        j = idx_of(xv, yv)
                        if 0 <= j < N:
                            ecell.add(j)
                    continue

                if n_iter == 2:
                    xv, yv = F(xv, yv)
                    if not (_x0 <= xv <= _x1 and _y0 <= yv <= _y1):
                        continue
                    j = idx_of(xv, yv)
                    if 0 <= j < N:
                        ecell.add(j)
                        cur = j
                    else:
                        continue

                    xv, yv = F(xv, yv)
                    if not (_x0 <= xv <= _x1 and _y0 <= yv <= _y1):
                        continue
                    j = idx_of(xv, yv)
                    if 0 <= j < N:
                        edges[cur].add(j)
                    continue

                # общий случай
                for _ in range(n_iter):
                    xv, yv = F(xv, yv)
                    if not (_x0 <= xv <= _x1 and _y0 <= yv <= _y1):
                        break
                    j = idx_of(xv, yv)
                    if 0 <= j < N:
                        edges[cur].add(j)
                        cur = j
                    else:
                        break

    return edges, nx, ny


# ======================
# Анализ графа (SCC + каноника) без NxN матриц
# ======================

def analyze_graph(edges):
    """
    Возвращает:
      - components, comp_id, comp_is_recurrent (Косарайю-Шарир модиф.)
      - order_all и new_index (каноническая нумерация вершин)
      - список возвратных вершин (orig, canon)
      - матрицы между возвратными (orig, canon) как 0/1 списки
    """
    N = len(edges)

    rev_edges = [set() for _ in range(N)]
    incoming = [set() for _ in range(N)]
    for u in range(N):
        for v in edges[u]:
            rev_edges[v].add(u)
            incoming[v].add(u)

    sys.setrecursionlimit(max(1000, N + 10))
    visited = [False] * N
    tout = [0] * N
    t = 0

    def dfs1(u: int):
        nonlocal t
        visited[u] = True
        for v in edges[u]:
            if not visited[v]:
                dfs1(v)
        t += 1
        tout[u] = t

    for v in range(N):
        if not visited[v]:
            dfs1(v)

    order = sorted(range(N), key=lambda v: tout[v], reverse=True)

    alive = [True] * N
    comp_id = [-1] * N
    components = []
    comp_is_recurrent = []
    comp_index = 0

    for v in order:
        if not alive[v]:
            continue

        # критерий “есть вход” как в твоём описании (чтобы отличать проходные)
        has_in = any(alive[w] for w in incoming[v])

        if not has_in:
            H = [v]
        else:
            stack = [v]
            seen = {v}
            H = []
            while stack:
                u = stack.pop()
                H.append(u)
                for w in rev_edges[u]:
                    if alive[w] and w not in seen:
                        seen.add(w)
                        stack.append(w)

        for u in H:
            alive[u] = False
            comp_id[u] = comp_index

        rec = (len(H) > 1) or any(u in edges[u] for u in H)
        components.append(H)
        comp_is_recurrent.append(rec)
        comp_index += 1

    # каноническая нумерация: компоненты идут в порядке удаления (как у тебя),
    # внутри компоненты порядок произвольный — оставим сортировку.
    order_all = []
    for H in components:
        order_all.extend(sorted(H))
    new_index = {v: i for i, v in enumerate(order_all)}

    # возвратные вершины: все вершины из рекуррентных компонент
    rec_nodes_orig = sorted(v for v in range(N) if comp_is_recurrent[comp_id[v]])
    rec_nodes_canon = sorted(rec_nodes_orig, key=lambda v: new_index[v])

    # матрица переходов между возвратными (orig) в виде списков 0/1
    m = len(rec_nodes_orig)
    pos_orig = {v: i for i, v in enumerate(rec_nodes_orig)}
    mat_rec_orig = [[0] * m for _ in range(m)]
    for v in rec_nodes_orig:
        i = pos_orig[v]
        for w in edges[v]:
            j = pos_orig.get(w, None)
            if j is not None:
                mat_rec_orig[i][j] = 1

    # canon-порядок (перестановка)
    perm = [pos_orig[v] for v in rec_nodes_canon]  # new_i -> old_i
    mat_rec_canon = [[0] * m for _ in range(m)]
    for i_new in range(m):
        i_old = perm[i_new]
        row_old = mat_rec_orig[i_old]
        row_new = mat_rec_canon[i_new]
        for j_new in range(m):
            row_new[j_new] = row_old[perm[j_new]]

    return {
        "N": N,
        "components": components,
        "comp_is_recurrent": comp_is_recurrent,
        "comp_id": comp_id,
        "order_all": order_all,
        "new_index": new_index,
        "rec_nodes_orig": rec_nodes_orig,
        "rec_nodes_canon": rec_nodes_canon,
        "mat_rec_orig": mat_rec_orig,
        "mat_rec_canon": mat_rec_canon,
    }


# ======================
# GUI
# ======================

class LocalizationApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Локализация цепно-рекуррентного множества")

        self.dimension = 1
        self.res = None
        self.edges = None

        self.x0 = self.x1 = self.y0 = self.y1 = None
        self.h = None
        self.nx = self.ny = None

        self.last_runtime_sec = 0.0

        self.templates = TEMPLATES

        self.build_ui()

    def build_ui(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill="both", expand=True)

        left = ttk.Frame(main_frame)
        left.pack(side="left", fill="y", padx=5, pady=5)

        right = ttk.Frame(main_frame)
        right.pack(side="right", fill="both", expand=True, padx=5, pady=5)

        dim_frame = ttk.LabelFrame(left, text="Размерность системы")
        dim_frame.pack(fill="x", pady=5)
        self.dim_var = tk.StringVar(value="1D")
        ttk.Radiobutton(dim_frame, text="Одномерная",
                        variable=self.dim_var, value="1D",
                        command=self.update_dim).pack(anchor="w")
        ttk.Radiobutton(dim_frame, text="Двумерная",
                        variable=self.dim_var, value="2D",
                        command=self.update_dim).pack(anchor="w")

        sys_frame = ttk.LabelFrame(left, text="Динамическая система")
        sys_frame.pack(fill="x", pady=5)

        tpl_row = ttk.Frame(sys_frame)
        tpl_row.pack(fill="x", pady=(0, 4))
        ttk.Label(tpl_row, text="Шаблон:").pack(side="left")
        self.template_var = tk.StringVar(value="")
        self.template_combo = ttk.Combobox(
            tpl_row,
            textvariable=self.template_var,
            state="readonly",
            values=[t["name"] for t in self.templates],
            width=32,
        )
        self.template_combo.pack(side="left", fill="x", expand=True, padx=2)
        self.template_combo.bind("<<ComboboxSelected>>", self.on_template_selected)

        ttk.Label(sys_frame, text="f(x) =").pack(anchor="w")
        self.entry_fx1d = ttk.Entry(sys_frame, width=40)
        self.entry_fx1d.pack(fill="x")
        self.entry_fx1d.insert(0, "x*(a - b*x*x)")

        ttk.Label(sys_frame, text="fx(x,y) =").pack(anchor="w")
        self.entry_fx2d = ttk.Entry(sys_frame, width=40)
        self.entry_fx2d.pack(fill="x")
        self.entry_fx2d.insert(0, "x")

        ttk.Label(sys_frame, text="fy(x,y) =").pack(anchor="w")
        self.entry_fy2d = ttk.Entry(sys_frame, width=40)
        self.entry_fy2d.pack(fill="x")
        self.entry_fy2d.insert(0, "y")

        param_frame = ttk.LabelFrame(left, text="Параметры системы")
        param_frame.pack(fill="x", pady=5)
        ttk.Label(param_frame, text="Параметры (например a=1.25; b=0.25)").pack(anchor="w")
        self.entry_params = ttk.Entry(param_frame, width=40)
        self.entry_params.pack(fill="x")
        self.entry_params.insert(0, "a=1.25; b=0.25")

        domain_frame = ttk.LabelFrame(left, text="Область исследования")
        domain_frame.pack(fill="x", pady=5)

        row1 = ttk.Frame(domain_frame)
        row1.pack(fill="x", pady=2)
        ttk.Label(row1, text="x0:").pack(side="left")
        self.entry_x0 = ttk.Entry(row1, width=8)
        self.entry_x0.pack(side="left", padx=2)
        self.entry_x0.insert(0, "-1.2")
        ttk.Label(row1, text="x1:").pack(side="left")
        self.entry_x1 = ttk.Entry(row1, width=8)
        self.entry_x1.pack(side="left", padx=2)
        self.entry_x1.insert(0, "1.2")

        row2 = ttk.Frame(domain_frame)
        row2.pack(fill="x", pady=2)
        ttk.Label(row2, text="y0:").pack(side="left")
        self.entry_y0 = ttk.Entry(row2, width=8)
        self.entry_y0.pack(side="left", padx=2)
        self.entry_y0.insert(0, "-1.2")
        ttk.Label(row2, text="y1:").pack(side="left")
        self.entry_y1 = ttk.Entry(row2, width=8)
        self.entry_y1.pack(side="left", padx=2)
        self.entry_y1.insert(0, "1.2")

        loc_frame = ttk.LabelFrame(left, text="Параметры локализации")
        loc_frame.pack(fill="x", pady=5)

        row_h = ttk.Frame(loc_frame)
        row_h.pack(fill="x", pady=2)
        ttk.Label(row_h, text="Размер ячейки h:").pack(side="left")
        self.entry_h = ttk.Entry(row_h, width=8)
        self.entry_h.pack(side="left", padx=2)
        self.entry_h.insert(0, "0.1")

        row_scan = ttk.Frame(loc_frame)
        row_scan.pack(fill="x", pady=2)
        ttk.Label(row_scan, text="Скан точек:").pack(side="left")
        self.entry_scan = ttk.Entry(row_scan, width=8)
        self.entry_scan.pack(side="left", padx=2)
        self.entry_scan.insert(0, "12")

        row_iter = ttk.Frame(loc_frame)
        row_iter.pack(fill="x", pady=2)
        ttk.Label(row_iter, text="Число итераций:").pack(side="left")
        self.entry_iter = ttk.Entry(row_iter, width=8)
        self.entry_iter.pack(side="left", padx=2)
        self.entry_iter.insert(0, "2")

        # Галочка бассейна
        self.show_basin_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(loc_frame, text="Показывать область притяжения",
                        variable=self.show_basin_var).pack(anchor="w", pady=4)

        # Инфо-строка
        info_frame = ttk.LabelFrame(left, text="Статистика")
        info_frame.pack(fill="x", pady=5)
        self.lbl_cells = ttk.Label(info_frame, text="Ячеек: -")
        self.lbl_cells.pack(anchor="w")
        self.lbl_rec = ttk.Label(info_frame, text="Возвратных: -")
        self.lbl_rec.pack(anchor="w")
        self.lbl_time = ttk.Label(info_frame, text="Время: -")
        self.lbl_time.pack(anchor="w")

        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill="x", pady=10)

        ttk.Button(btn_frame, text="Запустить локализацию",
                   command=self.run_localization).pack(fill="x", pady=2)
        ttk.Button(btn_frame, text="Показать матрицу переходов",
                   command=self.show_transition_matrix).pack(fill="x", pady=2)
        ttk.Button(btn_frame, text="Нарисовать аттракторы",
                   command=self.draw_attractors).pack(fill="x", pady=2)

        self.fig = Figure(figsize=(5, 3), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("Локализованное множество (пока пусто)")
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.draw()

        self.update_dim()

    def apply_template(self, tpl):
        self.entry_fx2d.delete(0, tk.END)
        self.entry_fx2d.insert(0, tpl["fx"])

        self.entry_fy2d.delete(0, tk.END)
        self.entry_fy2d.insert(0, tpl["fy"])

        self.entry_params.delete(0, tk.END)
        self.entry_params.insert(0, tpl["params"])

        # если в выражениях нет y, можно подсказать и 1D-формулу
        if "y" not in tpl["fx"] and "y" not in tpl["fy"]:
            self.entry_fx1d.delete(0, tk.END)
            self.entry_fx1d.insert(0, tpl["fx"])

    def on_template_selected(self, event=None):
        name = self.template_var.get()
        for tpl in self.templates:
            if tpl["name"] == name:
                self.apply_template(tpl)
                break

    def update_dim(self):
        dim = self.dim_var.get()
        if dim == "1D":
            self.dimension = 1
            self.entry_y0.configure(state="disabled")
            self.entry_y1.configure(state="disabled")
            self.entry_fx2d.configure(state="disabled")
            self.entry_fy2d.configure(state="disabled")
        else:
            self.dimension = 2
            self.entry_y0.configure(state="normal")
            self.entry_y1.configure(state="normal")
            self.entry_fx2d.configure(state="normal")
            self.entry_fy2d.configure(state="normal")

    def run_localization(self):
        try:
            x0 = float(self.entry_x0.get().replace(",", "."))
            x1 = float(self.entry_x1.get().replace(",", "."))
            y0 = float(self.entry_y0.get().replace(",", ".")) if self.dimension == 2 else None
            y1 = float(self.entry_y1.get().replace(",", ".")) if self.dimension == 2 else None
            h = float(self.entry_h.get().replace(",", "."))
            scan = int(self.entry_scan.get())
            n_iter = int(self.entry_iter.get())
            param_str = self.entry_params.get()

            t0 = time.perf_counter()

            if self.dimension == 1:
                expr = self.entry_fx1d.get()
                edges, nx = localize_1d(expr, param_str, x0, x1, h, scan, n_iter)
                self.nx, self.ny = nx, 1
                self.x0, self.x1, self.y0, self.y1, self.h = x0, x1, 0.0, 1.0, h
            else:
                expr_fx = self.entry_fx2d.get()
                expr_fy = self.entry_fy2d.get()
                edges, nx, ny = localize_2d(expr_fx, expr_fy, param_str, x0, x1, y0, y1, h, scan, n_iter)
                self.nx, self.ny = nx, ny
                self.x0, self.x1, self.y0, self.y1, self.h = x0, x1, y0, y1, h

            res = analyze_graph(edges)

            t1 = time.perf_counter()
            self.last_runtime_sec = t1 - t0

            self.edges = edges
            self.res = res

            # статистика
            self.lbl_cells.config(text=f"Ячеек: {res['N']}")
            self.lbl_rec.config(text=f"Возвратных: {len(res['rec_nodes_orig'])}")
            self.lbl_time.config(text=f"Время: {self.last_runtime_sec:.4f} сек")

            self.draw_localized_set()

        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось выполнить локализацию:\n{e}")

    def draw_localized_set(self):
        if not self.res:
            return
        rec = self.res["rec_nodes_orig"]
        self.ax.clear()

        if self.dimension == 1:
            x0 = float(self.entry_x0.get().replace(",", "."))
            x1 = float(self.entry_x1.get().replace(",", "."))
            h = float(self.entry_h.get().replace(",", "."))

            intervals = []
            rec_sorted = sorted(rec)
            if rec_sorted:
                start = rec_sorted[0]
                prev = start
                for idx in rec_sorted[1:]:
                    if idx == prev + 1:
                        prev = idx
                    else:
                        left = x0 + start * h
                        right = x0 + (prev + 1) * h
                        intervals.append((left, right - left))
                        start = prev = idx
                left = x0 + start * h
                right = x0 + (prev + 1) * h
                intervals.append((left, right - left))

            if intervals:
                self.ax.broken_barh(intervals, (-0.05, 0.1))
            self.ax.set_ylim(-0.1, 0.1)
            self.ax.set_yticks([])
            self.ax.set_xlim(x0, x1)
            self.ax.set_title("Локализованное множество")
        else:
            x0 = self.x0
            y0 = self.y0
            h = self.h
            nx = self.nx

            for idx in rec:
                ix = idx % nx
                iy = idx // nx
                rect = Rectangle((x0 + ix * h, y0 + iy * h),
                                 h, h, facecolor="lightblue", edgecolor="none")
                self.ax.add_patch(rect)

            self.ax.set_xlim(self.x0, self.x1)
            self.ax.set_ylim(self.y0, self.y1)
            self.ax.set_aspect("equal", "box")
            self.ax.set_title("Локализованное множество")

        self.canvas.draw()

    # ======================
    # Показ матрицы (только 50×50)
    # ======================

    def show_transition_matrix(self):
        if not self.res or self.edges is None:
            messagebox.showinfo("Матрица переходов", "Сначала выполните локализацию.")
            return

        res = self.res
        edges = self.edges
        N = res["N"]
        order_all = res["order_all"]
        new_index = res["new_index"]

        # для печати 50×50
        LIM = 50
        rows = min(LIM, N)
        cols = min(LIM, N)

        def row_bits_orig(i):
            # строка i исходной матрицы: единицы там, куда есть ребро
            bits = ["0"] * cols
            for j in edges[i]:
                if j < cols:
                    bits[j] = "1"
            return "".join(bits)

        # обратная перестановка: new -> old
        inv = [0] * N
        for old_v in range(N):
            inv[new_index[old_v]] = old_v

        def row_bits_canon(i_new):
            # строка i_new канон матрицы = строка old_u в исходном,
            # но столбцы также в новом порядке: new_j -> old_v
            old_u = inv[i_new]
            bits = ["0"] * cols
            # перебираем исходные соседи old_u и отмечаем их new-индексы
            for old_v in edges[old_u]:
                j_new = new_index[old_v]
                if j_new < cols:
                    bits[j_new] = "1"
            return "".join(bits)

        # рекуррентная часть как раньше
        rec_orig = res["rec_nodes_orig"]
        rec_canon = res["rec_nodes_canon"]
        mat_rec_orig = res["mat_rec_orig"]
        mat_rec_canon = res["mat_rec_canon"]

        win = tk.Toplevel(self.root)
        win.title("Матрица переходов (печать только 50×50)")

        text = tk.Text(win, font=("Courier New", 9))
        text.pack(fill="both", expand=True)

        text.insert("end", f"Статистика:\n")
        text.insert("end", f"  Ячеек всего: {N}\n")
        text.insert("end", f"  Возвратных: {len(rec_orig)}\n")
        text.insert("end", f"  Время локализации: {self.last_runtime_sec:.4f} сек\n\n")

        text.insert("end", f"Полная матрица переходов (исходная нумерация, показываем {rows}×{cols}):\n")
        for i in range(rows):
            text.insert("end", f"{i:2d}: {row_bits_orig(i)}\n")

        text.insert("end", f"\nПолная матрица переходов (каноническая нумерация, показываем {rows}×{cols}):\n")
        for i in range(rows):
            text.insert("end", f"{i:2d}: {row_bits_canon(i)}\n")

        text.insert("end", "\nВозвратные ячейки (исходная нумерация):\n")
        if self.dimension == 1:
            x0 = float(self.entry_x0.get().replace(",", "."))
            h = float(self.entry_h.get().replace(",", "."))
            for k, idx in enumerate(rec_orig):
                left = x0 + idx * h
                right = left + h
                text.insert("end", f"{k:2d} (cell {idx:2d}): [{left:.3f}, {right:.3f}]\n")
        else:
            x0, y0, h, nx = self.x0, self.y0, self.h, self.nx
            for k, idx in enumerate(rec_orig):
                ix = idx % nx
                iy = idx // nx
                left = x0 + ix * h
                right = left + h
                bottom = y0 + iy * h
                top = bottom + h
                text.insert("end", f"{k:2d} (cell {idx:3d}): x∈[{left:.3f},{right:.3f}], y∈[{bottom:.3f},{top:.3f}]\n")

        text.insert("end", "\nВозвратные ячейки в каноническом порядке (новый индекс -> старая ячейка):\n")
        for new_idx, cell in enumerate(rec_canon):
            text.insert("end", f"{new_idx:2d} -> {cell}\n")

        text.insert("end", "\nМатрица переходов между возвратными (исходная нумерация):\n")
        for i, row in enumerate(mat_rec_orig):
            text.insert("end", f"{i:2d}: {''.join(str(v) for v in row)}\n")

        text.insert("end", "\nМатрица переходов между возвратными (канонический порядок):\n")
        for i, row in enumerate(mat_rec_canon):
            text.insert("end", f"{i:2d}: {''.join(str(v) for v in row)}\n")

        text.config(state="disabled")

    # ======================
    # Аттракторы + бассейн (по галочке)
    # ======================

    def _component_center_1d(self, comp_vertices):
        x0 = float(self.entry_x0.get().replace(",", "."))
        h = float(self.entry_h.get().replace(",", "."))
        if not comp_vertices:
            return 0.0
        avg = sum(comp_vertices) / len(comp_vertices)
        return x0 + (avg + 0.5) * h

    def _intervals_1d_from_cells(self, cells):
        x0 = float(self.entry_x0.get().replace(",", "."))
        h = float(self.entry_h.get().replace(",", "."))
        cells = sorted(cells)
        intervals = []
        if not cells:
            return intervals
        start = cells[0]
        prev = start
        for idx in cells[1:]:
            if idx == prev + 1:
                prev = idx
            else:
                left = x0 + start * h
                right = x0 + (prev + 1) * h
                intervals.append((left, right - left))
                start = prev = idx
        left = x0 + start * h
        right = x0 + (prev + 1) * h
        intervals.append((left, right - left))
        return intervals

    def _draw_cells_1d(self, ax, cells, color):
        x0 = float(self.entry_x0.get().replace(",", "."))
        x1 = float(self.entry_x1.get().replace(",", "."))
        intervals = self._intervals_1d_from_cells(cells)
        if intervals:
            ax.broken_barh(intervals, (-0.05, 0.1), facecolors=color)
        ax.set_ylim(-0.1, 0.1)
        ax.set_yticks([])
        ax.set_xlim(x0, x1)

    def _draw_cells_2d(self, ax, cells, color):
        x0, y0, h, nx = self.x0, self.y0, self.h, self.nx
        for idx in cells:
            ix = idx % nx
            iy = idx // nx
            rect = Rectangle((x0 + ix * h, y0 + iy * h),
                             h, h, facecolor=color, edgecolor="none")
            ax.add_patch(rect)
        ax.set_xlim(self.x0, self.x1)
        ax.set_ylim(self.y0, self.y1)
        ax.set_aspect("equal", "box")

    def draw_attractors(self):
        if not self.res or self.edges is None:
            messagebox.showinfo("Аттракторы", "Сначала выполните локализацию.")
            return

        edges = self.edges
        res = self.res

        components = res["components"]
        comp_id = res["comp_id"]
        comp_is_recurrent = res["comp_is_recurrent"]

        S = len(components)
        if S == 0:
            return

        # граф конденсации
        dag = [set() for _ in range(S)]
        N = res["N"]
        for u in range(N):
            cu = comp_id[u]
            for v in edges[u]:
                cv = comp_id[v]
                if cu != cv:
                    dag[cu].add(cv)

        # sink-рекуррентные компоненты (аттракторы)
        sink_comps = [i for i in range(S) if comp_is_recurrent[i] and len(dag[i]) == 0]
        if not sink_comps:
            messagebox.showinfo("Аттракторы", "Не найдено sink-рекуррентных компонент.")
            return

        if self.dimension == 1:
            sink_comps_sorted = sorted(sink_comps, key=lambda c: self._component_center_1d(components[c]))
        else:
            sink_comps_sorted = sink_comps[:]

        last_sink = sink_comps_sorted[-1]

        # reverse dag
        rdag = [set() for _ in range(S)]
        for u in range(S):
            for v in dag[u]:
                rdag[v].add(u)

        from collections import deque

        # BFS расстояния до sink
        INF = 10**9
        dist_to_sink = {s: [INF] * S for s in sink_comps_sorted}
        for s in sink_comps_sorted:
            dq = deque([s])
            dist_to_sink[s][s] = 0
            while dq:
                x = dq.popleft()
                dx = dist_to_sink[s][x]
                for p in rdag[x]:
                    if dist_to_sink[s][p] == INF:
                        dist_to_sink[s][p] = dx + 1
                        dq.append(p)

        # топологический порядок dag (для масок достижимости)
        indeg = [0] * S
        for u in range(S):
            for v in dag[u]:
                indeg[v] += 1
        q = deque([u for u in range(S) if indeg[u] == 0])
        topo = []
        while q:
            u = q.popleft()
            topo.append(u)
            for v in dag[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
        if len(topo) != S:
            topo = list(range(S))

        sink_index = {s: k for k, s in enumerate(sink_comps_sorted)}
        mask = [0] * S
        for u in reversed(topo):
            m = 0
            if u in sink_index:
                m |= (1 << sink_index[u])
            for v in dag[u]:
                m |= mask[v]
            mask[u] = m

        # dist_nearest (до ближайшего sink)
        dist_nearest = [INF] * S
        maxD = 0
        for u in range(S):
            if mask[u] == 0:
                continue
            best = INF
            for s in sink_comps_sorted:
                d = dist_to_sink[s][u]
                if d < best:
                    best = d
            dist_nearest[u] = best
            if best < INF:
                maxD = max(maxD, best)

        # frames = [(title, basin_comp_set, core_comp_set)]
        frames = []

        # кадр 1: всё, что ведёт хоть куда-то (полная линия)
        basin0 = set(u for u in range(S) if mask[u] != 0)
        core0 = set(sink_comps_sorted)  # ядро всегда sink-компоненты
        frames.append(("", basin0, core0))

        switch_d = 1 if maxD >= 1 else 0

        # общий shrink (два крыла вместе)
        for d in range(maxD, switch_d - 1, -1):
            basin = set(u for u in range(S) if mask[u] != 0 and dist_nearest[u] <= d)
            if basin != frames[-1][1]:
                frames.append((f"", basin, core0))

        # теперь shrink только к last_sink (чтобы в конце оставался один)
        last_bit = 1 << sink_index[last_sink]
        dist_last = dist_to_sink[last_sink]
        core_last = {last_sink}

        for d in range(switch_d, -1, -1):
            basin = set()
            for u in range(S):
                if (mask[u] & last_bit) == 0:
                    continue
                if dist_last[u] <= d:
                    basin.add(u)
            if basin and basin != frames[-1][1]:
                frames.append((f"", basin, core_last))

        # рисуем
        show_basin = bool(self.show_basin_var.get())

        win = tk.Toplevel(self.root)
        win.title("Аттракторы")

        n_attr = len(frames)
        fig = Figure(figsize=(max(6, 2.6 * n_attr), 3), dpi=100)

        for k, (title, basin_comps, core_comps) in enumerate(frames, start=1):
            basin_cells = set()
            for c in basin_comps:
                basin_cells.update(components[c])

            core_cells = set()
            for c in core_comps:
                core_cells.update(components[c])

            ax = fig.add_subplot(1, n_attr, k)

            # цвета: бассейн светлый, ядро тёмнее
            if self.dimension == 1:
                if show_basin:
                    self._draw_cells_1d(ax, basin_cells, color="#9ecae1")   # светлый
                self._draw_cells_1d(ax, core_cells, color="#08519c")       # тёмный
            else:
                if show_basin:
                    self._draw_cells_2d(ax, basin_cells, color="#9ecae1")
                self._draw_cells_2d(ax, core_cells, color="#08519c")

            ax.set_title(title)

        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.draw()


# ======================
# Запуск
# ======================

if __name__ == "__main__":
    root = tk.Tk()
    app = LocalizationApp(root)
    root.mainloop()
