"""Which apps were used most in the last hour.

Android does not give third-party apps a per-app battery percentage, so Harara
shows foreground time from UsageStatsManager (needs the 'Usage access' permission).
iPhone gives no information about other apps at all.
"""
import time
from dataclasses import dataclass

from .platform_info import android_activity, current_platform


@dataclass
class AppUsage:
    name: str
    minutes: float
    share: float      # 0..1 of the total foreground time in the window


def _shares(items: list) -> list:
    total = sum(m for _, m in items) or 1.0
    return [AppUsage(n, m, m / total) for n, m in items]


def top_apps(window_s: float = 3600, limit: int = 5):
    """List of AppUsage, [] if permission is missing, or None if unsupported (iPhone)."""
    plat = current_platform()
    if plat in ("ios", "windows"):
        return None
    if plat == "desktop":
        return _shares([("Game app", 23.0), ("Video player", 12.5),
                        ("Camera", 8.0), ("Maps", 5.0)])
    try:
        from jnius import autoclass
        Context = autoclass("android.content.Context")
        UsageStatsManager = autoclass("android.app.usage.UsageStatsManager")
        activity = android_activity()
        usm = activity.getSystemService(Context.USAGE_STATS_SERVICE)
        pm = activity.getPackageManager()
        now_ms = int(time.time() * 1000)
        stats = usm.queryUsageStats(UsageStatsManager.INTERVAL_DAILY, now_ms - int(window_s * 1000), now_ms)
        if stats is None or stats.isEmpty():
            return []                                   # permission not granted yet
        own = activity.getPackageName()
        items = []
        for i in range(stats.size()):
            s = stats.get(i)
            pkg = s.getPackageName()
            minutes = s.getTotalTimeInForeground() / 60000.0
            if pkg == own or minutes < 0.5:
                continue
            try:
                name = str(pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)))
            except Exception:
                name = pkg
            items.append((name, minutes))
        items.sort(key=lambda x: x[1], reverse=True)
        return _shares(items[:limit])
    except Exception as exc:
        print(f"[harara] usage stats failed: {exc}")
        return []


# ---------------------------------------------------------------- last 10 minutes (Android)
FOREGROUND, BACKGROUND = 1, 2       # UsageEvents.Event ACTIVITY_RESUMED / ACTIVITY_PAUSED


def foreground_minutes(events, start_ms: int, end_ms: int) -> dict:
    """events: (package, type, time_ms) in time order. Minutes each package was on screen
    between start_ms and end_ms. An app still open at the end counts until end_ms."""
    opened, total = {}, {}
    for pkg, kind, ts in events:
        if kind == FOREGROUND:
            opened[pkg] = max(ts, start_ms)
        elif kind == BACKGROUND:
            begin = opened.pop(pkg, start_ms)       # opened before the window started
            total[pkg] = total.get(pkg, 0) + max(0, min(ts, end_ms) - begin)
    for pkg, begin in opened.items():
        total[pkg] = total.get(pkg, 0) + max(0, end_ms - begin)
    return {pkg: ms / 60000.0 for pkg, ms in total.items()}


def recent_top_app(window_s: float = 600):
    """(name, minutes) of the app used most in the last `window_s` seconds, or None.

    Android only (needs Usage access). Uses UsageEvents, which are exact to the
    second, unlike the daily totals that top_apps() shows."""
    plat = current_platform()
    if plat == "desktop":
        return ("Game app", 6.0)
    if plat != "android":
        return None
    try:
        from jnius import autoclass
        Context = autoclass("android.content.Context")
        Event = autoclass("android.app.usage.UsageEvents$Event")
        activity = android_activity()
        usm = activity.getSystemService(Context.USAGE_STATS_SERVICE)
        pm = activity.getPackageManager()
        end = int(time.time() * 1000)
        start = end - int(window_s * 1000)
        stream = usm.queryEvents(start, end)
        own = activity.getPackageName()
        events, e = [], Event()
        while stream.hasNextEvent():
            stream.getNextEvent(e)
            kind = e.getEventType()
            if kind in (FOREGROUND, BACKGROUND):
                events.append((e.getPackageName(), kind, e.getTimeStamp()))
        minutes = {p: m for p, m in foreground_minutes(events, start, end).items() if p != own}
        if not minutes:
            return None
        pkg = max(minutes, key=minutes.get)
        try:
            name = str(pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)))
        except Exception:  # noqa: BLE001
            name = pkg
        return (name, minutes[pkg])
    except Exception as exc:  # noqa: BLE001
        print(f"[harara] recent usage failed: {exc}")
        return None


# ---------------------------------------------------------------- busiest programs (Windows)
PROGRAMS_SCRIPT = (
    "$n=[Environment]::ProcessorCount; $a=@{}; "
    "Get-Process | ForEach-Object { $a[$_.Id]=$_.CPU }; Start-Sleep -Milliseconds 1000; "
    "Get-Process | Where-Object { $a.ContainsKey($_.Id) -and $_.CPU -ne $null -and $_.Id -ne 0 } | "
    "ForEach-Object { '{0}|{1}' -f $_.ProcessName, [int](($_.CPU - $a[$_.Id]) / $n * 1000) }"
)


def parse_programs(text: str, limit: int = 5) -> list:
    """Lines 'name|tenths of a %' (one per process) -> [(name, %)], busiest first,
    with processes of the same name added together."""
    totals = {}
    for line in text.splitlines():
        name, _, value = line.strip().rpartition("|")
        if not name or name.lower() == "idle":
            continue
        try:
            totals[name] = totals.get(name, 0) + int(value) / 10.0
        except ValueError:
            continue
    ranked = sorted(((n, round(p, 1)) for n, p in totals.items() if p >= 0.5), key=lambda x: -x[1])
    return ranked[:limit]


def top_programs(limit: int = 5):
    """Windows: [(program, processor %)] over one second, busiest first. None elsewhere.
    Takes about 1.5 seconds, so the app calls it off the screen thread."""
    plat = current_platform()
    if plat == "desktop":
        return [("Game", 41.0), ("chrome", 12.5), ("Teams", 6.0)]
    if plat != "windows":
        return None
    import subprocess
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PROGRAMS_SCRIPT],
                             capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse_programs(out.stdout, limit)
    except Exception as exc:  # noqa: BLE001
        print(f"[harara] could not list programs: {exc}")
        return []
