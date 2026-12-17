import json
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "wellbeing.db"
RULES_PATH = BASE_DIR / "rules.json"

DEVICE_ID = "laptop"
MERGE_GAP_SEC = 20.0
RAW_RETENTION_DAYS = 60
VACUUM_INTERVAL_DAYS = 30


def get_conn(autocommit: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(
        str(DB_PATH),
        timeout=15.0,
        isolation_level=None if autocommit else "",
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS activity_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device TEXT NOT NULL DEFAULT 'laptop',
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    duration_sec REAL NOT NULL DEFAULT 0,
                    process_name TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT '',
                    window_title TEXT NOT NULL DEFAULT ''
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_date_device "
                "ON activity_sessions(date, device);"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_summary (
                    date TEXT NOT NULL,
                    device TEXT NOT NULL DEFAULT 'laptop',
                    process_name TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT '',
                    total_sec REAL NOT NULL DEFAULT 0,
                    session_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (date, device, process_name, domain)
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_stats (
                    date TEXT NOT NULL,
                    device TEXT NOT NULL DEFAULT 'laptop',
                    idle_sec REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (date, device)
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
    finally:
        conn.close()


def normalize_domain(domain: str | None) -> str:
    d = (domain or "").strip().lower()
    if d.startswith("www."):
        d = d[4:]
    return d


def set_meta(key: str, value: str) -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                "INSERT INTO app_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value;",
                (key, value),
            )
    finally:
        conn.close()


def get_meta(key: str) -> str | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key = ?;", (key,)
        ).fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def load_rules() -> dict:
    try:
        with RULES_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {
            "browser_processes": ["msedge.exe", "chrome.exe", "brave.exe"],
            "rules": [],
            "title_fallbacks": [],
            "browser_fallback": {
                "app": "Edge (Other Browsing)",
                "category": "Browsing & Utilities",
            },
        }


def resolve_rule(process_name: str, domain: str, rules_cfg: dict) -> dict:
    proc_lower = (process_name or "").strip().lower()
    dom = normalize_domain(domain)
    browsers = {b.lower() for b in rules_cfg.get("browser_processes", [])}
    is_browser = proc_lower in browsers

    for rule in rules_cfg.get("rules", []):
        if "domain_match" in rule and is_browser and dom:
            target = normalize_domain(rule["domain_match"])
            if dom == target or dom.endswith("." + target):
                return {
                    "app": rule["app"],
                    "category": rule["category"],
                    "is_browser_fallback": False,
                }
        if "process_match" in rule and proc_lower == rule["process_match"].lower():
            return {
                "app": rule["app"],
                "category": rule["category"],
                "is_browser_fallback": False,
            }

    if is_browser:
        fb = rules_cfg.get("browser_fallback", {})
        return {
            "app": fb.get("app", "Browser (Other)"),
            "category": fb.get("category", "Browsing & Utilities"),
            "is_browser_fallback": True,
        }

    clean_name = process_name[:-4] if proc_lower.endswith(".exe") else process_name
    clean_name = clean_name.strip() or "Unknown App"
    return {
        "app": clean_name,
        "category": "Uncategorized",
        "is_browser_fallback": False,
    }


def _split_midnight(prev_dt: datetime, now_dt: datetime):
    segments = []
    cur = prev_dt
    while cur.date() < now_dt.date():
        next_midnight = datetime.combine(cur.date() + timedelta(days=1), time.min)
        end_of_day = next_midnight - timedelta(milliseconds=1)
        dur = (next_midnight - cur).total_seconds()
        if dur > 0:
            segments.append((cur.date().isoformat(), cur, end_of_day, dur))
        cur = next_midnight

    dur = (now_dt - cur).total_seconds()
    if dur > 0:
        segments.append((cur.date().isoformat(), cur, now_dt, dur))
    return segments


def record_heartbeat(
    prev_dt: datetime,
    now_dt: datetime,
    process_name: str,
    domain: str,
    window_title: str,
    device: str = DEVICE_ID,
) -> None:
    dom = normalize_domain(domain)
    title = (window_title or "")[:240]
    segments = _split_midnight(prev_dt, now_dt)
    if not segments:
        return

    conn = get_conn()
    try:
        with conn:
            for seg_date, seg_start, seg_end, seg_dur in segments:
                last = conn.execute(
                    """
                    SELECT id, date, end_time, process_name, domain, duration_sec
                    FROM activity_sessions
                    WHERE device = ?
                    ORDER BY id DESC
                    LIMIT 1;
                    """,
                    (device,),
                ).fetchone()

                can_merge = False
                if last:
                    last_end = datetime.fromisoformat(last["end_time"])
                    gap = (seg_start - last_end).total_seconds()
                    if (
                        last["date"] == seg_date
                        and last["process_name"].lower() == process_name.lower()
                        and last["domain"] == dom
                        and -1.0 <= gap <= MERGE_GAP_SEC
                    ):
                        can_merge = True

                if can_merge:
                    conn.execute(
                        """
                        UPDATE activity_sessions
                        SET end_time = ?,
                            duration_sec = duration_sec + ?,
                            window_title = ?
                        WHERE id = ?;
                        """,
                        (seg_end.isoformat(timespec="seconds"), seg_dur, title, last["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO activity_sessions
                            (device, date, start_time, end_time, duration_sec, process_name, domain, window_title)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            device,
                            seg_date,
                            seg_start.isoformat(timespec="seconds"),
                            seg_end.isoformat(timespec="seconds"),
                            seg_dur,
                            process_name,
                            dom,
                            title,
                        ),
                    )
    finally:
        conn.close()


def add_idle_seconds(date_str: str, seconds: float, device: str = DEVICE_ID) -> None:
    if seconds <= 0:
        return
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO daily_stats(date, device, idle_sec)
                VALUES(?, ?, ?)
                ON CONFLICT(date, device) DO UPDATE
                SET idle_sec = idle_sec + excluded.idle_sec;
                """,
                (date_str, device, seconds),
            )
    finally:
        conn.close()


def add_idle_range(prev_dt: datetime, now_dt: datetime, device: str = DEVICE_ID) -> None:
    segments = _split_midnight(prev_dt, now_dt)
    if not segments:
        return
    conn = get_conn()
    try:
        with conn:
            for seg_date, _seg_start, _seg_end, seg_dur in segments:
                if seg_dur <= 0:
                    continue
                conn.execute(
                    """
                    INSERT INTO daily_stats(date, device, idle_sec)
                    VALUES(?, ?, ?)
                    ON CONFLICT(date, device) DO UPDATE
                    SET idle_sec = idle_sec + excluded.idle_sec;
                    """,
                    (seg_date, device, seg_dur),
                )
    finally:
        conn.close()


def rollup_and_cleanup() -> None:
    today_str = date.today().isoformat()
    last_rollup = get_meta("last_rollup_date")
    if last_rollup == today_str:
        return

    cutoff = (date.today() - timedelta(days=RAW_RETENTION_DAYS)).isoformat()
    conn = get_conn()
    try:
        with conn:
            old_rows = conn.execute(
                """
                SELECT date, device, process_name, domain,
                       SUM(duration_sec) AS total_sec,
                       COUNT(*) AS session_count
                FROM activity_sessions
                WHERE date < ?
                GROUP BY date, device, process_name, domain;
                """,
                (cutoff,),
            ).fetchall()

            for row in old_rows:
                conn.execute(
                    """
                    INSERT INTO daily_summary
                        (date, device, process_name, domain, total_sec, session_count)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(date, device, process_name, domain) DO UPDATE SET
                        total_sec = total_sec + excluded.total_sec,
                        session_count = session_count + excluded.session_count;
                    """,
                    (
                        row["date"],
                        row["device"],
                        row["process_name"],
                        row["domain"],
                        row["total_sec"],
                        row["session_count"],
                    ),
                )

            if old_rows:
                conn.execute("DELETE FROM activity_sessions WHERE date < ?;", (cutoff,))

            conn.execute(
                "INSERT INTO app_meta(key, value) VALUES('last_rollup_date', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value;",
                (today_str,),
            )
    finally:
        conn.close()

    # Periodic VACUUM on an autocommit connection so SQLite shrinks the file safely
    last_vac = get_meta("last_vacuum_date")
    needs_vacuum = False
    if not last_vac:
        needs_vacuum = True
    else:
        try:
            delta_days = (date.today() - date.fromisoformat(last_vac)).days
            needs_vacuum = delta_days >= VACUUM_INTERVAL_DAYS
        except ValueError:
            needs_vacuum = True

    if needs_vacuum:
        vac_conn = get_conn(autocommit=True)
        try:
            vac_conn.execute("VACUUM;")
        finally:
            vac_conn.close()
        set_meta("last_vacuum_date", today_str)
