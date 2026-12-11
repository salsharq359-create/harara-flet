"""Why is the device hot? Automatic cause detection.

Rules over what Harara really measures: the charger, how fast the heat rises,
the app the user is tracking, the app used most in the last 10 minutes (Android
"Usage access"), the processor load and the busiest program (Windows). When none of
those explain the heat, the likely cause is the surroundings (sun, a hot car).

Each cause is (key, values, score); the screen turns the key into words with
core.i18n. Higher score = more likely. Pure Python, unit-tested.
"""
from .rules import LEVEL_ORDER, WARM

HEAVY_APP_MIN = 3.0       # minutes on screen in the last 10 that make an app "heavy"
BUSY_CPU = 60.0           # % processor load that counts as busy (Windows)
IDLE_CPU = 25.0
FAST_RISE = 3.0           # °C in 10 minutes


def detect_causes(reading, rise=None, session_app=None, top_app=None, cpu_pct=None,
                  top_program=None, platform="android", limit=2):
    """reading: the newest Reading. rise: °C gained in the last 10 minutes (None if unknown).
    top_app: (name, minutes) for the app used most in the last 10 minutes (Android).
    top_program: (name, cpu %) for the busiest program (Windows).
    Returns up to `limit` causes as (key, values), most likely first; [] when not warm."""
    if reading is None:
        return []
    if cpu_pct is None:
        cpu_pct = getattr(reading, "cpu_pct", None)
    hotish = LEVEL_ORDER.index(reading.level) >= LEVEL_ORDER.index(WARM)
    rising = rise is not None and rise >= FAST_RISE
    if not (hotish or rising):
        return []
    causes = []
    if reading.charging:
        score = 3 if (rise or 0) > 0.5 else 2
        if reading.battery_pct is not None and reading.battery_pct >= 90:
            causes.append(("charging_full", {"pct": reading.battery_pct}, score))
        else:
            causes.append(("charging", {}, score))
    busy = False
    if cpu_pct is not None and cpu_pct >= BUSY_CPU:
        busy = True
        if top_program and top_program[1] >= 15:
            causes.append(("busy_program", {"app": top_program[0], "cpu": round(top_program[1])}, 3))
        else:
            causes.append(("busy_cpu", {"cpu": round(cpu_pct)}, 3))
    if session_app:
        busy = True
        causes.append(("session_app", {"app": session_app}, 2.5))
    elif top_app and top_app[1] >= HEAVY_APP_MIN:
        busy = True
        causes.append(("heavy_app", {"app": top_app[0], "min": round(top_app[1])}, 2))
    if not reading.charging and not busy:
        idle_known = (cpu_pct is not None and cpu_pct < IDLE_CPU) or top_app is not None
        if rising and not idle_known:
            causes.append(("heavy_use", {}, 2))
        elif platform == "ios" or not idle_known:
            causes.append(("use_or_surroundings", {}, 1.5))
        else:
            causes.append(("surroundings", {}, 2))
    causes.sort(key=lambda c: -c[2])
    return [(k, v) for k, v, _ in causes[:limit]]
