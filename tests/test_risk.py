"""Version 0.7: danger level (colour), the reasons for the colour, and what to do."""
import asyncio

import pytest

from core import i18n
from core.risk import (CAUTION, DANGER, ELEVATED, RISK_LABEL, RISK_ORDER, SAFE, SEVERE, STEP_TEXT, UNKNOWN,
                       assess, heat_points, reason_text, risk_from_score, step_text, steps_for)
from core.rules import Reading
from monitor import Monitor
from test_ui import make


def rd(temp=None, level="normal", charging=False, pct=50, source="android", cpu=None):
    return Reading(1000.0, temp, level, pct, charging, source, cpu)


def keys(risk):
    return [r[0] for r in risk.reasons]


def steps(risk):
    return [s.key for s in risk.steps]


# ---------------------------------------------------------------- part 1: the colour
def test_score_bands_give_five_colours():
    assert [risk_from_score(s) for s in (0, 19, 20, 39, 40, 59, 60, 79, 80, 100)] == [
        SAFE, SAFE, CAUTION, CAUTION, ELEVATED, ELEVATED, DANGER, DANGER, SEVERE, SEVERE]


def test_heat_points_rise_with_the_temperature_and_follow_the_bands():
    pts = [heat_points(c, 35, 40, 45) for c in (20, 30, 34.9, 35, 39.9, 40, 44.9, 45, 50)]
    assert pts == sorted(pts)
    assert heat_points(35, 35, 40, 45) == 20 and heat_points(40, 35, 40, 45) == 40
    assert heat_points(45, 35, 40, 45) == 85 and heat_points(60, 35, 40, 45) == 100


@pytest.mark.parametrize("temp,level", [(30, SAFE), (37, CAUTION), (41, ELEVATED), (43.5, DANGER), (46, SEVERE)])
def test_temperature_alone_sets_the_colour(temp, level):
    r = assess(rd(temp, "hot" if temp >= 40 else "normal"))
    assert r.level == level
    assert keys(r)[0] == "temp"          # the first reason is always the heat itself


def test_charging_while_warm_raises_the_colour_and_says_why():
    plain = assess(rd(39.0, "warm"))
    charging = assess(rd(39.0, "warm", charging=True))
    full = assess(rd(39.0, "warm", charging=True, pct=95))
    assert plain.level == CAUTION and charging.level == ELEVATED
    assert charging.score == plain.score + 10 and full.score == plain.score + 15
    assert "charging" in keys(charging) and "charging_full" in keys(full)


def test_charging_while_cool_is_not_a_danger():
    r = assess(rd(28.0, charging=True))
    assert r.level == SAFE and keys(r) == ["temp"]


def test_fast_rise_and_forecast_count_once_warm():
    r = assess(rd(36.0, "warm"), rise=2.0, forecast_minutes=6)       # slow rise +5, forecast +10
    assert {"rising", "forecast"} <= set(keys(r))
    assert r.score == round(heat_points(36, 35, 40, 45) + 5 + 10)
    # a fast rise and the forecast are the same trend: counted once
    fast = assess(rd(36.0, "warm"), rise=3.5, forecast_minutes=6)
    assert "rising" in keys(fast) and "forecast" not in keys(fast)
    # a fast rise counts even below Warm: it is the early warning
    assert "rising" in keys(assess(rd(33.0), rise=4.0))
    # a forecast is not added once the device is already Hot
    assert "forecast" not in keys(assess(rd(41.0, "hot"), forecast_minutes=3))


def test_detected_causes_are_reasons_but_charging_is_not_counted_twice():
    causes = [("charging", {}), ("heavy_app", {"app": "PUBG", "min": 7})]
    r = assess(rd(41.0, "hot", charging=True), causes=causes)
    assert keys(r).count("charging") == 1 and "heavy_app" in keys(r)


def test_the_system_level_is_never_ignored():
    """Android thermal status says Critical while the battery reads only 38°C."""
    r = assess(rd(38.0, "critical"))
    assert r.level == SEVERE and keys(r)[0] == "system_level"


def test_iphone_uses_the_heat_level():
    assert assess(rd(None, "normal", source="ios"), platform="ios").level == SAFE
    assert assess(rd(None, "warm", source="ios"), platform="ios").level == CAUTION
    assert assess(rd(None, "hot", source="ios"), platform="ios").level == ELEVATED
    assert assess(rd(None, "critical", source="ios"), platform="ios").level == SEVERE


def test_laptop_bands_and_a_laptop_without_temperature():
    assert assess(rd(75.0, "warm", source="windows"), platform="windows").level == CAUTION
    assert assess(rd(97.0, "critical", source="windows"), platform="windows").level == SEVERE
    unknown = assess(rd(None, "normal", source="windows"), platform="windows")
    assert unknown.level == UNKNOWN and unknown.score is None and keys(unknown) == ["no_temp"]
    assert unknown.steps            # still says what to do


def test_score_is_capped_at_100():
    r = assess(rd(55.0, "critical", charging=True, pct=99), rise=6, causes=[("heavy_use", {})])
    assert r.score == 100


# ---------------------------------------------------------------- part 2: what to do
def test_reason_steps_come_first():
    r = assess(rd(42.0, "hot", charging=True), causes=[("heavy_app", {"app": "TikTok", "min": 5})])
    assert steps(r)[:2] == ["unplug", "close_app"]
    assert r.steps[1].values == {"app": "TikTok"} and r.steps[1].action == "heavy_apps"


def test_each_colour_has_its_own_steps():
    assert steps(assess(rd(28.0))) == ["keep_safe"]
    assert "watch" in steps(assess(rd(37.0, "warm")))
    elevated = steps(assess(rd(41.0, "hot")))
    assert {"brightness", "power_saver"} <= set(elevated)
    danger = steps(assess(rd(43.5, "hot")))
    assert {"remove_case", "cool_place"} <= set(danger)


def test_severe_danger_starts_with_stop_and_keeps_the_safety_steps():
    r = assess(rd(48.0, "critical", charging=True, pct=95), rise=5,
               causes=[("heavy_app", {"app": "Camera", "min": 9})])
    s = steps(r)
    assert s[0] == "stop_now"
    assert "no_fridge" in s and "service" in s          # never cut off by the step limit
    assert len(s) <= 6


def test_laptop_steps_talk_about_a_laptop():
    s = steps_for(SEVERE, ["busy_program"], "windows", {"busy_program": {"app": "chrome", "cpu": 80}})
    assert "stop_laptop" in s[0].key and "vents" in [x.key for x in s] and "remove_case" not in [x.key for x in s]


# ---------------------------------------------------------------- words
def test_every_label_reason_and_step_has_arabic():
    i18n.set_lang("ar")
    try:
        for level in RISK_LABEL:
            assert RISK_LABEL[level] in i18n.AR
        for key, (title, detail) in STEP_TEXT.items():
            assert title in i18n.AR and detail in i18n.AR, key
        r = assess(rd(42.0, "hot", charging=True, pct=95), rise=3.2,
                   causes=[("busy_program", {"app": "chrome", "cpu": 70})])
        for k, v, _ in r.reasons:
            text = reason_text(k, v)
            assert text and not text.isascii(), text
        for st in r.steps:
            assert all(not part.isascii() for part in step_text(st))
    finally:
        i18n.set_lang("en")


def test_rise_has_no_leading_sign_so_arabic_keeps_its_order():
    i18n.set_lang("ar")
    try:
        text = reason_text("rising", {"rise": 3.0})
        assert "+" not in text and "3.0°C" in text   # ends in a letter, like "39°C"
    finally:
        i18n.set_lang("en")


def test_reason_text_in_english():
    r = assess(rd(41.0, "hot"))
    k, v, _ = r.reasons[0]
    assert reason_text(k, v) == "Battery temperature 41°C is in the Hot band (from 40°C)."


# ---------------------------------------------------------------- the app
def all_text(control, out=None):
    """Every string shown by a control tree."""
    out = [] if out is None else out
    if isinstance(control, (list, tuple)):
        for c in control:
            all_text(c, out)
        return out
    value = getattr(control, "value", None)
    if isinstance(value, str):
        out.append(value)
    for attr in ("content", "controls", "title"):
        child = getattr(control, attr, None)
        if child is not None and not isinstance(child, str):
            all_text(child, out)
        elif isinstance(child, str):
            out.append(child)
    return out


def test_monitor_keeps_the_danger_level_and_alert_says_it(tmp_path):
    app, m, _ = make(tmp_path, "android")
    m.sensor.temp_c = 46
    r = m.tick()
    assert m.risk.level == SEVERE and m.risk.score >= 80
    _, body = m.make_alert(r)
    assert body.startswith("Danger level: Severe danger")


@pytest.mark.parametrize("platform", ["android", "ios", "windows", "desktop"])
def test_home_and_actions_show_the_colour_reasons_and_steps(tmp_path, platform):
    app, m, _ = make(tmp_path, platform)
    for _ in range(3):
        m.tick()
    app.screen = "home"
    app.render()
    home = " ".join(all_text(app.body.controls))
    assert "Danger level" in home and "What to do?" in home
    app.screen = "actions"
    app.render()
    actions = " ".join(all_text(app.body.controls))
    assert "What to do now" in actions
    for step in m.risk.steps:
        assert step_text(step)[0] in actions
