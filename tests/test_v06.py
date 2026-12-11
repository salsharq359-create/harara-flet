"""Version 0.6: heat forecast, cause detection, weekly report and export,
processor load on Windows, and the battery saver button."""
import ast
import asyncio
import glob
import os
import sqlite3
import time

import flet as ft
import pytest

import main as app_main
from core import actions, i18n
from core.causes import detect_causes
from core.forecast import linear_forecast
from core.report import csv_bytes, weekly_report
from core.rules import Reading
from core.sensors import cpu_percent
from core.storage import Store
from core.usage import BACKGROUND, FOREGROUND, foreground_minutes, parse_programs
from monitor import Monitor
from test_ui import FakeNotes, FakePage

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


# ---------------------------------------------------------------- forecast
def line(start, per_min, n=20, step=30, noise=None):
    return [(i * step, start + per_min * i * step / 60 + (noise[i] if noise else 0)) for i in range(n)]


def test_forecast_follows_a_straight_line():
    f = linear_forecast(line(36.0, 0.3), 600)          # +0.3° a minute for 9.5 minutes
    assert f.per_min == pytest.approx(0.3, abs=1e-6)
    assert f.predicted_c == pytest.approx(36.0 + 0.3 * 9.5 + 3.0, abs=0.05)
    assert f.trend == "rising" and f.margin_c == 0.5   # no noise: the smallest margin


def test_forecast_minutes_to_limit_and_trends():
    f = linear_forecast(line(38.0, 0.25), 600)
    assert f.minutes_to(42.0) == pytest.approx((42.0 - f.now_c) / 0.25, rel=1e-3)
    assert f.minutes_to(40.0) is None          # already past it
    assert linear_forecast(line(40.0, -0.2), 600).trend == "falling"
    steady = linear_forecast(line(37.0, 0.0), 600)
    assert steady.trend == "steady" and steady.minutes_to(40) is None


def test_forecast_needs_enough_readings_and_time():
    assert linear_forecast(line(36, 0.3, n=4)) is None              # too few
    assert linear_forecast(line(36, 0.3, n=6, step=10)) is None     # only 50 seconds
    assert linear_forecast([(0, None)] * 10) is None


def test_forecast_margin_grows_with_noise_and_change_is_capped():
    noise = [(-1) ** i * 0.8 for i in range(20)]
    noisy = linear_forecast(line(36, 0.1, noise=noise), 600)
    assert noisy.margin_c > 0.5
    wild = linear_forecast(line(30, 5.0), 600)                      # +5° a minute is not believable
    assert wild.predicted_c - wild.now_c == pytest.approx(10.0)


# ---------------------------------------------------------------- causes
def R(level="warm", charging=False, batt=50, cpu=None, temp=38.0, source="android"):
    return Reading(0, temp, level, batt, charging, source, cpu_pct=cpu)


def keys(causes):
    return [k for k, _ in causes]


def test_no_cause_when_cool_and_steady():
    assert detect_causes(R("normal"), rise=0.5) == []
    assert keys(detect_causes(R("normal"), rise=3.5, top_app=("Game", 8))) == ["heavy_app"]


def test_charging_and_heavy_app():
    causes = detect_causes(R(charging=True), rise=1.0, top_app=("PUBG", 7.5))
    assert keys(causes) == ["charging", "heavy_app"] and causes[1][1] == {"app": "PUBG", "min": 8}
    assert keys(detect_causes(R(charging=True, batt=95), rise=0))[0] == "charging_full"


def test_tracked_session_beats_screen_time():
    assert keys(detect_causes(R(), session_app="TikTok", top_app=("Game", 9))) == ["session_app"]


def test_surroundings_when_nothing_else_explains_it():
    assert keys(detect_causes(R(), rise=0.5, top_app=("Notes", 1.0))) == ["surroundings"]
    assert keys(detect_causes(R("hot", source="windows", cpu=8), platform="windows")) == ["surroundings"]
    assert keys(detect_causes(R(temp=None, source="ios"), platform="ios")) == ["use_or_surroundings"]
    assert keys(detect_causes(R(), rise=4.0)) == ["heavy_use"]


def test_windows_busy_program():
    c = detect_causes(R("hot", cpu=85, source="windows"), top_program=("chrome", 52.4), platform="windows")
    assert c == [("busy_program", {"app": "chrome", "cpu": 52})]
    assert keys(detect_causes(R("hot", cpu=85, source="windows"), platform="windows")) == ["busy_cpu"]


# ---------------------------------------------------------------- weekly report and CSV
DAY = 86400


def rows_for(now, days_ago, temps, level="normal", charging=False):
    base = now - days_ago * DAY
    return [(base + i * 600, t, level, 60, charging) for i, t in enumerate(temps)]


def test_weekly_report_compares_with_last_week():
    now = 100 * DAY
    old = rows_for(now, 10, [38, 39, 40], "warm", True) + rows_for(now, 9, [41], "hot")
    new = rows_for(now, 3, [33, 34, 35]) + rows_for(now, 1, [36], "warm", True)
    rep = weekly_report(old + new, 1, 3, now)
    assert rep["verdict"] == "better"
    assert rep["this"]["peak"] == 36 and rep["this"]["avg"] == 34.5
    assert rep["avg_change"] == pytest.approx(34.5 - 39.5)
    assert rep["this"]["warm_share"] == 0.25 and rep["this"]["warm_on_charger"] == 1.0
    assert len(rep["days"]) == 7 and rep["days"][6]["peak"] == 36 and rep["days"][0]["peak"] is None
    cool_old = rows_for(now, 10, [30, 31, 32])
    assert weekly_report(cool_old + new, 2, 0, now)["verdict"] == "worse"


def test_weekly_report_first_week_and_empty():
    now = 100 * DAY
    assert weekly_report(rows_for(now, 2, [35]), 0, 0, now)["verdict"] == "first_week"
    assert weekly_report([], 0, 0, now)["verdict"] == "no_data"


def test_csv_opens_in_excel():
    data = csv_bytes([(0, 41.26, "hot", 80, True), (60, None, "warm", None, False)])
    assert data.startswith("﻿".encode())
    lines = data.decode("utf-8-sig").splitlines()
    assert lines[0] == "time,temperature_c,heat_level,battery_pct,charging"
    assert lines[1].endswith(",41.3,hot,80,yes") and lines[2].endswith(",,warm,,no")


# ---------------------------------------------------------------- platform helpers
def test_cpu_percent_from_system_times():
    # idle 600 of 1000 ticks (kernel includes idle) -> 40% busy
    assert cpu_percent((0, 0, 0), (600, 700, 300)) == 40.0
    assert cpu_percent((5, 5, 5), (5, 5, 5)) is None


def test_parse_programs_adds_same_names_and_skips_idle():
    text = "chrome|120\nchrome|85\nIdle|7000\nTeams|60\nbad line\nexplorer|2\n"
    assert parse_programs(text) == [("chrome", 20.5), ("Teams", 6.0)]


def test_foreground_minutes_from_usage_events():
    start, end = 0, 600_000
    events = [("game", BACKGROUND, 120_000),           # opened before the window: counts from start
              ("chat", FOREGROUND, 120_000), ("chat", BACKGROUND, 180_000),
              ("game", FOREGROUND, 300_000)]            # still open at the end
    m = foreground_minutes(events, start, end)
    assert m == {"game": 7.0, "chat": 1.0}


def test_old_database_gets_the_cpu_column(tmp_path):
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE readings (ts REAL NOT NULL, temp_c REAL, level TEXT NOT NULL, "
               "battery INTEGER, charging INTEGER NOT NULL, source TEXT)")
    db.execute("INSERT INTO readings VALUES (1, 30, 'normal', 50, 0, 'android')")
    db.commit()
    db.close()
    store = Store(path)
    store.add_reading(Reading(2, 31, "normal", 50, False, "windows", cpu_pct=12.5))
    assert store.db.execute("SELECT cpu FROM readings ORDER BY ts").fetchall() == [(None,), (12.5,)]
    assert store.alert_count(0) == 0


# ---------------------------------------------------------------- monitor
class RampSensor:
    """Heats 0.4° a minute; each read is 30 seconds later."""

    def __init__(self, start=37.0, per_min=0.4, platform="android", charging=False, saver=False):
        self.t, self.temp, self.per_min = time.time(), start, per_min
        self.source, self.charging, self.saver = platform, charging, saver

    def read(self):
        self.t += 30
        self.temp += self.per_min / 2
        level = "hot" if self.temp >= 40 else "warm" if self.temp >= 35 else "normal"
        return Reading(self.t, round(self.temp, 2), level, 70, self.charging, self.source,
                       power_saver=self.saver)


def make_monitor(tmp_path, sensor, platform="android"):
    store = Store(":memory:")
    store.set("lang", "en")
    return Monitor(store, sensor, platform, str(tmp_path))


def test_forecast_early_warning_once_before_the_alert(tmp_path):
    m = make_monitor(tmp_path, RampSensor(start=36.0))
    notices = []
    for _ in range(10):                      # 5 minutes: 36° -> 38°
        m.tick()
        n = m.forecast_notice()
        if n:
            notices.append(n)
    assert m.forecast.trend == "rising"
    assert "40°C" in m.forecast_text and "min" in m.forecast_text
    assert len(notices) == 1 and "getting hot" in notices[0][0]
    assert "Likely cause" in notices[0][1]


def test_no_forecast_warning_when_turned_off_or_already_hot(tmp_path):
    m = make_monitor(tmp_path, RampSensor(start=36.0))
    m.store.set("forecast_alerts", False)
    for _ in range(10):
        m.tick()
        assert m.forecast_notice() is None
    hot = make_monitor(tmp_path, RampSensor(start=41.0))
    for _ in range(10):
        hot.tick()
        assert hot.forecast_notice() is None     # the normal alert handles this


def test_forecast_texts_are_honest_on_iphone_and_without_a_number(tmp_path):
    m = make_monitor(tmp_path, RampSensor(), platform="ios")
    m.tick()
    assert "cannot forecast" in m.forecast_text and m.forecast_value == "--"
    m2 = make_monitor(tmp_path, RampSensor())
    m2.tick()
    assert "few minutes" in m2.forecast_text


def test_alert_body_names_the_cause(tmp_path):
    m = make_monitor(tmp_path, RampSensor(start=41.0, charging=True))
    r = m.tick()
    m.tick()
    title, body = m.make_alert(m.last)
    assert "Likely cause: charging" in body


def test_export_csv_and_weekly_from_monitor(tmp_path):
    m = make_monitor(tmp_path, RampSensor())
    for _ in range(5):
        m.tick()
    name, data, n = m.export_csv()
    assert name.endswith(".csv") and n == 5 and data.decode("utf-8-sig").count("\n") == 6
    assert m.weekly()["this"]["readings"] == 5


# ---------------------------------------------------------------- screens
def make_app(tmp_path, platform, lang="en", sensor=None):
    m = make_monitor(tmp_path, sensor or RampSensor(platform=platform), platform)
    m.store.set("lang", lang)
    app_main.PLATFORM = platform
    return app_main.HararaApp(FakePage(), m, FakeNotes()), m


def texts(controls):
    out = []
    for c in controls:
        if isinstance(c, ft.Text) and isinstance(c.value, str):
            out.append(c.value)
        for attr in ("content", "controls", "title"):
            v = getattr(c, attr, None)
            if isinstance(v, list):
                out += texts(v)
            elif v is not None and not isinstance(v, str):
                out += texts([v])
    return out


@pytest.mark.parametrize("platform", ["android", "ios", "windows", "desktop"])
@pytest.mark.parametrize("lang", ["en", "ar"])
def test_every_screen_builds_with_new_parts(tmp_path, platform, lang):
    app, m = make_app(tmp_path, platform, lang)
    for _ in range(12):
        m.tick()
    for screen in ["home", "alert", "actions", "log", "report", "apps", "settings", "privacy", "about"]:
        app.screen = screen
        app.render()
        assert app.body.controls, screen
    app.screen = "home"
    app.render()
    home = " ".join(texts(app.body.controls))
    assert (i18n.t("Battery saver mode")) in home
    assert i18n.t("Forecast in 10 minutes") in home


def test_home_shows_power_saver_state_and_button_opens_battery_page(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(actions, "open_battery_page", lambda: calls.append(1) or True)
    app, m = make_app(tmp_path, "android", sensor=RampSensor(saver=True))
    m.tick()
    app.screen = "home"
    app.render()
    assert "On" in texts(app.body.controls)
    app.open_battery()
    app.run_action("power_saver")
    assert calls == [1, 1]


def test_windows_home_shows_processor_and_programs(tmp_path, monkeypatch):
    import core.usage as usage
    monkeypatch.setattr(usage, "top_apps", lambda *a, **k: None)     # as on Windows
    app, m = make_app(tmp_path, "windows")
    m.tick()
    app.screen = "home"
    app.render()
    assert "Processor" in texts(app.body.controls)
    app.programs, app._programs_ts = [("Game", 41.0), ("chrome", 12.5)], time.time()
    app.screen = "apps"
    app.render()
    shown = texts(app.body.controls)
    assert "Game" in shown and "41%" in shown


def test_load_programs_sets_the_cause(tmp_path, monkeypatch):
    import core.usage as usage
    monkeypatch.setattr(usage, "top_programs", lambda: [("Blender", 70.0)])
    sensor = RampSensor(start=90, per_min=0, platform="windows")
    app, m = make_app(tmp_path, "windows", sensor=sensor)
    m.tick()
    m.last.cpu_pct = 92
    asyncio.run(app.load_programs())
    assert m.top_program == ("Blender", 70.0) and "Blender" in m.cause_text


def test_export_on_desktop_writes_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    app, m = make_app(tmp_path, "desktop")
    for _ in range(3):
        m.tick()
    app.screen = "report"
    asyncio.run(app.export_csv())
    files = glob.glob(str(tmp_path / "harara-readings-*.csv"))
    assert files and "3" in app.export_status


def test_every_screen_text_has_arabic():
    """Each literal t("...") in the app has an Arabic entry, so no English shows in Arabic mode."""
    missing = []
    for path in glob.glob(os.path.join(SRC, "**", "*.py"), recursive=True):
        for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "t" and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
                    and node.args[0].value not in i18n.AR):
                missing.append(node.args[0].value)
    assert missing == []


def test_temperatures_keep_their_order_inside_arabic_sentences():
    i18n.set_lang("ar")
    out = i18n.t("Steady: about {temp} in 10 minutes.", temp="40°C")
    assert "‎40°C‎" in out
    assert i18n.t("{n} min", n="5") == i18n.AR["{n} min"].format(n="5")     # plain numbers untouched
    assert i18n.ltr("+2°").count("‎") == 2
