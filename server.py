import json
import sqlite3
import sys
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from categorizer import (
    MAX_SLICES as CAT_MAX_SLICES,
    MISC_NAME,
    OTHER_NAME,
    build_umbrella_summary,
    classify_row,
    get_compiled_rules,
)

from db import (
    BASE_DIR,
    DEVICE_ID,
    get_conn,
    get_meta,
    init_db,
    load_rules,
    normalize_domain,
    resolve_rule,
    rollup_and_cleanup,
    set_meta,
)

# Handle silent pythonw.exe mode cleanly
HEADLESS = sys.stdout is None or sys.stderr is None
if HEADLESS:
    log_file = (BASE_DIR / "server.log").open("a", encoding="utf-8", buffering=1)
    sys.stdout = log_file
    sys.stderr = log_file

DASHBOARD_HTML = BASE_DIR / "dashboard" / "index.html"
RULES_PATH = BASE_DIR / "rules.json"
FOCUS_BLOCK_MIN_SEC = 1200.0  # 20 minutes
FOCUS_GAP_TOLERANCE_SEC = 120.0


class ActiveTabPayload(BaseModel):
    domain: str = ""
    title: str = ""
    incognito: bool = False
    reason: str = ""


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    rollup_and_cleanup()
    yield


app = FastAPI(title="Laptop Wellbeing", lifespan=lifespan)

# Allow only local dashboard and browser extensions
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(chrome-extension://.*|extension://.*|http://127\.0\.0\.1:5000|http://localhost:5000)$",
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/")
def serve_dashboard():
    if not DASHBOARD_HTML.exists():
        raise HTTPException(status_code=404, detail="dashboard/index.html not found")
    return FileResponse(
    str(DASHBOARD_HTML),
    headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
)


@app.get("/api/health")
def health():
    return {"status": "ok", "ts": time.time()}


@app.post("/api/active-tab")
def receive_active_tab(payload: ActiveTabPayload):
    data = {
        "domain": "" if payload.incognito else normalize_domain(payload.domain),
        "title": "" if payload.incognito else payload.title[:240],
        "incognito": bool(payload.incognito),
        "reason": payload.reason,
        "ts": time.time(),
    }
    set_meta("active_browser_tab", json.dumps(data))
    return {"ok": True}


@app.get("/api/rules")
def get_rules():
    return load_rules()


def _fetch_day_aggregates(date_str: str) -> list[dict]:
    conn = get_conn()
    try:
        try:
            rows = conn.execute(
                """
                SELECT process_name, domain, SUM(duration_sec) AS total_sec, MAX(rowid) AS last_rowid
                FROM activity_sessions
                WHERE date = ? AND device = ?
                GROUP BY process_name, domain
                UNION ALL
                SELECT process_name, domain, total_sec, 0 AS last_rowid
                FROM daily_summary
                WHERE date = ? AND device = ?;
                """,
                (date_str, DEVICE_ID, date_str, DEVICE_ID),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = conn.execute(
                """
                SELECT process_name, domain, SUM(duration_sec) AS total_sec, 0 AS last_rowid
                FROM activity_sessions
                WHERE date = ? AND device = ?
                GROUP BY process_name, domain
                UNION ALL
                SELECT process_name, domain, total_sec, 0 AS last_rowid
                FROM daily_summary
                WHERE date = ? AND device = ?;
                """,
                (date_str, DEVICE_ID, date_str, DEVICE_ID),
            ).fetchall()

        merged_sec: dict[tuple[str, str], float] = defaultdict(float)
        merged_last: dict[tuple[str, str], int] = defaultdict(int)
        for r in rows:
            key = (r["process_name"], r["domain"])
            merged_sec[key] += float(r["total_sec"] or 0)
            merged_last[key] = max(merged_last[key], int(r["last_rowid"] or 0))

        return [
            {
                "process_name": p,
                "domain": d,
                "total_sec": sec,
                "last_rowid": merged_last[(p, d)],
            }
            for (p, d), sec in merged_sec.items()
            if sec > 0
        ]
    finally:
        conn.close()


def _fetch_week_days(selected: date, mode: str, filter_item: str, rules_cfg: dict) -> list[dict]:
    # Sun-Sat week matching Android Digital Wellbeing
    days_since_sunday = (selected.weekday() + 1) % 7
    sunday = selected - timedelta(days=days_since_sunday)
    labels = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

    dates = [(sunday + timedelta(days=i)).isoformat() for i in range(7)]
    placeholders = ",".join("?" for _ in dates)

    conn = get_conn()
    try:
        rows = conn.execute(
            f"""
            SELECT date, process_name, domain, SUM(duration_sec) AS total_sec
            FROM activity_sessions
            WHERE date IN ({placeholders}) AND device = ?
            GROUP BY date, process_name, domain
            UNION ALL
            SELECT date, process_name, domain, total_sec
            FROM daily_summary
            WHERE date IN ({placeholders}) AND device = ?;
            """,
            (*dates, DEVICE_ID, *dates, DEVICE_ID),
        ).fetchall()
    finally:
        conn.close()

    totals = {d: 0.0 for d in dates}
    filtered = {d: 0.0 for d in dates}
    compiled_rules = get_compiled_rules(BASE_DIR / "rules.json")
    known_categories = (
        set(compiled_rules["color_map"].keys())
        | set(compiled_rules["app_map"].values())
        | {cat for _pat, cat in compiled_rules["domain_patterns"]}
        | {MISC_NAME}
    )
    use_filter = bool(filter_item and filter_item != OTHER_NAME)
    filter_as_category = mode in ("umbrella", "categories") or filter_item in known_categories

    for r in rows:
        d = r["date"]
        sec = float(r["total_sec"] or 0)
        totals[d] += sec

        if not use_filter:
            filtered[d] += sec
            continue

        proc_name = r["process_name"] or ""
        dom = r["domain"] or ""
        if filter_as_category:
            cat_name, _label, _color = classify_row(proc_name, dom, compiled_rules)
            if cat_name == filter_item:
                filtered[d] += sec
        else:
            meta = resolve_rule(proc_name, dom, rules_cfg)
            if meta["app"] == filter_item:
                filtered[d] += sec

    return [
        {
            "date": dates[i],
            "label": labels[i],
            "total_sec": round(totals[dates[i]], 1),
            "filtered_sec": round(filtered[dates[i]], 1),
        }
        for i in range(7)
    ]



def _fetch_day_metrics(date_str: str, rules_cfg: dict) -> dict:
    conn = get_conn()
    try:
        raw_rows = conn.execute(
            """
            SELECT start_time, end_time, duration_sec, process_name, domain
            FROM activity_sessions
            WHERE date = ? AND device = ?
            ORDER BY start_time ASC;
            """,
            (date_str, DEVICE_ID),
        ).fetchall()

        idle_row = conn.execute(
            "SELECT idle_sec FROM daily_stats WHERE date = ? AND device = ?;",
            (date_str, DEVICE_ID),
        ).fetchone()
        idle_sec = float(idle_row["idle_sec"]) if idle_row else 0.0
    finally:
        conn.close()

    if not raw_rows:
        # Older rolled-up days keep daily totals and idle_sec, without raw timeline counters
        return {"focus_blocks": None, "app_switches": None, "idle_sec": round(idle_sec, 1)}

    app_switches = 0
    prev_identity = None
    focus_blocks = 0

    cur_cat = None
    cur_end = None
    cur_dur = 0.0

    for r in raw_rows:
        identity = (r["process_name"].lower(), r["domain"])
        if prev_identity is not None and identity != prev_identity:
            app_switches += 1
        prev_identity = identity

        cat = resolve_rule(r["process_name"], r["domain"], rules_cfg)["category"]
        s_dt = datetime.fromisoformat(r["start_time"])
        e_dt = datetime.fromisoformat(r["end_time"])
        dur = float(r["duration_sec"] or 0)

        if cur_cat == cat and cur_end is not None and (s_dt - cur_end).total_seconds() <= FOCUS_GAP_TOLERANCE_SEC:
            if e_dt > cur_end:
                cur_end = e_dt
            cur_dur += dur
        else:
            if cur_dur >= FOCUS_BLOCK_MIN_SEC:
                focus_blocks += 1
            cur_cat = cat
            cur_end = e_dt
            cur_dur = dur

    if cur_dur >= FOCUS_BLOCK_MIN_SEC:
        focus_blocks += 1

    return {
        "focus_blocks": focus_blocks,
        "app_switches": app_switches,
        "idle_sec": round(idle_sec, 1),
    }


def _get_status() -> dict:
    conn = get_conn()
    try:
        last = conn.execute(
            "SELECT end_time FROM activity_sessions WHERE device = ? ORDER BY id DESC LIMIT 1;",
            (DEVICE_ID,),
        ).fetchone()
    finally:
        conn.close()

    tracker_live = False
    if last:
        try:
            age = (datetime.now() - datetime.fromisoformat(last["end_time"])).total_seconds()
            tracker_live = age <= 60
        except ValueError:
            pass

    ext_live = False
    raw_ext = get_meta("active_browser_tab")
    if raw_ext:
        try:
            ext_age = time.time() - float(json.loads(raw_ext).get("ts", 0))
            ext_live = ext_age <= 300
        except (ValueError, TypeError):
            pass

    return {"tracker_live": tracker_live, "extension_connected": ext_live}


@app.get("/api/dashboard")
def get_dashboard(
    date_str: str | None = Query(default=None, alias="date"),
    mode: Literal["umbrella", "apps", "categories"] = Query(default="umbrella"),
    filter_item: str = Query(default=""),
):
    if date_str:
        try:
            selected = date.fromisoformat(date_str)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format (use YYYY-MM-DD)")
    else:
        selected = date.today()

    iso = selected.isoformat()
    rules_cfg = load_rules()
    raw_aggs = _fetch_day_aggregates(iso)

    groups: dict[str, dict] = {}
    total_sec = 0.0

    for item in raw_aggs:
        sec = item["total_sec"]
        total_sec += sec
        meta = resolve_rule(item["process_name"], item["domain"], rules_cfg)
        key = meta["app"] if mode == "apps" else meta["category"]

        if key not in groups:
            groups[key] = {
                "name": key,
                "category": meta["category"],
                "total_sec": 0.0,
                "children_map": defaultdict(lambda: {"label": "", "sublabel": "", "seconds": 0.0}),
            }

        groups[key]["total_sec"] += sec

        # Populate expandable children for browser fallback (minor domains) or category view (apps + sites)
        if mode == "apps" and meta["is_browser_fallback"]:
            dom_label = item["domain"] if item["domain"] else "New Tab / Internal"
            entry = groups[key]["children_map"][dom_label]
            entry["label"] = dom_label
            entry["sublabel"] = item["process_name"]
            entry["seconds"] += sec
        elif mode == "categories":
            app_label = meta["app"]
            entry = groups[key]["children_map"][app_label]
            entry["label"] = app_label
            entry["sublabel"] = item["domain"] if item["domain"] else item["process_name"]
            entry["seconds"] += sec

    ranked = []
    for g in sorted(groups.values(), key=lambda x: x["total_sec"], reverse=True):
        children = sorted(
            [
                {
                    "label": c["label"],
                    "sublabel": c["sublabel"],
                    "seconds": round(c["seconds"], 1),
                }
                for c in g["children_map"].values()
            ],
            key=lambda c: c["seconds"],
            reverse=True,
        )
        ranked.append(
            {
                "name": g["name"],
                "category": g["category"],
                "seconds": round(g["total_sec"], 1),
                "percent": round((g["total_sec"] / total_sec) * 100, 1) if total_sec > 0 else 0.0,
                "children": children,
            }
        )

    # Unified Top-5 umbrella rollup (Top 4 + 5th "Other") shared with widget.py
    umbrella_rows = [
        (
            item["process_name"],
            item["domain"],
            item["total_sec"],
            item.get("last_rowid", 0),
        )
        for item in raw_aggs
    ]
    umbrella_summary = build_umbrella_summary(
        umbrella_rows,
        rules_path=RULES_PATH,
        max_slices=CAT_MAX_SLICES,
    )
    donut = [
        {
            "name": s["label"],
            "seconds": round(s["sec"], 1),
            "percent": s["pct"],
            "color": s["color"],
            "is_other": bool(s["is_other"]),
            "child_count": int(s["child_count"]),
            "children": [
                {
                    "name": c["name"],
                    "seconds": round(c["sec"], 1),
                    "percent": c["pct"],
                }
                for c in s["children"]
            ],
        }
        for s in umbrella_summary["slices"]
    ]

    week_days = _fetch_week_days(selected, mode, filter_item, rules_cfg)
    metrics = _fetch_day_metrics(iso, rules_cfg)

    return {
        "date": iso,
        "date_label": selected.strftime("%a, %b %d"),
        "today": date.today().isoformat(),
        "mode": mode,
        "filter_item": filter_item,
        "total_sec": round(total_sec, 1),
        "donut": donut,
        "ranked": ranked,
        "week_days": week_days,
        "metrics": metrics,
        "status": _get_status(),
    }


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=5000,
        log_config=None if HEADLESS else uvicorn.config.LOGGING_CONFIG,
        use_colors=False if HEADLESS else True,
    )
