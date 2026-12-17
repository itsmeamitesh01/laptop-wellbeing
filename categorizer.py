import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_RULES_PATH = BASE_DIR / "rules.json"

MAX_SLICES = 5  # 6+ active categories roll into Top 4 + "Other" as the 5th slice
OTHER_NAME = "Other"
OTHER_COLOR = "#64748b"  # Neutral slate for the rolled-up 5th bucket
MISC_NAME = "Miscellaneous"
MISC_COLOR = "#a8a29e"   # Distinct warm stone gray for unmatched apps/sites

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
GENERIC_SUBDOMAINS = {"www", "m", "web", "app", "en"}
COMMON_TLDS = {
    "com", "org", "net", "io", "dev", "ai", "co", "in", "gov", "edu",
    "tv", "me", "app", "info", "biz", "uk", "us", "ac", "site", "bike", "tech",
}

DEFAULT_RULES: dict = {
    "schema_version": 2,
    "categories": {
        "Streaming": {
            "color": "#3b82f6",
            "apps": [],
            "domains": [
                "youtube.com",
                "youtu.be",
                "music.youtube.com",
                "studio.youtube.com",
                "twitch.tv",
                "kick.com",
                "vimeo.com",
                "dailymotion.com",
            ],
        },
        "AI Tools": {
            "color": "#ef4444",
            "apps": [
                "chatgpt.exe",
                "claude.exe",
                "copilot.exe",
                "ollama.exe",
                "lm studio.exe",
                "lmstudio.exe",
            ],
            "domains": [
                "chatgpt.com",
                "chat.openai.com",
                "openai.com",
                "gemini.google.com",
                "aistudio.google.com",
                "notebooklm.google.com",
                "claude.ai",
                "anthropic.com",
                "perplexity.ai",
                "deepseek.com",
                "chat.deepseek.com",
                "grok.com",
                "copilot.microsoft.com",
                "poe.com",
                "huggingface.co",
                "cursor.com",
                "meta.ai",
            ],
        },
        "Coding & Dev": {
            "color": "#22c55e",
            "apps": [
                "code.exe",
                "devenv.exe",
                "pycharm64.exe",
                "pycharm.exe",
                "idea64.exe",
                "webstorm64.exe",
                "clion64.exe",
                "goland64.exe",
                "sublime_text.exe",
                "notepad++.exe",
                "cursor.exe",
                "windsurf.exe",
                "windowsterminal.exe",
                "powershell.exe",
                "pwsh.exe",
                "cmd.exe",
                "git-bash.exe",
                "bash.exe",
                "python.exe",
                "pythonw.exe",
                "node.exe",
                "docker desktop.exe",
                "postman.exe",
                "dbeaver.exe",
                "mysqlworkbench.exe",
                "pgadmin4.exe",
                "ssms.exe",
                "datagrip64.exe",
            ],
            "domains": [
                "github.com",
                "gist.github.com",
                "gitlab.com",
                "bitbucket.org",
                "stackoverflow.com",
                "stackexchange.com",
                "leetcode.com",
                "codechef.com",
                "codeforces.com",
                "hackerrank.com",
                "geeksforgeeks.org",
                "atcoder.jp",
                "hackerearth.com",
                "interviewbit.com",
                "kaggle.com",
                "colab.research.google.com",
                "replit.com",
                "codepen.io",
                "npmjs.com",
                "pypi.org",
                "docs.python.org",
                "developer.mozilla.org",
                "vercel.com",
                "netlify.com",
                "console.cloud.google.com",
                "aws.amazon.com",
                "portal.azure.com",
            ],
        },
        "Browsers & Search": {
            "color": "#eab308",
            "apps": [
                "msedge.exe",
                "chrome.exe",
                "firefox.exe",
                "brave.exe",
                "opera.exe",
                "opera_gx.exe",
                "vivaldi.exe",
                "arc.exe",
                "zen.exe",
            ],
            "domains": [
                "google.com",
                "google.co.in",
                "bing.com",
                "duckduckgo.com",
                "search.brave.com",
            ],
        },
        "System & Utilities": {
            "color": "#06b6d4",
            "apps": [
                "explorer.exe",
                "screenclippinghost.exe",
                "snippingtool.exe",
                "systemsettings.exe",
                "taskmgr.exe",
                "calculatorapp.exe",
                "calc.exe",
                "notepad.exe",
                "control.exe",
                "mmc.exe",
                "regedit.exe",
                "lockapp.exe",
                "searchhost.exe",
                "shellexperiencehost.exe",
                "startmenuexperiencehost.exe",
                "time.exe",
                "applicationframehost.exe",
                "anydesk.exe",
                "winrar.exe",
                "7zfm.exe",
                "photos.exe",
                "microsoft.photos.exe",
                "windowscamera.exe",
            ],
            "domains": [
                "127.0.0.1",
                "localhost",
            ],
        },
        "Productivity & Docs": {
            "color": "#6366f1",
            "apps": [
                "winword.exe",
                "excel.exe",
                "powerpnt.exe",
                "onenote.exe",
                "acrobat.exe",
                "acrord32.exe",
                "foxitpdfreader.exe",
                "sumatrapdf.exe",
                "obsidian.exe",
                "notion.exe",
                "anki.exe",
            ],
            "domains": [
                "docs.google.com",
                "sheets.google.com",
                "slides.google.com",
                "drive.google.com",
                "calendar.google.com",
                "keep.google.com",
                "forms.google.com",
                "notion.so",
                "notion.site",
                "overleaf.com",
                "coursera.org",
                "udemy.com",
                "edx.org",
                "khanacademy.org",
                "wikipedia.org",
                "medium.com",
                "substack.com",
                "trello.com",
                "linear.app",
                "atlassian.net",
                "dropbox.com",
                "onedrive.live.com",
                "office.com",
                "sharepoint.com",
                "ilovepdf.com",
                "smallpdf.com",
            ],
        },
        "Messaging": {
            "color": "#14b8a6",
            "apps": [
                "whatsapp.exe",
                "telegram.exe",
                "discord.exe",
                "slack.exe",
                "teams.exe",
                "ms-teams.exe",
                "signal.exe",
                "outlook.exe",
                "olk.exe",
                "thunderbird.exe",
                "zoom.exe",
            ],
            "domains": [
                "mail.google.com",
                "outlook.live.com",
                "outlook.office.com",
                "mail.yahoo.com",
                "mail.proton.me",
                "proton.me",
                "web.whatsapp.com",
                "whatsapp.com",
                "web.telegram.org",
                "telegram.org",
                "t.me",
                "discord.com",
                "slack.com",
                "teams.microsoft.com",
                "meet.google.com",
                "zoom.us",
            ],
        },
        "Social Media": {
            "color": "#a855f7",
            "apps": [
                "instagram.exe",
                "facebook.exe",
                "twitter.exe",
                "reddit.exe",
            ],
            "domains": [
                "instagram.com",
                "facebook.com",
                "fb.com",
                "x.com",
                "twitter.com",
                "reddit.com",
                "threads.net",
                "snapchat.com",
                "pinterest.com",
                "tumblr.com",
                "quora.com",
            ],
        },
        "Jobs & Careers": {
            "color": "#38bdf8",
            "apps": [],
            "domains": [
                "linkedin.com",
                "indeed.com",
                "in.indeed.com",
                "glassdoor.com",
                "glassdoor.co.in",
                "naukri.com",
                "wellfound.com",
                "angel.co",
                "internshala.com",
                "unstop.com",
                "foundit.in",
                "hirist.tech",
                "cutshort.io",
                "instahyre.com",
                "greenhouse.io",
                "lever.co",
                "myworkdayjobs.com",
            ],
        },
        "OTT & Entertainment": {
            "color": "#ec4899",
            "apps": [
                "netflix.exe",
                "primevideo.exe",
                "vlc.exe",
                "mpv.exe",
            ],
            "domains": [
                "netflix.com",
                "primevideo.com",
                "jiohotstar.com",
                "hotstar.com",
                "jiocinema.com",
                "zee5.com",
                "sonyliv.com",
                "mxplayer.in",
                "tv.apple.com",
                "crunchyroll.com",
                "hulu.com",
                "disneyplus.com",
                "bookmyshow.com",
                "imdb.com",
            ],
        },
        "Music & Audio": {
            "color": "#84cc16",
            "apps": [
                "spotify.exe",
                "itunes.exe",
                "applemusic.exe",
                "aimp.exe",
                "foobar2000.exe",
            ],
            "domains": [
                "open.spotify.com",
                "spotify.com",
                "music.apple.com",
                "jiosaavn.com",
                "gaana.com",
                "wynk.in",
                "soundcloud.com",
                "audible.in",
                "audible.com",
                "pocketcasts.com",
            ],
        },
        "Design & Creative": {
            "color": "#d946ef",
            "apps": [
                "mspaint.exe",
                "paintstudio.view.exe",
                "figma.exe",
                "photoshop.exe",
                "illustrator.exe",
                "afterfx.exe",
                "adobe premiere pro.exe",
                "blender.exe",
                "resolve.exe",
                "capcut.exe",
                "gimp-2.10.exe",
                "inkscape.exe",
                "obs64.exe",
                "audacity.exe",
                "lightroom.exe",
            ],
            "domains": [
                "figma.com",
                "canva.com",
                "excalidraw.com",
                "miro.com",
                "dribbble.com",
                "behance.net",
                "unsplash.com",
                "pexels.com",
                "coolors.co",
            ],
        },
        "Shopping": {
            "color": "#f97316",
            "apps": [],
            "domains": [
                "amazon.in",
                "amazon.com",
                "flipkart.com",
                "myntra.com",
                "ajio.com",
                "meesho.com",
                "nykaa.com",
                "tatacliq.com",
                "croma.com",
                "reliancedigital.in",
                "snapdeal.com",
                "firstcry.com",
                "apple.com",
                "ikea.com",
            ],
        },
        "Food & Groceries": {
            "color": "#10b981",
            "apps": [],
            "domains": [
                "swiggy.com",
                "blinkit.com",
                "zomato.com",
                "zeptonow.com",
                "zepto.com",
                "bigbasket.com",
                "jiomart.com",
                "eatsure.com",
                "dominos.co.in",
                "pizzahut.co.in",
                "mcdelivery.co.in",
                "dunzo.com",
            ],
        },
        "Travel & Booking": {
            "color": "#0ea5e9",
            "apps": [],
            "domains": [
                "makemytrip.com",
                "goibibo.com",
                "redbus.in",
                "irctc.co.in",
                "cleartrip.com",
                "easemytrip.com",
                "yatra.com",
                "ixigo.com",
                "booking.com",
                "airbnb.co.in",
                "airbnb.com",
                "agoda.com",
                "trivago.in",
                "uber.com",
                "olacabs.com",
                "rapido.bike",
                "confirmtkt.com",
                "maps.google.com",
            ],
        },
    },
    "aliases": {
        "apps": {
            "msedge.exe": "Edge (Other Browsing)",
            "chrome.exe": "Chrome (Other Browsing)",
            "firefox.exe": "Firefox (Other Browsing)",
            "brave.exe": "Brave (Other Browsing)",
            "opera.exe": "Opera (Other Browsing)",
            "opera_gx.exe": "Opera GX (Other Browsing)",
            "vivaldi.exe": "Vivaldi (Other Browsing)",
            "arc.exe": "Arc (Other Browsing)",
            "zen.exe": "Zen (Other Browsing)",
            "code.exe": "VS Code",
            "devenv.exe": "Visual Studio",
            "pycharm64.exe": "PyCharm",
            "pycharm.exe": "PyCharm",
            "idea64.exe": "IntelliJ IDEA",
            "webstorm64.exe": "WebStorm",
            "sublime_text.exe": "Sublime Text",
            "notepad++.exe": "Notepad++",
            "windowsterminal.exe": "Terminal",
            "powershell.exe": "PowerShell",
            "pwsh.exe": "PowerShell",
            "cmd.exe": "Command Prompt",
            "python.exe": "Python",
            "pythonw.exe": "Python",
            "docker desktop.exe": "Docker Desktop",
            "explorer.exe": "File Explorer",
            "screenclippinghost.exe": "Snipping Tool",
            "snippingtool.exe": "Snipping Tool",
            "systemsettings.exe": "Settings",
            "taskmgr.exe": "Task Manager",
            "calculatorapp.exe": "Calculator",
            "calc.exe": "Calculator",
            "notepad.exe": "Notepad",
            "control.exe": "Control Panel",
            "mspaint.exe": "MS Paint",
            "paintstudio.view.exe": "Paint 3D",
            "winword.exe": "Word",
            "excel.exe": "Excel",
            "powerpnt.exe": "PowerPoint",
            "onenote.exe": "OneNote",
            "acrobat.exe": "Adobe Acrobat",
            "acrord32.exe": "Adobe Reader",
            "sumatrapdf.exe": "SumatraPDF",
            "spotify.exe": "Spotify",
            "vlc.exe": "VLC",
            "mpv.exe": "mpv",
            "itunes.exe": "iTunes",
            "whatsapp.exe": "WhatsApp",
            "telegram.exe": "Telegram",
            "discord.exe": "Discord",
            "slack.exe": "Slack",
            "teams.exe": "Teams",
            "ms-teams.exe": "Teams",
            "outlook.exe": "Outlook",
            "olk.exe": "Outlook",
            "zoom.exe": "Zoom",
            "obs64.exe": "OBS Studio",
            "resolve.exe": "DaVinci Resolve",
            "applicationframehost.exe": "Windows App",
            "microsoft.photos.exe": "Photos",
            "photos.exe": "Photos",
        },
        "domains": {
            "music.youtube.com": "YT Music",
            "studio.youtube.com": "YT Studio",
            "youtube.com": "YouTube",
            "youtu.be": "YouTube",
            "gemini.google.com": "Gemini",
            "aistudio.google.com": "Google AI Studio",
            "notebooklm.google.com": "NotebookLM",
            "colab.research.google.com": "Google Colab",
            "docs.google.com": "Google Docs",
            "sheets.google.com": "Google Sheets",
            "slides.google.com": "Google Slides",
            "drive.google.com": "Google Drive",
            "mail.google.com": "Gmail",
            "calendar.google.com": "Google Calendar",
            "keep.google.com": "Google Keep",
            "forms.google.com": "Google Forms",
            "meet.google.com": "Google Meet",
            "maps.google.com": "Google Maps",
            "console.cloud.google.com": "Google Cloud",
            "google.com": "Google Search",
            "google.co.in": "Google Search",
            "bing.com": "Bing",
            "duckduckgo.com": "DuckDuckGo",
            "chatgpt.com": "ChatGPT",
            "chat.openai.com": "ChatGPT",
            "claude.ai": "Claude",
            "perplexity.ai": "Perplexity",
            "deepseek.com": "DeepSeek",
            "chat.deepseek.com": "DeepSeek",
            "grok.com": "Grok",
            "copilot.microsoft.com": "Copilot",
            "github.com": "GitHub",
            "gist.github.com": "GitHub Gist",
            "gitlab.com": "GitLab",
            "stackoverflow.com": "Stack Overflow",
            "leetcode.com": "LeetCode",
            "codechef.com": "CodeChef",
            "codeforces.com": "Codeforces",
            "hackerrank.com": "HackerRank",
            "geeksforgeeks.org": "GeeksforGeeks",
            "aws.amazon.com": "AWS",
            "portal.azure.com": "Azure",
            "instagram.com": "Instagram",
            "facebook.com": "Facebook",
            "fb.com": "Facebook",
            "x.com": "X",
            "twitter.com": "X",
            "reddit.com": "Reddit",
            "threads.net": "Threads",
            "web.whatsapp.com": "WhatsApp Web",
            "whatsapp.com": "WhatsApp Web",
            "web.telegram.org": "Telegram Web",
            "discord.com": "Discord",
            "linkedin.com": "LinkedIn",
            "indeed.com": "Indeed",
            "in.indeed.com": "Indeed",
            "glassdoor.com": "Glassdoor",
            "glassdoor.co.in": "Glassdoor",
            "naukri.com": "Naukri",
            "wellfound.com": "Wellfound",
            "angel.co": "Wellfound",
            "internshala.com": "Internshala",
            "unstop.com": "Unstop",
            "netflix.com": "Netflix",
            "primevideo.com": "Prime Video",
            "jiohotstar.com": "JioHotstar",
            "hotstar.com": "JioHotstar",
            "jiocinema.com": "JioHotstar",
            "zee5.com": "ZEE5",
            "sonyliv.com": "SonyLIV",
            "mxplayer.in": "MX Player",
            "tv.apple.com": "Apple TV+",
            "crunchyroll.com": "Crunchyroll",
            "open.spotify.com": "Spotify Web",
            "spotify.com": "Spotify Web",
            "music.apple.com": "Apple Music",
            "jiosaavn.com": "JioSaavn",
            "amazon.in": "Amazon",
            "amazon.com": "Amazon",
            "flipkart.com": "Flipkart",
            "myntra.com": "Myntra",
            "ajio.com": "AJIO",
            "meesho.com": "Meesho",
            "nykaa.com": "Nykaa",
            "tatacliq.com": "Tata CLiQ",
            "swiggy.com": "Swiggy",
            "blinkit.com": "Blinkit",
            "zomato.com": "Zomato",
            "zeptonow.com": "Zepto",
            "zepto.com": "Zepto",
            "bigbasket.com": "BigBasket",
            "jiomart.com": "JioMart",
            "makemytrip.com": "MakeMyTrip",
            "goibibo.com": "Goibibo",
            "redbus.in": "redBus",
            "irctc.co.in": "IRCTC",
            "cleartrip.com": "Cleartrip",
            "easemytrip.com": "EaseMyTrip",
            "booking.com": "Booking.com",
            "airbnb.co.in": "Airbnb",
            "airbnb.com": "Airbnb",
            "overleaf.com": "Overleaf",
            "notion.so": "Notion",
            "figma.com": "Figma",
            "canva.com": "Canva",
            "wikipedia.org": "Wikipedia",
            "coursera.org": "Coursera",
            "udemy.com": "Udemy",
            "127.0.0.1": "Local Dashboard",
            "localhost": "Local Dashboard",
        },
    },
}


def normalize_host(domain: str) -> str:
    host = (domain or "").strip().lower()
    if not host:
        return ""
    if "://" in host:
        host = host.split("://", 1)[1]
    host = host.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if ":" in host and not host.startswith("["):
        host = host.split(":", 1)[0]
    while host.startswith("www."):
        host = host[4:]
    return host


def _proc_keys(process_name: str) -> tuple[str, str]:
    raw = (process_name or "").strip().lower()
    base = raw[:-4] if raw.endswith(".exe") else raw
    return raw, base


def _compile_rules(raw_rules: dict) -> dict:
    app_map: dict[str, str] = {}
    domain_patterns: list[tuple[str, str]] = []
    color_map: dict[str, str] = {MISC_NAME: MISC_COLOR}

    categories = raw_rules.get("categories", {})
    if isinstance(categories, dict):
        for cat_name, cfg in categories.items():
            if not isinstance(cfg, dict):
                continue
            color_val = cfg.get("color")
            if isinstance(color_val, str) and HEX_COLOR_RE.match(color_val.strip()):
                color_map[cat_name] = color_val.strip()
            for app in cfg.get("apps", []) or []:
                if isinstance(app, str) and app.strip():
                    raw_k, base_k = _proc_keys(app)
                    app_map[raw_k] = cat_name
                    app_map[base_k] = cat_name
            for dom in cfg.get("domains", []) or []:
                host = normalize_host(dom) if isinstance(dom, str) else ""
                if host:
                    domain_patterns.append((host, cat_name))

    domain_patterns.sort(key=lambda item: len(item[0]), reverse=True)

    app_aliases: dict[str, str] = {}
    domain_aliases: list[tuple[str, str]] = []
    aliases = raw_rules.get("aliases", {})
    if isinstance(aliases, dict):
        for app_k, label in (aliases.get("apps") or {}).items():
            if isinstance(app_k, str) and isinstance(label, str) and label.strip():
                raw_k, base_k = _proc_keys(app_k)
                app_aliases[raw_k] = label.strip()
                app_aliases[base_k] = label.strip()
        for dom_k, label in (aliases.get("domains") or {}).items():
            host = normalize_host(dom_k) if isinstance(dom_k, str) else ""
            if host and isinstance(label, str) and label.strip():
                domain_aliases.append((host, label.strip()))

    domain_aliases.sort(key=lambda item: len(item[0]), reverse=True)

    return {
        "app_map": app_map,
        "domain_patterns": domain_patterns,
        "color_map": color_map,
        "app_aliases": app_aliases,
        "domain_aliases": domain_aliases,
    }


_DEFAULT_COMPILED = _compile_rules(DEFAULT_RULES)
_RULES_CACHE: dict = {"path": None, "mtime": None, "compiled": _DEFAULT_COMPILED}


def _is_v2_rules(data: object) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("schema_version") == 2:
        return isinstance(data.get("categories"), dict)
    cats = data.get("categories")
    return isinstance(cats, dict) and any(isinstance(v, dict) for v in cats.values())


def get_compiled_rules(rules_path: Path | None = None) -> dict:
    global _RULES_CACHE
    path = Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH
    try:
        mtime = path.stat().st_mtime if path.exists() else None
    except OSError:
        mtime = None

    cache = _RULES_CACHE
    if cache["path"] == str(path) and cache["mtime"] == mtime:
        return cache["compiled"]

    compiled = _DEFAULT_COMPILED
    if mtime is not None:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if _is_v2_rules(loaded):
                compiled = _compile_rules(loaded)
        except (OSError, json.JSONDecodeError):
            compiled = _DEFAULT_COMPILED

    _RULES_CACHE = {"path": str(path), "mtime": mtime, "compiled": compiled}
    return compiled


def friendly_label(process_name: str, domain: str, compiled: dict | None = None) -> str:
    rules = compiled if compiled is not None else _DEFAULT_COMPILED
    host = normalize_host(domain)
    if host:
        for pat, label in rules["domain_aliases"]:
            if host == pat or host.endswith("." + pat):
                return label
        parts = [p for p in host.split(".") if p and p not in GENERIC_SUBDOMAINS]
        while len(parts) > 1 and parts[-1] in COMMON_TLDS:
            parts.pop()
        cleaned = " ".join(p.replace("-", " ").title() for p in parts[-2:]) if parts else host
        return cleaned or host

    raw_k, base_k = _proc_keys(process_name)
    if raw_k in rules["app_aliases"]:
        return rules["app_aliases"][raw_k]
    if base_k in rules["app_aliases"]:
        return rules["app_aliases"][base_k]
    cleaned = re.sub(r"[_\-]+", " ", base_k).strip()
    return cleaned.title() if cleaned else "Unknown"


def classify_row(process_name: str, domain: str, compiled: dict | None = None) -> tuple[str, str, str]:
    """Return (umbrella_category, friendly_name, color_hex)."""
    rules = compiled if compiled is not None else _DEFAULT_COMPILED
    label = friendly_label(process_name, domain, rules)
    host = normalize_host(domain)

    if host:
        for pat, cat_name in rules["domain_patterns"]:
            if host == pat or host.endswith("." + pat):
                return cat_name, label, rules["color_map"].get(cat_name, MISC_COLOR)
        return MISC_NAME, label, rules["color_map"].get(MISC_NAME, MISC_COLOR)

    raw_k, base_k = _proc_keys(process_name)
    cat_name = rules["app_map"].get(raw_k) or rules["app_map"].get(base_k) or MISC_NAME
    return cat_name, label, rules["color_map"].get(cat_name, MISC_COLOR)


def build_umbrella_summary(
    rows,
    rules_path: Path | None = None,
    max_slices: int = MAX_SLICES,
) -> dict:
    """
    Aggregate (process_name, domain, duration_sec[, last_rowid]) rows into
    at most max_slices entries (default: Top 4 umbrellas + 5th "Other").
    - Main rows expand to friendly apps/sites.
    - "Other" expands strictly to level-1 category totals only.
    """
    compiled = get_compiled_rules(rules_path)

    cat_totals: dict[str, float] = {}
    cat_colors: dict[str, str] = {}
    cat_last_seen: dict[str, int] = {}
    cat_items: dict[str, dict[str, float]] = {}
    grand_total = 0.0

    for row in rows:
        proc_name = row[0] or ""
        domain = row[1] or ""
        sec = float(row[2] or 0.0)
        last_rowid = int(row[3] or 0) if len(row) >= 4 else 0
        if sec <= 0:
            continue

        cat_name, item_label, color_hex = classify_row(proc_name, domain, compiled)
        cat_totals[cat_name] = cat_totals.get(cat_name, 0.0) + sec
        cat_colors[cat_name] = color_hex
        cat_last_seen[cat_name] = max(cat_last_seen.get(cat_name, 0), last_rowid)

        bucket = cat_items.setdefault(cat_name, {})
        bucket[item_label] = bucket.get(item_label, 0.0) + sec
        grand_total += sec

    if grand_total <= 0:
        return {"total_sec": 0.0, "categories_count": 0, "slices": []}

    ranked = sorted(
        cat_totals.items(),
        key=lambda item: (-item[1], -cat_last_seen.get(item[0], 0), item[0].lower()),
    )

    if len(ranked) <= max_slices:
        primary = ranked
        tail: list[tuple[str, float]] = []
    else:
        primary = ranked[: max_slices - 1]
        tail = ranked[max_slices - 1 :]

    slices: list[dict] = []
    for cat_name, cat_sec in primary:
        items_sorted = sorted(
            cat_items.get(cat_name, {}).items(),
            key=lambda kv: (-kv[1], kv[0].lower()),
        )
        children = [
            {
                "name": item_name,
                "sec": item_sec,
                "pct": round((item_sec / grand_total) * 100.0, 1),
            }
            for item_name, item_sec in items_sorted
        ]
        slices.append({
            "label": cat_name,
            "sec": cat_sec,
            "pct": round((cat_sec / grand_total) * 100.0, 1),
            "color": cat_colors.get(cat_name, MISC_COLOR),
            "is_other": False,
            "child_count": len(children),
            "children": children,
        })

    if tail:
        other_sec = sum(sec for _name, sec in tail)
        # Strictly level-1 category names only inside "Other"
        other_children = [
            {
                "name": cat_name,
                "sec": cat_sec,
                "pct": round((cat_sec / grand_total) * 100.0, 1),
            }
            for cat_name, cat_sec in tail
        ]
        slices.append({
            "label": OTHER_NAME,
            "sec": other_sec,
            "pct": round((other_sec / grand_total) * 100.0, 1),
            "color": OTHER_COLOR,
            "is_other": True,
            "child_count": len(other_children),
            "children": other_children,
        })

    return {
        "total_sec": grand_total,
        "categories_count": len(ranked),
        "slices": slices,
    }


def write_example_rules(dest: Path | None = None) -> Path:
    target = Path(dest) if dest is not None else (BASE_DIR / "rules.example.json")
    target.write_text(json.dumps(DEFAULT_RULES, indent=2) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    if "--write-example" in sys.argv[1:]:
        out = write_example_rules()
        print(f"Wrote {out}")
