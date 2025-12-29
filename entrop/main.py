import os
import time
import math
import ctypes
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib import cm
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

# Число итераций степенного метода для нахождения стационарной меры
SOLVER_MAX_ITER = 60

# Шаблоны динамических систем (совместимые с C-ядером)
TEMPLATES = [
    {
        "name": "Жюлиа",
        "fx": "x*x - y*y + a",
        "fy": "2*x*y + b",
        "params": "a=-0.5; b=-0.5",
    },
    {
        "name": "Хенона",
        "fx": "1 - a*x*x + y",
        "fy": "b*x",
        "params": "a=1.4; b=0.3",
    },
    {
        "name": "Пользовательский",
        "fx": "x*(a - x*x)",
        "fy": "b*y",
        "params": "a=1.25; b=0.5",
    },
]

EXAMPLE_TEXT = (
    ""
)


def load_library():
    here = os.path.dirname(os.path.abspath(__file__))
    if os.name == "nt":
        lib_name = "core.dll"
    else:
        lib_name = "libcore.so"
    path = os.path.join(here, lib_name)
    if not os.path.exists(path):
        messagebox.showerror(
            "Ошибка",
            f"Не найден {lib_name}.\nСначала соберите библиотеку C (см. README.md).",
        )
        raise SystemExit(1)
    lib = ctypes.CDLL(path)
    DoublePtr = ctypes.POINTER(ctypes.c_double)
    lib.compute_max_entropy.argtypes = [
        ctypes.c_char_p,  # expr1
        ctypes.c_char_p,  # expr2
        DoublePtr,        # params[4]
        ctypes.c_int,     # num_params
        ctypes.c_double,  # xmin
        ctypes.c_double,  # xmax
        ctypes.c_double,  # ymin
        ctypes.c_double,  # ymax
        ctypes.c_int,     # nx
        ctypes.c_int,     # ny
        ctypes.c_int,     # samples_per_cell
        ctypes.c_int,     # max_iter
        ctypes.c_double,  # tol
        DoublePtr,        # out_measures
        ctypes.POINTER(ctypes.c_int),  # out_recurrent_count
        DoublePtr,        # out_lambda_max
    ]
    lib.compute_max_entropy.restype = None
    return lib


def parse_params_string(s: str):
    """
    "a=-0.5; b=1.2 c=3" -> [a, b, c, d].
    Отсутствующие параметры = 0.0.
    """
    import re

    vals = {"a": 0.0, "b": 0.0, "c": 0.0, "d": 0.0}
    s = s.strip()
    if not s:
        return [vals["a"], vals["b"], vals["c"], vals["d"]]

    tokens = re.split(r"[;]|\s+", s)
    for t in tokens:
        if not t:
            continue
        if "=" not in t:
            raise ValueError(f"Неверный формат константы: '{t}', ожидается имя=значение")
        name, val = t.split("=", 1)
        name = name.strip().lower()
        val = val.strip().replace(",", ".")
        if not name:
            continue
        key = name[0]
        if key in vals:
            vals[key] = float(val)
    return [vals["a"], vals["b"], vals["c"], vals["d"]]


class MaxEntropyApp(tk.Tk):
    def __init__(self, lib):
        super().__init__()
        self.lib = lib
        self.title("Поток максимальной энтропии для отображения")
        self.geometry("1200x720")
        self.configure(bg="#f0f2f5")

        self._init_style()
        self._build_ui()

    # ----------------- Оформление -----------------
    def _init_style(self):
        style = ttk.Style(self)
        # Попробуем приятную тему
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # Базовый шрифт и отступы
        style.configure("TFrame", background="#f0f2f5")
        style.configure("TLabelframe", background="#f0f2f5")
        style.configure("TLabelframe.Label", font=("Segoe UI", 9, "bold"))
        style.configure("TLabel", background="#f0f2f5", font=("Segoe UI", 9))
        style.configure("TButton", font=("Segoe UI", 9))
        style.configure("TCombobox", font=("Segoe UI", 9))
        style.configure("Status.TLabel", background="#e3e5ea", font=("Segoe UI", 9))

    # ----------------- UI -----------------
    def _build_ui(self):
        # Верхний уровень: панед-окно и статусная строка
        root_frame = ttk.Frame(self)
        root_frame.pack(fill=tk.BOTH, expand=True)

        paned = ttk.Panedwindow(root_frame, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        control = ttk.Frame(paned)
        plot_frame = ttk.Frame(paned)

        paned.add(control, weight=0)   # левая панель фиксированной ширины
        paned.add(plot_frame, weight=1)

        # ---- Левая панель: параметры ----
        control.columnconfigure(0, weight=1)

        row = 0

        # Блок "Система"
        lf_system = ttk.Labelframe(control, text="Динамическая система")
        lf_system.grid(row=row, column=0, sticky="nsew", padx=4, pady=4)
        lf_system.columnconfigure(1, weight=1)
        row += 1

        ttk.Label(lf_system, text="Шаблон:").grid(row=0, column=0, sticky="w", padx=2, pady=2)
        self.preset_var = tk.StringVar()
        self.preset_box = ttk.Combobox(
            lf_system,
            textvariable=self.preset_var,
            values=[tpl["name"] for tpl in TEMPLATES],
            state="readonly",
            width=25,
        )
        self.preset_box.grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        self.preset_box.bind("<<ComboboxSelected>>", self.on_preset)
        self.preset_box.current(0)
        self.preset_var.set(TEMPLATES[0]["name"])

        ttk.Label(lf_system, text="xₙ₊₁ =").grid(row=1, column=0, sticky="w", padx=2, pady=2)
        self.expr1_var = tk.StringVar(value="x*x - y*y + a")
        ttk.Entry(lf_system, textvariable=self.expr1_var).grid(
            row=1, column=1, sticky="ew", padx=2, pady=2
        )

        ttk.Label(lf_system, text="yₙ₊₁ =").grid(row=2, column=0, sticky="w", padx=2, pady=2)
        self.expr2_var = tk.StringVar(value="2*x*y + b")
        ttk.Entry(lf_system, textvariable=self.expr2_var).grid(
            row=2, column=1, sticky="ew", padx=2, pady=2
        )

        ttk.Label(lf_system, text="Константы (a,b,c,d):").grid(
            row=3, column=0, sticky="w", padx=2, pady=(4, 2)
        )
        self.params_str_var = tk.StringVar(value="a=-0.5; b=-0.5")
        ttk.Entry(lf_system, textvariable=self.params_str_var).grid(
            row=3, column=1, sticky="ew", padx=2, pady=(4, 2)
        )

        # Блок "Область"
        lf_domain = ttk.Labelframe(control, text="Область значений")
        lf_domain.grid(row=row, column=0, sticky="nsew", padx=4, pady=4)
        lf_domain.columnconfigure(1, weight=1)
        row += 1

        ttk.Label(lf_domain, text="Xmin, Xmax:").grid(row=0, column=0, sticky="w", padx=2, pady=2)
        f = ttk.Frame(lf_domain)
        f.grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        f.columnconfigure((0, 1), weight=1)
        self.xmin_var = tk.StringVar(value="-1.5")
        self.xmax_var = tk.StringVar(value="1.5")
        ttk.Entry(f, textvariable=self.xmin_var, width=8).grid(row=0, column=0, padx=(0, 2))
        ttk.Entry(f, textvariable=self.xmax_var, width=8).grid(row=0, column=1, padx=(2, 0))

        ttk.Label(lf_domain, text="Ymin, Ymax:").grid(row=1, column=0, sticky="w", padx=2, pady=2)
        f2 = ttk.Frame(lf_domain)
        f2.grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        f2.columnconfigure((0, 1), weight=1)
        self.ymin_var = tk.StringVar(value="-1.5")
        self.ymax_var = tk.StringVar(value="1.5")
        ttk.Entry(f2, textvariable=self.ymin_var, width=8).grid(row=0, column=0, padx=(0, 2))
        ttk.Entry(f2, textvariable=self.ymax_var, width=8).grid(row=0, column=1, padx=(2, 0))

        # Блок "Сетка и сканирование"
        lf_grid = ttk.Labelframe(control, text="Параметры сетки")
        lf_grid.grid(row=row, column=0, sticky="nsew", padx=4, pady=4)
        lf_grid.columnconfigure(1, weight=1)
        row += 1

        ttk.Label(lf_grid, text="Сторона ячейки h =").grid(
            row=0, column=0, sticky="w", padx=2, pady=2
        )
        self.h_var = tk.StringVar(value="0.02")
        ttk.Entry(lf_grid, textvariable=self.h_var, width=10).grid(
            row=0, column=1, sticky="w", padx=2, pady=2
        )

        ttk.Label(lf_grid, text="Точек сканирования\nна ячейку ≈").grid(
            row=1, column=0, sticky="w", padx=2, pady=2
        )
        self.samples_per_cell_var = tk.StringVar(value="4")
        ttk.Entry(lf_grid, textvariable=self.samples_per_cell_var, width=10).grid(
            row=1, column=1, sticky="w", padx=2, pady=2
        )

        ttk.Label(lf_grid, text="Количество итераций:").grid(
            row=2, column=0, sticky="w", padx=2, pady=(4, 2)
        )
        self.iters_var = tk.StringVar(value="5")
        ttk.Entry(lf_grid, textvariable=self.iters_var, width=10).grid(
            row=2, column=1, sticky="w", padx=2, pady=(4, 2)
        )

        # Кнопки действий
        btn_frame = ttk.Frame(control)
        btn_frame.grid(row=row, column=0, sticky="ew", padx=4, pady=(8, 4))
        row += 1
        btn_frame.columnconfigure((0, 1), weight=1)

        ttk.Button(btn_frame, text="Вычислить", command=self.on_compute).grid(
            row=0, column=0, padx=3, pady=2, sticky="ew"
        )
        ttk.Button(btn_frame, text="Очистить", command=self.on_clear).grid(
            row=0, column=1, padx=3, pady=2, sticky="ew"
        )

        # Блок "Данные расчёта"
        lf_metrics = ttk.Labelframe(control, text="Данные расчёта")
        lf_metrics.grid(row=row, column=0, sticky="nsew", padx=4, pady=4)
        lf_metrics.columnconfigure(1, weight=1)
        row += 1

        self.info_sum_measures = ttk.Label(lf_metrics, text="Сумма мер: -")
        self.info_metric_entropy = ttk.Label(lf_metrics, text="Метрическая энтропия E: -")
        self.info_lambda = ttk.Label(lf_metrics, text="Максимальное λ: -")
        self.info_symbolic_entropy = ttk.Label(
            lf_metrics, text="Энтропия символического образа log(λ): -"
        )
        self.info_diff_entropy = ttk.Label(lf_metrics, text="Отличие от E: -")

        self.info_sum_measures.grid(row=0, column=0, columnspan=2, sticky="w", padx=2, pady=2)
        self.info_metric_entropy.grid(row=1, column=0, columnspan=2, sticky="w", padx=2, pady=2)
        self.info_lambda.grid(row=2, column=0, columnspan=2, sticky="w", padx=2, pady=2)
        self.info_symbolic_entropy.grid(row=3, column=0, columnspan=2, sticky="w", padx=2, pady=2)
        self.info_diff_entropy.grid(row=4, column=0, columnspan=2, sticky="w", padx=2, pady=(2, 4))

        # Пример ожидаемых данных
        lf_example = ttk.Labelframe(control, text="Пример результата")
        lf_example.grid(row=row, column=0, sticky="nsew", padx=4, pady=4)
        row += 1
        ttk.Label(
            lf_example, text=EXAMPLE_TEXT, justify="left", wraplength=280
        ).grid(row=0, column=0, sticky="w", padx=4, pady=4)

        # ---- Правая панель: график ----
        self.fig = Figure(figsize=(6, 5))
        self.ax = self.fig.add_subplot(111, projection="3d")
        self.fig.patch.set_facecolor("#ffffff")
        self.ax.set_facecolor("#ffffff")
        self.ax.set_xlabel("x")
        self.ax.set_ylabel("y")
        self.ax.set_zlabel("m_i")
        self.ax.set_title("")

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # ---- Статус-строка внизу ----
        status = ttk.Frame(root_frame)
        status.pack(side=tk.BOTTOM, fill=tk.X)

        self.info_time = ttk.Label(status, style="Status.TLabel", text="Время: -")
        self.info_cells = ttk.Label(status, style="Status.TLabel", text="Возвратных ячеек: -")
        self.info_total = ttk.Label(status, style="Status.TLabel", text="Всего ячеек: -")

        self.info_time.pack(side=tk.LEFT, padx=(8, 16), pady=3)
        self.info_cells.pack(side=tk.LEFT, padx=(0, 16), pady=3)
        self.info_total.pack(side=tk.LEFT, padx=(0, 16), pady=3)

        # Init preset
        self.apply_template(TEMPLATES[0]["name"])

    # Presets ---------------------------------------------------
    def on_preset(self, event=None):
        self.apply_template(self.preset_var.get())

    def apply_template(self, name: str):
        tpl = next((t for t in TEMPLATES if t["name"] == name), None)
        if not tpl:
            return
        self.expr1_var.set(tpl["fx"])
        self.expr2_var.set(tpl["fy"])
        self.params_str_var.set(tpl["params"])
        # оставляем пользовательские диапазоны/сетка, но если заданы в шаблоне — обновляем
        for key, var in [
            ("xmin", self.xmin_var),
            ("xmax", self.xmax_var),
            ("ymin", self.ymin_var),
            ("ymax", self.ymax_var),
        ]:
            if key in tpl:
                var.set(tpl[key])

    # Actions ---------------------------------------------------
    def on_compute(self):
        try:
            expr1 = self.expr1_var.get().strip()
            expr2 = self.expr2_var.get().strip()
            if not expr1 or not expr2:
                messagebox.showerror("Ошибка", "Введите оба уравнения xₙ₊₁ и yₙ₊₁.")
                return

            params = parse_params_string(self.params_str_var.get())
            params_arr = (ctypes.c_double * 4)(*params)

            xmin = float(self.xmin_var.get().replace(",", "."))
            xmax = float(self.xmax_var.get().replace(",", "."))
            ymin = float(self.ymin_var.get().replace(",", "."))
            ymax = float(self.ymax_var.get().replace(",", "."))

            h0 = float(self.h_var.get().replace(",", "."))
            if h0 <= 0:
                raise ValueError("Сторона ячейки h должна быть > 0")
            width = xmax - xmin
            height = ymax - ymin
            if width <= 0 or height <= 0:
                raise ValueError("Неверные границы области")

            refine_iters = int(self.iters_var.get())
            if refine_iters <= 0:
                raise ValueError("Число уточнений должно быть > 0")

            # как в локализации: на каждой итерации h делится пополам
            h = h0 / (2 ** (refine_iters - 1))
            nx = max(1, int(round(width / h)))
            ny = max(1, int(round(height / h)))
            if nx < 2 or ny < 2:
                raise ValueError("Сторона ячейки h слишком велика для заданной области")

            samples_per_cell = int(self.samples_per_cell_var.get())
            if samples_per_cell <= 0:
                raise ValueError("Точек на ячейку должно быть > 0")
        except Exception as e:
            messagebox.showerror("Ошибка ввода", str(e))
            return

        N = nx * ny
        measures_arr = (ctypes.c_double * N)()
        recurrent_count = ctypes.c_int(0)
        lambda_max = ctypes.c_double(0.0)

        start = time.time()
        self.lib.compute_max_entropy(
            expr1.encode("utf-8"),
            expr2.encode("utf-8"),
            params_arr,
            ctypes.c_int(4),
            ctypes.c_double(xmin),
            ctypes.c_double(xmax),
            ctypes.c_double(ymin),
            ctypes.c_double(ymax),
            ctypes.c_int(nx),
            ctypes.c_int(ny),
            ctypes.c_int(samples_per_cell),
            ctypes.c_int(SOLVER_MAX_ITER),
            ctypes.c_double(1e-8),
            measures_arr,
            ctypes.byref(recurrent_count),
            ctypes.byref(lambda_max),
        )
        elapsed = time.time() - start

        lambda_value = lambda_max.value
        measures = np.frombuffer(measures_arr, dtype=np.float64).reshape((ny, nx))
        total_measure = float(np.sum(measures))
        metric_entropy = math.log(lambda_value) if lambda_value > 0 else float("nan")
        symbolic_entropy = metric_entropy
        diff_entropy = (
            metric_entropy - symbolic_entropy
            if math.isfinite(metric_entropy) and math.isfinite(symbolic_entropy)
            else float("nan")
        )
        fmt = lambda v: "-" if not math.isfinite(v) else f"{v:.5f}"

        self.draw_bars(xmin, xmax, ymin, ymax, measures)

        self.info_time.config(text=f"Время: {elapsed:.3f} с")
        self.info_cells.config(text=f"Возвратных ячеек: {recurrent_count.value}")
        self.info_total.config(text=f"Всего ячеек: {N}")
        self.info_sum_measures.config(text=f"Сумма мер: {fmt(total_measure)}")
        self.info_metric_entropy.config(text=f"Метрическая энтропия E: {fmt(metric_entropy)}")
        self.info_lambda.config(text=f"Максимальное λ: {fmt(lambda_value)}")
        self.info_symbolic_entropy.config(
            text=f"Энтропия символического образа log(λ): {fmt(symbolic_entropy)}"
        )
        self.info_diff_entropy.config(text=f"Отличие от E: {fmt(diff_entropy)}")

    def draw_bars(self, xmin, xmax, ymin, ymax, measures):
        """
        Рисуем только ненулевые ячейки в виде цветных столбиков.
        Цвет кодирует высоту (меру).
        """
        self.ax.clear()
        n_y, n_x = measures.shape
        dx = (xmax - xmin) / n_x
        dy = (ymax - ymin) / n_y

        xs = []
        ys = []
        dz = []
        for iy in range(n_y):
            for ix in range(n_x):
                val = measures[iy, ix]
                if val <= 0.0:
                    continue
                x = xmin + ix * dx
                y = ymin + iy * dy
                xs.append(x)
                ys.append(y)
                dz.append(val)

        if len(dz) == 0:
            self.ax.set_xlabel("x")
            self.ax.set_ylabel("y")
            self.ax.set_zlabel("m_i")
            self.ax.set_title("Нет ненулевых значений меры")
            self.canvas.draw_idle()
            return

        xs = np.array(xs)
        ys = np.array(ys)
        dz = np.array(dz)
        zs = np.zeros_like(dz)

        norm = (dz - dz.min()) / (dz.max() - dz.min() + 1e-16)
        colors = cm.viridis(norm)

        self.ax.bar3d(xs, ys, zs, dx, dy, dz, color=colors, shade=True)
        self.ax.set_xlabel("x")
        self.ax.set_ylabel("y")
        self.ax.set_zlabel("m_i")
        self.ax.set_title("")
        self.fig.tight_layout()
        self.canvas.draw_idle()

    def on_clear(self):
        self.ax.clear()
        self.ax.set_xlabel("x")
        self.ax.set_ylabel("y")
        self.ax.set_zlabel("m_i")
        self.ax.set_title("")
        self.fig.tight_layout()
        self.canvas.draw_idle()
        self.info_time.config(text="Время: -")
        self.info_cells.config(text="Возвратных ячеек: -")
        self.info_total.config(text="Всего ячеек: -")
        self.info_sum_measures.config(text="Сумма мер: -")
        self.info_metric_entropy.config(text="Метрическая энтропия E: -")
        self.info_lambda.config(text="Максимальное λ: -")
        self.info_symbolic_entropy.config(text="Энтропия символического образа log(λ): -")
        self.info_diff_entropy.config(text="Отличие от E: -")


def main():
    lib = load_library()
    app = MaxEntropyApp(lib)
    app.mainloop()


if __name__ == "__main__":
    main()
