# ScreenRing

Ever wondered how much of your day actually goes into your laptop—and where those hours really disappear?

**ScreenRing** is a private, local-first screen-time monitor for Windows. It tracks active desktop apps and Microsoft Edge tabs quietly in the background, stores usage locally in SQLite, and surfaces everything in a floating desktop donut widget plus a local dashboard at `http://127.0.0.1:5000`—with no accounts, cloud sync, or telemetry.

<!-- Tip: Add 1–2 screenshots here (dashboard + desktop widget) once pushed—visuals hook readers faster than text. -->

## Screenshots

<p align="center">
  <img src="assets/dashboard_v2.png" alt="ScreenRing Dashboard" width="420" />
  &nbsp;&nbsp;
  <img src="assets/widget_v2.png" alt="ScreenRing Floating Widget" width="220" />
</p>

<!-- <detailss>
<summary><b>View Activity Breakdown</b></summary>
<br />
<p align="center">
  <img src="assets/breakdown.png" alt="Activity Breakdown" width="520" />
</p>
</details> -->



## v1 → v2

| Area | What v1 had | What's new in v2 |
| :--- | :--- | :--- |
| **UI & Overview** | Web dashboard (`Apps & Sites` / `Categories` views, Focus Blocks `20m+`, App Switches, Idle Paused, Sun–Sat weekly bar chart) | Added floating desktop donut widget (`widget.py`, Tkinter + Pillow) with `Card Tint` opacity presets (`55%`–`100%`), `Drag` handle, and live status dot |
| **Categorization** | Flat `rules.json` rules with manual app/domain grouping | Shared Top-5 umbrella rollup (`categorizer.py`) syncing widget & dashboard: Top 4 umbrellas + `Other`, with single-open accordions (`Other` stops at level-1 categories) |
| **Time Accuracy** | Heartbeat merging + 60-day raw retention (`daily_summary`) & 30-day `VACUUM` | Strict `00:00` midnight resets across active time, idle time (`add_idle_range`), Focus Blocks, App Switches, and Weekly Trend |
| **Reliability** | Silent launcher (`start_hidden.vbs`) for `server.py` + `tracker.py` | Win32 single-instance mutex in `tracker.py` to prevent duplicate-process double-counting, plus `no-store` cache headers on `/` |
| **Dashboard UX** | Donut hover tooltips + separate list/chart mode dropdown | Disabled obstructing donut hover tooltip/pop-out (click-to-filter stays); Weekly Trend bars tint to match the selected umbrella |

## Quick Start (Windows)

> [!TIP]
> **One-click launch (recommended):**
> Clone/download the repo and double-click **`screenring.bat`**.
> It automatically sets up `.venv`, installs dependencies, copies `rules.example.json` → `rules.json`, starts the tracker + floating widget, and opens `http://127.0.0.1:5000`.

<details>
<summary><b>Manual setup (PowerShell)</b></summary>

```powershell
git clone [https://github.com/itsmeamitesh01/screenring.git](https://github.com/itsmeamitesh01/screenring.git)
cd screenring
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item rules.example.json rules.json
```

1. **Optional (recommended) — load the Edge extension:** open `edge://extensions` → enable **Developer mode** → **Load unpacked** → select `edge_extension/`.
2. **Run silently:** double-click `start_hidden.vbs` (starts `server.py` + `tracker.py`), and launch the widget with `pythonw widget.py`.
3. **Open the dashboard:** visit `http://127.0.0.1:5000` in Microsoft Edge. Both status dots turn green (`Tracker active` / `Edge ext linked`).

*To test visibly first, run `python server.py`, `python tracker.py`, and `python widget.py` in separate terminals.*
</details>

---

## Project Structure

```text
screenring/
├── categorizer.py       # Shared v2 Top-5 umbrella taxonomy & rollup
├── db.py                # SQLite WAL storage, midnight splits, rollup & VACUUM
├── tracker.py           # Foreground window + idle polling (single-instance locked)
├── server.py            # FastAPI server hosting dashboard & local API
├── widget.py            # Floating Tkinter/Pillow desktop donut widget
├── dashboard/           # Single-page dark dashboard (index.html + Chart.js)
├── edge_extension/      # Manifest V3 Edge extension (ScreenRing Tab Bridge)
├── start_hidden.vbs     # Silent launcher for server.py & tracker.py
├── rules.example.json   # Schema v2 template (copy to private rules.json)
└── requirements.txt     # fastapi, uvicorn, psutil, Pillow
```

---

<details>
<summary><b>Auto-start on Windows sign-in & stopping</b></summary>

1. Right-click `start_hidden.vbs` → **Create shortcut**, press `Win + R` → `shell:startup`, and move **only the `.lnk` shortcut** into `Startup`. It uses `.venv\Scripts\pythonw.exe` when `fastapi`, `uvicorn`, and `psutil` are installed there, or falls back to `pythonw` on `PATH`.
2. Add the desktop widget as a **separate** Startup shortcut so closing it with `×` leaves tracking running:
   ```powershell
   $repo = (Get-Location).Path
   $pyw = if (Test-Path "$repo\.venv\Scripts\pythonw.exe") { "$repo\.venv\Scripts\pythonw.exe" } else { (Get-Command pythonw.exe).Source }
   $wsh = New-Object -ComObject WScript.Shell
   $lnk = $wsh.CreateShortcut("$([Environment]::GetFolderPath('Startup'))\WellBeing Widget.lnk")
   $lnk.TargetPath = $pyw
   $lnk.Arguments = "`"$repo\widget.py`""
   $lnk.WorkingDirectory = $repo
   $lnk.Save()
   ```
3. **Stop processes:** use **Task Manager → Details** (enable the *Command line* column) or PowerShell:
   ```powershell
   Get-CimInstance Win32_Process |
       Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'tracker\.py|server\.py|widget\.py' } |
       ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
   ```

> **Note:** Microsoft plans to disable VBScript by default on newer Windows 11 builds (24H2+) around 2027. If `start_hidden.vbs` stops launching after a future update, run `server.py` and `tracker.py` directly via Windows Task Scheduler using `pythonw.exe`.

</details>

<details>
<summary><b>Privacy & configuration (<code>rules.json</code>)</b></summary>

* All data stays on `127.0.0.1` inside `wellbeing.db`. Incognito tabs drop both domain and title before saving.
* Personal/runtime files are excluded via `.gitignore`: `*.db` (WAL/SHM/backup snapshots), `*.log`, `rules.json`, `.venv/`, `__pycache__/`, and `*.lnk`.
* `rules.json` supports `schema_version: 2` (`categories`, `aliases`) alongside `browser_processes`, `title_fallbacks`, and `browser_fallback`. Older v1 rule files continue working using `categorizer.py`'s built-in taxonomy.

</details>

<details>
<summary><b>Troubleshooting & local API</b></summary>

* **`ERR_CONNECTION_REFUSED`:** Check **Task Manager → Details** for running `pythonw.exe` processes, inspect `server.log` / `tracker.log`, and verify `fastapi`, `uvicorn`, `psutil`, and `Pillow` are installed in the active Python environment.
* **No browser domains / amber `Title fallback mode`:** Ensure the extension is enabled at `edge://extensions` and visit a regular site. Seeing *"Extensions are not allowed on edge://newtab"* is normal Edge behavior on internal pages (`edge://newtab`, `edge://settings`, `edge://extensions`).
* **Local endpoints (`127.0.0.1:5000`):** `GET /` (dashboard, `no-store`), `GET /api/health`, `GET /api/dashboard` (`date`, `mode=umbrella|apps|categories`, `filter_item`), `POST /api/active-tab`, `GET /api/rules`.

</details>

## License

See `LICENSE` for details.
