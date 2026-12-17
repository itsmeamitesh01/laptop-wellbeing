# Laptop Wellbeing

Ever wondered how much of your day actually goes into your laptop—and where those hours really disappear?

**Laptop Wellbeing** is a private, local-first screen-time monitor for Windows that answers that question without sending a single byte to the cloud. It quietly tracks active desktop apps and Microsoft Edge tabs in the background, stores summarized usage locally in SQLite, and serves a clean interactive dashboard at `http://127.0.0.1:5000`.

## Features

- **Private & local-only:** Everything stays on your machine—no accounts, no cloud sync, no telemetry.
- **App & browser tab awareness:** Tracks the active foreground window with Python (`ctypes` and `psutil`) and pairs with a lightweight Manifest V3 Edge extension for domain-level accuracy.
- **Smart, lightweight storage:** Uses SQLite WAL mode with heartbeat-based session merging. Detailed session rows stay for a rolling 60 days before rolling into long-term daily summaries (`daily_summary`), with periodic `VACUUM` compaction every 30 days.
- **Live web dashboard:** FastAPI + Chart.js interface featuring daily category breakdowns, **Apps & Sites** drilldowns, Focus Blocks (`20m+`), App Switches, Idle Paused time, and a Weekly Screen Time (Sun–Sat) chart.
- **Runs quietly in the background:** `start_hidden.vbs` launches both background scripts silently with no open terminal windows.
- **Your rules, your categories:** Edit `rules.json` anytime to group apps and websites however you like; changes show up on dashboard refresh without restarting the tracker.

## Repository Structure

```text
laptop-wellbeing/
├── dashboard/           # Local web dashboard (index.html + Chart.js)
├── edge_extension/      # Manifest V3 Edge extension (Laptop Wellbeing Tab Bridge)
├── db.py                # SQLite schema, WAL mode, rollup & cleanup
├── tracker.py           # Background foreground-window polling script
├── server.py            # FastAPI server hosting dashboard & local APIs
├── start_hidden.vbs     # Silent background launcher for Windows
├── rules.example.json   # Sample categorization rules (copy to rules.json)
├── requirements.txt     # Python dependencies
├── .gitignore           # Excludes wellbeing.db*, logs, .venv, and rules.json
└── LICENSE
```

## Setup (Windows)

### 1. Clone and install dependencies

```powershell
git clone [https://github.com/itsmeamitesh01/laptop-wellbeing.git](https://github.com/itsmeamitesh01/laptop-wellbeing.git)
cd laptop-wellbeing
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create your local `rules.json`

Copy `rules.example.json` to `rules.json` and tweak categories, apps, and domains to match your day. `rules.json` is ignored by Git so your personal site list always stays local.

```powershell
Copy-Item rules.example.json rules.json
```

### 3. Load the Microsoft Edge extension

1. Open `edge://extensions` in Microsoft Edge.
2. Turn on **Developer mode**.
3. Click **Load unpacked** and select the `edge_extension/` folder.
4. Keep the extension enabled—there's no need to pin it, since it runs quietly as a background service worker.

> [!NOTE]
> Seeing *"Extensions are not allowed on edge://newtab"* in Edge's extension menu is normal browser behavior on internal pages (`edge://newtab`, `edge://settings`, `edge://extensions`). Tracking falls back to the window title on internal pages and works normally on regular websites.

### 4. Start the tracker and dashboard

- **Test visibly first (two terminals):**
  ```powershell
  python server.py
  python tracker.py
  ```
- **Run silently in the background:**
  Double-click `start_hidden.vbs`. It uses `.venv\Scripts\pythonw.exe` when packages are installed there, or falls back to `pythonw` on your system `PATH`.

Open `http://127.0.0.1:5000` in Microsoft Edge. Both top-left indicators should turn green:
- **Tracker active**
- **Edge ext linked** *(shows amber `Title fallback mode` until you visit a regular website tab)*

Health check endpoint: `http://127.0.0.1:5000/api/health`

## Auto-Start on Windows Sign-In

1. Right-click `start_hidden.vbs` inside the repository folder → **Create shortcut**. *(On Windows 11, open **Show more options** first.)*
2. Press `Win + R`, type `shell:startup`, and press **Enter**.
3. Move **only the shortcut** (`.lnk`) into the `Startup` folder so the original `start_hidden.vbs` stays next to `server.py` and `tracker.py`.

To stop or restart the background scripts, open **Task Manager → Details** (enable the **Command line** column if needed) and end the two `pythonw.exe` processes.

> [!NOTE]
> Microsoft plans to disable VBScript by default on Windows 11 (24H2 and newer) around 2027. If auto-start stops working after a future Windows feature update, you can launch `server.py` and `tracker.py` directly via **Windows Task Scheduler** using `pythonw.exe` instead of `start_hidden.vbs`.

## Privacy

All runtime and personal files are excluded via `.gitignore`:
- `wellbeing.db` (plus `-wal`, `-shm`, and journal files)
- `*.log` (`server.log`, `tracker.log`)
- `rules.json`
- `.venv/` and Python cache files

## Troubleshooting

- **Dashboard shows `ERR_CONNECTION_REFUSED`:** Open **Task Manager → Details** and confirm two `pythonw.exe` processes are running, check `server.log` / `tracker.log`, and make sure `fastapi`, `uvicorn`, and `psutil` are installed in the Python environment `start_hidden.vbs` selects.
- **No browser domains showing:** Confirm the extension is enabled at `edge://extensions`, visit a regular site (not `edge://newtab`), and refresh `http://127.0.0.1:5000`. If the status stays amber, inspect the **service worker** console under the extension card.

## License

See `LICENSE` for details.
