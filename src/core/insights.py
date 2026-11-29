"""Personal tips from the user's own heat log ("tips based on your usage").

Pure Python: the rows come from the readings table, so this is unit-tested
without a phone. Each tip is (key, values): the screen turns it into words in
the user's language with core.i18n, so the logic never holds display text.
"""
from collections import Counter
from datetime import datetime

from .rules import LEVEL_ORDER, WARM

MIN_READINGS = 20          # fewer readings than this say too little about habits


def _hot(level: str) -> bool:
    return LEVEL_ORDER.index(level) >= LEVEL_ORDER.index(WARM)


def tips_from_history(rows, sessions=(), limit: int = 3):
    """rows: (ts, temp_c, level, battery, charging). sessions: summaries with
    .name, .temp_rise and .drain_per_hour. Returns a list of (key, values)."""
    rows = list(rows)
    if len(rows) < MIN_READINGS:
        return [("need_data", {"count": len(rows), "need": MIN_READINGS})]
    tips = []
    hot = [r for r in rows if _hot(r[2])]

    # 1. Hot while charging: the biggest single cause the user can change.
    if len(hot) >= 3:
        charging_share = sum(1 for r in hot if r[4]) / len(hot)
        if charging_share >= 0.6:
            tips.append(("hot_charging", {"pct": round(charging_share * 100)}))

    # 2. The hour of the day when the device is most often warm or hotter.
    if len(hot) >= 3:
        hours = Counter(datetime.fromtimestamp(r[0]).hour for r in hot)
        hour, count = hours.most_common(1)[0]
        if count / len(hot) >= 0.25:
            tips.append(("hot_hour", {"hour": hour}))

    # 3. Long time at 100% on the charger wears the battery.
    charging = [r for r in rows if r[4] and r[3] is not None]
    if len(charging) >= 5:
        full = sum(1 for r in charging if r[3] >= 100) / len(charging)
        if full >= 0.4:
            tips.append(("full_on_charger", {"pct": round(full * 100)}))

    # 4. Charging at night (midnight to 6 am).
    night = [r for r in charging if datetime.fromtimestamp(r[0]).hour < 6]
    if len(charging) >= 5 and len(night) / len(charging) >= 0.5:
        tips.append(("night_charging", {}))

    # 5. The tracked app that heats the device or drains the battery most.
    rated = [s for s in sessions if s.temp_rise is not None and s.temp_rise >= 2]
    if rated:
        worst = max(rated, key=lambda s: s.temp_rise)
        tips.append(("hot_app", {"app": worst.name, "rise": round(worst.temp_rise)}))
    else:
        drained = [s for s in sessions if s.drain_per_hour is not None and s.drain_per_hour >= 15]
        if drained:
            worst = max(drained, key=lambda s: s.drain_per_hour)
            tips.append(("drain_app", {"app": worst.name, "rate": round(worst.drain_per_hour)}))

    if not tips:
        tips.append(("all_good", {}))
    return tips[:limit]
