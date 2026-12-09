#!/usr/bin/env python3
"""E-M1 Mark III mod builder.

Downloads the official E-M1 Mark III firmware 1.6 from OM Digital Solutions' update server, lets you
pick mods and writes E1399999.BIN for the camera's card updater. Nothing of OM's firmware is stored
in this program: the mods are edit lists (builder/mods.json) applied to your own download.

  python3 builder/em1iii_builder.py                    window
  python3 builder/em1iii_builder.py --list             list the mods
  python3 builder/em1iii_builder.py --cli --mods panorama,hhrs_flash [--out DIR] [--version 1.601]
                                    [--stock FILE] [--frame-width 3] [--underwater-tint 0..4]
                                    [--menu-colour "#RRGGBB"] [--lv-overlay 25|50|75]
                                    [--owner-text "NAME PHONE"]
                                    [--curve1 "0:30 128:128 255:235"] [--curve2 ...]   Gradation Custom1/2 curves (in:out, 0-255)
                                                       no window ('--mods all' / '--mods none')

Needs Python 3.8+ and the lz4 package (pip install lz4). The window needs tkinter.
UNOFFICIAL. Flashing modified firmware is at your own risk.
"""
import json
import os
import queue
import sys
import threading
import traceback

# packaged app (PyInstaller): data files and the tools modules sit in sys._MEIPASS
HERE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

APP = "E-M1 Mark III mod builder"
PACK = os.path.join(HERE, "mods.json")
DATA_DIR = os.path.join(os.path.expanduser("~"), ".em1iii-mod-builder")
SETTINGS = os.path.join(DATA_DIR, "settings.json")

INSTALL = """How to install
1. Charge the battery fully.
2. Copy E1399999.BIN to the SD card as DCOLYMP/E1399999.BIN (a folder named DCOLYMP at the top level of the card, next to DCIM). It must be the only E139....BIN file on the card.
3. With the camera off, hold OK and switch it on to start the card update. Wait until the light stops (it may blink or simply go out), then switch the camera off and on.
4. Delete DCOLYMP/E1399999.BIN from the card afterwards.
To go back to stock, build with no mods ticked and install that file the same way."""


def missing_dependency():
    try:
        import lz4.block  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        return "lz4 or Pillow is missing. Install them with:  %s -m pip install lz4 pillow" % os.path.basename(sys.executable)
    return None


def reveal(path):
    """Show the built file in Finder (macOS) or the folder in the file manager."""
    import subprocess
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    except OSError:
        pass


def load_settings():
    try:
        with open(SETTINGS) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_settings(s):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS, "w") as fh:
        json.dump(s, fh, indent=1)


VERSION = "1.601"   # fixed firmware version written to every build


def stock_path(s):
    return s.get("stock") or os.path.join(DATA_DIR, "OLY_E_139_1600_0000_0000.BIN")


def read_stock(path):
    import modcore
    with open(path, "rb") as fh:
        data = fh.read()
    modcore.verify_stock(data)
    return data


def do_build(stock, pack, selected, version_text, out_dir, log, options=None):
    import modcore
    ver = modcore.bcd_version(version_text)
    log("Building version %s with %d mod(s)..." % (version_text, len(selected)))
    data = modcore.build(stock, pack, selected, ver, log=log, options=options)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, modcore.CARD_NAME)
    with open(dst + ".part", "wb") as fh:
        fh.write(data)
    os.replace(dst + ".part", dst)
    with open(os.path.join(out_dir, "E1399999_mods.txt"), "w") as fh:
        fh.write("Built by %s\nBase: official %s\nVersion: %s\nMods:\n" % (APP, modcore.STOCK_NAME, version_text))
        for m in pack["mods"]:
            if m["id"] in selected:
                opts = (options or {}).get(m["id"], {})
                extra = "".join(", %s %s" % (m["options"][k]["label"],
                                             dict(m["options"][k].get("choices", [])).get(v, v)) for k, v in opts.items())
                fh.write("  - %s%s  (%s)\n" % (m["title"], extra, m["camera"]))
        if not selected:
            fh.write("  (none: stock 1.6)\n")
        import hashlib
        fh.write("sha256: %s\n\n%s\n" % (hashlib.sha256(data).hexdigest(), INSTALL))
    log("Wrote %s" % dst)
    return dst


# ---------------------------------------------------------------- command line

def cli(argv):
    import modcore
    err = missing_dependency()
    if err:
        print(err)
        return 1
    pack = modcore.load_pack(PACK)
    ids = [m["id"] for m in pack["mods"]]
    if "--list" in argv:
        for m in pack["mods"]:
            req = ("  needs: " + ", ".join(m["requires"])) if m["requires"] else ""
            print("%-15s %s\n%17s%s\n%17s%s%s" % (m["id"], m["title"], "", m["description"], "", m["camera"], req))
        return 0
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d   # noqa: E731
    s = load_settings()
    sel = arg("--mods", "")
    selected = set(ids) if sel == "all" else set() if sel in ("", "none") else set(sel.split(","))
    unknown = selected - set(ids)
    if unknown:
        print("unknown mod(s): %s  (see --list)" % ", ".join(sorted(unknown)))
        return 1
    path = arg("--stock") or stock_path(s)
    try:
        if not os.path.exists(path):
            print("Downloading the official firmware from OM Digital Solutions...")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            last = [-1]

            def prog(done, total):
                p = done * 100 // max(total, 1)
                if p // 10 != last[0]:
                    last[0] = p // 10
                    print("  %d%%" % p)
            modcore.download_stock(path, prog)
        stock = read_stock(path)
        version = arg("--version") or VERSION
        options = {}
        if arg("--frame-width"):
            options["white_frame"] = {"width_pct": float(arg("--frame-width"))}
        if arg("--underwater-tint"):
            options["underwater_mono"] = {"tint": int(arg("--underwater-tint"))}
        if arg("--menu-colour"):
            options["menu_colour"] = {"colour": arg("--menu-colour")}
        if arg("--lv-overlay"):
            options["lv_overlay_alpha"] = {"level": arg("--lv-overlay")}
        if arg("--owner-text"):
            options["owner_title"] = {"text": arg("--owner-text")}
        for i in (1, 2):
            if arg("--curve%d" % i):
                options.setdefault("art_gradation", {})["curve%d" % i] = arg("--curve%d" % i)
        do_build(stock, pack, selected, version, arg("--out", os.getcwd()), print, options)
    except (modcore.BuildError, OSError) as e:
        print("error:", e)
        return 1
    if not arg("--stock"):
        s["stock"] = path
    save_settings(s)
    print("\n" + INSTALL)
    return 0


# ---------------------------------------------------------------- window

PREVIEW_W, PREVIEW_H = 300, 240


def preview_test_image():
    """Built-in preview for the curve editor: a gray ramp, a colour ramp and tone patches.
    The editor can load any photo instead."""
    import colorsys
    from PIL import Image, ImageDraw
    w, h = 320, 256
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    top, band = int(h * 0.55), int(h * 0.15)
    for x in range(w):                                   # smooth gray ramp, black to white
        v = round(x * 255 / (w - 1))
        d.line([(x, 0), (x, top)], fill=(v, v, v))
    for x in range(w):                                   # colour ramp
        r, g, b = colorsys.hsv_to_rgb(x / (w - 1), 1, 1)
        d.line([(x, top), (x, top + band)],
               fill=(round(r * 255), round(g * 255), round(b * 255)))
    patches = [(16, 16, 16), (64, 48, 40), (128, 90, 70), (200, 155, 125), (238, 208, 182),
               (140, 30, 30), (30, 110, 50), (35, 60, 140), (225, 185, 40), (242, 242, 242)]
    n = len(patches)
    for i, col in enumerate(patches):                    # tone / colour patches
        d.rectangle([i * w // n, top + band, (i + 1) * w // n - 1, h], fill=col)
    return img


def curve_editor(root, var, title):
    """Tone curve editor: drag points, double-click to add, right-click to remove. Writes 'in:out' points
    (0-255) into VAR; the camera gets the smooth curve through them (tools/modcore.py)."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import modcore
    from PIL import Image, ImageTk
    S, P = 512, 24                       # canvas size, margin
    win = tk.Toplevel(root)
    win.title(title)
    try:
        pts = modcore.parse_curve_points(var.get())
    except Exception:
        pts = [(0, 0), (255, 255)]
    pts = [list(p) for p in pts]
    body = ttk.Frame(win)
    body.pack(padx=8, pady=8)
    cv = tk.Canvas(body, width=S + 2 * P, height=S + 2 * P, bg=PALETTE.get("field", "white"))
    cv.pack(side="left")
    side = ttk.Frame(body)
    side.pack(side="left", fill="both", padx=(10, 0))
    ttk.Label(side, text="Preview").pack(anchor="w")
    img_label = tk.Label(side, bd=0, bg=PALETTE.get("log", "#000"))
    img_label.pack(pady=(4, 6))
    info = ttk.Label(win, text="")
    info.pack()
    sx = lambda x: P + x * S / 255.0                 # noqa: E731
    sy = lambda y: P + S - y * S / 255.0             # noqa: E731
    vx = lambda X: max(0, min(255, round((X - P) * 255.0 / S)))      # noqa: E731
    vy = lambda Y: max(0, min(255, round((P + S - Y) * 255.0 / S)))  # noqa: E731
    drag = {"i": None}
    base = preview_test_image()
    base.thumbnail((PREVIEW_W, PREVIEW_H))
    preview = {"base": base, "photo": None, "job": None}
    show_original = tk.BooleanVar(value=False)

    def preview_lut():
        pts.sort()
        return [min(255, round(v * 255 / 1023)) for v in modcore.curve_from_points([tuple(p) for p in pts])]

    def show_preview():
        if preview["job"] is not None:
            try:
                win.after_cancel(preview["job"])
            except Exception:
                pass
            preview["job"] = None
        if not img_label.winfo_exists():
            return
        im = preview["base"]
        if not show_original.get():
            im = im.point(preview_lut() * 3)
        preview["photo"] = ImageTk.PhotoImage(im)
        img_label.configure(image=preview["photo"])

    def queue_preview():
        if preview["job"] is None:
            preview["job"] = win.after(30, show_preview)

    def choose_image():
        path = filedialog.askopenfilename(
            parent=win, title="Preview image",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.gif *.webp *.tif *.tiff"),
                       ("All files", "*")])
        if not path:
            return
        try:
            im = Image.open(path).convert("RGB")
        except Exception as e:
            messagebox.showerror(title, "Cannot open that image:\n%s" % e, parent=win)
            return
        im.thumbnail((PREVIEW_W, PREVIEW_H))
        preview["base"] = im
        show_preview()

    ttk.Button(side, text="Choose image…", command=choose_image).pack(fill="x")
    ttk.Checkbutton(side, text="Show original", variable=show_original,
                    command=show_preview).pack(anchor="w", pady=(6, 0))
    ttk.Label(side, text="The preview follows the curve\nas you drag points.",
              foreground=PALETTE.get("muted", "#666"), justify="left").pack(anchor="w", pady=(6, 0))

    def draw():
        cv.delete("all")
        for k in range(5):
            g = k * 255 / 4
            cv.create_line(sx(g), sy(0), sx(g), sy(255), fill="#ddd")
            cv.create_line(sx(0), sy(g), sx(255), sy(g), fill="#ddd")
        cv.create_line(sx(0), sy(0), sx(255), sy(255), fill="#bbb", dash=(3, 3))
        pts.sort()
        curve = modcore.curve_from_points([tuple(p) for p in pts])
        cv.create_line(*[c for x in range(256) for c in (sx(x), sy(curve[x] * 255 / 1023.0))], fill="#0a5", width=2)
        for x, y in pts:
            cv.create_oval(sx(x) - 5, sy(y) - 5, sx(x) + 5, sy(y) + 5, fill="#06c", outline="")
        info.config(text="  ".join("%d:%d" % tuple(p) for p in pts) +
                    "     drag points, double-click adds, right-click removes")
        queue_preview()

    def nearest(e):
        best = None
        for i, (x, y) in enumerate(pts):
            d = (sx(x) - e.x) ** 2 + (sy(y) - e.y) ** 2
            if d < 100 and (best is None or d < best[0]):
                best = (d, i)
        return None if best is None else best[1]

    def press(e):
        drag["i"] = nearest(e)

    def move(e):
        i = drag["i"]
        if i is None:
            return
        x, y = vx(e.x), vy(e.y)
        if pts[i][0] in (0, 255):          # end points move up and down only
            x = pts[i][0]
        elif any(j != i and p[0] == x for j, p in enumerate(pts)):
            return
        pts[i][:] = [x, y]
        draw()

    def add(e):
        x, y = vx(e.x), vy(e.y)
        if all(p[0] != x for p in pts):
            pts.append([x, y])
            draw()

    def remove(e):
        i = nearest(e)
        if i is not None and pts[i][0] not in (0, 255):
            del pts[i]
            draw()

    cv.bind("<ButtonPress-1>", press)
    cv.bind("<B1-Motion>", move)
    cv.bind("<ButtonRelease-1>", lambda e: drag.update(i=None))
    cv.bind("<Double-Button-1>", add)
    cv.bind("<Button-3>", remove)
    cv.bind("<Button-2>", remove)
    presets = {"Straight (no change)": [(0, 0), (255, 255)],
               "Soft contrast": [(0, 0), (64, 56), (192, 200), (255, 255)],
               "Strong contrast": [(0, 0), (64, 40), (192, 215), (255, 255)],
               "Faded (lifted blacks)": [(0, 32), (128, 128), (255, 240)],
               "Washed out, flat": [(0, 40), (64, 82), (192, 186), (255, 225)]}
    bar = ttk.Frame(win)
    bar.pack(fill="x", padx=8, pady=(0, 8))
    pv = tk.StringVar(value="Presets...")

    def preset(*_):
        if pv.get() in presets:
            pts[:] = [list(p) for p in presets[pv.get()]]
            draw()
    ttk.Combobox(bar, textvariable=pv, values=list(presets), state="readonly", width=22).pack(side="left")
    pv.trace_add("write", preset)

    def ok():
        pts.sort()
        var.set("" if pts == [[0, 0], [255, 255]] else " ".join("%d:%d" % tuple(p) for p in pts))
        win.destroy()
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right")
    ttk.Button(bar, text="OK", command=ok).pack(side="right", padx=6)
    draw()
    show_preview()
    win.transient(root)
    win.grab_set()


def system_dark():
    """Best-effort OS light/dark detection (macOS, Windows, common Linux desktops)."""
    try:
        if sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                 capture_output=True, text=True, timeout=2).stdout.strip().lower()
            return out == "dark"
        if sys.platform.startswith("win"):
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
        import subprocess
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                             capture_output=True, text=True, timeout=2).stdout.strip().lower()
        return "dark" in out
    except Exception:
        return False


PALETTE = {}


def palette_for(dark):
    if dark:
        return dict(bg="#141824", card="#1c2230", border="#2b3446", text="#e8ecf5",
                    muted="#9aa6bf", accent="#7c83ff", accent_active="#6873f0",
                    accent_text="#0b1020", success="#5bd68b", warn="#ffcc66",
                    error="#ff8080", log="#151b28", field="#232b3a", field_border="#3a465d")
    return dict(bg="#f4f6fb", card="#ffffff", border="#dfe4ee", text="#1c2333",
                muted="#64708a", accent="#4f46e5", accent_active="#4338ca",
                accent_text="#ffffff", success="#0f9d58", warn="#b26a00",
                error="#c62828", log="#fbfcfe", field="#ffffff", field_border="#cbd3e1")


def apply_theme(root):
    """One consistent, themeable look on macOS and Windows (ttk 'clam')."""
    import tkinter as tk
    from tkinter import ttk
    p = palette_for(system_dark())
    PALETTE.update(p)
    root.configure(bg=p["bg"])
    try:
        root.tk_setPalette(background=p["bg"], foreground=p["text"],
                           activeBackground=p["border"], activeForeground=p["text"],
                           selectBackground=p["accent"], selectForeground=p["accent_text"])
    except Exception:
        pass
    st = ttk.Style()
    names = st.theme_names()
    st.theme_use("clam" if "clam" in names else st.theme_use())
    font = ("Segoe UI", 10) if sys.platform.startswith("win") else ("Helvetica", 11)
    heading = (("Segoe UI Semibold", 20) if sys.platform.startswith("win")
               else ("Helvetica", 19, "bold"))
    title = (("Segoe UI Semibold", 12) if sys.platform.startswith("win")
             else ("Helvetica", 12, "bold"))
    small = (("Segoe UI Semibold", 10) if sys.platform.startswith("win")
             else ("Helvetica", 10, "bold"))
    st.configure(".", font=font, background=p["bg"], foreground=p["text"],
                 fieldbackground=p["field"], bordercolor=p["border"],
                 lightcolor=p["border"], darkcolor=p["border"], troughcolor=p["border"])
    st.configure("Root.TFrame", background=p["bg"])
    st.configure("Card.TFrame", background=p["card"])
    st.configure("H1.TLabel", background=p["bg"], foreground=p["text"], font=heading)
    st.configure("Sub.TLabel", background=p["bg"], foreground=p["muted"], font=font)
    st.configure("Warn.TLabel", background=p["bg"], foreground=p["warn"], font=font)
    st.configure("Badge.TLabel", background=p["accent"], foreground=p["accent_text"],
                 font=font, padding=(8, 3))
    st.configure("Card.TLabel", background=p["card"], foreground=p["text"], font=font)
    st.configure("CardTitle.TLabel", background=p["card"], foreground=p["text"], font=title)
    st.configure("CardMuted.TLabel", background=p["card"], foreground=p["muted"], font=font)
    st.configure("Count.TLabel", background=p["card"], foreground=p["accent"], font=small)
    st.configure("Card.TCheckbutton", background=p["card"], foreground=p["text"],
                 indicatorcolor=p["field"], bordercolor=p["field_border"],
                 lightcolor=p["card"], darkcolor=p["card"], focuscolor=p["card"])
    st.map("Card.TCheckbutton",
           indicatorcolor=[("selected", p["accent"]), ("pressed", p["accent_active"])],
           background=[("active", p["card"])], lightcolor=[("active", p["card"])])
    st.configure("TButton", background=p["card"], foreground=p["text"],
                 bordercolor=p["field_border"], lightcolor=p["card"], darkcolor=p["card"],
                 padding=(10, 6), font=font)
    st.map("TButton", background=[("active", p["border"]), ("disabled", p["card"])])
    st.configure("Accent.TButton", background=p["accent"], foreground=p["accent_text"],
                 borderwidth=0, focusthickness=0, focuscolor=p["accent"],
                 padding=(12, 7), font=small)
    st.map("Accent.TButton", background=[("active", p["accent_active"]), ("disabled", p["border"])],
           foreground=[("disabled", p["muted"])])
    st.configure("TEntry", fieldbackground=p["field"], foreground=p["text"],
                 insertcolor=p["text"], bordercolor=p["field_border"],
                 lightcolor=p["field_border"], darkcolor=p["field_border"])
    st.configure("TCombobox", fieldbackground=p["field"], foreground=p["text"],
                 selectbackground=p["accent"], selectforeground=p["accent_text"],
                 bordercolor=p["field_border"], lightcolor=p["field_border"],
                 darkcolor=p["field_border"])
    st.configure("TSpinbox", fieldbackground=p["field"], foreground=p["text"],
                 bordercolor=p["field_border"], lightcolor=p["field_border"],
                 darkcolor=p["field_border"])
    st.configure("Accent.Horizontal.TProgressbar", background=p["accent"],
                 troughcolor=p["border"], bordercolor=p["border"],
                 lightcolor=p["accent"], darkcolor=p["accent"])
    st.configure("Card.Vertical.TScrollbar", background=p["border"], troughcolor=p["card"],
                 bordercolor=p["card"], arrowcolor=p["muted"],
                 lightcolor=p["card"], darkcolor=p["card"])
    return p


def gui():
    import tkinter as tk
    from tkinter import colorchooser, filedialog, messagebox, ttk
    import modcore

    root = tk.Tk()
    root.title(APP)
    root.minsize(980, 660)
    p = apply_theme(root)
    s = load_settings()
    pack = modcore.load_pack(PACK)
    events = queue.Queue()
    state = {"stock": None, "busy": False}

    def pick_colour(var, swatch=None):
        _rgb, hx = colorchooser.askcolor(color=var.get().strip() or None, parent=root)
        if hx:
            var.set(hx.upper())
            if swatch is not None:
                swatch.configure(background=hx)

    class Switch(tk.Canvas):
        """A small iOS-style switch bound to a BooleanVar."""

        def __init__(self, parent, var, bg, command=None, width=34, height=20, enabled=True):
            super().__init__(parent, width=width, height=height, bg=bg,
                             highlightthickness=0, bd=0,
                             cursor="hand2" if enabled else "arrow")
            self.var, self.command, self.enabled = var, command, enabled
            self.w, self.h = width, height
            self._draw()
            if enabled:
                self.bind("<Button-1>", self._toggle)
            var.trace_add("write", lambda *_: self._draw())

        def _draw(self):
            on = bool(self.var.get())
            track = (p["accent"] if on else p["field_border"]) if self.enabled else p["border"]
            knob = p["accent_text"] if on else p["muted"]
            self.delete("all")
            self.create_oval(0, 0, self.h, self.h, fill=track, outline=track)
            self.create_oval(self.w - self.h, 0, self.w, self.h, fill=track, outline=track)
            self.create_rectangle(self.h / 2, 0, self.w - self.h / 2, self.h, fill=track, outline=track)
            kx = self.w - self.h + 3 if on else 3
            self.create_oval(kx, 3, kx + self.h - 6, self.h - 3, fill=knob, outline="")

        def _toggle(self, _e):
            self.var.set(not self.var.get())
            if self.command:
                self.command()

    # ------------------------------------------------------------- top bar
    top = ttk.Frame(root, style="Card.TFrame", padding=(16, 10))
    top.pack(fill="x")
    tk.Frame(root, bg=p["border"], height=1).pack(fill="x")

    big = ("Segoe UI Semibold", 15) if sys.platform.startswith("win") else ("Helvetica", 15, "bold")
    ttk.Label(top, text="Mod Builder", style="CardTitle.TLabel", font=big).pack(side="left")
    ttk.Label(top, text="E-M1 III", style="CardMuted.TLabel").pack(side="left", padx=(8, 0))

    qvar = tk.StringVar(value="Search mods")
    qent = ttk.Entry(top, textvariable=qvar, width=24)
    try:
        qent.configure(foreground=p["muted"])
    except tk.TclError:
        pass
    qent.pack(side="left", padx=(22, 0))

    fw_label = ttk.Label(top, text="", style="CardMuted.TLabel")
    fw_label.pack(side="right", padx=(12, 0))
    b_pick = ttk.Button(top, text="File…", style="TButton")
    b_pick.pack(side="right", padx=(6, 0))
    b_dl = ttk.Button(top, text="Download", style="TButton")
    b_dl.pack(side="right")

    bar = ttk.Progressbar(root, mode="determinate", style="Accent.Horizontal.TProgressbar")
    bar.pack(fill="x")

    # ------------------------------------------------------------- main
    main = ttk.Frame(root, style="Root.TFrame", padding=(16, 12))
    main.pack(fill="both", expand=True)
    main.columnconfigure(0, weight=1)
    main.columnconfigure(1, minsize=372, weight=0)
    main.rowconfigure(0, weight=1)
    left = ttk.Frame(main, style="Root.TFrame")
    left.grid(row=0, column=0, sticky="nsew")
    right = ttk.Frame(main, style="Root.TFrame")
    right.grid(row=0, column=1, sticky="nsew", padx=(14, 0))

    lh = ttk.Frame(left, style="Root.TFrame")
    lh.pack(fill="x", pady=(0, 8))
    ttk.Label(lh, text="Mods", style="H1.TLabel").pack(side="left")
    count = ttk.Label(lh, text="", style="Sub.TLabel")
    count.pack(side="left", padx=(10, 0), pady=(6, 0))
    ttk.Button(lh, text="Select none", style="TButton",
               command=lambda: set_all(False)).pack(side="right")
    ttk.Button(lh, text="Select all", style="TButton",
               command=lambda: set_all(True)).pack(side="right", padx=(0, 6))

    canvas = tk.Canvas(left, bg=p["bg"], highlightthickness=0)
    sb = ttk.Scrollbar(left, orient="vertical", command=canvas.yview,
                       style="Card.Vertical.TScrollbar")
    inner = ttk.Frame(canvas, style="Root.TFrame")
    win = canvas.create_window((0, 0), window=inner, anchor="nw")
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    inner.columnconfigure(0, weight=1)
    inner.columnconfigure(1, weight=1)

    def wheel(e):
        if e.widget.winfo_class() in ("Entry", "TEntry", "TSpinbox", "Spinbox", "TCombobox", "Text"):
            return
        step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
        canvas.yview_scroll(step * (1 if abs(getattr(e, "delta", 0)) < 120 else abs(e.delta) // 120), "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        canvas.bind_all(seq, wheel)

    chosen = set(s.get("mods", []))
    vars_ = {}
    cards = {}
    by_id = {m["id"]: m for m in pack["mods"]}
    unavailable = {m["id"] for m in pack["mods"]
                   if m.get("generator") and m["generator"] not in modcore.GENERATORS}
    active = {"id": next((m["id"] for m in pack["mods"] if m["id"] in chosen), pack["mods"][0]["id"])}
    dvar = tk.BooleanVar(value=False)

    def update_count():
        count.config(text="%d of %d on" % (sum(v.get() for v in vars_.values()), len(pack["mods"])))

    def toggled(mid):
        if vars_[mid].get():
            for r in by_id[mid]["requires"]:
                if r not in unavailable:
                    vars_[r].set(True)
            for c in by_id[mid].get("conflicts", []):
                if c in vars_:
                    vars_[c].set(False)
            for m in pack["mods"]:
                if mid in m.get("conflicts", []):
                    vars_[m["id"]].set(False)
        else:
            for m in pack["mods"]:
                if mid in m["requires"]:
                    vars_[m["id"]].set(False)
        update_count()
        dvar.set(bool(vars_[active["id"]].get()))

    def set_all(val):
        for mid, v in vars_.items():
            if val and mid in unavailable:
                continue
            v.set(val)
        update_count()
        dvar.set(bool(vars_[active["id"]].get()))

    def select(mid):
        active["id"] = mid
        for k, w in cards.items():
            w.configure(bg=p["accent"] if k == mid else p["border"])
        render_detail()

    for i, m in enumerate(pack["mods"]):
        ok = m["id"] not in unavailable
        v = tk.BooleanVar(value=m["id"] in chosen and ok)
        vars_[m["id"]] = v
        holder = tk.Frame(inner, bg=p["border"])
        holder.grid(row=i // 2, column=i % 2, sticky="nsew",
                    padx=(0, 5) if i % 2 == 0 else (5, 0), pady=5)
        box = ttk.Frame(holder, style="Card.TFrame", padding=(10, 9))
        box.pack(fill="both", expand=True)
        title = ttk.Label(box, text=m["title"], style="Card.TLabel", wraplength=180, justify="left")
        title.pack(side="left", fill="x", expand=True)
        sw = Switch(box, v, bg=p["card"], command=lambda k=m["id"]: toggled(k), enabled=ok)
        sw.pack(side="right", anchor="n")
        for w in (box, title):
            w.bind("<Button-1>", lambda _e, k=m["id"]: select(k))
        cards[m["id"]] = holder

    def filter_cards(*_a):
        q = qvar.get().strip().lower()
        if q == "search mods":
            q = ""
        for mid, w in cards.items():
            if not q or q in by_id[mid]["title"].lower():
                w.grid()
            else:
                w.grid_remove()

    def q_focus_in(_e):
        if qvar.get() == "Search mods":
            qvar.set("")
            try:
                qent.configure(foreground=p["text"])
            except tk.TclError:
                pass

    def q_focus_out(_e):
        if not qvar.get().strip():
            qvar.set("Search mods")
            try:
                qent.configure(foreground=p["muted"])
            except tk.TclError:
                pass
    qent.bind("<FocusIn>", q_focus_in)
    qent.bind("<FocusOut>", q_focus_out)
    qvar.trace_add("write", filter_cards)

    # ------------------------------------------------------------- drawer
    drawer = tk.Frame(right, bg=p["border"])
    drawer.pack(fill="both", expand=True)
    d = ttk.Frame(drawer, style="Card.TFrame", padding=14)
    d.pack(fill="both", expand=True)

    dfoot = ttk.Frame(d, style="Card.TFrame")
    dfoot.pack(side="bottom", fill="x")

    b_build = ttk.Button(dfoot, text="Build E1399999.BIN", style="Accent.TButton")
    b_build.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Label(dfoot, text="Version 1.601 · Unofficial, flash at your own risk",
              style="CardMuted.TLabel").pack(side="bottom", anchor="w", pady=(6, 0))

    outrow = ttk.Frame(dfoot, style="Card.TFrame")
    outrow.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Label(outrow, text="Save to", style="CardMuted.TLabel").pack(anchor="w")
    r2 = ttk.Frame(outrow, style="Card.TFrame")
    r2.pack(fill="x", pady=(2, 0))
    out = tk.StringVar(value=s.get("out") or os.path.join(os.path.expanduser("~"), "E-M1III-firmware"))
    ttk.Entry(r2, textvariable=out, width=24).pack(side="left", fill="x", expand=True)
    ttk.Button(r2, text="…", style="TButton", width=3,
               command=lambda: out.set(filedialog.askdirectory() or out.get())).pack(side="left", padx=(6, 0))

    act = ttk.Frame(dfoot, style="Card.TFrame")
    act.pack(side="bottom", fill="x", pady=(12, 0))
    act_head = ttk.Frame(act, style="Card.TFrame")
    act_head.pack(fill="x")
    ttk.Label(act_head, text="Activity", style="CardMuted.TLabel").pack(side="left")
    logbox = ttk.Frame(act, style="Card.TFrame")
    log = tk.Text(logbox, height=6, wrap="word", bg=p["log"], fg=p["text"],
                  insertbackground=p["text"], relief="flat", borderwidth=1,
                  highlightbackground=p["border"], highlightcolor=p["border"],
                  font=("Menlo", 9) if sys.platform == "darwin" else ("Consolas", 9))
    log.pack(fill="both", expand=True)
    shown = {"log": True}

    def toggle_log():
        if shown["log"]:
            logbox.pack_forget()
        else:
            logbox.pack(fill="x", pady=(6, 0))
        shown["log"] = not shown["log"]
    ttk.Button(act_head, text="Clear", style="TButton",
               command=lambda: log.delete("1.0", "end")).pack(side="right")
    ttk.Button(act_head, text="Hide", style="TButton", command=toggle_log).pack(side="right", padx=(0, 6))
    logbox.pack(fill="x", pady=(6, 0))

    dhead = ttk.Frame(d, style="Card.TFrame")
    dhead.pack(side="top", fill="x")
    dtitle = ttk.Label(dhead, text="", style="CardTitle.TLabel", wraplength=220, justify="left")
    dtitle.pack(side="left", fill="x", expand=True)

    def on_detail_switch():
        mid = active["id"]
        vars_[mid].set(dvar.get())
        toggled(mid)
    dsw = Switch(dhead, dvar, bg=p["card"], command=on_detail_switch)
    dsw.pack(side="right", anchor="n")

    ddesc = ttk.Label(d, text="", style="CardMuted.TLabel", wraplength=330, justify="left")
    ddesc.pack(side="top", anchor="w", pady=(6, 0))
    opt_frame = ttk.Frame(d, style="Card.TFrame")
    opt_frame.pack(side="top", fill="x", pady=(10, 0))

    opt_vars = {}
    for m in pack["mods"]:
        for name, o in m["options"].items():
            saved = s.get("options", {}).get(m["id"], {}).get(name, o["default"])
            if "choices" in o:
                keys = [c[0] for c in o["choices"]]
                labels = [c[1] for c in o["choices"]]
                val = labels[keys.index(saved)] if saved in keys else labels[keys.index(o["default"])]
                opt_vars[(m["id"], name)] = (tk.StringVar(value=val), dict(zip(labels, keys)))
            elif o.get("rgb"):
                opt_vars[(m["id"], name)] = (tk.StringVar(value=str(saved)), "rgb")
            elif o.get("text"):
                opt_vars[(m["id"], name)] = (tk.StringVar(value=str(saved)), "text")
            else:
                opt_vars[(m["id"], name)] = (tk.StringVar(value=str(saved)), None)

    def render_detail():
        m = by_id[active["id"]]
        dtitle.config(text=m["title"])
        note = m["description"]
        if m["requires"]:
            note += "\nNeeds: " + ", ".join(by_id[r]["title"] for r in m["requires"]) + "."
        if m.get("conflicts"):
            note += "\nCannot be combined with: " + ", ".join(
                by_id[c]["title"] for c in m["conflicts"]) + "."
        ddesc.config(text=note)
        dvar.set(bool(vars_[m["id"]].get()))
        for w in opt_frame.winfo_children():
            w.destroy()
        first = True
        for name, o in m["options"].items():
            var, keymap = opt_vars[(m["id"], name)]
            box = ttk.Frame(opt_frame, style="Card.TFrame")
            box.pack(fill="x", pady=(0 if first else 8, 0))
            first = False
            ttk.Label(box, text=o["label"], style="CardMuted.TLabel").pack(anchor="w")
            row = ttk.Frame(box, style="Card.TFrame")
            row.pack(fill="x", pady=(3, 0))
            if o.get("rgb"):
                swatch = tk.Label(row, width=3, text="  ", relief="solid", borderwidth=1)
                try:
                    swatch.configure(background=var.get() or p["field"])
                except tk.TclError:
                    pass
                swatch.pack(side="left")
                ttk.Entry(row, textvariable=var, width=9).pack(side="left", padx=4)
                ttk.Button(row, text="Pick…", style="TButton",
                           command=lambda v=var, w=swatch: pick_colour(v, w)).pack(side="left")
                ttk.Button(row, text="Stock", style="TButton",
                           command=lambda v=var: v.set("")).pack(side="left", padx=(4, 0))
            elif "choices" in o:
                ttk.Combobox(row, textvariable=var, values=list(keymap.keys()),
                             state="readonly", width=18).pack(side="left")
            elif o.get("text"):
                ttk.Entry(row, textvariable=var, width=30).pack(side="left")
                if o.get("curve"):
                    ttk.Button(row, text="Edit curve…", style="TButton",
                               command=lambda v=var, t=o["label"]: curve_editor(root, v, t)).pack(
                        side="left", padx=(6, 0))
            elif "min" in o:
                ttk.Spinbox(row, textvariable=var, from_=o["min"], to=o["max"],
                            increment=o.get("step", 0.5), width=6).pack(side="left")
            else:
                ttk.Entry(row, textvariable=var, width=10).pack(side="left")
        if first:
            ttk.Label(opt_frame, text="No options - on or off.",
                      style="CardMuted.TLabel").pack(anchor="w")

    # ------------------------------------------------------------- logic
    def say(msg):
        events.put(("log", msg))

    def refresh_fw():
        path = stock_path(s)
        if state["stock"] is not None:
            fw_label.config(text="● Firmware 1.6 ready", foreground=p["success"])
        elif os.path.exists(path):
            fw_label.config(text="● Checking firmware…", foreground=p["muted"])
        else:
            fw_label.config(text="● No firmware", foreground=p["muted"])
        busy = state["busy"]
        b_build.state(["disabled"] if busy or state["stock"] is None else ["!disabled"])
        b_dl.state(["disabled"] if busy or state["stock"] is not None else ["!disabled"])
        b_pick.state(["disabled"] if busy else ["!disabled"])

    def work(fn, *a):
        state["busy"] = True
        refresh_fw()

        def run():
            try:
                events.put(("done", fn(*a)))
            except modcore.BuildError as e:
                events.put(("error", str(e)))
            except Exception as e:      # network errors, disk full, ...
                events.put(("error", "%s: %s" % (type(e).__name__, e)))
                traceback.print_exc()
        threading.Thread(target=run, daemon=True).start()

    def load(path):
        data = read_stock(path)
        state["stock"] = data
        s["stock"] = path
        save_settings(s)
        say("Firmware ready: %s" % path)
        return None

    def download():
        path = os.path.join(DATA_DIR, modcore.STOCK_NAME)
        os.makedirs(DATA_DIR, exist_ok=True)
        say("Asking OM's update server for the E-M1 Mark III firmware...")
        modcore.download_stock(path, lambda d, t: events.put(("progress", d * 100.0 / max(t, 1))))
        say("Downloaded and verified.")
        return load(path)

    def pick():
        path = filedialog.askopenfilename(title="Official E-M1 Mark III 1.6 firmware",
                                          filetypes=[("Firmware", "*.BIN *.bin"), ("All files", "*")])
        if path:
            work(load, path)

    def build():
        sel = {k for k, v in vars_.items() if v.get()}
        if not sel and not messagebox.askyesno(APP, "No mods selected. Build plain stock 1.6?"):
            return
        options = {}
        try:
            for (mid, name), (var, keymap) in opt_vars.items():
                options.setdefault(mid, {})[name] = (var.get().strip() if keymap in ("text", "rgb") else
                                                     keymap[var.get()] if keymap else float(var.get()))
        except ValueError:
            messagebox.showerror(APP, "Please enter a number for the options.")
            return
        s["mods"] = sorted(sel)
        s["out"] = out.get()
        s["options"] = options
        save_settings(s)
        work(lambda: ("built", do_build(state["stock"], pack, sel, VERSION, out.get(), say, options)))

    b_dl.config(command=lambda: work(download))
    b_pick.config(command=pick)
    b_build.config(command=build)

    def poll():
        try:
            while True:
                kind, val = events.get_nowait()
                if kind == "log":
                    log.insert("end", val + "\n")
                    log.see("end")
                elif kind == "progress":
                    bar["value"] = val
                elif kind in ("done", "error"):
                    state["busy"] = False
                    if kind == "error":
                        log.insert("end", "Error: " + val + "\n")
                        log.see("end")
                        messagebox.showerror(APP, val)
                    elif isinstance(val, tuple) and val[0] == "built":
                        messagebox.showinfo(APP, "Saved %s\n\n%s" % (val[1], INSTALL))
                        reveal(val[1])
                    refresh_fw()
        except queue.Empty:
            pass
        root.after(100, poll)

    err = missing_dependency()
    if err:
        messagebox.showerror(APP, err)
        root.destroy()
        return 1
    select(active["id"])
    update_count()
    refresh_fw()
    if os.path.exists(stock_path(s)):
        work(load, stock_path(s))
    poll()
    root.mainloop()
    return 0


def main(argv):
    # the windowed Windows .exe has no console: print() would fail on a None stream
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    if "--cli" in argv or "--list" in argv:
        return cli(argv)
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("tkinter is not available; use --cli (see --help)")
        return 1
    return gui()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
