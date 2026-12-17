import ctypes
import json
import re
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import psutil

from db import (
    BASE_DIR,
    add_idle_range,
    get_meta,
    init_db,
    load_rules,
    normalize_domain,
    record_heartbeat,
    rollup_and_cleanup,
)

# Redirect stdout/stderr when launched silently via pythonw.exe
if sys.stdout is None or sys.stderr is None:
    log_path = BASE_DIR / "tracker.log"
    log_file = log_path.open("a", encoding="utf-8", buffering=1)
    sys.stdout = log_file
    sys.stderr = log_file

POLL_INTERVAL_SEC = 5.0
MAX_TICK_SEC = 15.0  # Ignore large jumps caused by sleep/hibernate
IDLE_THRESHOLD_SEC = 180.0
EXT_STALE_SEC = 180.0

IGNORED_PROCESSES = {"lockapp.exe", "logonui.exe"}
ERROR_ALREADY_EXISTS = 183
SINGLE_INSTANCE_MUTEX = "Local\\LaptopWellbeingTrackerMutex"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetForegroundWindow.argtypes = []
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.EnumChildWindows.restype = wintypes.BOOL
user32.EnumChildWindows.argtypes = [wintypes.HWND, WNDENUMPROC, wintypes.LPARAM]
kernel32.GetTickCount.restype = wintypes.DWORD
kernel32.GetTickCount.argtypes = []
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.GetLastInputInfo.restype = wintypes.BOOL
user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]


def acquire_single_instance_lock() -> tuple[bool, int | None]:
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
    last_err = ctypes.get_last_error()
    if not handle:
        print(
            f"[{datetime.now().isoformat(timespec='seconds')}] "
            f"Warning: could not create mutex (err={last_err}); continuing."
        )
        return True, None
    if last_err == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return False, None
    return True, handle


def get_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    # Mask to 32 bits to handle the ~49.7-day GetTickCount rollover cleanly
    elapsed_ms = (kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF
    return elapsed_ms / 1000.0


def _get_process_name(pid: int) -> str:
    if pid <= 0:
        return ""
    try:
        return psutil.Process(pid).name() or ""
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return ""


def _resolve_uwp_child_process(hwnd: int, host_pid: int) -> str:
    child_pids: list[int] = []

    @WNDENUMPROC
    def enum_cb(child_hwnd, _lparam):
        cpid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(child_hwnd, ctypes.byref(cpid))
        if cpid.value and cpid.value != host_pid:
            child_pids.append(cpid.value)
        return True

    user32.EnumChildWindows(hwnd, enum_cb, 0)
    for cpid in child_pids:
        cname = _get_process_name(cpid)
        if cname and cname.lower() != "applicationframehost.exe":
            return cname
    return "ApplicationFrameHost.exe"


def get_active_window() -> tuple[str, str]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc_name = _get_process_name(pid.value)

    if proc_name.lower() == "applicationframehost.exe":
        proc_name = _resolve_uwp_child_process(hwnd, pid.value)

    length = user32.GetWindowTextLengthW(hwnd)
    if length > 0:
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
    else:
        title = ""

    return proc_name, title


def _clean_browser_title(title: str) -> str:
    t = (title or "").replace("\u200b", " ").strip()
    t = re.sub(r"\s+and\s+\d+\s+more\s+pages?\b.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*[-–—]\s*(?:Personal|Work|Profile\s*\d+)\s*[-–—]\s*Microsoft\s*Edge.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*[-–—]\s*Microsoft\s*Edge.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*[-–—]\s*Google\s*Chrome.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*[-–—]\s*Brave.*$", "", t, flags=re.IGNORECASE)
    return t.strip().lower()


def _guess_domain_from_title(title: str, rules_cfg: dict) -> str:
    cleaned = _clean_browser_title(title)
    if not cleaned:
        return ""
    for item in rules_cfg.get("title_fallbacks", []):
        kw = (item.get("keyword") or "").lower()
        if kw and kw in cleaned:
            return normalize_domain(item.get("domain", ""))
    return ""


def resolve_browser_domain(window_title: str, rules_cfg: dict) -> tuple[str, str]:
    raw = get_meta("active_browser_tab")
    if raw:
        try:
            data = json.loads(raw)
            age = time.time() - float(data.get("ts", 0))
            if age <= EXT_STALE_SEC:
                if data.get("incognito"):
                    return "", "Incognito"
                ext_domain = normalize_domain(data.get("domain", ""))
                ext_title = _clean_browser_title(data.get("title", ""))
                win_clean = _clean_browser_title(window_title)
                titles_match = (
                    not ext_title
                    or not win_clean
                    or ext_title[:16] in win_clean
                    or win_clean[:16] in ext_title
                )
                if titles_match:
                    return ext_domain, window_title
        except (ValueError, TypeError):
            pass

    # Fallback for Guest windows or if extension isn't installed
    guessed = _guess_domain_from_title(window_title, rules_cfg)
    return guessed, window_title


def main() -> None:
    acquired, mutex_handle = acquire_single_instance_lock()
    if not acquired:
        print(f"[{datetime.now().isoformat(timespec='seconds')}] Tracker already running; exiting.")
        return

    try:
        init_db()
        rollup_and_cleanup()
        print(f"[{datetime.now().isoformat(timespec='seconds')}] Tracker started.")

        prev_dt = datetime.now()
        last_rules_load = 0.0
        last_rollup_check = time.time()
        rules_cfg = load_rules()
        browsers = {b.lower() for b in rules_cfg.get("browser_processes", [])}

        while True:
            time.sleep(POLL_INTERVAL_SEC)
            now_dt = datetime.now()
            tick_start_dt = prev_dt
            dt = (now_dt - tick_start_dt).total_seconds()
            prev_dt = now_dt

            # Skip sleep/hibernate spikes
            if dt <= 0 or dt > MAX_TICK_SEC:
                continue

            # Reload rules.json periodically (~60s) and check daily rollup (~1h)
            now_epoch = time.time()
            if now_epoch - last_rules_load > 60:
                rules_cfg = load_rules()
                browsers = {b.lower() for b in rules_cfg.get("browser_processes", [])}
                last_rules_load = now_epoch
            if now_epoch - last_rollup_check > 3600:
                rollup_and_cleanup()
                last_rollup_check = now_epoch

            idle_sec = get_idle_seconds()
            if idle_sec >= IDLE_THRESHOLD_SEC:
                add_idle_range(tick_start_dt, now_dt)
                continue

            proc_name, window_title = get_active_window()
            if not proc_name or proc_name.lower() in IGNORED_PROCESSES:
                add_idle_range(tick_start_dt, now_dt)
                continue

            domain = ""
            logged_title = window_title
            if proc_name.lower() in browsers:
                domain, logged_title = resolve_browser_domain(window_title, rules_cfg)

            record_heartbeat(
                prev_dt=tick_start_dt,
                now_dt=now_dt,
                process_name=proc_name,
                domain=domain,
                window_title=logged_title,
            )
    except KeyboardInterrupt:
        print(f"[{datetime.now().isoformat(timespec='seconds')}] Tracker stopped.")
    finally:
        if mutex_handle:
            kernel32.CloseHandle(mutex_handle)


if __name__ == "__main__":
    main()
