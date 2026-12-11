"""Arabic interface, dark mode, safe charging mode and usage tips."""
import time
from datetime import datetime

import flet as ft

import main as app_main
from core import i18n
from core.insights import MIN_READINGS, tips_from_history
from core.rules import Reading
from core.sessions import SessionSummary
from core.storage import Store
from monitor import Monitor
from test_ui import FakeNotes, FakePage


class FixedSensor:
    def __init__(self, temp=30.0, level="normal", batt=50, charging=False):
        self.temp, self.level, self.batt, self.charging = temp, level, batt, charging

    def read(self):
        return Reading(time.time(), self.temp, self.level, self.batt, self.charging, "android")


def make(tmp_path, platform="android", lang="ar", dark=False, sensor=None):
    store = Store(":memory:")
    store.set("lang", lang)
    store.set("dark_mode", dark)
    m = Monitor(store, sensor or FixedSensor(), platform, str(tmp_path))
    app_main.PLATFORM = platform
    app = app_main.HararaApp(FakePage(), m, FakeNotes())
    return app, m


def texts(controls):
    out = []
    for c in controls:
        if isinstance(c, ft.Text) and isinstance(c.value, str):
            out.append(c.value)
        for attr in ("content", "controls", "title"):
            v = getattr(c, attr, None)
            if v is not None and not isinstance(v, str):
                out += texts(v if isinstance(v, list) else [v])
    return out


def test_arabic_is_default_and_right_to_left(tmp_path):
    assert Store(":memory:").get("lang") == "ar"
    app, m = make(tmp_path)
    m.tick()
    app.screen = "home"
    app.render()
    assert app.page.rtl is True
    words = texts(app.body.controls)
    assert "الرئيسية" in words and "البطارية" in words
    assert app.nav.destinations[0].label == "الرئيسية"


def test_every_screen_builds_in_arabic_and_dark(tmp_path):
    for platform in ["android", "ios", "windows"]:
        app, m = make(tmp_path, platform, "ar", True)
        for _ in range(3):
            m.tick()
        for screen in ["welcome", "home", "alert", "actions", "log", "apps", "settings"]:
            app.screen = screen
            app.render()
            assert app.body.controls
        assert app.page.bgcolor == app_main.DARK["CREAM"]
        assert app.page.theme_mode == ft.ThemeMode.DARK


def test_switching_language_updates_texts(tmp_path):
    app, m = make(tmp_path, lang="en")
    m.tick()
    assert m.charger_text == "Battery"
    m.store.set("lang", "ar")
    app.render()
    m.update_texts()
    assert m.charger_text == "البطارية"
    m.store.set("lang", "en")
    app.render()
    assert app.page.rtl is False


def test_every_template_formats_in_arabic():
    i18n.set_lang("ar")
    import string
    for en, ar in i18n.AR.items():
        names = {f for _, f, _, _ in string.Formatter().parse(en) if f}
        assert names == {f for _, f, _, _ in string.Formatter().parse(ar) if f}, en


def test_safe_charging_reminds_once_at_80(tmp_path):
    sensor = FixedSensor(batt=79, charging=True)
    app, m = make(tmp_path, lang="en", sensor=sensor)
    m.tick()
    assert m.charging_notice() is None
    sensor.batt = 80
    m.tick()
    title, body = m.charging_notice()
    assert "80%" in title
    m.tick()
    assert m.charging_notice() is None            # once per charge
    sensor.charging = False
    m.tick()
    m.charging_notice()
    sensor.charging = True
    m.tick()
    assert m.charging_notice() is not None        # new charge, new reminder


def test_safe_charging_warns_when_warm_before_the_limit(tmp_path):
    sensor = FixedSensor(temp=37.0, level="warm", batt=40, charging=True)
    app, m = make(tmp_path, lang="en", sensor=sensor)
    m.tick()
    title, _ = m.charging_notice()
    assert title == "Warm while charging"
    assert m.charging_notice(now=m.last.timestamp + 60) is None      # 10-minute cooldown
    m.store.set("safe_charging", False)
    assert m.charging_notice(now=m.last.timestamp + 900) is None


def _rows(n, hour, charging, level="warm", batt=60):
    base = datetime(2026, 11, 20, hour).timestamp()
    return [(base + i * 60, 37.0, level, batt, charging) for i in range(n)]


def test_tips_need_data_first():
    assert tips_from_history(_rows(5, 9, False))[0][0] == "need_data"


def test_tips_find_charging_heat_and_hot_hour():
    rows = _rows(30, 21, True) + _rows(5, 10, False, level="normal")
    keys = [k for k, _ in tips_from_history(rows)]
    assert "hot_charging" in keys and "hot_hour" in keys


def test_tips_find_night_charging_and_full_battery():
    rows = _rows(30, 2, True, level="normal", batt=100)
    keys = [k for k, _ in tips_from_history(rows)]
    assert "full_on_charger" in keys and "night_charging" in keys


def test_tips_name_the_hottest_app():
    rows = _rows(MIN_READINGS, 12, False, level="normal")
    sessions = [SessionSummary("Video", 30, 2.5, 35, 5, 10), SessionSummary("PUBG", 40, 7.0, 42, 12, 18)]
    tips = tips_from_history(rows, sessions)
    assert tips[0] == ("hot_app", {"app": "PUBG", "rise": 7})


def test_usage_tips_are_shown_in_arabic(tmp_path):
    app, m = make(tmp_path)
    app.apply_look()
    m.tick()
    title, detail = m.usage_tips()[0]
    assert title == "النصائح جاية" and "حرارة" in detail


def test_privacy_screen_counts_and_deletes(tmp_path):
    app, m = make(tmp_path, lang="en")
    page = app.page
    page.popped = 0
    page.pop_dialog = lambda: setattr(page, "popped", page.popped + 1)
    for _ in range(4):
        m.tick()
    assert m.store.data_counts()["readings"] == 4
    app.screen = "privacy"
    app.render()
    assert "Delete all my data" in str(texts(app.body.controls)) or app.body.controls
    app.ask_delete()
    dlg = page.dialogs[-1]
    dlg.actions[0].on_click(None)                 # Cancel keeps everything
    assert m.store.data_counts()["readings"] == 4
    app.ask_delete()
    page.dialogs[-1].actions[1].on_click(None)    # Delete
    c = m.store.data_counts()
    assert c["readings"] == 0 and c["alerts"] == 0 and c["sessions"] == 0
    assert m.store.get("lang") == "en"            # settings stay


def test_about_screen_lists_licences_in_arabic(tmp_path):
    app, m = make(tmp_path)
    app.screen = "about"
    app.render()
    words = texts(app.body.controls)
    assert "تراخيص المصادر المفتوحة" in words
    assert any("Apache" in w for w in words)
    assert any("مو جهاز سلامة" in w for w in words)


def test_no_warm_notice_when_already_hot(tmp_path):
    """Found on iPhone: after a Hot alert, the 'warm while charging' notice came 2 minutes later."""
    sensor = FixedSensor(temp=None, level="hot", batt=60, charging=True)
    app, m = make(tmp_path, platform="ios", lang="en", sensor=sensor)
    r = m.tick()
    assert r is not None                       # the normal Hot alert
    m.make_alert(r)
    m.tick()
    assert m.charging_notice(now=m.last.timestamp + 120) is None
