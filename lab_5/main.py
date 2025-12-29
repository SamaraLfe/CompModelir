
import os
import time
import ctypes
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib import cm
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401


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
    ]
    lib.compute_max_entropy.restype = None
    return lib


def parse_params_string(s: str):
    """
    Парсинг строки вида "a=10, b=-0.5, c=0, d=1".
    Возвращает массив [a, b, c, d]. Отсутствующие параметры = 0.0.
    """
    values = {"a": 0.0, "b": 0.0, "c": 0.0, "d": 0.0}
    s = s.strip()
    if not s:
        return [values["a"], values["b"], values["c"], values["d"]]

    parts = s.split(",")
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            continue
        name, val = part.split("=", 1)
        name = name.strip().lower()
        val = val.strip().replace(",", ".")
        if not name:
            continue
        key = name[0]
        if key in values:
            try:
                values[key] = float(val)
            except ValueError:
                # просто игнорируем плохое значение
                pass
    return [values["a"], values["b"], values["c"], values["d"]]


class MaxEntropyApp(tk.Tk):
    def __init__(self, lib):
        super().__init__()
        self.lib = lib
        self.title("Поток максимальной энтропии для отображения")
        self.geometry("1200x720")
        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self)
        main.pack(fill=tk.BOTH, expand=True)

        control = ttk.Frame(main)
        control.pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=5)

        plot_frame = ttk.Frame(main)
        plot_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        row = 0

        # Preset
        ttk.Label(control, text="Пресет:").grid(row=row, column=0, sticky="w")
        self.preset_var = tk.StringVar()
        self.preset_box = ttk.Combobox(
            control,
            textvariable=self.preset_var,
            values=["Жулия (пример из методички)", "Пользовательский"],
            state="readonly",
            width=32,
        )
        self.preset_box.grid(row=row, column=1, sticky="ew", pady=2)
        self.preset_box.bind("<<ComboboxSelected>>", self.on_preset)
        self.preset_box.current(0)
        row += 1

        # Equations
        ttk.Label(control, text="x' = f(x, y):").grid(row=row, column=0, sticky="w")
        self.expr1_var = tk.StringVar()
        ttk.Entry(control, textvariable=self.expr1_var, width=34).grid(
            row=row, column=1, sticky="ew", pady=2
        )
        row += 1

        ttk.Label(control, text="y' = g(x, y):").grid(row=row, column=0, sticky="w")
        self.expr2_var = tk.StringVar()
        ttk.Entry(control, textvariable=self.expr2_var, width=34).grid(
            row=row, column=1, sticky="ew", pady=2
        )
        row += 1

        # Parameters string
        ttk.Label(control, text="Параметры (a,b,c,d):").grid(row=row, column=0, sticky="w")
        self.params_str_var = tk.StringVar()
        ttk.Entry(control, textvariable=self.params_str_var, width=34).grid(
            row=row, column=1, sticky="ew", pady=2
        )
        row += 1

        # Domain
        ttk.Label(control, text="Xmin, Xmax:").grid(row=row, column=0, sticky="w")
        self.xmin_var = tk.StringVar()
        self.xmax_var = tk.StringVar()
        f = ttk.Frame(control)
        f.grid(row=row, column=1, sticky="ew", pady=2)
        ttk.Entry(f, textvariable=self.xmin_var, width=8).grid(row=0, column=0, padx=1)
        ttk.Entry(f, textvariable=self.xmax_var, width=8).grid(row=0, column=1, padx=1)
        row += 1

        ttk.Label(control, text="Ymin, Ymax:").grid(row=row, column=0, sticky="w")
        self.ymin_var = tk.StringVar()
        self.ymax_var = tk.StringVar()
        f = ttk.Frame(control)
        f.grid(row=row, column=1, sticky="ew", pady=2)
        ttk.Entry(f, textvariable=self.ymin_var, width=8).grid(row=0, column=0, padx=1)
        ttk.Entry(f, textvariable=self.ymax_var, width=8).grid(row=0, column=1, padx=1)
        row += 1

        # Grid size
        ttk.Label(control, text="Число ячеек по оси:").grid(row=row, column=0, sticky="w")
        self.ncells_var = tk.StringVar(value="160")
        ttk.Entry(control, textvariable=self.ncells_var, width=10).grid(
            row=row, column=1, sticky="w", pady=2
        )
        row += 1

        # Samples per cell
        ttk.Label(control, text="Точек на ячейку:").grid(row=row, column=0, sticky="w")
        self.samples_per_cell_var = tk.StringVar(value="4")
        ttk.Entry(control, textvariable=self.samples_per_cell_var, width=10).grid(
            row=row, column=1, sticky="w", pady=2
        )
        row += 1

        # Iterations
        ttk.Label(control, text="Итераций метода:").grid(row=row, column=0, sticky="w")
        self.iters_var = tk.StringVar(value="60")
        ttk.Entry(control, textvariable=self.iters_var, width=10).grid(
            row=row, column=1, sticky="w", pady=2
        )
        row += 1

        # Buttons
        btn_frame = ttk.Frame(control)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=8)
        ttk.Button(btn_frame, text="Вычислить", command=self.on_compute).grid(
            row=0, column=0, padx=4
        )
        ttk.Button(btn_frame, text="Очистить", command=self.on_clear).grid(
            row=0, column=1, padx=4
        )
        row += 1

        # Info
        self.info_time = ttk.Label(control, text="Время: -")
        self.info_time.grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1
        self.info_cells = ttk.Label(control, text="Возвратных ячеек: -")
        self.info_cells.grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1

        control.columnconfigure(1, weight=1)

        # Plot
        self.fig = Figure(figsize=(6, 5))
        self.ax = self.fig.add_subplot(111, projection="3d")
        self.ax.set_xlabel("x")
        self.ax.set_ylabel("y")
        self.ax.set_zlabel("m_i")
        self.ax.set_title("Распределение меры максимальной энтропии")

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Init preset
        self.set_julia_preset()

    # Presets ---------------------------------------------------
    def set_julia_preset(self):
        self.expr1_var.set("x*x - y*y + a")
        self.expr2_var.set("2*x*y + b")
        self.params_str_var.set("a=-0.5, b=-0.5")
        self.xmin_var.set("-2.0")
        self.xmax_var.set("2.0")
        self.ymin_var.set("-2.0")
        self.ymax_var.set("2.0")
        self.ncells_var.set("160")
        self.samples_per_cell_var.set("4")
        self.iters_var.set("60")

    def on_preset(self, event=None):
        preset = self.preset_var.get()
        if preset.startswith("Жулия"):
            self.set_julia_preset()
        else:
            # пользовательский — ничего не меняем
            pass

    # Drawing ---------------------------------------------------
    def clear_plot(self):
        self.ax.cla()
        self.ax.set_xlabel("x")
        self.ax.set_ylabel("y")
        self.ax.set_zlabel("m_i")
        self.ax.set_title("Распределение меры максимальной энтропии")
        self.canvas.draw_idle()

    def draw_measure(self, measures, xmin, xmax, ymin, ymax, nx, ny):
        self.clear_plot()
        m = measures.reshape((ny, nx))

        # ограничим количество столбиков для скорости
        max_bars = 8000
        inds = np.argpartition(-measures, min(max_bars, measures.size - 1))[:max_bars]

        xs = []
        ys = []
        zs = []
        dxs = []
        dys = []
        dzs = []
        colors = []

        mu_max = measures.max() if measures.size else 1.0
        if mu_max <= 0:
            mu_max = 1.0

        for idx in inds:
            iy, ix = divmod(idx, nx)
            x_left = xmin + ix * (xmax - xmin) / nx
            y_bottom = ymin + iy * (ymax - ymin) / ny
            xs.append(x_left)
            ys.append(y_bottom)
            zs.append(0.0)
            dxs.append((xmax - xmin) / nx)
            dys.append((ymax - ymin) / ny)
            dzs.append(measures[idx])
            colors.append(cm.viridis(measures[idx] / mu_max))

        self.ax.bar3d(xs, ys, zs, dxs, dys, dzs, color=colors, shade=True)
        self.ax.set_xlim(xmin, xmax)
        self.ax.set_ylim(ymin, ymax)
        self.ax.set_title("Распределение меры максимальной энтропии")
        self.canvas.draw_idle()

    # Compute ---------------------------------------------------
    def on_clear(self):
        self.expr1_var.set("")
        self.expr2_var.set("")
        self.params_str_var.set("")
        self.clear_plot()
        self.info_cells.config(text="Возвратных ячеек: -")
        self.info_time.config(text="Время: -")

    def on_compute(self):
        try:
            expr1 = self.expr1_var.get().strip().encode("utf-8")
            expr2 = self.expr2_var.get().strip().encode("utf-8")
            params = parse_params_string(self.params_str_var.get())

            xmin = float(self.xmin_var.get())
            xmax = float(self.xmax_var.get())
            ymin = float(self.ymin_var.get())
            ymax = float(self.ymax_var.get())
            nx = int(self.ncells_var.get())
            ny = nx  # квадратная сетка
            samples_per_cell = int(self.samples_per_cell_var.get())
            iters = int(self.iters_var.get())

            # буфер для меры
            measures = np.zeros(nx * ny, dtype=np.float64)
            recurrent_count = ctypes.c_int(0)

            t0 = time.perf_counter()
            self.lib.compute_max_entropy(
                expr1,
                expr2,
                (ctypes.c_double * 4)(*params),
                len(params),
                ctypes.c_double(xmin),
                ctypes.c_double(xmax),
                ctypes.c_double(ymin),
                ctypes.c_double(ymax),
                ctypes.c_int(nx),
                ctypes.c_int(ny),
                ctypes.c_int(samples_per_cell),
                ctypes.c_int(iters),
                ctypes.c_double(1e-9),
                measures.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                ctypes.byref(recurrent_count),
            )
            elapsed = time.perf_counter() - t0

            self.info_time.config(text=f"Время: {elapsed:.3f} с")
            self.info_cells.config(text=f"Возвратных ячеек: {recurrent_count.value}")

            self.draw_measure(measures, xmin, xmax, ymin, ymax, nx, ny)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            return


if __name__ == "__main__":
    lib = load_library()
    app = MaxEntropyApp(lib)
    app.mainloop()
