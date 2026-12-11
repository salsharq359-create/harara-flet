"""Weekly heat report and CSV export.

weekly_report() compares the last 7 days with the 7 days before, from the readings
table rows (ts, temp_c, level, battery, charging). csv_bytes() writes those rows as a
UTF-8 CSV that Excel and Google Sheets open directly. Pure Python, unit-tested.
"""
import csv
import io
from datetime import datetime

from .rules import LEVEL_ORDER

DAY = 86400
HOT_INDEX = LEVEL_ORDER.index("hot")
WARM_INDEX = LEVEL_ORDER.index("warm")


def _summary(rows):
    temps = [r[1] for r in rows if r[1] is not None]
    n = len(rows)
    hot = [r for r in rows if LEVEL_ORDER.index(r[2]) >= HOT_INDEX]
    warm = [r for r in rows if LEVEL_ORDER.index(r[2]) >= WARM_INDEX]
    return {
        "readings": n,
        "avg": round(sum(temps) / len(temps), 1) if temps else None,
        "peak": max(temps) if temps else None,
        "peak_level": max((r[2] for r in rows), key=LEVEL_ORDER.index) if rows else None,
        "hot_share": round(len(hot) / n, 3) if n else None,
        "warm_share": round(len(warm) / n, 3) if n else None,
        "warm_on_charger": round(sum(1 for r in warm if r[4]) / len(warm), 3) if warm else None,
    }


def weekly_report(rows, alerts_this: int, alerts_prev: int, now: float):
    """rows: readings of the last 14 days, oldest first."""
    start = now - 7 * DAY
    this = [r for r in rows if r[0] >= start]
    prev = [r for r in rows if now - 14 * DAY <= r[0] < start]
    cur, old = _summary(this), _summary(prev)
    days = []                                   # one entry per day, oldest first
    for i in range(7):
        d0 = start + i * DAY
        day_rows = [r for r in this if d0 <= r[0] < d0 + DAY]
        temps = [r[1] for r in day_rows if r[1] is not None]
        level = max((r[2] for r in day_rows), key=LEVEL_ORDER.index) if day_rows else None
        days.append({"start": d0, "peak": max(temps) if temps else None, "level": level})
    if not this:
        verdict = "no_data"
    elif not prev:
        verdict = "first_week"
    else:
        a, b = cur["warm_share"], old["warm_share"]
        if a <= b - 0.05 or (cur["avg"] is not None and old["avg"] is not None and cur["avg"] <= old["avg"] - 1):
            verdict = "better"
        elif a >= b + 0.05 or (cur["avg"] is not None and old["avg"] is not None and cur["avg"] >= old["avg"] + 1):
            verdict = "worse"
        else:
            verdict = "same"
    avg_change = (round(cur["avg"] - old["avg"], 1)
                  if cur["avg"] is not None and old["avg"] is not None else None)
    return {"this": cur, "prev": old, "alerts": alerts_this, "alerts_prev": alerts_prev,
            "days": days, "verdict": verdict, "avg_change": avg_change}


def csv_bytes(rows) -> bytes:
    """Readings as CSV bytes (with a BOM so Excel reads UTF-8)."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["time", "temperature_c", "heat_level", "battery_pct", "charging"])
    for ts, temp, level, batt, charging in rows:
        w.writerow([datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S"),
                    "" if temp is None else f"{temp:.1f}", level,
                    "" if batt is None else batt, "yes" if charging else "no"])
    return ("﻿" + out.getvalue()).encode("utf-8")
