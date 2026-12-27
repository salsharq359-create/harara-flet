"""Danger level (0.7): one colour for how risky the heat is right now, the reasons
that gave that colour, and what to do about it.

Part 1 - the danger level. A score from 0 to 100 is built from:
  * the heat itself: the exact temperature inside its band (Normal / Warm / Hot /
    Critical), or the heat level when the platform gives no number (iPhone), never
    below the level the system itself reports;
  * what makes that heat worse, only once the device is warm or heating fast:
    charging (more when the battery is nearly full), a fast rise in the last
    10 minutes, a forecast that crosses the limit within 10 minutes, and the
    detected causes (a busy program, a heavy app, the surroundings).
The score falls into five colours: Safe, Caution, Elevated, Danger, Severe danger.
Every point comes with its reason, so the screen can say exactly why it shows
that colour.

Part 2 - what to do. Ordered steps for that level, with the steps for the
detected reasons first (unplug, close the app...). Some steps open a page.

Pure Python, unit-tested. Text is English; the screen translates with core.i18n.
"""
from dataclasses import dataclass, field

from .i18n import level_label, t
from .rules import (CRITICAL, CRITICAL_FROM, HOT, HOT_FROM, LAPTOP_CRITICAL_FROM, LAPTOP_HOT_FROM,
                    LAPTOP_WARM_FROM, LEVEL_ORDER, NORMAL, WARM, WARM_FROM, format_temp)

SAFE, CAUTION, ELEVATED, DANGER, SEVERE, UNKNOWN = "safe", "caution", "elevated", "danger", "severe", "unknown"
RISK_ORDER = [SAFE, CAUTION, ELEVATED, DANGER, SEVERE]
RISK_FROM = {SAFE: 0, CAUTION: 20, ELEVATED: 40, DANGER: 60, SEVERE: 80}    # lowest score of each colour
RISK_LABEL = {SAFE: "Safe", CAUTION: "Caution", ELEVATED: "Elevated", DANGER: "Danger",
              SEVERE: "Severe danger", UNKNOWN: "Unknown"}
RISK_MEANING = {
    SAFE: "No risk. Use your device normally.",
    CAUTION: "Getting warm. Nothing to worry about yet, but watch it.",
    ELEVATED: "Rising risk. Act now so it does not get worse.",
    DANGER: "High risk of overheating, which wears the battery. Act right away.",
    SEVERE: "Dangerous heat. Stop using the device now.",
    UNKNOWN: "This device does not share its temperature.",
}
# Colours: green, yellow, orange, red, purple (the usual heat-warning scale), and grey for unknown.
RISK_COLOR = {SAFE: "#15803D", CAUTION: "#CA8A04", ELEVATED: "#EA580C", DANGER: "#DC2626",
              SEVERE: "#7E22CE", UNKNOWN: "#64748B"}
RISK_COLOR_DARK = {SAFE: "#4ADE80", CAUTION: "#FACC15", ELEVATED: "#FB923C", DANGER: "#F87171",
                   SEVERE: "#C084FC", UNKNOWN: "#94A3B8"}

LEVEL_FLOOR = {NORMAL: 0, WARM: 20, HOT: 40, CRITICAL: 85}     # the system's own level is never ignored
LEVEL_ONLY = {NORMAL: 5, WARM: 25, HOT: 50, CRITICAL: 85}      # iPhone: a level, no number
CHARGING_PTS, CHARGING_FULL_PTS, FULL_PCT = 10, 15, 90
FAST_RISE, SLOW_RISE = 3.0, 1.5                                 # °C in 10 minutes
FAST_RISE_PTS, SLOW_RISE_PTS, FORECAST_PTS, CAUSE_PTS = 10, 5, 10, 5
MAX_STEPS = 6


@dataclass
class Step:
    key: str
    values: dict = field(default_factory=dict)
    action: str | None = None      # 'unplug' is a tip; 'heavy_apps', 'power_saver', 'brightness' open something


@dataclass
class Risk:
    level: str                     # safe / caution / elevated / danger / severe / unknown
    score: int | None              # 0..100, None when unknown
    reasons: list                  # (key, values, points), biggest first
    steps: list                    # [Step], most urgent first

    @property
    def index(self) -> int:
        return RISK_ORDER.index(self.level) if self.level in RISK_ORDER else -1


def risk_from_score(score: float) -> str:
    level = SAFE
    for name in RISK_ORDER:
        if score >= RISK_FROM[name]:
            level = name
    return level


def heat_points(temp_c: float, warm: float, hot: float, crit: float) -> float:
    """Score of a temperature inside its band: 0-15 below Warm, 20-40 Warm, 40-80 Hot, 85-100 Critical."""
    if temp_c < warm:
        return 15.0 * max(0.0, temp_c - (warm - 10.0)) / 10.0
    if temp_c < hot:
        return 20.0 + 20.0 * (temp_c - warm) / (hot - warm)
    if temp_c < crit:
        return 40.0 + 40.0 * (temp_c - hot) / (crit - hot)
    return 85.0 + min(15.0, (temp_c - crit) * 3.0)


def assess(reading, rise=None, forecast_minutes=None, causes=(), platform="android") -> Risk:
    """reading: the newest Reading. rise: °C gained in the last 10 minutes.
    forecast_minutes: minutes until the forecast reaches the limit (None if not heading there).
    causes: (key, values) from core.causes.detect_causes."""
    if reading is None:
        return Risk(UNKNOWN, None, [], [])
    laptop = platform == "windows" or reading.source == "windows"
    if laptop and reading.temp_c is None:
        return Risk(UNKNOWN, None, [("no_temp", {}, 0)], steps_for(UNKNOWN, [], platform))

    reasons = []
    level = reading.level if reading.level in LEVEL_ORDER else NORMAL
    if reading.temp_c is None:
        pts = LEVEL_ONLY[level]
        reasons.append(("level", {"level": level}, pts))
    else:
        bands = ((LAPTOP_WARM_FROM, LAPTOP_HOT_FROM, LAPTOP_CRITICAL_FROM) if laptop
                 else (WARM_FROM, HOT_FROM, CRITICAL_FROM))
        temp_pts = heat_points(reading.temp_c, *bands)
        band = (CRITICAL if reading.temp_c >= bands[2] else HOT if reading.temp_c >= bands[1]
                else WARM if reading.temp_c >= bands[0] else NORMAL)
        if LEVEL_FLOOR[level] > temp_pts:          # e.g. Android thermal status says Severe
            pts = LEVEL_FLOOR[level]
            reasons.append(("system_level", {"level": level, "temp": reading.temp_c}, pts))
        else:
            pts = temp_pts
            start = {NORMAL: None, WARM: bands[0], HOT: bands[1], CRITICAL: bands[2]}[band]
            reasons.append(("temp", {"temp": reading.temp_c, "band": band, "from": start,
                                     "laptop": laptop}, pts))

    rising_fast = rise is not None and rise >= FAST_RISE
    if pts >= RISK_FROM[CAUTION] or rising_fast:
        if reading.charging:
            if reading.battery_pct is not None and reading.battery_pct >= FULL_PCT:
                reasons.append(("charging_full", {"pct": reading.battery_pct}, CHARGING_FULL_PTS))
            else:
                reasons.append(("charging", {}, CHARGING_PTS))
        if rising_fast:
            reasons.append(("rising", {"rise": rise}, FAST_RISE_PTS))
        elif rise is not None and rise >= SLOW_RISE:
            reasons.append(("rising", {"rise": rise}, SLOW_RISE_PTS))
        # the forecast and a fast rise measure the same trend: count it once
        if (forecast_minutes is not None and forecast_minutes <= 10 and pts < RISK_FROM[ELEVATED]
                and not rising_fast):
            reasons.append(("forecast", {"min": max(1, round(forecast_minutes))}, FORECAST_PTS))
        for key, values in causes:
            if key not in ("charging", "charging_full"):        # already counted above
                reasons.append((key, values, CAUSE_PTS))

    score = int(round(min(100.0, sum(r[2] for r in reasons))))
    head, rest = reasons[0], sorted(reasons[1:], key=lambda r: -r[2])
    level_name = risk_from_score(score)
    keys = [r[0] for r in rest]
    values = {r[0]: r[1] for r in rest}
    return Risk(level_name, score, [head] + rest, steps_for(level_name, keys, platform, values))


def steps_for(level: str, reason_keys, platform="android", values=None) -> list:
    """What to do: the steps for the reasons first, then the steps of the colour."""
    values = values or {}
    laptop = platform == "windows"
    out = []

    def add(key, action=None, **v):
        if all(s.key != key for s in out):
            out.append(Step(key, v, action))

    if level in (SEVERE,):
        add("stop_laptop" if laptop else "stop_now")
    for key in reason_keys:
        if key == "charging_full":
            add("unplug_full", pct=values[key]["pct"])
        elif key == "charging":
            add("unplug")
        elif key == "busy_program":
            add("close_program", "heavy_apps", app=values[key]["app"])
        elif key in ("session_app", "heavy_app"):
            add("close_app", "heavy_apps", app=values[key]["app"])
        elif key == "busy_cpu":
            add("close_programs", "heavy_apps")
        elif key == "heavy_use":
            add("pause_heavy")
        elif key == "rising":
            add("pause_10")
        elif key == "forecast":
            add("act_now", m=values[key]["min"])
        elif key in ("surroundings", "use_or_surroundings"):
            add("vents" if laptop else "shade")
    if level == UNKNOWN:
        add("vents")
        add("close_programs", "heavy_apps")
    elif level == SAFE:
        add("keep_safe")
    elif level == CAUTION:
        add("watch")
    elif level == ELEVATED:
        add("pause_heavy")
        add("brightness", "brightness")
        add("power_saver", "power_saver")
    elif level == DANGER:
        add("pause_heavy")
        add("vents" if laptop else "remove_case")
        add("cool_place")
        add("power_saver", "power_saver")
        add("brightness", "brightness")
    elif level == SEVERE:
        add("vents" if laptop else "remove_case")
        add("cool_place")
        add("no_fridge")
        add("service")
    if level == SEVERE:           # the safety steps must not be cut off
        tail = [s for s in out if s.key in ("no_fridge", "service")]
        head = [s for s in out if s.key not in ("no_fridge", "service")][:MAX_STEPS - len(tail)]
        return head + tail
    return out[:MAX_STEPS]


# ---------------------------------------------------------------- words for the screen
def risk_label(level: str) -> str:
    return t(RISK_LABEL[level])


def risk_meaning(level: str) -> str:
    return t(RISK_MEANING[level])


def reason_text(key: str, v: dict, unit: str = "C") -> str:
    """Why the colour: one line per reason."""
    def temp(c):
        return format_temp(c, unit)
    if key == "temp":
        what = t("Laptop temperature") if v.get("laptop") else t("Battery temperature")
        if v["from"] is None:
            return t("{what} {temp} is below the Warm band.", what=what, temp=temp(v["temp"]))
        return t("{what} {temp} is in the {band} band (from {start}).", what=what, temp=temp(v["temp"]),
                 band=level_label(v["band"]), start=temp(v["from"]))
    texts = {
        "level": lambda: t("The system reports the heat level {level}.", level=level_label(v["level"])),
        "system_level": lambda: t("The system reports the heat level {level}, even at {temp}.",
                                  level=level_label(v["level"]), temp=temp(v["temp"])),
        "no_temp": lambda: t("This laptop does not share its temperature with apps."),
        "charging": lambda: t("Charging while warm adds heat."),
        "charging_full": lambda: t("Charging while warm with the battery nearly full ({pct}%).", pct=v["pct"]),
        "rising": lambda: t("Rising fast: up {rise} in the last 10 minutes.",
                            rise=f"{v['rise'] * (9 / 5 if unit == 'F' else 1):.1f}°{unit}"),
        "forecast": lambda: t("The forecast passes the limit in about {m} min.", m=v["min"]),
        "busy_program": lambda: t("{app} is using {cpu}% of the processor.", app=v["app"], cpu=v["cpu"]),
        "busy_cpu": lambda: t("The processor is busy ({cpu}%).", cpu=v["cpu"]),
        "session_app": lambda: t("You are using {app}.", app=v["app"]),
        "heavy_app": lambda: t("{app} was on screen {min} min of the last 10.", app=v["app"], min=v["min"]),
        "heavy_use": lambda: t("Heavy use (games, camera or video)."),
        "use_or_surroundings": lambda: t("Heavy use or hot surroundings."),
        "surroundings": lambda: t("Hot surroundings (sun or a hot car)."),
    }
    return texts[key]()


STEP_TEXT = {
    "stop_now": ("Stop using the phone now", "Close the game, camera or video. If it stays this hot, turn the phone off for 15 minutes."),
    "stop_laptop": ("Save your work and stop", "Close heavy programs now. If it stays this hot, shut the laptop down for 15 minutes."),
    "unplug": ("Unplug the charger", "Charging while hot is the biggest heat source."),
    "unplug_full": ("Unplug the charger: the battery is at {pct}%", "Charging a nearly full battery while it is hot wears it fastest."),
    "close_program": ("Close {app}", "It is the program working the processor hardest. Task Manager can end it."),
    "close_app": ("Close {app}", "It is the app heating the device the most right now."),
    "close_programs": ("Close heavy programs", "Games, video editing and many browser tabs work the processor hardest."),
    "pause_heavy": ("Pause games, camera and video", "These work the processor and screen hardest."),
    "pause_10": ("Take a 10-minute break", "The heat is climbing fast. A short pause stops it before it gets worse."),
    "act_now": ("Act now: the limit is about {m} min away", "Unplugging and closing heavy apps now keeps it from getting hot."),
    "shade": ("Move out of the sun", "Never leave the phone in a parked car or on a sunny dashboard."),
    "vents": ("Keep the vents clear", "Use the laptop on a desk, not on a bed, blanket or your lap."),
    "remove_case": ("Take off the case", "A thick case keeps the heat in."),
    "cool_place": ("Put it on a cool, hard surface", "In the shade or an air-conditioned room, screen off."),
    "power_saver": ("Turn on battery saver", "It limits background work and processor speed."),
    "brightness": ("Lower the brightness", "The screen is one of the main heat sources."),
    "no_fridge": ("Do not put it in the fridge, freezer or water", "Sudden cold can leave water inside the device. Let it cool slowly."),
    "service": ("If the battery swells, smells or is too hot to hold", "Stop using it and take it to a service centre."),
    "keep_safe": ("No action needed", "Keep it out of the sun and avoid gaming on the charger."),
    "watch": ("Keep an eye on it", "Harara will warn you if it gets worse."),
}


def step_text(step: Step) -> tuple:
    title, detail = STEP_TEXT[step.key]
    return t(title, **step.values), t(detail, **step.values)
