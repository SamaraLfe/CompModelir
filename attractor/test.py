import math
import sys
import tkinter as tk
from tkinter import ttk, messagebox

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle


# ======================
# Вспомогательные функции
# ======================

def parse_params(param_str: str):
    """
    Разбор строки вида: a=1.25; b=0.25
    """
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
    """
    expr: строка вида 'x*(a - b*x*x)'
    params: словарь параметров
    Возвращает функцию f(x).
    """
    def f(x):
        local = {"x": x, "math": math}
        local.update(params)
        return eval(expr, {"__builtins__": {}}, local)

    return f


def make_2d_func(expr_fx: str, expr_fy: str, params):
    """
    expr_fx, expr_fy: строки для fx(x,y), fy(x,y)
    Возвращает функцию F(x,y) -> (fx, fy)
    """
    def F(x, y):
        local = {"x": x, "y": y, "math": math}
        local.update(params)
        fx = eval(expr_fx, {"__builtins__": {}}, local)
        fy = eval(expr_fy, {"__builtins__": {}}, local)
        return fx, fy

    return F


# ======================
# Локализация 1D и 2D
# ======================

def localize_1d(expr, param_str, x0, x1, h, scan, n_iter):
    """
    Локализация одномерной системы на отрезке [x0,x1].
    """
    params = parse_params(param_str)
    f = make_1d_func(expr, params)

    nx = math.ceil((x1 - x0) / h)
    edges = [set() for _ in range(nx)]

    for i in range(nx):
        left = x0 + i * h
        for s in range(scan):
            x = left + (s + 0.5) / scan * h
            cell_idx = i
            x_val = x
            for _ in range(n_iter):
                x_val = f(x_val)
                if x_val < x0 or x_val > x1:
                    break
                j = int((x_val - x0) / h)
                if 0 <= j < nx:
                    next_idx = j
                    edges[cell_idx].add(next_idx)
                    cell_idx = next_idx
                else:
                    break

    return edges, nx


def localize_2d(expr_fx, expr_fy, param_str, x0, x1, y0, y1, h, scan, n_iter):
    """
    Локализация двумерной системы на прямоугольнике [x0,x1]x[y0,y1].
    """
    params = parse_params(param_str)
    F = make_2d_func(expr_fx, expr_fy, params)

    nx = math.ceil((x1 - x0) / h)
    ny = math.ceil((y1 - y0) / h)
    N = nx * ny
    edges = [set() for _ in range(N)]

    for ix in range(nx):
        for iy in range(ny):
            cell_idx = iy * nx + ix
            left = x0 + ix * h
            bottom = y0 + iy * h

            for sx in range(scan):
                for sy in range(scan):
                    x = left + (sx + 0.5) / scan * h
                    y = bottom + (sy + 0.5) / scan * h
                    cur_idx = cell_idx
                    x_val, y_val = x, y

                    for _ in range(n_iter):
                        x_val, y_val = F(x_val, y_val)
                        if not (x0 <= x_val <= x1 and y0 <= y_val <= y1):
                            break
                        jx = int((x_val - x0) / h)
                        jy = int((y_val - y0) / h)
                        if 0 <= jx < nx and 0 <= jy < ny:
                            next_idx = jy * nx + jx
                            edges[cur_idx].add(next_idx)
                            cur_idx = next_idx
                        else:
                            break

    return edges, nx, ny


# ======================
# Каноническая сортировка (алгоритм 6.6)
# ======================

def analyze_graph(edges):
    """
    edges: список множеств соседей для всех ячеек.

    Возвращает словарь с матрицами и структурой компонент:
      matrix_full_orig   – полная матрица переходов (исходная нумерация)
      matrix_full_canon  – полная матрица переходов (каноническая нумерация)
      rec_nodes_orig     – возвратные ячейки (исходные индексы)
      rec_nodes_canon    – возвратные ячейки в порядке канонической нумерации
      matrix_rec_orig    – матрица переходов между возвратными (исходный порядок)
      matrix_rec_canon   – то же в каноническом порядке
      components         – список компонент H(v) в каноническом порядке (по вершинам)
      comp_is_recurrent  – список флагов возвратности для каждой компоненты
      comp_id            – номер компоненты для каждой вершины
    """
    N = len(edges)

    # ---------- полная матрица в исходной нумерации ----------
    matrix_full_orig = [[0] * N for _ in range(N)]
    for i in range(N):
        for j in edges[i]:
            matrix_full_orig[i][j] = 1

    # ---------- транспонированный граф + входящие рёбра ----------
    rev_edges = [set() for _ in range(N)]
    incoming = [set() for _ in range(N)]
    for u in range(N):
        for v in edges[u]:
            rev_edges[v].add(u)
            incoming[v].add(u)

    # ---------- DFS с метками времени ----------
    sys.setrecursionlimit(max(1000, N + 10))
    visited = [False] * N
    tin = [0] * N
    tout = [0] * N
    t = 0

    def dfs1(u: int):
        nonlocal t
        visited[u] = True
        t += 1
        tin[u] = t
        for v in edges[u]:
            if not visited[v]:
                dfs1(v)
        t += 1
        tout[u] = t

    for v in range(N):
        if not visited[v]:
            dfs1(v)

    # сортировка вершин по убыванию времени выхода
    order = sorted(range(N), key=lambda v: tout[v], reverse=True)

    # ---------- шаги 4–8 алгоритма 6.6 ----------
    alive = [True] * N
    comp_id = [-1] * N
    components = []
    comp_is_recurrent = []
    comp_index = 0

    for v in order:
        if not alive[v]:
            continue

        # шаг 5: есть ли входящее ребро w -> v от ещё "живой" вершины?
        has_in = any(alive[w] for w in incoming[v])

        if not has_in:
            # H(v) = {v}
            H = [v]
        else:
            # строим компоненту на транспонированном графе из v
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

        # помечаем вершины компоненты удалёнными
        for u in H:
            alive[u] = False
            comp_id[u] = comp_index

        # возвратность компоненты
        rec = (len(H) > 1) or any(u in edges[u] for u in H)

        components.append(H)
        comp_is_recurrent.append(rec)
        comp_index += 1

    S = len(components)

    # ---------- каноническая нумерация вершин ----------
    order_all = []
    for H in components:
        order_all.extend(sorted(H))
    new_index = {v: i for i, v in enumerate(order_all)}

    # полная матрица в канонической нумерации
    matrix_full_canon = [[0] * N for _ in range(N)]
    for i_old in range(N):
        for j_old in range(N):
            if matrix_full_orig[i_old][j_old]:
                i_new = new_index[i_old]
                j_new = new_index[j_old]
                matrix_full_canon[i_new][j_new] = 1

    # ---------- возвратные вершины ----------
    rec_nodes_orig = sorted(
        v for v in range(N) if comp_is_recurrent[comp_id[v]]
    )
    m = len(rec_nodes_orig)

    rec_nodes_canon = sorted(rec_nodes_orig, key=lambda v: new_index[v])

    # матрица переходов между возвратными (исходная нумерация)
    pos_orig = {v: i for i, v in enumerate(rec_nodes_orig)}
    matrix_rec_orig = [[0] * m for _ in range(m)]
    for v in rec_nodes_orig:
        i = pos_orig[v]
        for w in edges[v]:
            if w in pos_orig:
                j = pos_orig[w]
                matrix_rec_orig[i][j] = 1

    # матрица переходов между возвратными (канонический порядок)
    perm = [pos_orig[v] for v in rec_nodes_canon]   # новый индекс -> старый
    matrix_rec_canon = [[0] * m for _ in range(m)]
    for i_new in range(m):
        i_old = perm[i_new]
        for j_new in range(m):
            j_old = perm[j_new]
            matrix_rec_canon[i_new][j_new] = matrix_rec_orig[i_old][j_old]

    return {
        "matrix_full_orig": matrix_full_orig,
        "matrix_full_canon": matrix_full_canon,
        "rec_nodes_orig": rec_nodes_orig,
        "rec_nodes_canon": rec_nodes_canon,
        "matrix_rec_orig": matrix_rec_orig,
        "matrix_rec_canon": matrix_rec_canon,
        "components": components,
        "comp_is_recurrent": comp_is_recurrent,
        "comp_id": comp_id,
    }


# ======================
# Графический интерфейс
# ======================

class LocalizationApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Локализация цепно-рекуррентного множества")

        self.dimension = 1  # 1 или 2
        self.localization_result = None
        self.edges = None   # <--- сохраняем граф
        self.x0 = self.x1 = self.y0 = self.y1 = None
        self.h = None
        self.nx = self.ny = None

        self.build_ui()

    def build_ui(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill="both", expand=True)

        left = ttk.Frame(main_frame)
        left.pack(side="left", fill="y", padx=5, pady=5)

        right = ttk.Frame(main_frame)
        right.pack(side="right", fill="both", expand=True, padx=5, pady=5)

        # -------- размерность --------
        dim_frame = ttk.LabelFrame(left, text="Размерность системы")
        dim_frame.pack(fill="x", pady=5)
        self.dim_var = tk.StringVar(value="1D")
        ttk.Radiobutton(dim_frame, text="Одномерная",
                        variable=self.dim_var, value="1D",
                        command=self.update_dim).pack(anchor="w")
        ttk.Radiobutton(dim_frame, text="Двумерная",
                        variable=self.dim_var, value="2D",
                        command=self.update_dim).pack(anchor="w")

        # -------- система --------
        sys_frame = ttk.LabelFrame(left, text="Динамическая система")
        sys_frame.pack(fill="x", pady=5)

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

        # -------- параметры --------
        param_frame = ttk.LabelFrame(left, text="Параметры системы")
        param_frame.pack(fill="x", pady=5)
        ttk.Label(param_frame,
                  text="Параметры (например a=1.25; b=0.25)").pack(anchor="w")
        self.entry_params = ttk.Entry(param_frame, width=40)
        self.entry_params.pack(fill="x")
        self.entry_params.insert(0, "a=1.25; b=0.25")

        # -------- область --------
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

        # -------- параметры локализации --------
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

        # -------- кнопки --------
        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill="x", pady=10)

        ttk.Button(btn_frame, text="Запустить локализацию",
                   command=self.run_localization).pack(fill="x", pady=2)
        ttk.Button(btn_frame, text="Показать матрицу переходов",
                   command=self.show_transition_matrix).pack(fill="x", pady=2)
        ttk.Button(btn_frame, text="Нарисовать аттракторы",
                   command=self.draw_attractors).pack(fill="x", pady=2)

        # -------- рисунок --------
        self.fig = Figure(figsize=(5, 3), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("Локализованное множество (пока пусто)")
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.draw()

        self.update_dim()

    # ------------------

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

    # ------------------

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

            if self.dimension == 1:
                expr = self.entry_fx1d.get()
                edges, nx = localize_1d(expr, param_str, x0, x1, h, scan, n_iter)
                self.nx, self.ny = nx, 1
                self.x0, self.x1, self.y0, self.y1, self.h = x0, x1, 0.0, 1.0, h
            else:
                expr_fx = self.entry_fx2d.get()
                expr_fy = self.entry_fy2d.get()
                edges, nx, ny = localize_2d(expr_fx, expr_fy, param_str,
                                            x0, x1, y0, y1, h, scan, n_iter)
                self.nx, self.ny = nx, ny
                self.x0, self.x1, self.y0, self.y1, self.h = x0, x1, y0, y1, h

            self.edges = edges
            self.localization_result = analyze_graph(edges)
            self.draw_localized_set()
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось выполнить локализацию:\n{e}")

    # ------------------

    def draw_localized_set(self):
        if not self.localization_result:
            return

        rec = self.localization_result["rec_nodes_orig"]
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
            self.ax.set_title("Локализованное множество (1D)")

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
            self.ax.set_title("Локализованное множество (2D)")

        self.canvas.draw()

    # ------------------

    def show_transition_matrix(self):
        if not self.localization_result:
            messagebox.showinfo("Матрица переходов",
                                "Сначала выполните локализацию.")
            return

        res = self.localization_result
        mat_full = res["matrix_full_orig"]
        mat_full_can = res["matrix_full_canon"]
        rec_orig = res["rec_nodes_orig"]
        rec_canon = res["rec_nodes_canon"]
        mat_rec_orig = res["matrix_rec_orig"]
        mat_rec_can = res["matrix_rec_canon"]

        N = len(mat_full)
        m = len(rec_orig)

        win = tk.Toplevel(self.root)
        win.title("Матрица переходов")

        text = tk.Text(win, font=("Courier New", 9))
        text.pack(fill="both", expand=True)

        # полная матрица (исходная)
        text.insert("end",
                    f"Полная матрица переходов (исходная нумерация, {N}x{N}):\n")
        for i in range(N):
            row = "".join(str(v) for v in mat_full[i])
            text.insert("end", f"{i:2d}: {row}\n")

        # полная матрица (каноническая)
        text.insert("end",
                    "\nПолная матрица переходов (каноническая нумерация):\n")
        for i in range(N):
            row = "".join(str(v) for v in mat_full_can[i])
            text.insert("end", f"{i:2d}: {row}\n")

        # возвратные ячейки
        text.insert("end", "\nВозвратные ячейки (исходная нумерация):\n")
        if self.dimension == 1:
            x0 = float(self.entry_x0.get().replace(",", "."))
            h = float(self.entry_h.get().replace(",", "."))
            for k, idx in enumerate(rec_orig):
                left = x0 + idx * h
                right = left + h
                text.insert("end",
                            f"{k:2d} (cell {idx:2d}): [{left:.3f}, {right:.3f}]\n")
        else:
            x0, y0, h, nx = self.x0, self.y0, self.h, self.nx
            for k, idx in enumerate(rec_orig):
                ix = idx % nx
                iy = idx // nx
                left = x0 + ix * h
                right = left + h
                bottom = y0 + iy * h
                top = bottom + h
                text.insert(
                    "end",
                    f"{k:2d} (cell {idx:3d}): "
                    f"x∈[{left:.3f},{right:.3f}], y∈[{bottom:.3f},{top:.3f}]\n",
                )

        text.insert("end",
                    "\nВозвратные ячейки в каноническом порядке "
                    "(новый индекс -> старая ячейка):\n")
        for new_idx, cell in enumerate(rec_canon):
            text.insert("end", f"{new_idx:2d} -> {cell:2d}\n")

        text.insert("end",
                    "\nМатрица переходов между возвратными "
                    "(исходная нумерация):\n")
        for i in range(m):
            row = "".join(str(v) for v in mat_rec_orig[i])
            text.insert("end", f"{i:2d}: {row}\n")

        text.insert("end",
                    "\nМатрица переходов между возвратными "
                    "(канонический порядок):\n")
        for i in range(m):
            row = "".join(str(v) for v in mat_rec_can[i])
            text.insert("end", f"{i:2d}: {row}\n")

        text.config(state="disabled")

    # ------------------

    def draw_attractors(self):
        """
        Аттракторы как вложенная цепочка, построенная по "высотам"
        компонент графа конденсации.
        """
        if not self.localization_result or self.edges is None:
            messagebox.showinfo("Аттракторы", "Сначала выполните локализацию.")
            return

        edges = self.edges
        res = self.localization_result
        components = res["components"]
        comp_id = res["comp_id"]

        S = len(components)
        if S == 0:
            return

        # --- строим DAG по компонентам ---
        dag = [set() for _ in range(S)]
        N = len(edges)
        for u in range(N):
            cu = comp_id[u]
            if cu < 0:
                continue
            for v in edges[u]:
                cv = comp_id[v]
                if cv >= 0 and cv != cu:
                    dag[cu].add(cv)

        # --- топологическая сортировка (Kahn) ---
        in_deg = [0] * S
        for i in range(S):
            for j in dag[i]:
                in_deg[j] += 1

        queue = [i for i in range(S) if in_deg[i] == 0]
        order = []
        while queue:
            u = queue.pop(0)
            order.append(u)
            for v in dag[u]:
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    queue.append(v)

        if len(order) != S:
            # На всякий случай fallback — считаем, что порядок уже канонический.
            order = list(range(S))

        # --- высота компоненты = макс длина пути до sink ---
        height = [0] * S
        for u in reversed(order):
            if not dag[u]:
                height[u] = 0
            else:
                height[u] = 1 + max(height[v] for v in dag[u])

        Hmax = max(height)

        # сколько уровней аттракторов показывать
        n_attr = Hmax + 1

        win = tk.Toplevel(self.root)
        win.title("Аттракторы (вложенная цепочка)")

        fig = Figure(figsize=(3 * n_attr, 3), dpi=100)

        for level in range(n_attr):
            # threshold: какие компоненты остаются на этом уровне
            # большой аттрактор (level=0) содержит всё,
            # дальше по мере роста level убираем "верхние" компоненты
            threshold = Hmax - level
            active_components = [
                i for i in range(S) if height[i] <= threshold
            ]

            cells = set()
            for idx in active_components:
                cells.update(components[idx])
            cells = sorted(cells)

            ax = fig.add_subplot(1, n_attr, level + 1)

            if self.dimension == 1:
                x0 = float(self.entry_x0.get().replace(",", "."))
                x1 = float(self.entry_x1.get().replace(",", "."))
                h = float(self.entry_h.get().replace(",", "."))

                intervals = []
                if cells:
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

                if intervals:
                    ax.broken_barh(intervals, (-0.05, 0.1))
                    ax.set_ylim(-0.1, 0.1)
                    ax.set_yticks([])
                    ax.set_xlim(x0, x1)

            else:
                x0, y0, h, nx = self.x0, self.y0, self.h, self.nx
                for idx in cells:
                    ix = idx % nx
                    iy = idx // nx
                    rect = Rectangle((x0 + ix * h, y0 + iy * h),
                                     h, h, facecolor="lightblue", edgecolor="none")
                    ax.add_patch(rect)
                ax.set_xlim(self.x0, self.x1)
                ax.set_ylim(self.y0, self.y1)
                ax.set_aspect("equal", "box")

            ax.set_title(f"Аттрактор {level + 1}")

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
