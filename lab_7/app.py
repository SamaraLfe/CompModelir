import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
import time

# matplotlib встраивание в Tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.patches import Rectangle

from projective import build_graph, chain_recurrent_nodes, nodes_by_chart

# ---- Пресеты -------------------------------------------------------------
PRESET_1 = [
    [1.0, -1.0, 1.0],
    [1.0, 1.0, -1.0],
    [0.0, -1.0, 2.0],
]

PRESET_2 = [
    [2.0, -1.0, 1.0],
    [1.0, 2.0, -1.0],
    [1.0, -1.0, 2.0],
]

PRESET_3 = [
    [2.0, 1.0, 0.0],
    [1.0, 3.0, -1.0],
    [-1.0, 2.0, 3.0],
]

PRESET_LIST = [
    ("1) (1 -1 1; 1 1 -1; 0 -1 2)", PRESET_1),
    ("2) (2 -1 1; 1 2 -1; 1 -1 2)", PRESET_2),
    ("3) (2 1 0; 1 3 -1; -1 2 3)", PRESET_3),
]
DEFAULT_PRESET_INDEX = 0
# -------------------------------------------------------------------------


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Локализация КР-множества (A*: P^{2} → P^{2})")
        self.geometry("1400x850")

        self._build_ui()

        # Пресет по умолчанию
        self.preset_combo.current(DEFAULT_PRESET_INDEX)
        self.apply_current_preset(reset_only=True)
        self.compute()

    # ---------- UI ----------
    def _build_ui(self):
        ttk.Style().theme_use("clam")

        main = ttk.Frame(self, padding=8)
        main.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(main, padding=(0, 0, 12, 0))
        left.pack(side=tk.LEFT, fill=tk.Y)

        right = ttk.Frame(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Пресеты
        preset_frame = ttk.LabelFrame(left, text="Пресет матрицы", padding=8)
        preset_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(preset_frame, text="Выберите:").grid(row=0, column=0, sticky="w")
        self.preset_combo = ttk.Combobox(
            preset_frame,
            state="readonly",
            values=[name for name, _ in PRESET_LIST],
            width=36,
        )
        self.preset_combo.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.preset_combo.bind("<<ComboboxSelected>>", self.on_preset_change)
        preset_frame.columnconfigure(1, weight=1)

        # Матрица (размер всегда 3×3)
        matrix_frame = ttk.LabelFrame(left, text="Матрица A (3×3)", padding=8)
        matrix_frame.pack(fill=tk.X, pady=(0, 8))
        self.grid_frame = ttk.Frame(matrix_frame)
        self.grid_frame.pack()
        self._init_matrix_grid()

        # Параметры разбиения
        params = ttk.LabelFrame(left, text="Параметры разбиения", padding=8)
        params.pack(fill=tk.X, pady=(0, 8))
        self.h_var = tk.StringVar(value="0.25")
        self.samples_var = tk.IntVar(value=3)
        self.iters_var = tk.IntVar(value=5)
        ttk.Label(params, text="Длина ячейки h:").grid(row=0, column=0, sticky="w")
        ttk.Entry(params, textvariable=self.h_var, width=10).grid(row=0, column=1, padx=(6, 12))
        ttk.Label(params, text="Скан-точек на ось:").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(params, from_=1, to=8, textvariable=self.samples_var, width=6).grid(
            row=0, column=3, padx=(6, 12)
        )
        ttk.Label(params, text="Итерации:").grid(row=0, column=4, sticky="w")
        ttk.Spinbox(params, from_=1, to=10, textvariable=self.iters_var, width=6).grid(
            row=0, column=5, padx=(6, 0)
        )
        for c in range(6):
            params.columnconfigure(c, weight=0)

        # Кнопки
        btns = ttk.Frame(left, padding=(0, 4, 0, 8))
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="Вычислить", command=self.compute).pack(side="left", padx=2, fill=tk.X, expand=True)
        ttk.Button(btns, text="Сохранить рисунок", command=self.save_figure).pack(
            side="left", padx=2, fill=tk.X, expand=True
        )
        ttk.Button(btns, text="Очистить", command=self.clear_workspace).pack(
            side="left", padx=2, fill=tk.X, expand=True
        )

        # Информация
        info = ttk.LabelFrame(left, text="Сводка", padding=8)
        info.pack(fill=tk.X)
        self.info_status_var = tk.StringVar(value="Готово.")
        self.info_eigs_var = tk.StringVar(value="Собственные числа: -")
        ttk.Label(info, textvariable=self.info_status_var, wraplength=240, justify="left").pack(anchor="w")
        ttk.Label(info, textvariable=self.info_eigs_var, wraplength=240, justify="left").pack(anchor="w", pady=(4, 0))
        self.info_stats_var = tk.StringVar(value="Время: -, ячеек: -, возвратных: -")
        ttk.Label(info, textvariable=self.info_stats_var, wraplength=240, justify="left").pack(anchor="w", pady=(4, 0))

        # Правая часть — график
        plot_frame = ttk.Frame(right)
        plot_frame.pack(fill=tk.BOTH, expand=True)

        self.fig = Figure(figsize=(10, 6.5), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(side="top", fill="both", expand=True)

        self.toolbar = NavigationToolbar2Tk(self.canvas, plot_frame)
        self.toolbar.update()

    # ---------- Пресеты ----------
    def on_preset_change(self, event=None):
        self.apply_current_preset(reset_only=True)

    def apply_current_preset(self, reset_only=False):
        name = self.preset_combo.get()
        mat = None
        for nm, A in PRESET_LIST:
            if nm == name:
                mat = A
                break
        if mat is None:
            return

        for i in range(3):
            for j in range(3):
                self.A_entries[i][j].delete(0, tk.END)
                self.A_entries[i][j].insert(0, str(mat[i][j]))

        # Сброс параметров
        self.h_var.set("0.25")
        self.samples_var.set(3)
        self.iters_var.set(5)

        self.fig.clf()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            f"Пресет загружен: {name}\nНажмите «Вычислить».",
            ha="center",
            va="center",
        )
        self.canvas.draw_idle()
        self.info_status_var.set("Готово. Задайте параметры и нажмите «Вычислить».")
        self.info_eigs_var.set("Собственные числа: -")
        self.info_stats_var.set("Время: -, ячеек: -, возвратных: -")

        if not reset_only:
            self.compute()

    # ---------- Матрица ----------
    def _init_matrix_grid(self):
        self.A_entries = []
        for i in range(3):
            row = []
            for j in range(3):
                e = ttk.Entry(self.grid_frame, width=10, justify="center")
                e.grid(row=i, column=j, padx=2, pady=2)
                e.insert(0, "0")
                row.append(e)
            self.A_entries.append(row)

    def get_matrix(self):
        A = np.zeros((3, 3), dtype=float)
        try:
            for i in range(3):
                for j in range(3):
                    A[i, j] = float(self.A_entries[i][j].get())
        except ValueError:
            messagebox.showerror("Ошибка", "Неверный формат числа в матрице A.")
            return None
        return A

    # ---------- Очистка ----------
    def clear_workspace(self):
        self.apply_current_preset(reset_only=True)
        self.info_status_var.set("Рабочая область очищена. Пресет загружен, нажмите «Вычислить».")
        self.info_eigs_var.set("Собственные числа: -")
        self.info_stats_var.set("Время: -, ячеек: -, возвратных: -")

    # ---------- Вычисления и отрисовка ----------
    def compute(self):
        A = self.get_matrix()
        if A is None:
            return
        try:
            h0 = float(self.h_var.get().replace(",", "."))
            if h0 <= 0:
                raise ValueError("Длина ячейки h должна быть > 0.")
            samples = int(self.samples_var.get())
            if samples <= 0:
                raise ValueError("Число скан-точек должно быть > 0.")
            iters = int(self.iters_var.get())
            if iters <= 0:
                raise ValueError("Число итераций должно быть > 0.")
        except ValueError as e:
            messagebox.showerror("Ошибка", str(e))
            return

        # Переводим h в глубину разбиения: h = 2 / 2^depth => depth = round(log2(2/h))
        depth0 = max(1, int(round(np.log2(2.0 / h0))))
        depth = depth0 + (iters - 1)

        self.info_status_var.set("Считаем..."); self.update_idletasks()
        t0 = time.perf_counter()
        try:
            edges, m_out, xs, n, dim = build_graph(A, depth=depth, samples_per_axis=samples)
            cr = chain_recurrent_nodes(edges)
            by_chart = nodes_by_chart(cr, m_out, n, dim)
            elapsed = time.perf_counter() - t0

            eigs = np.linalg.eigvals(A)
            eigs_str = ", ".join(f"{v:.4g}" for v in eigs)
            self.info_eigs_var.set(f"Собственные числа: {eigs_str}")

            self.fig.clf()
            drawn = self.draw_result(self.fig, by_chart, m_out, n, dim)
            if not drawn:
                ax = self.fig.add_subplot(111)
                ax.axis("off")
                ax.text(
                    0.5,
                    0.5,
                    "Визуализация поддерживается для n=2 (P¹) и n=3 (P²).",
                    ha="center",
                    va="center",
                )
            self.canvas.draw_idle()

            self.info_status_var.set("Готово.")
            total_cells = n * (m_out ** dim)
            self.info_stats_var.set(
                f"Время: {elapsed:.3f} с, ячеек: {total_cells}, возвратных: {len(cr)}"
            )
        except Exception as e:
            self.info_status_var.set("Ошибка.")
            messagebox.showerror("Ошибка вычисления", str(e))

    def draw_result(self, fig: Figure, by_chart, m: int, n: int, dim: int) -> bool:
        """
        Визуализация с подписями координат, квадратом [-1,1]^2 и
        человеческими обозначениями карт для n=3.
        """

        # --- P^2 (n=3, dim=2) ---
        if dim == 2:
            cols = min(3, n)
            rows = (n + cols - 1) // cols
            axes = fig.subplots(rows, cols, squeeze=False)
            h = 2.0 / m
            fig.subplots_adjust(hspace=0.4, wspace=0.35)

            # Фиксированные подписи карт и осей
            if n == 3:
                chart_titles = ["Карта x = 1", "Карта y = 1", "Карта z = 1"]
                axis_labels = [["y", "z"], ["x", "z"], ["x", "y"]]
            else:
                chart_titles = [f"Карта {c}: coord[{c}]=1" for c in range(n)]
                # Если вдруг n>3 — просто даём универсальные оси
                axis_labels = [["u", "v"]] * n

            for c in range(n):
                r, col = divmod(c, cols)
                ax = axes[r, col]

                # Ограничиваем квадратом
                ax.set_xlim(-1, 1)
                ax.set_ylim(-1, 1)
                ax.set_aspect("equal", adjustable="box")

                # Включаем видимость рамок
                for sp in ax.spines.values():
                    sp.set_visible(True)

                # Подписи осей (оставляем!)
                ax.set_xlabel(axis_labels[c][0])
                ax.set_ylabel(axis_labels[c][1])

                # Без сетки и без числовых тиков — но сами оси видны
                ax.set_xticks([-1, 0, 1])
                ax.set_yticks([-1, 0, 1])
                ax.tick_params(labelsize=8)

                # Заголовок карты
                ax.set_title(chart_titles[c])

                # Рисуем клетки
                for (i, j) in by_chart.get(c, []):
                    u = -1 + i * h
                    v = -1 + j * h
                    ax.add_patch(Rectangle((u, v), h, h, fill=True, alpha=0.9))

            # Убрать пустые оси
            for k in range(n, rows * cols):
                r, col = divmod(k, cols)
                axes[r, col].axis("off")

            return True

        # --- P^1 (n=2, dim=1) ---
        if dim == 1:
            cols = min(3, n)
            rows = (n + cols - 1) // cols
            axes = fig.subplots(rows, cols, squeeze=False)
            h = 2.0 / m
            fig.subplots_adjust(hspace=0.35, wspace=0.35)

            for c in range(n):
                r, col = divmod(c, cols)
                ax = axes[r, col]
                ax.set_xlim(-1, 1)
                ax.set_ylim(0, 1)
                ax.set_title(f"Карта {c}: coord[{c}]=1")
                ax.set_xlabel("t")
                ax.set_yticks([])
                ax.set_xticks([-1, 0, 1])
                ax.tick_params(labelsize=8)

                for (i,) in by_chart.get(c, []):
                    u = -1 + i * h
                    ax.add_patch(Rectangle((u, 0.2), h, 0.6, fill=True, alpha=0.9))

            for k in range(n, rows * cols):
                r, col = divmod(k, cols)
                axes[r, col].axis("off")

            return True

        return False

    def save_figure(self):
        fn = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")],
        )
        if not fn:
            return
        self.fig.savefig(fn, dpi=300, bbox_inches="tight")
        messagebox.showinfo("Сохранено", f"Файл сохранён:\n{fn}")


if __name__ == "__main__":
    App().mainloop()
