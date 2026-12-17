# Laptop Wellbeing

A private, local-first Digital Wellbeing monitor for Windows. It tracks active desktop applications and Microsoft Edge tab domains in the background, stores summarized usage locally in SQLite, and serves an interactive dashboard at `http://127.0.0.1:5000`.

## Features

- **Local-only tracking:** Runs entirely on your machine with no cloud sync or login.
- **App & browser tab awareness:** Polls the foreground window via Python (`ctypes` and `psutil`) and pairs with a lightweight Manifest V3 Edge extension for active domain tracking.
- **Lightweight SQLite storage:** Uses WAL mode and heartbeat-based session merging to roll raw events into hourly sessions and daily summaries.
- **Live web dashboard:** FastAPI + Chart.js interface showing daily category breakdowns, **Apps & Sites** drilldowns, Focus Blocks (`20m+`), App Switches, Idle Paused time, and a Weekly Screen Time (Sun–Sat) chart.
- **Silent Windows startup:** `start_hidden.vbs` launches both background scripts without keeping terminal windows open.
- **Custom categorization:** Edit `rules.json` anytime to organize apps and websites; changes take effect on dashboard refresh without restarting the tracker.

## Repository Structure

```text
laptop-wellbeing/
├── dashboard/           # Local web dashboard (index.html + Chart.js)
├── edge_extension/      # Manifest V3 Edge extension (Laptop Wellbeing Tab Bridge)
├── db.py                # SQLite schema, WAL mode & session aggregation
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
git clone [https://github.com/itsmeamitesh01/laptop-wellbeing.git]
cd laptop-wellbeing
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create your local `rules.json`

Copy `rules.example.json` to `rules.json` and customize categories, apps, and domains. `rules.json` is ignored by Git so your personal site list stays local.

```powershell
Copy-Item rules.example.json rules.json
```

### 3. Load the Microsoft Edge extension

1. Open `edge://extensions` in Microsoft Edge.
2. Enable **Developer mode**.
3. Click **Load unpacked** and select the `edge_extension/` folder.
4. Keep the extension enabled (no need to pin it—it runs in the background as a service worker).

> **Note:** Seeing *"Extensions are not allowed on edge://newtab"* in Edge's extension menu is normal browser behavior on internal pages (`edge://newtab`, `edge://settings`, `edge://extensions`). Tracking falls back to the window title on internal pages and works normally on regular websites.

### 4. Start the tracker and dashboard

- **Test visibly first (two terminals):**
  ```powershell
  python server.py
  python tracker.py
  ```
- **Run silently in the background:**
  Double-click `start_hidden.vbs`. It uses `.venv\Scripts\pythonw.exe` when packages are installed there, or falls back to `pythonw` on your system `PATH`.

Open `http://127.0.0.1:5000` in Microsoft Edge. The top-left status indicators should turn green:
- **Tracker active**
- **Edge ext linked** *(shows amber `Title fallback mode` until a regular website tab is visited)*

Health check endpoint: `http://127.0.0.1:5000/api/health`

## Auto-Start on Windows Sign-In

1. Right-click `start_hidden.vbs` inside the repository folder → **Create shortcut**. *(On Windows 11, open **Show more options** first.)*
2. Press `Win + R`, type `shell:startup`, and press **Enter**.
3. Move **only the shortcut** (`.lnk`) into the `Startup` folder so the original `start_hidden.vbs` stays next to `server.py` and `tracker.py`.

To stop or restart background processes, open **Task Manager → Details**, enable the **Command line** column if helpful, and end the two `pythonw.exe` processes.

## Privacy

Runtime data is excluded via `.gitignore`:
- `wellbeing.db` (plus `-wal`, `-shm`, and journal files)
- `*.log` (`server.log`, `tracker.log`)
- `rules.json`
- `.venv/` and Python cache files

## Troubleshooting

- **Dashboard shows `ERR_CONNECTION_REFUSED`:** Check Task Manager → **Details** for two `pythonw.exe` processes, inspect `server.log` / `tracker.log`, and confirm packages (`fastapi`, `uvicorn`, `psutil`) are installed in whichever Python environment `start_hidden.vbs` picks.
- **No browser domains showing:** Confirm the extension is enabled at `edge://extensions`, visit a regular site (not `edge://newtab`), and refresh `http://127.0.0.1:5000`. Inspect the **service worker** console under the extension card if the status stays amber.

## License

See `LICENSE` for details.

HEllo