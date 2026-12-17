import ctypes
from ctypes import wintypes
import json
import math
import re
import sqlite3
import sys
import threading
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from datetime import date
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageTk
except ImportError as exc:
    raise SystemExit(
        "Pillow is required for the translucent donut widget.\n"
        "Install it with: C:\\Dev\\Python\\python.exe -m pip install pillow"
    ) from exc

# ── Config ─────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "wellbeing.db"
RULES_PATH = BASE_DIR / "rules.json"
STATE_PATH = Path.home() / ".laptop_wellbeing_widget.json"  # Kept outside repo
SERVER_URL = "http://127.0.0.1:5000"
HEALTH_URL = f"{SERVER_URL}/api/health"

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from categorizer import MAX_SLICES as CAT_MAX_SLICES, OTHER_NAME, build_umbrella_summary

POLL_MS = 10_000
DESKTOP_CHECK_MS = 3_000
ANIM_MS = 16
DRAG_THRESHOLD_PX = 3
MAX_SLICES = CAT_MAX_SLICES  # 6+ categories roll into Top 4 + "Other"
SCREEN_MARGIN = 22
DEFAULT_CARD_ALPHA = 0.76

CHECK_ON = "✓ "
CHECK_OFF = "    "

CARD_TINT_OPTIONS = [
    ("55% (Light Glass)", 0.55),
    ("68% (Glass)", 0.68),
    ("76% (Default)", 0.76),
    ("86% (Dark)", 0.86),
    ("100% (Opaque)", 1.00),
]

# ── Theme ──────────────────────────────────────────────────────────────────────
CARD_RGB = (17, 19, 24)
BORDER_RGBA = (255, 255, 255, 30)
TRACK_RGBA = (255, 255, 255, 22)
HOVER_PILL_RGBA = (255, 255, 255, 28)
CLOSE_PILL_RGBA = (248, 113, 113, 55)

TEXT_PRIMARY = (243, 244, 246, 255)
TEXT_WHITE = (255, 255, 255, 255)
TEXT_MUTED = (148, 163, 184, 235)
TEXT_DIM = (120, 129, 145, 220)
ACCENT_LINK = (125, 211, 252, 245)

DOT_GREEN = (52, 211, 153, 255)
DOT_AMBER = (251, 191, 36, 255)
DOT_RED = (248, 113, 113, 255)

STATUS_TEXT_GREEN = (110, 231, 183, 230)
STATUS_TEXT_AMBER = (252, 211, 77, 230)
STATUS_TEXT_RED = (252, 165, 165, 230)

OTHER_COLOR = "#64748b"
OTHER_LABEL_RGB = (156, 170, 189)
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# ── Win32 Structures & Setup ───────────────────────────────────────────────────
class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 1),
    ]


user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

GWL_EXSTYLE = -20
GWLP_HWNDPARENT = -8

WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008

HWND_BOTTOM = wintypes.HWND(1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

GA_ROOT = 2
SPI_GETWORKAREA = 48
DIB_RGB_COLORS = 0
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01

SetWindowLongPtrW = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
GetWindowLongPtrW = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
SetWindowLongPtrW.restype = ctypes.c_ssize_t
GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
GetWindowLongPtrW.restype = ctypes.c_ssize_t

user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT
]
user32.SystemParametersInfoW.restype = wintypes.BOOL
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC,
    ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(POINT),
    wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def get_work_area() -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def find_desktop_host() -> int:
    """Return the Progman/WorkerW handle hosting SHELLDLL_DefView."""
    progman = user32.FindWindowW("Progman", None)
    if progman and user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None):
        return int(progman)

    found: list[int] = []

    def enum_cb(h: int, _lp: int) -> bool:
        if user32.FindWindowExW(h, None, "SHELLDLL_DefView", None):
            found.append(int(h))
            return False
        return True

    cb = WNDENUMPROC(enum_cb)
    user32.EnumWindows(cb, 0)
    return found[0] if found else int(progman or 0)


# ── Helpers & Data Loading ─────────────────────────────────────────────────────
def hex_to_rgb(value: str, fallback: str = OTHER_COLOR) -> tuple[int, int, int]:
    h = value.strip() if isinstance(value, str) and HEX_COLOR_RE.match(value.strip()) else fallback
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def fmt_dur(total_sec: float) -> str:
    sec = max(0, int(total_sec))
    hrs, rem = divmod(sec, 3600)
    mins = rem // 60
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    if mins > 0:
        return f"{mins}m"
    return f"{sec}s"


def fmt_pct(sec: float, total: float) -> str:
    if total <= 0:
        return "0%"
    pct = (sec / total) * 100.0
    if 0 < pct < 0.5:
        return "<1%"
    return f"{round(pct)}%"


def check_server_alive() -> bool:
    try:
        req = urllib.request.Request(HEALTH_URL, method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def fetch_snapshot() -> dict:
    server_ok = check_server_alive()
    if not DB_PATH.exists():
        return {
            "ok": False, "dot": DOT_RED, "status_rgb": STATUS_TEXT_RED,
            "status": "No DB", "total": 0.0, "slices": [],
        }

    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    today_iso = date.today().isoformat()
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            try:
                db_rows = conn.execute(
                    """
                    SELECT process_name, domain,
                           SUM(duration_sec) AS total_sec,
                           MAX(rowid) AS last_rowid
                    FROM activity_sessions
                    WHERE date = ?
                    GROUP BY process_name, domain;
                    """,
                    (today_iso,),
                ).fetchall()
            except sqlite3.OperationalError:
                raw_rows = conn.execute(
                    """
                    SELECT process_name, domain, SUM(duration_sec) AS total_sec
                    FROM activity_sessions
                    WHERE date = ?
                    GROUP BY process_name, domain;
                    """,
                    (today_iso,),
                ).fetchall()
                db_rows = [(p, d, s, 0) for p, d, s in raw_rows]
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return {
            "ok": False, "dot": DOT_AMBER, "status_rgb": STATUS_TEXT_AMBER,
            "status": "DB busy", "total": 0.0, "slices": [],
        }

    status_dot = DOT_GREEN if server_ok else DOT_AMBER
    status_rgb = STATUS_TEXT_GREEN if server_ok else STATUS_TEXT_AMBER
    status_txt = "Active" if server_ok else "Server off"

    summary = build_umbrella_summary(db_rows, rules_path=RULES_PATH, max_slices=MAX_SLICES)
    grand_total = summary["total_sec"]
    if grand_total <= 0:
        return {
            "ok": True, "dot": status_dot, "status_rgb": status_rgb,
            "status": status_txt, "total": 0.0, "slices": [],
        }

    # Build slice geometry clockwise from 12 o'clock (-90 deg)
    slices = []
    cur = 0.0
    raw_slices = summary["slices"]
    for idx, entry in enumerate(raw_slices):
        span = (360.0 - cur) if idx == len(raw_slices) - 1 else (entry["sec"] / grand_total) * 360.0
        rgb = hex_to_rgb(entry["color"])
        is_other = bool(entry["is_other"])
        slices.append({
            "label": entry["label"],
            "sec": entry["sec"],
            "rgb": rgb,
            "text_rgb": OTHER_LABEL_RGB if is_other else rgb,
            "other_count": int(entry["child_count"]) if is_other else 0,
            "rel_start": cur,
            "rel_end": cur + span,
        })
        cur += span

    return {
        "ok": True, "dot": status_dot, "status_rgb": status_rgb,
        "status": status_txt, "total": grand_total, "slices": slices,
    }


def load_font(candidates: tuple[str, ...], size: int) -> ImageFont.ImageFont:
    fonts_dir = Path(r"C:\Windows\Fonts")
    for name in candidates:
        path = fonts_dir / name
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def image_to_premultiplied_bgra(img: Image.Image) -> bytes:
    rgba = img.convert("RGBA")
    r, g, b, a = rgba.split()
    r = ImageChops.multiply(r, a)
    g = ImageChops.multiply(g, a)
    b = ImageChops.multiply(b, a)
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


def load_state() -> dict:
    defaults = {
        "compact": False,
        "card_alpha": DEFAULT_CARD_ALPHA,
    }
    try:
        saved = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            if "compact" in saved:
                defaults["compact"] = bool(saved["compact"])
            if isinstance(saved.get("card_alpha"), (int, float)):
                defaults["card_alpha"] = float(saved["card_alpha"])
            elif isinstance(saved.get("alpha"), (int, float)):
                defaults["card_alpha"] = float(saved["alpha"])
    except (OSError, json.JSONDecodeError):
        pass
    return defaults


def save_state(state: dict) -> None:
    try:
        STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        pass


class DesktopDonutWidget:
    def __init__(self) -> None:
        enable_dpi_awareness()
        self.state = load_state()

        self.root = tk.Tk()
        self.root.title("Laptop Wellbeing Widget")
        self.root.overrideredirect(True)
        self.root.resizable(False, False)
        self.root.attributes("-topmost", False)

        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.ss = 2 if self.scale >= 1.25 else 3

        self.card_alpha = max(0.45, min(1.0, float(self.state["card_alpha"])))
        self.compact = bool(self.state["compact"])

        self._init_fonts()

        self._running = True
        self._fetching = False
        self._poll_job = None
        self._desktop_job = None
        self._anim_job = None

        self._hwnd = 0
        self._desktop_host = 0
        self._layered_ok = False
        self._fallback_label = None
        self._fallback_img_ref = None

        self._hovered = False
        self._hover_slice: int | None = None
        self._center_hot = False
        self._hot_btn: str | None = None
        self._pop: list[float] = []
        self._refresh_angle = 0.0
        self._refresh_spin_rem = 0.0

        self._dragging = False
        self._moved = False
        self._btn_consumed = False
        self._drag_dx = 0
        self._drag_dy = 0
        self._press_card_x = 0
        self._press_card_y = 0

        self._btn_refresh_rect = (0.0, 0.0, 0.0, 0.0)
        self._btn_compact_rect = (0.0, 0.0, 0.0, 0.0)
        self._btn_close_rect = (0.0, 0.0, 0.0, 0.0)

        self._snap = {
            "ok": False, "dot": DOT_AMBER, "status_rgb": STATUS_TEXT_AMBER,
            "status": "Loading", "total": 0.0, "slices": [],
        }

        self._cur_w, self._cur_h = self._measure_size()
        self._cur_x, self._cur_y = self._top_right_coords(self._cur_w, self._cur_h)

        self._build_menu()
        self._sync_menu_labels()
        self._bind_events()

        self.root.geometry(f"{self._cur_w}x{self._cur_h}+{self._cur_x}+{self._cur_y}")
        self.root.update()
        self._setup_win32_window()
        self._render_frame(move=True)

        self._schedule_poll()
        self._schedule_desktop_guard()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def _s(self, px: float) -> int:
        return int(round(px * self.scale))

    def _p(self, px: float) -> int:
        return int(round(px * self.scale * self.ss))

    def _init_fonts(self) -> None:
        bold = ("segoeuib.ttf", "arialbd.ttf")
        semi = ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf")
        reg = ("segoeui.ttf", "arial.ttf")

        self.f_hero = load_font(bold, self._p(22))
        self.f_hero_sm = load_font(bold, self._p(18.5))
        self.f_name = load_font(semi, self._p(13.5))
        self.f_name_sm = load_font(semi, self._p(11))
        self.f_sub = load_font(reg, self._p(10.5))
        self.f_status = load_font(semi, self._p(10.2))
        self.f_micro = load_font(semi, self._p(8.5))
        self.f_compact = load_font(bold, self._p(16))
        self.f_icon = load_font(reg, self._p(13))

    def _measure_size(self) -> tuple[int, int]:
        if self.compact:
            return self._s(216), self._s(58)
        return self._s(248), self._s(248)

    def _donut_metrics(self) -> tuple[float, float, float, float, float]:
        cx = self._cur_w / 2.0
        cy = self._cur_h * 0.495
        r_out = self._s(80)
        r_in = self._s(54)
        pop_max = self._s(7)
        return cx, cy, r_out, r_in, pop_max

    def _top_right_coords(self, w: int, _h: int) -> tuple[int, int]:
        _left, top, right, _bottom = get_work_area()
        m = self._s(SCREEN_MARGIN)
        return right - w - m, top + m

    # ── Menus & Bindings ───────────────────────────────────────────────────────
    def _build_menu(self) -> None:
        m_cfg = {
            "tearoff": 0,
            "bg": "#181c24",
            "fg": "#f3f4f6",
            "activebackground": "#2a3140",
            "activeforeground": "#f3f4f6",
            "font": ("Segoe UI", 9),
            "bd": 0,
        }
        self.menu = tk.Menu(self.root, **m_cfg)
        self.menu.add_command(
            label=f"{CHECK_OFF}Card Tint",
            foreground="#94a3b8",
            activebackground="#181c24",
            activeforeground="#94a3b8",
            command=lambda: None,
        )
        self.menu.add_separator()
        self._op_indices: list[tuple[int, str, float]] = []
        for label, val in CARD_TINT_OPTIONS:
            self.menu.add_command(label="", command=lambda v=val: self.set_card_alpha(v))
            self._op_indices.append((self.menu.index("end"), label, val))

    def _sync_menu_labels(self) -> None:
        for idx, label, val in self._op_indices:
            prefix = CHECK_ON if abs(self.card_alpha - val) < 0.005 else CHECK_OFF
            self.menu.entryconfig(idx, label=f"{prefix}{label}")

    def _bind_events(self) -> None:
        self._bind_target(self.root)
        self.root.bind("<FocusIn>", lambda _e: self.root.after_idle(self._push_to_bottom))
        self.root.bind(chr(60) + "Map" + chr(62), lambda _e: self.root.after_idle(self._push_to_bottom))

    def _bind_target(self, target: tk.Widget) -> None:
        target.bind("<Motion>", self._on_motion)
        target.bind("<Leave>", self._on_leave)
        target.bind("<ButtonPress-1>", self._on_press)
        target.bind("<B1-Motion>", self._on_drag)
        target.bind("<ButtonRelease-1>", self._on_release)
        target.bind("<Double-Button-1>", self._on_double_click)
        target.bind("<Button-3>", self._show_menu)

    # ── Win32 Desktop Layer & Per-Pixel Alpha ──────────────────────────────────
    def _setup_win32_window(self) -> None:
        try:
            self._hwnd = int(user32.GetAncestor(self.root.winfo_id(), GA_ROOT) or self.root.winfo_id())
            if not self._hwnd:
                return

            ex_style = GetWindowLongPtrW(self._hwnd, GWL_EXSTYLE)
            new_ex = (ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED) & ~(
                WS_EX_APPWINDOW | WS_EX_TOPMOST
            )
            SetWindowLongPtrW(self._hwnd, GWL_EXSTYLE, new_ex)
            self._attach_desktop_owner()
            self._layered_ok = True

            user32.SetWindowPos(
                self._hwnd, HWND_BOTTOM, self._cur_x, self._cur_y, self._cur_w, self._cur_h,
                SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
        except Exception:
            self._layered_ok = False

    def _attach_desktop_owner(self) -> None:
        if not self._hwnd:
            return
        host = find_desktop_host()
        if host and host != self._desktop_host:
            SetWindowLongPtrW(self._hwnd, GWLP_HWNDPARENT, host)
            self._desktop_host = host

    def _push_layered_image(self, img: Image.Image, move: bool = False) -> bool:
        if not self._hwnd:
            return False
        w, h = img.size
        bgra = image_to_premultiplied_bgra(img)

        screen_dc = user32.GetDC(None)
        if not screen_dc:
            return False
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        if not mem_dc:
            user32.ReleaseDC(None, screen_dc)
            return False

        hbmp = None
        old_obj = None
        try:
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0

            bits = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(
                mem_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0
            )
            if not hbmp or not bits.value:
                return False

            old_obj = gdi32.SelectObject(mem_dc, hbmp)
            ctypes.memmove(bits.value, bgra, len(bgra))

            pt_dst = ctypes.byref(POINT(int(self._cur_x), int(self._cur_y))) if move else None
            sz = SIZE(w, h)
            pt_src = POINT(0, 0)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

            return bool(
                user32.UpdateLayeredWindow(
                    self._hwnd, screen_dc, pt_dst, ctypes.byref(sz),
                    mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA,
                )
            )
        finally:
            if old_obj:
                gdi32.SelectObject(mem_dc, old_obj)
            if hbmp:
                gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)

    def _push_to_bottom(self) -> None:
        if not self._running or not self._hwnd:
            return
        try:
            if not self._desktop_host or not user32.IsWindow(self._desktop_host):
                self._desktop_host = 0
                self._attach_desktop_owner()
            user32.SetWindowPos(
                self._hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
        except Exception:
            pass

    def _schedule_desktop_guard(self) -> None:
        if not self._running:
            return
        self._push_to_bottom()
        if self._hovered and not self._dragging:
            px, py = self.root.winfo_pointerxy()
            if not (self._cur_x <= px < self._cur_x + self._cur_w and self._cur_y <= py < self._cur_y + self._cur_h):
                self._clear_hover()
        self._desktop_job = self.root.after(DESKTOP_CHECK_MS, self._schedule_desktop_guard)

    # ── Pillow Rendering ───────────────────────────────────────────────────────
    def _fit_text(self, draw: ImageDraw.ImageDraw, text: str, max_w: float, primary_font, fallback_font):
        if draw.textlength(text, font=primary_font) <= max_w:
            return text, primary_font
        if draw.textlength(text, font=fallback_font) <= max_w:
            return text, fallback_font
        trimmed = text
        while len(trimmed) > 3 and draw.textlength(trimmed + "…", font=fallback_font) > max_w:
            trimmed = trimmed[:-1]
        return trimmed + "…", fallback_font

    def _render_card_base(self, cw: int, ch: int) -> Image.Image:
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        radius = self._p(20 if not self.compact else 16)
        alpha_byte = int(round(self.card_alpha * 255))
        d.rounded_rectangle(
            [0, 0, cw - 1, ch - 1],
            radius=radius,
            fill=(CARD_RGB[0], CARD_RGB[1], CARD_RGB[2], alpha_byte),
            outline=BORDER_RGBA,
            width=max(1, self.ss),
        )
        return img

    def _draw_refresh_button(self, draw: ImageDraw.ImageDraw, cx_l: float, cy_l: float) -> None:
        r_hit = self._s(11)
        self._btn_refresh_rect = (cx_l - r_hit, cy_l - r_hit, cx_l + r_hit, cy_l + r_hit)
        ss = self.ss
        cx, cy = cx_l * ss, cy_l * ss

        is_hot = self._hot_btn == "refresh"
        if is_hot:
            draw.ellipse(
                [(cx_l - r_hit) * ss, (cy_l - r_hit) * ss, (cx_l + r_hit) * ss, (cy_l + r_hit) * ss],
                fill=HOVER_PILL_RGBA,
            )

        if is_hot or self._refresh_spin_rem > 0:
            col = TEXT_WHITE
        elif self._hovered:
            col = TEXT_MUTED
        else:
            col = (148, 163, 184, 165)

        rad = self._p(5.4)
        stroke = max(1, self._p(1.45))
        rot = self._refresh_angle

        start_deg = 15.0 + rot
        end_deg = 300.0 + rot
        draw.arc([cx - rad, cy - rad, cx + rad, cy + rad], start=start_deg, end=end_deg, fill=col, width=stroke)

        # Crisp clockwise arrowhead at the end of the arc
        end_rad = math.radians(end_deg)
        nx, ny = math.cos(end_rad), math.sin(end_rad)
        tx, ty = -ny, nx
        arc_r = rad - stroke * 0.45
        px, py = cx + arc_r * nx, cy + arc_r * ny
        alen = self._p(3.5)
        awid = self._p(2.4)
        tip = (px + tx * alen * 0.80, py + ty * alen * 0.80)
        b1 = (px - tx * alen * 0.32 + nx * awid, py - ty * alen * 0.32 + ny * awid)
        b2 = (px - tx * alen * 0.32 - nx * awid, py - ty * alen * 0.32 - ny * awid)
        draw.polygon([tip, b1, b2], fill=col)

    def _draw_hover_buttons(self, draw: ImageDraw.ImageDraw, w: int, cy_l: float, include_refresh: bool = False) -> None:
        r = self._s(11)
        close_cx = w - self._s(18)
        compact_cx = close_cx - self._s(24)

        self._btn_compact_rect = (compact_cx - r, cy_l - r, compact_cx + r, cy_l + r)
        self._btn_close_rect = (close_cx - r, cy_l - r, close_cx + r, cy_l + r)

        if include_refresh:
            self._draw_refresh_button(draw, compact_cx - self._s(24), cy_l)

        ss = self.ss
        for name, cx, glyph, fill_pill, hot_col in (
            ("compact", compact_cx, "+" if self.compact else "−", HOVER_PILL_RGBA, TEXT_PRIMARY),
            ("close", close_cx, "×", CLOSE_PILL_RGBA, (252, 165, 165, 255)),
        ):
            if self._hot_btn == name:
                draw.ellipse(
                    [(cx - r) * ss, (cy_l - r) * ss, (cx + r) * ss, (cy_l + r) * ss],
                    fill=fill_pill,
                )
            draw.text(
                (cx * ss, (cy_l - 0.5) * ss),
                glyph,
                font=self.f_icon,
                fill=hot_col if self._hot_btn == name else TEXT_MUTED,
                anchor="mm",
            )

    def _compose_image(self) -> Image.Image:
        ss = self.ss
        w, h = self._cur_w, self._cur_h
        cw, ch = w * ss, h * ss
        img = self._render_card_base(cw, ch)
        d = ImageDraw.Draw(img)

        self._btn_refresh_rect = (0.0, 0.0, 0.0, 0.0)
        self._btn_compact_rect = (0.0, 0.0, 0.0, 0.0)
        self._btn_close_rect = (0.0, 0.0, 0.0, 0.0)

        snap = self._snap

        if self.compact:
            cy = h * 0.42
            dot_x = self._s(18) * ss
            dot_r = self._s(3.4) * ss
            d.ellipse([dot_x - dot_r, cy * ss - dot_r, dot_x + dot_r, cy * ss + dot_r], fill=snap["dot"])

            total_txt = fmt_dur(snap["total"]) if snap["ok"] else "--"
            d.text((self._s(29) * ss, cy * ss), total_txt, font=self.f_compact, fill=TEXT_PRIMARY, anchor="lm")

            if self._hovered:
                self._draw_hover_buttons(d, w, cy, include_refresh=True)
            else:
                hint = "OPEN ↗" if self._center_hot else snap["status"]
                hcol = ACCENT_LINK if self._center_hot else snap["status_rgb"]
                d.text(((w - self._s(16)) * ss, cy * ss), hint, font=self.f_status, fill=hcol, anchor="rm")

            bx1, bx2 = self._s(18) * ss, (w - self._s(18)) * ss
            by1 = int(h * 0.76 * ss)
            by2 = by1 + self._p(4)
            d.rounded_rectangle([bx1, by1, bx2, by2], radius=(by2 - by1) // 2, fill=TRACK_RGBA)
            slices = snap["slices"]
            total = snap["total"]
            if slices and total > 0:
                gap = self._p(1.5) if len(slices) > 1 else 0
                avail = max(0, (bx2 - bx1) - gap * (len(slices) - 1))
                cx_bar = bx1
                for idx, sl in enumerate(slices):
                    seg_w = (bx2 - cx_bar) if idx == len(slices) - 1 else int(avail * (sl["sec"] / total))
                    if seg_w >= 2:
                        sx2 = min(bx2, cx_bar + seg_w)
                        d.rounded_rectangle([cx_bar, by1, sx2, by2], radius=(by2 - by1) // 2, fill=sl["rgb"] + (255,))
                        cx_bar = sx2 + gap

            return img.resize((w, h), Image.Resampling.LANCZOS)

        # ── Expanded Translucent Donut Card ──
        # Upper-left refresh icon
        self._draw_refresh_button(d, self._s(19), self._s(19))

        # Upper-right compact & close buttons on hover
        if self._hovered:
            self._draw_hover_buttons(d, w, self._s(19), include_refresh=False)

        cx_l, cy_l, r_out_l, r_in_l, pop_max_l = self._donut_metrics()
        cx, cy = cx_l * ss, cy_l * ss
        r_out, r_in, pop_max = r_out_l * ss, r_in_l * ss, pop_max_l * ss

        slices = snap["slices"]
        total = snap["total"]
        if not slices or total <= 0:
            ring_mask = Image.new("L", (cw, ch), 0)
            md = ImageDraw.Draw(ring_mask)
            md.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=255)
            md.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=0)
            track_layer = Image.new("RGBA", (cw, ch), TRACK_RGBA)
            track_layer.putalpha(ring_mask.point(lambda p: (p * TRACK_RGBA[3]) // 255))
            img = Image.alpha_composite(img, track_layer)
        else:
            if len(self._pop) != len(slices):
                self._pop = [0.0] * len(slices)

            single = len(slices) == 1
            order = list(range(len(slices)))
            if self._hover_slice is not None and 0 <= self._hover_slice < len(order):
                order.remove(self._hover_slice)
                order.append(self._hover_slice)

            for idx in order:
                sl = slices[idx]
                prog = self._pop[idx] if idx < len(self._pop) else 0.0
                eased = 1.0 - (1.0 - prog) ** 3

                mid_rel = (sl["rel_start"] + sl["rel_end"]) / 2.0
                mid_rad = math.radians(mid_rel - 90.0)
                scx = cx + math.cos(mid_rad) * (pop_max * eased)
                scy = cy + math.sin(mid_rad) * (pop_max * eased)

                mask = Image.new("L", (cw, ch), 0)
                md = ImageDraw.Draw(mask)
                if single:
                    md.ellipse([scx - r_out, scy - r_out, scx + r_out, scy + r_out], fill=255)
                else:
                    span = sl["rel_end"] - sl["rel_start"]
                    half_gap = min(1.05, span * 0.14)
                    a0 = sl["rel_start"] - 90.0 + half_gap
                    a1 = sl["rel_end"] - 90.0 - half_gap
                    if a1 <= a0:
                        a0 = sl["rel_start"] - 90.0
                        a1 = sl["rel_end"] - 90.0
                    md.pieslice([scx - r_out, scy - r_out, scx + r_out, scy + r_out], start=a0, end=a1, fill=255)

                md.ellipse([scx - r_in, scy - r_in, scx + r_in, scy + r_in], fill=0)

                slice_alpha = 255 if (self._hover_slice is None or idx == self._hover_slice) else 135
                rgb = sl["rgb"]
                layer = Image.new("RGBA", (cw, ch), (rgb[0], rgb[1], rgb[2], 0))
                if slice_alpha == 255:
                    layer.putalpha(mask)
                else:
                    layer.putalpha(mask.point(lambda p, a=slice_alpha: (p * a) // 255))
                img = Image.alpha_composite(img, layer)

        # Center readout
        d = ImageDraw.Draw(img)
        max_inner_w = r_in * 1.66

        if self._hover_slice is not None and 0 <= self._hover_slice < len(slices):
            sl = slices[self._hover_slice]
            name_txt, name_font = self._fit_text(d, sl["label"], max_inner_w, self.f_name, self.f_name_sm)
            dur_txt = fmt_dur(sl["sec"])
            pct_txt = fmt_pct(sl["sec"], total)

            if sl["label"] == OTHER_NAME and sl["other_count"] > 0:
                grp_lbl = "group" if sl["other_count"] == 1 else "groups"
                sub_line = f"{pct_txt} · {sl['other_count']} {grp_lbl}"
            else:
                sub_line = pct_txt

            d.text((cx, cy - self._p(15)), name_txt, font=name_font, fill=sl["text_rgb"] + (255,), anchor="mm")
            d.text((cx, cy + self._p(4)), dur_txt, font=self.f_hero_sm, fill=TEXT_PRIMARY, anchor="mm")
            d.text((cx, cy + self._p(22)), sub_line, font=self.f_sub, fill=TEXT_MUTED, anchor="mm")
        else:
            hero_txt = fmt_dur(total) if snap["ok"] else "--"
            d.text((cx, cy - self._p(5)), hero_txt, font=self.f_hero, fill=TEXT_PRIMARY, anchor="mm")

            if self._center_hot:
                sub_lbl, sub_col = "OPEN ↗", ACCENT_LINK
            elif not snap["ok"]:
                sub_lbl, sub_col = snap["status"].upper(), TEXT_DIM
            elif total <= 0:
                sub_lbl, sub_col = "NO DATA", TEXT_DIM
            else:
                sub_lbl, sub_col = "TODAY", TEXT_DIM
            d.text((cx, cy + self._p(16)), sub_lbl, font=self.f_micro, fill=sub_col, anchor="mm")

        # Lower-left status dot + "Active" label
        st_y = (h - self._s(18)) * ss
        dot_cx = self._s(16) * ss
        dot_r = self._s(3.0) * ss
        d.ellipse([dot_cx - dot_r, st_y - dot_r, dot_cx + dot_r, st_y + dot_r], fill=snap["dot"])
        d.text((self._s(24) * ss, st_y), snap["status"], font=self.f_status, fill=snap["status_rgb"], anchor="lm")

        # Lower-right crisp white "Drag" hint (visible on hover or while dragging)
        if self._hovered or self._dragging:
            d.text(
                ((w - self._s(16)) * ss, st_y),
                "Drag",
                font=self.f_status,
                fill=TEXT_WHITE,
                anchor="rm",
            )

        return img.resize((w, h), Image.Resampling.LANCZOS)

    def _render_frame(self, move: bool = False) -> None:
        if not self._running:
            return
        img = self._compose_image()

        if self._layered_ok:
            if self._push_layered_image(img, move=move):
                return
            self._layered_ok = False

        photo = ImageTk.PhotoImage(img)
        self._fallback_img_ref = photo
        if self._fallback_label is None:
            self._fallback_label = tk.Label(self.root, image=photo, bg="#111318", bd=0, highlightthickness=0)
            self._fallback_label.pack(fill="both", expand=True)
            self._bind_target(self._fallback_label)
        else:
            self._fallback_label.config(image=photo)
        self.root.attributes("-alpha", self.card_alpha)
        self.root.geometry(f"{self._cur_w}x{self._cur_h}+{self._cur_x}+{self._cur_y}")

    # ── Hover & Refresh Animations ─────────────────────────────────────────────
    def _kick_animation(self) -> None:
        if self._anim_job is None and self._running:
            self._anim_job = self.root.after(ANIM_MS, self._animate_step)

    def _animate_step(self) -> None:
        self._anim_job = None
        if not self._running:
            return
        slices = self._snap["slices"]
        if len(self._pop) != len(slices):
            self._pop = [0.0] * len(slices)

        need_more = False
        step = 0.24
        for idx in range(len(self._pop)):
            target = 1.0 if idx == self._hover_slice else 0.0
            cur = self._pop[idx]
            if abs(target - cur) <= 0.02:
                self._pop[idx] = target
            else:
                self._pop[idx] = max(0.0, min(1.0, cur + (step if target > cur else -step)))
                need_more = True

        if self._refresh_spin_rem > 0:
            spin_step = min(24.0, self._refresh_spin_rem)
            self._refresh_angle = (self._refresh_angle + spin_step) % 360.0
            self._refresh_spin_rem -= spin_step
            if self._refresh_spin_rem <= 0.1:
                self._refresh_spin_rem = 0.0
                self._refresh_angle = 0.0
            else:
                need_more = True

        self._render_frame(move=False)
        if need_more:
            self._anim_job = self.root.after(ANIM_MS, self._animate_step)

    # ── Hit Testing & Events ───────────────────────────────────────────────────
    @staticmethod
    def _in_rect(rect: tuple[float, float, float, float], x: float, y: float) -> bool:
        return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]

    def _local_xy(self, event: tk.Event) -> tuple[float, float]:
        return event.x_root - self._cur_x, event.y_root - self._cur_y

    def _hit_button(self, x: float, y: float) -> str | None:
        if self._in_rect(self._btn_close_rect, x, y):
            return "close"
        if self._in_rect(self._btn_compact_rect, x, y):
            return "compact"
        if self._in_rect(self._btn_refresh_rect, x, y):
            return "refresh"
        return None

    def _hit_donut(self, x: float, y: float) -> tuple[int | None, bool]:
        if self.compact:
            return None, x < self._cur_w - self._s(82)
        slices = self._snap["slices"]
        cx, cy, r_out, r_in, pop_max = self._donut_metrics()
        dx, dy = x - cx, y - cy
        dist = math.hypot(dx, dy)

        if dist <= r_in - self._s(5):
            return None, True

        if slices and (r_in - self._s(4) <= dist <= r_out + pop_max + self._s(3)):
            rel = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
            for idx, sl in enumerate(slices):
                if sl["rel_start"] <= rel < sl["rel_end"]:
                    return idx, False
            return len(slices) - 1, False

        return None, False

    def _cursor_for(self, btn: str | None, slice_idx: int | None, center_hot: bool) -> str:
        if btn or center_hot:
            return "hand2"
        if slice_idx is None:
            return "fleur"
        return ""

    def _clear_hover(self) -> None:
        self._hovered = False
        self._hot_btn = None
        self._center_hot = False
        prev_slice = self._hover_slice
        self._hover_slice = None
        self.root.config(cursor="")
        if prev_slice is not None or self._refresh_spin_rem > 0:
            self._kick_animation()
        else:
            self._render_frame(move=False)

    def _on_motion(self, event: tk.Event) -> None:
        if self._dragging:
            return
        x, y = self._local_xy(event)
        need_redraw = False
        need_anim = False

        if not self._hovered:
            self._hovered = True
            need_redraw = True

        btn = self._hit_button(x, y)
        if btn != self._hot_btn:
            self._hot_btn = btn
            need_redraw = True

        slice_idx, center_hot = (None, False) if btn else self._hit_donut(x, y)
        if slice_idx != self._hover_slice:
            self._hover_slice = slice_idx
            need_anim = True
        if center_hot != self._center_hot:
            self._center_hot = center_hot
            need_redraw = True

        self.root.config(cursor=self._cursor_for(btn, slice_idx, center_hot))

        if need_anim:
            self._kick_animation()
        elif need_redraw:
            self._render_frame(move=False)

    def _on_leave(self, _event=None) -> None:
        if self._dragging:
            return
        px, py = self.root.winfo_pointerxy()
        if not (self._cur_x <= px < self._cur_x + self._cur_w and self._cur_y <= py < self._cur_y + self._cur_h):
            self._clear_hover()

    def _on_press(self, event: tk.Event) -> None:
        x, y = self._local_xy(event)
        btn = self._hit_button(x, y)
        if btn == "close":
            self._btn_consumed = True
            self.quit()
            return
        if btn == "compact":
            self._btn_consumed = True
            self.toggle_compact()
            return
        if btn == "refresh":
            self._btn_consumed = True
            self.trigger_poll_now(spin=True)
            return

        self._btn_consumed = False
        self._dragging = True
        self._moved = False
        self._press_card_x = self._cur_x
        self._press_card_y = self._cur_y
        self._drag_dx = event.x_root - self._cur_x
        self._drag_dy = event.y_root - self._cur_y
        self.root.after_idle(self._push_to_bottom)

    def _on_drag(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        nx = event.x_root - self._drag_dx
        ny = event.y_root - self._drag_dy
        if not self._moved:
            if abs(nx - self._press_card_x) <= DRAG_THRESHOLD_PX and abs(ny - self._press_card_y) <= DRAG_THRESHOLD_PX:
                return
            self._moved = True
            self.root.config(cursor="fleur")
        self._cur_x, self._cur_y = nx, ny
        if self._layered_ok and self._hwnd:
            user32.SetWindowPos(
                self._hwnd, HWND_BOTTOM, int(nx), int(ny), 0, 0,
                SWP_NOSIZE | SWP_NOACTIVATE,
            )
        else:
            self.root.geometry(f"+{nx}+{ny}")

    def _on_release(self, event: tk.Event) -> None:
        if not self._running:
            return
        if self._btn_consumed:
            self._btn_consumed = False
            return

        was_moved = self._moved
        if self._dragging:
            self._dragging = False
            self._moved = False
            self._push_to_bottom()

        x, y = self._local_xy(event)
        btn = self._hit_button(x, y)
        sl, center_hot = (None, False) if btn else self._hit_donut(x, y)
        self.root.config(cursor=self._cursor_for(btn, sl, center_hot))

        if was_moved or btn:
            return
        if center_hot:
            self.open_dashboard()

    def _on_double_click(self, event: tk.Event) -> None:
        x, y = self._local_xy(event)
        if not self._hit_button(x, y):
            self.open_dashboard()

    def _show_menu(self, event: tk.Event) -> None:
        self._sync_menu_labels()
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    # ── Actions ────────────────────────────────────────────────────────────────
    def _resize_anchored(self, new_w: int, new_h: int) -> None:
        left, top, right, bottom = get_work_area()
        on_right = (self._cur_x + self._cur_w / 2.0) >= (left + right) / 2.0
        on_bottom = (self._cur_y + self._cur_h / 2.0) >= (top + bottom) / 2.0
        new_x = (self._cur_x + self._cur_w - new_w) if on_right else self._cur_x
        new_y = (self._cur_y + self._cur_h - new_h) if on_bottom else self._cur_y

        self._cur_x, self._cur_y = int(new_x), int(new_y)
        self._cur_w, self._cur_h = new_w, new_h
        self.root.geometry(f"{new_w}x{new_h}+{self._cur_x}+{self._cur_y}")
        self._render_frame(move=True)
        self._push_to_bottom()

    def set_card_alpha(self, alpha: float) -> None:
        self.card_alpha = max(0.45, min(1.0, float(alpha)))
        self._sync_menu_labels()
        self._persist_state()
        self._render_frame(move=False)

    def toggle_compact(self) -> None:
        self.compact = not self.compact
        self._hover_slice = None
        self._hot_btn = None
        self._center_hot = False
        new_w, new_h = self._measure_size()
        self._resize_anchored(new_w, new_h)
        self._sync_menu_labels()
        self._persist_state()

    def open_dashboard(self) -> None:
        webbrowser.open(SERVER_URL)

    def _persist_state(self) -> None:
        self.state.update(
            compact=self.compact,
            card_alpha=self.card_alpha,
        )
        save_state(self.state)

    # ── Background Polling ─────────────────────────────────────────────────────
    def trigger_poll_now(self, spin: bool = True) -> None:
        if not self._running:
            return
        if spin:
            self._refresh_spin_rem = 360.0
            self._kick_animation()
        if not self._fetching:
            self._start_fetch_thread()

    def _schedule_poll(self) -> None:
        if not self._running:
            return
        if not self._fetching:
            self._start_fetch_thread()
        self._poll_job = self.root.after(POLL_MS, self._schedule_poll)

    def _start_fetch_thread(self) -> None:
        self._fetching = True
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _fetch_worker(self) -> None:
        try:
            snap = fetch_snapshot()
            if self._running:
                try:
                    self.root.after(0, self._apply_snapshot, snap)
                except (tk.TclError, RuntimeError):
                    pass
        finally:
            self._fetching = False

    def _apply_snapshot(self, snap: dict) -> None:
        if not self._running:
            return
        old_labels = [s["label"] for s in self._snap["slices"]]
        new_labels = [s["label"] for s in snap["slices"]]
        self._snap = snap
        if old_labels != new_labels:
            self._hover_slice = None
            self._pop = [0.0] * len(new_labels)
        self._render_frame(move=False)

    def quit(self) -> None:
        self._running = False
        for job in (self._poll_job, self._desktop_job, self._anim_job):
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    DesktopDonutWidget().run()
