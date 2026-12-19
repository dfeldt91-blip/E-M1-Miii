#!/usr/bin/env python3
"""Tkinter front-end for the Art Filter Studio.

  python3 tools/art_filter_studio_gui.py
  python3 tools/art_filter_studio.py gui

Left: every Art Filter.  Right: its stock tables with an editable tone-curve
canvas, colour parameters, matrix and register words.  Build writes a
checksum-valid firmware with the pending edits (data-only, no code patches).
"""
import argparse
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art_filter_dump as afd  # noqa: E402
import art_filter_studio as studio  # noqa: E402
import modcore  # noqa: E402
import patch_art_styles as pas  # noqa: E402

SAMPLES = 17


def parse_word(text):
    s = text.strip().lower()
    if s.startswith("0x"):
        return int(s, 16)
    if any(ch in "abcdef" for ch in s):
        return int(s, 16)
    return int(s, 10)


class ArtStudioApp:
    PAD = 8
    MARGIN = 34

    def __init__(self, root, firmware=studio.STOCK_FIRMWARE, config=studio.DEFAULT_CONFIG):
        self.root = root
        self.firmware_path = tk.StringVar(value=firmware)
        self.config_path = tk.StringVar(value=config)
        self.preset = tk.StringVar(value="contrast")
        self.search = tk.StringVar()
        self.status = tk.StringVar(value="starting")
        self.header = tk.StringVar(value="Select a filter")
        self.shared = tk.StringVar()
        self.stats = tk.StringVar()
        self.blocks = None
        self.main = None
        self.cfg = {}
        self.current = None
        self.points = []
        self.drag = None
        self.list_keys = []
        self.curve_editable = False

        self._build_ui()
        self._load_firmware()
        self._load_config()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------ layout

    def _build_ui(self):
        self.root.title("Art Filter Studio")
        self.root.geometry("1120x760")
        self.root.minsize(940, 640)

        outer = ttk.Frame(self.root, padding=self.PAD)
        outer.pack(fill="both", expand=True)

        sources = ttk.LabelFrame(outer, text="Sources", padding=6)
        sources.pack(fill="x")
        sources.columnconfigure(1, weight=1)

        ttk.Label(sources, text="Firmware").grid(row=0, column=0, sticky="w")
        ttk.Entry(sources, textvariable=self.firmware_path).grid(
            row=0, column=1, sticky="ew", padx=4)
        ttk.Button(sources, text="Browse...", command=self._browse_firmware).grid(
            row=0, column=2)
        ttk.Button(sources, text="Reload", command=self._load_firmware).grid(
            row=0, column=3, padx=(4, 0))

        ttk.Label(sources, text="Edits").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(sources, textvariable=self.config_path).grid(
            row=1, column=1, sticky="ew", padx=4, pady=(4, 0))
        ttk.Button(sources, text="Load", command=self._load_config).grid(
            row=1, column=2, pady=(4, 0))
        ttk.Button(sources, text="Save", command=self._save_config).grid(
            row=1, column=3, padx=(4, 0), pady=(4, 0))

        paned = ttk.PanedWindow(outer, orient="horizontal")
        paned.pack(fill="both", expand=True, pady=(self.PAD, 0))

        left = ttk.Frame(paned)
        right = ttk.Frame(paned)
        paned.add(left, weight=1)
        paned.add(right, weight=3)

        ttk.Label(left, text="Art filters").pack(anchor="w")
        ttk.Entry(left, textvariable=self.search).pack(fill="x", pady=4)
        self.search.trace_add("write", lambda *a: self._fill_filter_list())
        listbox = ttk.Frame(left)
        listbox.pack(fill="both", expand=True)
        self.filter_list = tk.Listbox(listbox, exportselection=False,
                                      activestyle="dotbox")
        scroll = ttk.Scrollbar(listbox, orient="vertical",
                               command=self.filter_list.yview)
        self.filter_list.configure(yscrollcommand=scroll.set)
        self.filter_list.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.filter_list.bind("<<ListboxSelect>>", self._on_filter_select)

        ttk.Label(right, textvariable=self.header,
                  font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(right, textvariable=self.shared, foreground="#8a5a00",
                  wraplength=700).pack(anchor="w", pady=(2, 6))

        notebook = ttk.Notebook(right)
        notebook.pack(fill="both", expand=True)
        self._build_curve_tab(notebook)
        self._build_colour_tab(notebook)
        self._build_register_tab(notebook)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(self.PAD, 0))
        ttk.Button(bottom, text="Build firmware...", command=self._build_clicked).pack(side="left")
        ttk.Button(bottom, text="Verify...", command=self._verify_clicked).pack(
            side="left", padx=4)
        ttk.Label(bottom, textvariable=self.status, anchor="w").pack(
            side="left", fill="x", expand=True, padx=8)

    def _build_curve_tab(self, notebook):
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Tone curve")

        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Label(bar, text="Preset").pack(side="left")
        ttk.Combobox(bar, textvariable=self.preset, values=list(studio.PRESETS),
                     state="readonly", width=12).pack(side="left", padx=4)
        ttk.Button(bar, text="Apply preset", command=self.apply_preset).pack(side="left")
        ttk.Button(bar, text="Stock", command=self.load_stock_points).pack(
            side="left", padx=(12, 2))
        ttk.Button(bar, text="Linear", command=self.load_linear_points).pack(
            side="left", padx=2)
        ttk.Button(bar, text="Apply curve", command=self.apply_curve).pack(side="right")

        self.canvas = tk.Canvas(tab, background="white", highlightthickness=1,
                                highlightbackground="#bbbbbb", width=520, height=340)
        self.canvas.pack(fill="both", expand=True, pady=6)
        self.canvas.bind("<Configure>", lambda e: self.draw_curve())
        self.canvas.bind("<Button-1>", self._curve_down)
        self.canvas.bind("<B1-Motion>", self._curve_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        for seq in ("<Button-2>", "<Button-3>"):
            self.canvas.bind(seq, self._curve_remove)
        ttk.Label(tab, textvariable=self.stats).pack(anchor="w")
        ttk.Label(tab, text="Click to add a point, drag to shape it, right-click to "
                            "remove. Grey = stock, blue = edited.",
                  foreground="#666666").pack(anchor="w", pady=(2, 0))

    def _build_colour_tab(self, notebook):
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Colour & matrix")

        ttk.Label(tab, text="Colour parameters A / B  (visual meaning unproven)",
                  font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=0, columnspan=8, sticky="w")
        self.a_vars = [tk.StringVar() for _ in range(6)]
        self.b_vars = [tk.StringVar() for _ in range(6)]
        self.a_entries = []
        self.b_entries = []
        for row, (label, variables, entries) in enumerate(
                (("A", self.a_vars, self.a_entries),
                 ("B", self.b_vars, self.b_entries)), start=1):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=2)
            for i, var in enumerate(variables):
                entry = ttk.Entry(tab, textvariable=var, width=8)
                entry.grid(row=row, column=i + 1, padx=2, pady=2)
                entries.append(entry)

        ttk.Separator(tab, orient="horizontal").grid(
            row=3, column=0, columnspan=8, sticky="ew", pady=8)
        ttk.Label(tab, text="Colour matrix  (256 = 1.0, Pop Art only)",
                  font=("TkDefaultFont", 10, "bold")).grid(
            row=4, column=0, columnspan=8, sticky="w")
        self.m_vars = [tk.StringVar() for _ in range(9)]
        self.m_entries = []
        for i, var in enumerate(self.m_vars):
            entry = ttk.Entry(tab, textvariable=var, width=8)
            entry.grid(row=5 + i // 3, column=1 + i % 3, padx=2, pady=2)
            self.m_entries.append(entry)

        ttk.Button(tab, text="Apply values", command=self.apply_values).grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Label(tab, text="Values are written to the tables shown above; shared "
                            "tables change every filter that uses them.",
                  foreground="#666666", wraplength=620).grid(
            row=10, column=0, columnspan=8, sticky="w", pady=(6, 0))

    def _build_register_tab(self, notebook):
        tab = ttk.Frame(notebook, padding=6)
        notebook.add(tab, text="Registers")
        ttk.Label(tab, text="Register record words  (16 x 24-bit, experimental)",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        grid = ttk.Frame(tab)
        grid.pack(anchor="w", pady=6)
        self.r_vars = [tk.StringVar() for _ in range(16)]
        self.r_entries = []
        for i, var in enumerate(self.r_vars):
            entry = ttk.Entry(grid, textvariable=var, width=10)
            entry.grid(row=i // 8, column=i % 8, padx=2, pady=2)
            self.r_entries.append(entry)
        ttk.Button(tab, text="Apply values", command=self.apply_values).pack(anchor="w")
        ttk.Label(tab, text="Their visual meaning is not decoded. Hex (0x.. or "
                            "a-f digits) or decimal is accepted.",
                  foreground="#666666").pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------ sources

    def set_status(self, text):
        self.status.set(text)
        self.root.update_idletasks()

    def _browse_firmware(self):
        path = filedialog.askopenfilename(
            title="Choose the official 1.6 firmware",
            filetypes=[("Firmware", "*.BIN *.bin"), ("All files", "*")])
        if path:
            self.firmware_path.set(path)
            self._load_firmware()

    def _load_firmware(self):
        try:
            self.blocks = studio.load_blocks(self.firmware_path.get())
            self.main = self.blocks[0]["plain"]
        except SystemExit as exc:
            self.blocks = self.main = None
            messagebox.showerror("Art Filter Studio", str(exc.code or exc))
            self.set_status("firmware not loaded")
            self._fill_filter_list()
            return
        self.set_status("firmware version %#06x" % studio.version_of(self.blocks))
        self._fill_filter_list()
        if self.current is not None:
            self._select_key(self.current)

    def _load_config(self):
        try:
            self.cfg = studio.load_config(self.config_path.get())
        except Exception as exc:  # bad JSON or unknown filter
            messagebox.showerror("Art Filter Studio", "cannot load %s: %s"
                                 % (self.config_path.get(), exc))
            self.cfg = {}
        self.set_status("%d filter edit(s) in %s"
                        % (len(self.cfg), self.config_path.get()))
        if self.current is not None:
            self._select_key(self.current)

    def _save_config(self, quiet=False):
        try:
            studio.save_config(self.config_path.get(), self.cfg)
        except OSError as exc:
            messagebox.showerror("Art Filter Studio", "cannot save: %s" % exc)
            return
        if not quiet:
            self.set_status("saved %s" % self.config_path.get())

    # ------------------------------------------------------------ filters

    def _fill_filter_list(self):
        query = self.search.get().strip().lower()
        self.filter_list.delete(0, "end")
        self.list_keys = []
        for k in pas.all_keys():
            title = pas.title(k)
            if query and query not in title.lower() and query not in studio.key_name(k):
                continue
            self.filter_list.insert("end", title)
            self.list_keys.append(k)

    def _on_filter_select(self, event=None):
        selection = self.filter_list.curselection()
        if not selection:
            return
        self._select_key(self.list_keys[selection[0]])

    def _select_key(self, k):
        self.current = k
        self.header.set("%s    %s" % (pas.title(k), pas.key_str(k)))
        self._update_shared(k)

        spec = self.cfg.get(k, {})
        self.curve_editable = pas.curve_table(k) is not None
        if self.curve_editable:
            if "curve" in spec:
                self.points = self._sample_points(spec["curve"])
            else:
                self.points = self._sample_points(
                    pas.curve_values(self.main, pas.curve_table(k)))
        else:
            self.points = [[0, 0], [255, 255]]
        self.draw_curve()

        if afd.A.get(k) == "zero":
            a_vals, b_vals = None, None
        else:
            a_addr, b_addr = pas.a_tables(k)
            a_vals = spec.get("colour_a") or pas.a_values(self.main, a_addr)
            b_vals = spec.get("colour_b") or pas.a_values(self.main, b_addr)
        self._fill_vars(self.a_vars, a_vals)
        self._fill_vars(self.b_vars, b_vals)
        for entry in self.a_entries + self.b_entries:
            entry.configure(state="disabled" if a_vals is None else "normal")

        m_addr = pas.matrix_table(k)
        m_vals = spec.get("matrix") or (
            pas.matrix_values(self.main, m_addr) if m_addr is not None else None)
        self._fill_vars(self.m_vars, m_vals)
        for entry in self.m_entries:
            entry.configure(state="disabled" if m_addr is None else "normal")

        rec = pas.register_record(k)
        r_vals = spec.get("register_words") or (
            pas.register_words(self.main, rec) if rec is not None else None)
        self._fill_vars(self.r_vars, r_vals)
        for entry in self.r_entries:
            entry.configure(state="disabled" if rec is None else "normal")

    def _update_shared(self, k):
        notes = []
        for field in ("curve", "colour_a", "colour_b", "matrix", "register_words"):
            users = studio.table_users(field, k)
            if not users:
                continue
            names = ", ".join(pas.title(u) for u in users[:4])
            if len(users) > 4:
                names += ", ... (%d more)" % (len(users) - 4)
            notes.append("%s shared with %s" % (studio.FIELD_LABEL[field], names))
        self.shared.set(" | ".join(notes))

    @staticmethod
    def _fill_vars(variables, values):
        for i, var in enumerate(variables):
            var.set("" if values is None else str(values[i]))

    # ------------------------------------------------------------ curve

    def _sample_points(self, values, n=SAMPLES):
        points = []
        for i in range(n):
            x = int(round(i * 255.0 / (n - 1)))
            y = int(round(values[x] * 255.0 / 1023.0))
            points.append([x, max(0, min(255, y))])
        return points

    def _plot_rect(self):
        width = max(self.canvas.winfo_width(), 240)
        height = max(self.canvas.winfo_height(), 180)
        return self.MARGIN, 14, width - 14, height - self.MARGIN

    def _data_to_canvas(self, x, y):
        x0, y0, x1, y1 = self._plot_rect()
        return (x0 + x / 255.0 * (x1 - x0),
                y1 - y / 255.0 * (y1 - y0))

    def _canvas_to_data(self, cx, cy):
        x0, y0, x1, y1 = self._plot_rect()
        x = (cx - x0) / float(x1 - x0) * 255.0
        y = (y1 - cy) / float(y1 - y0) * 255.0
        return (max(0, min(255, int(round(x)))),
                max(0, min(255, int(round(y)))))

    def values_from_points(self):
        text = " ".join("%d:%d" % (p[0], p[1]) for p in self.points)
        return modcore.curve_from_points(modcore.parse_curve_points(text))

    def draw_curve(self):
        canvas = self.canvas
        canvas.delete("all")
        x0, y0, x1, y1 = self._plot_rect()
        for i in range(0, 256, 32):
            cx, _ = self._data_to_canvas(i, 0)
            canvas.create_line(cx, y0, cx, y1, fill="#eeeeee")
            _, cy = self._data_to_canvas(0, i)
            canvas.create_line(x0, cy, x1, cy, fill="#eeeeee")
        canvas.create_text(x0 - 6, y1, text="0", anchor="e", fill="#888888")
        canvas.create_text(x0 - 6, y0, text="255", anchor="e", fill="#888888")
        canvas.create_text(x1, y1 + 8, text="255", anchor="e", fill="#888888")

        if self.main is not None and self.current is not None:
            addr = pas.curve_table(self.current)
            if addr is not None:
                self._draw_values(pas.curve_values(self.main, addr), "#999999")
        values = self.values_from_points()
        self._draw_values(values, "#1f6feb")
        for point in self.points:
            cx, cy = self._data_to_canvas(*point)
            canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="white",
                               outline="#1f6feb", width=2)
        note = "" if self.curve_editable else "   (conditional curve - not editable)"
        self.stats.set("edited  " + studio.curve_summary(values) + note)

    def _draw_values(self, values, colour):
        coords = []
        for i, value in enumerate(values):
            cx, cy = self._data_to_canvas(i, value * 255.0 / 1023.0)
            coords.extend((cx, cy))
        self.canvas.create_line(*coords, fill=colour, width=2)

    def _nearest_point(self, cx, cy):
        for i, point in enumerate(self.points):
            px, py = self._data_to_canvas(*point)
            if (px - cx) ** 2 + (py - cy) ** 2 <= 81:
                return i
        return None

    def _curve_down(self, event):
        if not self.curve_editable:
            return
        index = self._nearest_point(event.x, event.y)
        if index is None:
            point = list(self._canvas_to_data(event.x, event.y))
            self.points.append(point)
            self.points.sort()
            index = self.points.index(point)
        self.drag = index
        self.draw_curve()

    def _curve_drag(self, event):
        if self.drag is None or not self.curve_editable:
            return
        x, y = self._canvas_to_data(event.x, event.y)
        point = self.points[self.drag]
        if self.drag == 0:
            x = 0
        elif self.drag == len(self.points) - 1:
            x = 255
        else:
            x = max(self.points[self.drag - 1][0] + 1,
                    min(self.points[self.drag + 1][0] - 1, x))
        point[0], point[1] = x, y
        self.draw_curve()

    def _curve_remove(self, event):
        if not self.curve_editable:
            return
        index = self._nearest_point(event.x, event.y)
        if index is None or index in (0, len(self.points) - 1):
            return
        del self.points[index]
        self.draw_curve()

    def load_stock_points(self):
        if not self.curve_editable:
            return
        self.points = self._sample_points(
            pas.curve_values(self.main, pas.curve_table(self.current)))
        self.draw_curve()

    def load_linear_points(self):
        self.points = [[0, 0], [255, 255]]
        self.draw_curve()

    def apply_preset(self):
        if not self.curve_editable:
            return
        self.points = [[int(x), int(y)] for x, y in
                       (p.split(":") for p in studio.PRESETS[self.preset.get()][0].split())]
        self.draw_curve()

    def apply_curve(self):
        if not self.curve_editable:
            return
        try:
            studio.set_field(self.cfg, self.current, "curve", self.values_from_points())
        except SystemExit as exc:
            messagebox.showerror("Art Filter Studio", str(exc.code or exc))
            return
        self._save_config(quiet=True)
        self.set_status("curve applied to %s" % pas.title(self.current))

    # ------------------------------------------------------------ values

    def apply_values(self):
        if self.current is None:
            return
        k = self.current
        try:
            if pas.matrix_table(k) is not None:
                studio.set_field(self.cfg, k, "matrix",
                                 [int(v.get()) for v in self.m_vars])
            if afd.A.get(k) != "zero":
                studio.set_field(self.cfg, k, "colour_a",
                                 [int(v.get()) for v in self.a_vars])
                studio.set_field(self.cfg, k, "colour_b",
                                 [int(v.get()) for v in self.b_vars])
            if pas.register_record(k) is not None:
                studio.set_field(self.cfg, k, "register_words",
                                 [parse_word(v.get()) for v in self.r_vars])
        except (SystemExit, ValueError) as exc:
            message = exc.code if isinstance(exc, SystemExit) else exc
            messagebox.showerror("Art Filter Studio", str(message))
            return
        self._save_config(quiet=True)
        self.set_status("values applied to %s" % pas.title(k))

    # ------------------------------------------------------------ build

    def build_to(self, out):
        self._save_config(quiet=True)
        if not self.cfg:
            raise SystemExit("no edits yet - shape a curve or apply values first")
        return studio.build_firmware(self.firmware_path.get(), self.cfg, out, None)

    def verify_file(self, path):
        blocks = studio.load_blocks(path)
        main = blocks[0]["plain"]
        bad = []
        for k in sorted(self.cfg, key=studio.sort_key):
            for field, expected in self.cfg[k].items():
                if studio.read_field(main, k, field) != expected:
                    bad.append((pas.title(k), studio.FIELD_LABEL[field]))
        return bad

    def _build_clicked(self):
        out = filedialog.asksaveasfilename(
            title="Save the built firmware",
            initialdir="build", initialfile="E1399999_ArtStudio.BIN",
            defaultextension=".BIN",
            filetypes=[("Firmware", "*.BIN"), ("All files", "*")])
        if not out:
            return
        try:
            self.set_status("building...")
            sha, version = self.build_to(out)
        except SystemExit as exc:
            messagebox.showerror("Build failed", str(exc.code or exc))
            self.set_status("build failed")
            return
        self.set_status("built %s" % out)
        messagebox.showinfo(
            "Build finished",
            "Wrote %s\nversion %#06x\nsha256 %s\n\nUnofficial firmware: "
            "flash at your own risk. Nothing here has been camera-tested."
            % (out, version, sha))

    def _verify_clicked(self):
        path = filedialog.askopenfilename(
            title="Choose a built firmware",
            filetypes=[("Firmware", "*.BIN *.bin"), ("All files", "*")])
        if not path:
            return
        try:
            bad = self.verify_file(path)
        except SystemExit as exc:
            messagebox.showerror("Verify failed", str(exc.code or exc))
            return
        if bad:
            messagebox.showerror("Verify failed", "%d check(s) failed:\n%s" % (
                len(bad), "\n".join("%s - %s" % item for item in bad)))
            self.set_status("verify failed")
        else:
            messagebox.showinfo("Verify", "All edits are present in %s" % path)
            self.set_status("verified %s" % path)

    def _close(self):
        try:
            self._save_config(quiet=True)
        except Exception:
            pass
        self.root.destroy()


def launch(firmware=studio.STOCK_FIRMWARE, config=studio.DEFAULT_CONFIG):
    root = tk.Tk()
    ArtStudioApp(root, firmware, config)
    root.mainloop()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Art Filter Studio GUI")
    parser.add_argument("--firmware", default=studio.STOCK_FIRMWARE)
    parser.add_argument("--config", default=studio.DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    launch(args.firmware, args.config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
