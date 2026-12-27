"""حرارة (Harara): مراقب صادق لحرارة الجوال، مكتوب بـ Flet.

نفس الشاشات السبع بتاعة نسخة Kivy الأصلية: Welcome, Home, Alert, Suggested Actions,
Log, Apps, Settings. المنطق في monitor.py و core/ (مختبر بدون جوال).
"""
import asyncio
import os
import time
import traceback
from datetime import datetime, timedelta

import flet as ft
try:
    import flet_notifications as ftn
except Exception:  # noqa: BLE001  (the app still works without notifications)
    ftn = None

from core import actions, i18n, usage
from core.i18n import level_label, t
from core.algorithms import RollingWindow
from core.platform_info import current_platform
from core.risk import (RISK_COLOR, RISK_COLOR_DARK, RISK_ORDER, CAUTION, reason_text, risk_label,
                       risk_meaning, step_text)
from core.rules import LAPTOP_HOT_FROM, LEVEL_ORDER, format_temp, suggestions_for
from core.sensors import make_sensor
from core.storage import Store
from monitor import Monitor

PLATFORM = current_platform()
APP_VERSION = "0.7.0"
LICENCES = [  # TM260 Meeting 5: credit every open-source part and its licence
    ("Python", "Python Software Foundation License"),
    ("Flet, flet-notifications", "Apache License 2.0"),
    ("cryptography", "Apache License 2.0 or BSD 3-Clause"),
    ("SQLite", "Public domain"),
    ("Pyjnius, Pyobjus", "MIT License"),
    ("Material Icons, Roboto (Flutter)", "Apache License 2.0"),
]

# الألوان حسب الدور، بنسختين: فاتح وليلي. apply_palette() يبدّلها قبل كل رسم.
LIGHT = dict(
    NAVY="#132839", GREY="#4A5A6D", BTN="#132839", BTN_FG="#FFFFFF", ORANGE="#EA580C",
    ORANGE_DARK="#C2410B", ORANGE_TEXT="#9A3412", TEAL="#0F766E", CREAM="#FBFAF7", CARD="#F2F4F7",
    WARM_CARD="#FDF0E6", MINT="#E3F2EF", SURFACE="#FFFFFF", WHITE="#FFFFFF", BAR="#4D5C6E",
    TRACK="#F6E4D8", BORDER="#E2E6EC", LEVEL_FG="#FFFFFF",
    LEVEL_COLOR={"normal": "#0F766E", "warm": "#B45309", "hot": "#EA580C", "critical": "#7F1D1D"},
    LEVEL_BG={"normal": "#D9F0EC", "warm": "#FBEBC8", "hot": "#FDE0CC", "critical": "#FDD9D9"})
DARK = dict(
    NAVY="#E8EDF3", GREY="#A7B3C2", BTN="#E8EDF3", BTN_FG="#0E1726", ORANGE="#F07A3C",
    ORANGE_DARK="#F07A3C", ORANGE_TEXT="#FDBA8C", TEAL="#3CC2B2", CREAM="#0E1726", CARD="#18233A",
    WARM_CARD="#33241B", MINT="#15302E", SURFACE="#1B2740", WHITE="#FFFFFF", BAR="#7A8BA3",
    TRACK="#2A3550", BORDER="#2E3B52", LEVEL_FG="#0E1726",
    LEVEL_COLOR={"normal": "#3CC2B2", "warm": "#F2A33A", "hot": "#F07A3C", "critical": "#F87171"},
    LEVEL_BG={"normal": "#15302E", "warm": "#3A2E14", "hot": "#3A2418", "critical": "#3A1A1A"})
DARK_ON = False


def apply_palette(dark: bool) -> None:
    global DARK_ON
    DARK_ON = bool(dark)
    globals().update(DARK if dark else LIGHT)


apply_palette(False)
W500, W600, W700 = ft.FontWeight.W_500, ft.FontWeight.W_600, ft.FontWeight.W_700

ALERT_ID, WEEKLY_ID, CHARGE_ID, FORECAST_ID = 10, 11, 12, 13
TICK_SECONDS = 3 if PLATFORM == "desktop" else 30


def clock_label(ts: float, minutes: bool = False) -> str:
    """'7pm' / '7:03pm' (بدون %-I عشان ويندوز)."""
    d = datetime.fromtimestamp(ts)
    hour = d.hour % 12 or 12
    ampm = t("am") if d.hour < 12 else t("pm")
    sep = " " if i18n.is_rtl() else ""
    return f"{hour}:{d.minute:02d}{sep}{ampm}" if minutes else f"{hour}{sep}{ampm}"


def txt(value, size=16, weight=None, color=None, **kw):
    return ft.Text(value, size=size, weight=weight, color=color or NAVY, **kw)


def card(content, bgcolor=None, padding=16, radius=14, **kw):
    return ft.Container(content=content, bgcolor=bgcolor or CARD, border_radius=radius, padding=padding, **kw)


def pill(text, on_click, bg=None, fg=None, outline=False, expand=True, height=52):
    bg, fg = bg or BTN, fg or BTN_FG
    style = ft.ButtonStyle(
        bgcolor=ft.Colors.TRANSPARENT if outline else bg,
        color=fg if not outline else NAVY,
        shape=ft.RoundedRectangleBorder(radius=26),
        side=ft.BorderSide(1.5, NAVY) if outline else None,
        text_style=ft.TextStyle(size=16, weight=W600),
    )
    btn = ft.FilledButton(text, on_click=on_click, style=style, height=height, expand=expand)
    return btn


def stat(label, value):
    value = str(value)
    size = 22 if len(value) <= 4 else 17 if len(value) <= 7 else 14
    one_line = dict(max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER)
    return card(
        ft.Column([txt(value, size, W700, **one_line), txt(label, 13, color=GREY, **one_line)],
                  spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        padding=12, expand=True,
    )


class HararaApp:
    def __init__(self, page: ft.Page, monitor: Monitor, notifications):
        self.page = page
        self.m = monitor
        self.store = monitor.store
        self.notifications = notifications
        self.screen = "home" if self.store.get_bool("onboarded") else "welcome"
        self.log_week = False
        self.session_message = ""
        self._consent_open = False
        self.app_name_field = ft.TextField(border_radius=12)
        self.pass_field = ft.TextField(password=True, can_reveal_password=True, border_radius=12)
        self.body = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        self.nav = ft.NavigationBar(on_change=self._nav_changed)
        self.programs = None             # Windows: busiest programs, loaded off the screen thread
        self._programs_ts = -1e18
        self._programs_loading = False
        self._share = None               # keeps the share sheet service alive while it is open

    def apply_look(self):
        """Language, direction and colours from the settings; called before every render."""
        i18n.set_lang(self.store.get("lang"))
        apply_palette(self.store.get_bool("dark_mode"))
        p = self.page
        p.rtl = i18n.is_rtl()
        p.bgcolor = CREAM
        p.theme_mode = ft.ThemeMode.DARK if DARK_ON else ft.ThemeMode.LIGHT
        for f in (self.app_name_field, self.pass_field):
            f.bgcolor, f.color = SURFACE, NAVY
            f.text_align = ft.TextAlign.RIGHT if i18n.is_rtl() else ft.TextAlign.LEFT
        self.app_name_field.hint_text = t("App name, e.g. Game or Video")
        self.pass_field.hint_text = t("Passphrase (8+ characters)")
        self.nav.bgcolor, self.nav.indicator_color = SURFACE, MINT
        self.nav.destinations = [
            ft.NavigationBarDestination(icon=ft.Icons.THERMOSTAT_OUTLINED, selected_icon=ft.Icons.THERMOSTAT, label=t("Home")),
            ft.NavigationBarDestination(icon=ft.Icons.INSIGHTS_OUTLINED, selected_icon=ft.Icons.INSIGHTS, label=t("Log")),
            ft.NavigationBarDestination(icon=ft.Icons.APPS_OUTLINED, selected_icon=ft.Icons.APPS, label=t("Apps")),
            ft.NavigationBarDestination(icon=ft.Icons.SETTINGS_OUTLINED, selected_icon=ft.Icons.SETTINGS, label=t("Settings")),
        ]

    # ---------- الإقلاع ----------
    def start(self):
        p = self.page
        p.title = "Harara"
        p.padding = 0
        p.theme = ft.Theme(color_scheme_seed=LIGHT["NAVY"])
        p.dark_theme = ft.Theme(color_scheme_seed=LIGHT["ORANGE"])
        self.apply_look()
        if PLATFORM in ("windows", "desktop"):
            try:
                p.window.width, p.window.height = 430, 860
                p.window.min_width = 360
            except Exception:  # noqa: BLE001  (fake page in tests)
                pass
        p.add(ft.SafeArea(expand=True, content=ft.Container(
            content=self.body, expand=True, padding=ft.Padding.symmetric(horizontal=20, vertical=16))))
        self.render()

    def toast(self, message: str):
        self.page.show_dialog(ft.SnackBar(content=ft.Text(message)))

    def go(self, name: str):
        self.screen = name
        self.render()

    def _nav_changed(self, e):
        self.go(["home", "log", "apps", "settings"][int(e.control.selected_index)])

    def render(self):
        builders = {"welcome": self.welcome_view, "home": self.home_view, "alert": self.alert_view,
                    "actions": self.actions_view, "log": self.log_view, "apps": self.apps_view,
                    "settings": self.settings_view, "privacy": self.privacy_view, "about": self.about_view,
                    "report": self.report_view}
        tabs = {"home": 0, "log": 1, "apps": 2, "settings": 3}
        self.apply_look()
        if self.screen in tabs:
            self.nav.selected_index = tabs[self.screen]
            self.page.navigation_bar = self.nav
        else:
            self.page.navigation_bar = None
        self.body.controls = builders[self.screen]()
        self.page.update()

    # ---------- حلقة المراقبة ----------
    async def monitor_loop(self):
        while True:
            try:
                await self.do_tick()
            except Exception:  # noqa: BLE001
                print("tick error:", traceback.format_exc())
            await asyncio.sleep(TICK_SECONDS)

    async def do_tick(self):
        alert_reading = self.m.tick()
        if alert_reading is not None:
            await self.send_alert(alert_reading)
            return
        for nid, notice in ((FORECAST_ID, self.m.forecast_notice()), (CHARGE_ID, self.m.charging_notice())):
            if notice is not None:
                try:
                    await self.notifications.show(nid, title=notice[0], body=notice[1])
                except Exception as ex:  # noqa: BLE001
                    print(f"notification error: {ex}")
        r = self.m.last
        if (PLATFORM == "windows" and r is not None and (r.cpu_pct or 0) >= 60
                and time.time() - self._programs_ts >= 120):
            await self.load_programs()          # who is using the processor? (for the cause)
        if self.screen in ("home", "alert", "actions"):
            self.render()

    async def load_programs(self, e=None):
        """Windows: the busiest programs over one second, read off the screen thread."""
        if self._programs_loading:
            return
        self._programs_loading = True
        try:
            self.programs = await asyncio.to_thread(usage.top_programs)
            self._programs_ts = time.time()
            self.m.top_program = self.programs[0] if self.programs else None
            if self.m.last is not None:
                self.m.update_causes(self.m.last, self.m.window.rise())
                self.m.update_risk(self.m.last, self.m.window.rise())
        finally:
            self._programs_loading = False
        if self.screen in ("apps", "home"):
            self.render()

    async def send_alert(self, r):
        title, body = self.m.make_alert(r)
        try:
            await self.notifications.show(ALERT_ID, title=title, body=body)
        except Exception as ex:  # noqa: BLE001
            print(f"notification error: {ex}")
        if self.store.get_bool("auto_brightness") and PLATFORM == "android":
            self.toggle_brightness(True)
        if self.screen in ("home", "log", "apps"):
            self.screen = "alert"
        self.render()

    async def schedule_weekly(self):
        """تقرير أسبوعي: إشعار كل أحد 8 مساءً يذكّرك تفتح السجل."""
        try:
            if not self.store.get_bool("weekly_report"):
                await self.notifications.cancel(WEEKLY_ID)
                return
            now = datetime.now()
            when = now.replace(hour=20, minute=0, second=0, microsecond=0)
            when += timedelta(days=(6 - now.weekday()) % 7)
            if when <= now:
                when += timedelta(days=7)
            await self.notifications.schedule(
                WEEKLY_ID, when=when, title=t("Your weekly heat report"),
                body=t("Open Harara to see how hot your phone got this week."),
                match_components=ftn.DateTimeComponents.DAY_OF_WEEK_AND_TIME)
        except Exception as ex:  # noqa: BLE001
            print(f"weekly report error: {ex}")

    # ---------- إجراءات ----------
    async def finish_onboarding(self, e=None):
        self.store.set("onboarded", True)
        try:
            await self.notifications.request_permissions()
        except Exception as ex:  # noqa: BLE001
            print(f"permission error: {ex}")
        await self.schedule_weekly()
        self.go("home")

    def toggle_brightness(self, on):
        self.m.brightness_lowered = bool(on)
        actions.set_brightness(0.4 if on else 1.0)

    def open_battery(self, e=None):
        if not actions.open_battery_page() and PLATFORM in ("desktop",):
            self.toast(t("The Battery page opens on a phone or a Windows laptop."))

    def run_action(self, key):
        if key == "power_saver":
            self.open_battery()
        elif key == "heavy_apps":
            self.go("apps")

    # ---------- 0.7: danger level ----------
    @staticmethod
    def risk_color(level: str) -> str:
        return (RISK_COLOR_DARK if DARK_ON else RISK_COLOR)[level]

    @staticmethod
    def risk_fg(level: str) -> str:
        """Text on a danger colour: dark on yellow and on every dark-mode colour, white otherwise."""
        return "#0E1726" if DARK_ON or level == CAUTION else "#FFFFFF"

    def risk_scale(self, level: str):
        """Five colours from safe to severe danger; the current one is taller."""
        return ft.Row([ft.Container(expand=True, height=16 if name == level else 8, border_radius=4,
                                    bgcolor=self.risk_color(name),
                                    tooltip=risk_label(name)) for name in RISK_ORDER],
                      spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def risk_card(self):
        """Part 1: the danger level, its colour and why it has that colour."""
        rk = self.m.risk
        color = self.risk_color(rk.level)
        reasons = [ft.Row([
            ft.Container(width=8, height=8, bgcolor=color, border_radius=4, margin=ft.Margin.only(top=7)),
            txt(reason_text(k, v, self.m.unit), 14, expand=True),
            txt(i18n.ltr(f"+{round(pts)}"), 13, W600, GREY) if pts else ft.Container(),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START) for k, v, pts in rk.reasons[:5]]
        score = f"{rk.score}/100" if rk.score is not None else "--"
        parts = [
            ft.Row([ft.Icon(ft.Icons.HEALTH_AND_SAFETY, color=color, size=32),
                    ft.Column([txt(t("Danger level"), 13, color=GREY), txt(risk_label(rk.level), 21, W700, color)],
                              spacing=0, expand=True),
                    txt(i18n.ltr(score), 22, W700, color)],
                   spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            txt(risk_meaning(rk.level), 14, color=GREY),
        ]
        if rk.score is not None:
            parts += [self.risk_scale(rk.level),
                      txt(t("Colours: green safe, yellow caution, orange elevated, red danger, purple severe danger."),
                          12, color=GREY)]
        if reasons:
            parts += [txt(t("Why this colour?"), 15, W600), *reasons]
        parts.append(ft.Row([pill(t("What to do?"), self.open_actions, bg=color, fg=self.risk_fg(rk.level),
                                  height=46)]))
        return ft.Container(content=ft.Column(parts, spacing=10), bgcolor=SURFACE, border_radius=16,
                            padding=16, border=ft.Border.all(2, color))

    def risk_steps(self):
        """Part 2: what to do, numbered, most urgent first."""
        rk = self.m.risk
        color = self.risk_color(rk.level) if rk.level in RISK_ORDER else GREY
        rows = []
        for i, step in enumerate(rk.steps, 1):
            title, detail = step_text(step)
            if step.action == "brightness" and PLATFORM == "android":
                trailing = ft.Switch(value=self.m.brightness_lowered, active_color=ORANGE,
                                     on_change=lambda e: self.toggle_brightness(e.control.value))
            elif step.action in ("power_saver", "heavy_apps"):
                trailing = ft.FilledButton(t("Open") if step.action == "power_saver" else t("View"),
                                           on_click=lambda e, k=step.action: self.run_action(k),
                                           style=ft.ButtonStyle(bgcolor=BTN, color=BTN_FG))
            else:
                trailing = ft.Container()
            number = ft.Container(content=txt(str(i), 15, W700, self.risk_fg(rk.level)), width=30, height=30,
                                  bgcolor=color, border_radius=15, alignment=ft.Alignment.CENTER)
            rows.append(card(ft.Row([number,
                                     ft.Column([txt(title, 16, W600), txt(detail, 13, color=GREY)], spacing=2, expand=True),
                                     trailing], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        return rows

    def manage_apps(self, e=None):
        if usage.top_apps() == []:
            actions.open_usage_access_settings()
        else:
            actions.open_app_management()

    def open_actions(self, e=None):
        if self.m.actions_start is None and self.m.last and self.m.last.temp_c is not None:
            self.m.actions_start = self.m.last.temp_c
        self.go("actions")

    def dismiss_alert(self, e=None):
        self.go("home")

    # ---------- الأجزاء المشتركة ----------
    def header(self, title, back_to="home"):
        return ft.Row([
            ft.IconButton(icon=ft.Icons.ARROW_BACK, icon_color=NAVY, on_click=lambda e: self.go(back_to)),
            txt(title, 22, W700),
        ])

    def logo(self, size=84):
        return ft.Container(
            width=size, height=size, border_radius=size * 0.22, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Image(src="icon.png", width=size, height=size, fit=ft.BoxFit.COVER))

    # ---------- 1. الترحيب ----------
    def welcome_view(self):
        ios = PLATFORM == "ios"
        bullets = ["•  " + t(b) for b in [
            "Live heat-level monitoring" if ios else "Live temperature monitoring",
            "Alert on screen when it gets Hot" if ios else "Alert when it passes your safe limit",
            "One-tap practical fixes",
            "Honest: it measures heat, it does not fake “cooling”",
        ]]
        return [
            ft.Container(height=24),
            ft.Row([self.logo(110)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Row([txt(t("Harara"), 36, W700)], alignment=ft.MainAxisAlignment.CENTER),
            txt(t("Watch your phone… before it overheats"), 17, color=GREY, text_align=ft.TextAlign.CENTER),
            ft.Container(height=8),
            card(ft.Column([txt(b, 15, color=NAVY) for b in bullets], spacing=10), padding=18),
            ft.Container(height=8),
            ft.Row([pill(t("Start monitoring"), self.finish_onboarding, bg=ORANGE, fg=WHITE)]),
            txt(t("Allow notifications when asked, so Harara can warn you."), 13, color=GREY,
                text_align=ft.TextAlign.CENTER),
        ]

    # ---------- 2. الرئيسية ----------
    def gauge(self, size=230):
        m = self.m
        color = LEVEL_COLOR[m.level]
        return ft.Stack(width=size, height=size, controls=[
            ft.ProgressRing(value=1, width=size, height=size, stroke_width=16, color=TRACK, bgcolor=TRACK),
            ft.ProgressRing(value=m.gauge_frac, width=size, height=size, stroke_width=16, color=color,
                            bgcolor=TRACK, stroke_cap=ft.StrokeCap.ROUND),
            ft.Container(width=size, height=size, alignment=ft.Alignment.CENTER, content=ft.Column(
                [txt(m.temp_text, 48 if PLATFORM != "ios" else 40, W700),
                 txt(self.gauge_caption(), 14, color=GREY),
                 ft.Container(content=txt(m.level_text, 14, W600, LEVEL_FG), bgcolor=color,
                              border_radius=14, padding=ft.Padding.symmetric(horizontal=12, vertical=3))],
                alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4)),
        ])

    def gauge_caption(self) -> str:
        if PLATFORM == "ios":
            return t("Heat level")
        if PLATFORM == "windows":
            return t("Laptop temp") if self.m.last and self.m.last.temp_c is not None else t("Not shared")
        return t("Battery temp")

    def home_view(self):
        m = self.m
        third = stat(t("Processor"), m.cpu_text) if PLATFORM == "windows" else stat(m.change_label, m.change_text)
        tip = [txt(m.tip_text, 15, color=ORANGE_TEXT)]
        if m.cause_text:
            tip.insert(0, ft.Row([ft.Icon(ft.Icons.TROUBLESHOOT, color=ORANGE_TEXT, size=20),
                                  txt(m.cause_text, 15, W600, ORANGE_TEXT, expand=True)], spacing=8,
                                 vertical_alignment=ft.CrossAxisAlignment.START))
        return [
            ft.Row([self.logo(36), txt(t("Home"), 22, W700)], spacing=10),
            ft.Row([self.gauge()], alignment=ft.MainAxisAlignment.CENTER),
            self.risk_card(),
            ft.Row([stat(t("Battery"), m.battery_text), stat(t("Charger"), m.charger_text), third], spacing=10),
            self.forecast_card(),
            card(ft.Column(tip, spacing=8), bgcolor=WARM_CARD, padding=16),
            self.battery_saver_card(),
            ft.Row([pill(t("See suggested actions"), self.open_actions)]),
        ]

    def forecast_card(self):
        m = self.m
        f = m.forecast
        icon = {"rising": ft.Icons.TRENDING_UP, "falling": ft.Icons.TRENDING_DOWN}.get(
            f.trend if f else "", ft.Icons.TRENDING_FLAT)
        near = f is not None and f.minutes_to(m.hot_from) is not None and f.minutes_to(m.hot_from) <= 10
        color = ORANGE if near else TEAL
        value = [txt(m.forecast_value, 26, W700, color)]
        if f is not None:
            value.append(txt(f"±{f.margin_c:.1f}°", 12, color=GREY))
        return card(ft.Row([
            ft.Icon(icon, color=color, size=30),
            ft.Column([txt(t("Forecast in 10 minutes"), 13, color=GREY), txt(m.forecast_text, 14, W600)],
                      spacing=2, expand=True),
            ft.Column(value, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER), bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER), padding=14)

    def battery_saver_card(self):
        """The battery saver button: opens the system Battery page (apps cannot switch it on themselves)."""
        r = self.m.last
        state = None if r is None else r.power_saver
        where = (t("Opens Settings › Battery. Turn on Low Power Mode there.") if PLATFORM == "ios" else
                 t("Opens Settings › Power & battery. Turn on Battery saver there.") if PLATFORM == "windows" else
                 t("Opens Settings › Battery. Turn on Power saving there."))
        status = (t("On") if state else t("Off")) if state is not None else ""
        title = [txt(t("Battery saver mode"), 16, W600)]
        if status:
            title.append(ft.Container(content=txt(status, 12, W600, LEVEL_FG),
                                      bgcolor=TEAL if state else GREY, border_radius=10,
                                      padding=ft.Padding.symmetric(horizontal=8, vertical=2)))
        return card(ft.Row([
            ft.Icon(ft.Icons.BATTERY_SAVER, color=TEAL, size=30),
            ft.Column([ft.Row(title, spacing=8), txt(where, 13, color=GREY)], spacing=2, expand=True),
            ft.FilledButton(t("Open"), on_click=self.open_battery, style=ft.ButtonStyle(bgcolor=BTN, color=BTN_FG)),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER), on_click=self.open_battery, padding=14)

    # ---------- 3. التنبيه ----------
    def alert_view(self):
        m = self.m
        ios = PLATFORM == "ios"
        color = LEVEL_COLOR[m.level]
        return [
            ft.Container(height=16),
            ft.Container(bgcolor=LEVEL_BG[m.level], border_radius=24, padding=22, content=ft.Column([
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=color, size=40),
                txt(m.alert_big, 64, W700, color),
                ft.Container(content=txt(m.risk_text, 14, W600, self.risk_fg(m.risk.level)),
                             bgcolor=self.risk_color(m.risk.level), border_radius=14,
                             padding=ft.Padding.symmetric(horizontal=12, vertical=4)),
                txt(t("Alerts at: Hot or Critical") if ios else t("Safe limit: {limit}", limit=m.limit_text), 15, color=GREY),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4), alignment=ft.Alignment.CENTER),
            card(ft.Column([
                ft.Row([txt(t("Harara · now"), 12, color=GREY)]),
                txt(m.alert_title or t("Your phone is hot"), 17, W700),
                txt(m.alert_body, 14, color=GREY),
                ft.Row([pill(t("See fixes"), self.open_actions, bg=ORANGE, fg=WHITE, height=44),
                        pill(t("Dismiss"), self.dismiss_alert, outline=True, height=44)], spacing=10),
            ], spacing=8), bgcolor=SURFACE, padding=16, border=ft.Border.all(1, BORDER)),
            txt(t("Tip: keep the phone out of direct sunlight"), 14, color=GREY, text_align=ft.TextAlign.CENTER),
        ]

    # ---------- 4. الإجراءات المقترحة ----------
    def actions_view(self):
        m = self.m
        rows = []
        n_apps = len(usage.top_apps() or [])
        saver_on = bool(m.last and m.last.power_saver)
        covered = set()
        for step in m.risk.steps:
            covered |= {step.key, step.action}
            if step.key == "pause_heavy":
                covered.add("pause_games")
        for s in suggestions_for(m.last, m.brightness_lowered, power_saver_on=saver_on, heavy_apps=n_apps) if m.last else []:
            if s.key in covered:
                continue
            kind = s.kind
            if kind == "toggle" and PLATFORM != "android":
                kind = "tip"            # تغيير السطوع من التطبيق متاح على أندرويد فقط
                s.title, s.detail = ("Lower your brightness", "Press the brightness key (F5 on many laptops) or use Quick Settings."
                                     ) if PLATFORM == "windows" else (
                                     "Lower your brightness", "Swipe down for Control Center and dim the screen.")
            if PLATFORM == "windows":
                laptop = {"pause_games": ("Close heavy programs", "Games, video editing and many browser tabs make the laptop work hardest."),
                          "shade": ("Keep the vents clear", "Use the laptop on a desk, not on a bed, blanket or your lap."),
                          "unplug": ("Unplug the charger for a while", "Charging while hot adds heat.")}
                if s.key in laptop:
                    s.title, s.detail = laptop[s.key]
            if kind == "toggle":
                trailing = ft.Switch(value=m.brightness_lowered, active_color=ORANGE,
                                     on_change=lambda e: self.toggle_brightness(e.control.value))
            elif kind == "button":
                trailing = ft.FilledButton(t("Open") if s.key == "power_saver" else t("View"),
                                           on_click=lambda e, k=s.key: self.run_action(k),
                                           style=ft.ButtonStyle(bgcolor=BTN, color=BTN_FG))
            else:
                trailing = txt(t("Tip"), 13, color=GREY)
            title = t("Heavy apps ({n})", n=n_apps) if s.key == "heavy_apps" else t(s.title)
            rows.append(card(ft.Row([
                ft.Column([txt(title, 16, W600), txt(t(s.detail), 13, color=GREY)], spacing=2, expand=True),
                trailing], vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        steps = self.risk_steps()
        color = self.risk_color(m.risk.level)
        top = []
        if steps:
            top = [ft.Row([txt(t("What to do now"), 18, W700, expand=True),
                           ft.Container(content=txt(risk_label(m.risk.level), 13, W600, self.risk_fg(m.risk.level)),
                                        bgcolor=color, border_radius=12,
                                        padding=ft.Padding.symmetric(horizontal=10, vertical=3))]),
                   *steps]
        more = [txt(t("More actions"), 18, W700), *rows] if rows else []
        return [
            self.header(t("Suggested Actions")),
            *top,
            *more,
            card(ft.Column([
                txt(t("Now"), 13, color=GREY),
                txt(m.temp_text, 34, W700, LEVEL_COLOR[m.level]),
                txt(m.after_text(), 14, color=GREY)], spacing=2), bgcolor=MINT, padding=18),
        ]

    # ---------- 5. السجل ----------
    def log_data(self):
        m, store = self.m, self.store
        ios = PLATFORM == "ios"
        now = time.time()
        if self.log_week:
            since, step, n = now - 7 * 86400, 86400, 7
            labels = [t(datetime.fromtimestamp(since + i * step + step).strftime("%a")) for i in (0, 3, 6)]
        else:
            since, step, n = now - 86400, 7200, 12
            labels = [clock_label(since + i * step) for i in (0, 4, 8, 11)]
        if ios:
            lo, hi, limit = 0, 4, 3
            values = [None if lv is None else LEVEL_ORDER.index(lv) + 1
                      for lv in store.level_buckets(since, step, n)]
            st = store.level_stats(since)
            stats = [(t("Hottest level"), level_label(st["peak"]) if st["peak"] else "--"),
                     (t("Time hot"), "--" if st["hot_share"] is None else f"{st['hot_share'] * 100:.0f}%"),
                     (t("Alerts"), str(st["alerts"]))]
            if st["hottest"]:
                ts, level, charging = st["hottest"]
                hot_when = f"{clock_label(ts, True)} · {t('while charging') if charging else t('on battery')}"
                hot_val = level_label(level)
            else:
                hot_when, hot_val = t("No data yet"), ""
        else:
            lo, hi, limit = (30, 100, LAPTOP_HOT_FROM) if PLATFORM == "windows" else (25, 50, m.policy.limit_c)
            values = store.buckets(since, step, n)
            st = store.stats(since)
            stats = [(t("Peak"), format_temp(st["peak"], m.unit, False) if st["peak"] else "--"),
                     (t("Average"), format_temp(st["avg"], m.unit, False) if st["avg"] else "--"),
                     (t("Alerts"), str(st["alerts"]))]
            if st["hottest"]:
                ts, temp, charging = st["hottest"]
                hot_when = f"{clock_label(ts, True)} · {t('while charging') if charging else t('on battery')}"
                hot_val = format_temp(temp, m.unit, False)
            else:
                hot_when, hot_val = t("No data yet"), ""
        return values, lo, hi, limit, labels, stats, hot_when, hot_val

    def bar_chart(self, values, lo, hi, limit, height=150):
        span = hi - lo
        bars = []
        for v in values:
            if v is None:
                h = 0
                color = BAR
            else:
                h = max(4, height * (min(v, hi) - lo) / span)
                color = ORANGE if v >= limit else BAR
            bars.append(ft.Container(expand=True, height=h, bgcolor=color if h else None,
                                     border_radius=ft.BorderRadius.only(top_left=4, top_right=4)))
        limit_y = height * (limit - lo) / span
        return ft.Stack(height=height, controls=[
            ft.Row(bars, spacing=5, vertical_alignment=ft.CrossAxisAlignment.END, left=0, right=0, bottom=0),
            ft.Container(height=1.5, bgcolor=ORANGE_DARK, left=0, right=0, bottom=max(0, limit_y - 0.75)),
        ])

    def set_log_range(self, week: bool):
        self.log_week = week
        self.render()

    def log_view(self):
        values, lo, hi, limit, labels, stats, hot_when, hot_val = self.log_data()
        ios = PLATFORM == "ios"

        def tab(label, week):
            on = self.log_week == week
            return ft.Container(
                content=txt(label, 15, W600, BTN_FG if on else NAVY, text_align=ft.TextAlign.CENTER),
                bgcolor=BTN if on else CARD, border_radius=20, padding=ft.Padding.symmetric(vertical=8),
                expand=True, on_click=lambda e: self.set_log_range(week))

        return [
            txt(t("Heat Log") if ios else t("Temperature Log"), 22, W700),
            ft.Row([tab(t("Today"), False), tab(t("Week"), True)], spacing=8),
            card(ft.Column([
                self.bar_chart(values, lo, hi, limit),
                ft.Row([txt(l, 12, color=GREY) for l in labels], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ], spacing=6), bgcolor=SURFACE, padding=16, border=ft.Border.all(1, BORDER)),
            ft.Row([stat(label, value) for label, value in stats], spacing=10),
            card(ft.Row([
                ft.Column([txt(t("Hottest moment"), 13, color=GREY), txt(hot_when, 15, W600)], spacing=2, expand=True),
                txt(hot_val, 26, W700, ORANGE_TEXT)], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=WARM_CARD),
            card(ft.Row([ft.Icon(ft.Icons.SUMMARIZE_OUTLINED, color=TEAL),
                         ft.Column([txt(t("Weekly report"), 16, W600),
                                    txt(t("This week against last week, and export your readings."), 13, color=GREY)],
                                   spacing=2, expand=True),
                         ft.Icon(ft.Icons.CHEVRON_RIGHT, color=GREY)]),
                 on_click=lambda e: self.go("report"), padding=14),
            self.tips_card(),
        ]

    def tips_card(self):
        """نصائح حسب الاستخدام: من سجل المستخدم نفسه في آخر 7 أيام."""
        rows = []
        for title, detail in self.m.usage_tips():
            rows.append(ft.Row([
                ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, color=TEAL, size=20),
                ft.Column([txt(title, 15, W600), txt(detail, 13, color=GREY)], spacing=2, expand=True),
            ], vertical_alignment=ft.CrossAxisAlignment.START, spacing=10))
        return card(ft.Column([txt(t("Tips for you"), 17, W700),
                               txt(t("From your own readings in the last 7 days."), 12, color=GREY),
                               *rows], spacing=10), bgcolor=MINT, padding=16)

    # ---------- 6. التطبيقات ----------
    def toggle_session(self, e=None):
        starting = self.store.active_session() is None
        if starting and (self.app_name_field.value or "").strip() and not self.store.get_bool("tracking_allowed"):
            self.ask_tracking(start_after=True)
            return
        self.session_message = self.m.toggle_session(self.app_name_field.value)
        if self.m.store.active_session() is None:
            self.app_name_field.value = ""
        self.render()

    # ---------- نافذة السماح بالتتبع ----------
    def tracking_text(self) -> str:
        if PLATFORM == "windows":
            return t("Harara will record the laptop's heat and battery while you track a program you name. "
                     "Windows does not let Harara see other programs, so you start and stop each session "
                     "yourself. Everything stays on this laptop.")
        if PLATFORM == "ios":
            return t("Harara will record the heat level and battery while you track an app you name. "
                     "iPhone does not let Harara see other apps, so you start and stop each session "
                     "yourself. Everything stays on this phone.")
        return t("Harara will read which apps were on screen in the last hour (Android “Usage access”) "
                 "and record heat and battery during sessions you start. Everything stays on this phone.")

    def ask_tracking(self, start_after=False):
        if self._consent_open:
            return
        self._consent_open = True

        def answer(allowed):
            def handler(e):
                self._consent_open = False
                self.page.pop_dialog()
                self.answer_tracking(allowed, start_after)
            return handler

        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            bgcolor=SURFACE,
            title=txt(t("Allow Harara to track app sessions?"), 18, W700),
            content=txt(self.tracking_text(), 14, color=GREY),
            actions=[ft.TextButton(t("Not now"), on_click=answer(False)),
                     ft.FilledButton(t("Allow"), on_click=answer(True),
                                     style=ft.ButtonStyle(bgcolor=BTN, color=BTN_FG))],
            actions_alignment=ft.MainAxisAlignment.END,
        ))

    def answer_tracking(self, allowed: bool, start_after: bool = False):
        self.m.set_setting("tracking_allowed", allowed)
        if not allowed:
            self.session_message = t("Tracking is off. You can turn it on in Settings.")
            self.render()
            return
        if PLATFORM == "android" and usage.top_apps() == []:
            actions.open_usage_access_settings()        # Android's own switch for Usage access
        if start_after:
            self.toggle_session()
        else:
            self.session_message = t("Tracking allowed.")
            self.render()

    def apps_view(self):
        m = self.m
        ios = PLATFORM == "ios"
        if not self.store.get_bool("tracking_asked"):
            self.ask_tracking()
        apps = usage.top_apps()
        rows = []
        if apps is None and PLATFORM == "windows":
            note = t("Programs using the processor now (over one second).")
            if self.programs is None or time.time() - self._programs_ts > 30:
                if not self._programs_loading:
                    self.page.run_task(self.load_programs)
            if self.programs:
                colors = [ORANGE, "#B45309", "#6B7F95", "#6B7F95"]
                top = max(p for _, p in self.programs) or 1
                for i, (name, pct) in enumerate(self.programs):
                    rows.append(card(ft.Column([
                        ft.Row([txt(name, 15, W600, expand=True), txt(f"{pct:.0f}%", 14, color=GREY)]),
                        ft.ProgressBar(value=pct / max(top, 1), color=colors[min(i, 3)], bgcolor=TRACK,
                                       bar_height=8, border_radius=4)], spacing=6), padding=12))
            elif self.programs == []:
                note = t("Windows did not list the programs. Open Task Manager › Processes to see which programs work hardest.")
            else:
                note = t("Reading the busiest programs…")
            rows.append(ft.Row([ft.TextButton(t("Refresh"), icon=ft.Icons.REFRESH,
                                              on_click=lambda e: self.page.run_task(self.load_programs))]))
        elif apps is None:
            note = t("iPhone does not let apps see how other apps use power. "
                     "Open Settings › Battery to see the list.")
        elif not apps:
            note = t("Allow “Usage access” for Harara to see which apps you used most.")
        else:
            note = t("Screen time in the last hour")
            colors = [ORANGE, "#B45309", "#6B7F95", "#6B7F95"]
            for i, a in enumerate(apps):
                rows.append(card(ft.Column([
                    ft.Row([txt(a.name, 15, W600, expand=True), txt(t("{n} min", n=f"{a.minutes:.0f}"), 14, color=GREY)]),
                    ft.ProgressBar(value=a.share, color=colors[min(i, 3)], bgcolor=TRACK, bar_height=8,
                                   border_radius=4)], spacing=6), padding=12))
        active = self.store.active_session()
        if self.session_message:
            status = self.session_message
        elif active:
            status = t("Running: {app} since {time}", app=active[1], time=clock_label(active[2], True))
        else:
            status = t("Not running.")
        sessions = [card(ft.Column([txt(t, 15, W600), txt(d, 13, color=GREY)], spacing=2), padding=12)
                    for t, d in m.session_lines(6)]
        return [
            txt(t("Power-Hungry Apps"), 22, W700),
            txt(note, 14, color=GREY),
            *rows,
            txt(t("Track an app"), 17, W700),
            txt(t("Start, use the app, then stop. Harara records heat and battery during it."), 13, color=GREY),
            self.app_name_field,
            ft.Row([pill(t("Stop session") if active else t("Start session"), self.toggle_session, height=46)]),
            txt(status, 13, color=GREY),
            *sessions,
            ft.Row([pill(t("Open iPhone Settings") if ios else t("Open Task Manager") if PLATFORM == "windows"
                         else t("Manage apps in Settings"), self.manage_apps,
                         outline=True, height=46)]),
        ]

    # ---------- 7. الإعدادات ----------
    def settings_view(self):
        m, s = self.m, self.store
        ios = PLATFORM == "ios"

        def switch_row(title, key, on_change=None):
            def changed(e):
                m.set_setting(key, e.control.value)
                if on_change:
                    on_change()
            return ft.Row([txt(t(title), 16, expand=True),
                           ft.Switch(value=s.get_bool(key), active_color=ORANGE, on_change=changed)])

        limit_label = txt(m.limit_text, 20, W700, ORANGE_TEXT)

        def slide(e):
            value = round(e.control.value)
            m.set_limit(value)
            limit_label.value = m.limit_text
            limit_label.update()

        items = []
        if not ios and PLATFORM != "windows":
            items.append(card(ft.Column([
                ft.Row([txt(t("Alert limit"), 16, W600, expand=True), limit_label]),
                ft.Slider(min=35, max=48, divisions=13, value=s.get_float("limit_c"),
                          active_color=ORANGE, on_change=slide)], spacing=0)))
        def look_changed():
            self.m.update_texts()
            self.render()

        def lang_changed(e):
            s.set("lang", "en" if "en" in e.control.selected else "ar")
            look_changed()

        items.append(card(ft.Column([
            ft.Row([txt(t("Language"), 16, expand=True),
                    ft.SegmentedButton(selected=[i18n.lang()], allow_empty_selection=False, on_change=lang_changed,
                                       segments=[ft.Segment(value="ar", label=ft.Text("العربية")),
                                                 ft.Segment(value="en", label=ft.Text("English"))])]),
            switch_row("Dark mode", "dark_mode", look_changed),
        ], spacing=6)))
        items.append(card(ft.Column([
            *([switch_row("Auto-lower brightness when hot", "auto_brightness")] if PLATFORM == "android" else []),
            switch_row("Alert while charging", "alert_while_charging"),
            switch_row("Safe charging mode", "safe_charging", look_changed),
            txt(t("Reminds you to unplug at 80% and warns early when the device is warm on the charger."),
                12, color=GREY),
            switch_row("Forecast early warning", "forecast_alerts"),
            txt(t("Warns you when the forecast says the device will pass the limit within 10 minutes."),
                12, color=GREY),
            switch_row("Weekly report", "weekly_report", lambda: self.page.run_task(self.schedule_weekly)),
            switch_row("Track app sessions", "tracking_allowed"),
        ], spacing=6)))
        if not ios:
            def unit_changed(e):
                m.set_unit("F" if "F" in e.control.selected else "C")
                self.render()
            items.append(card(ft.Row([
                txt(t("Unit"), 16, expand=True),
                ft.SegmentedButton(selected=[m.unit], allow_empty_selection=False, on_change=unit_changed,
                                   segments=[ft.Segment(value="C", label=ft.Text("°C")),
                                             ft.Segment(value="F", label=ft.Text("°F"))])])))

        status = txt(m.backup_status or t("Readings are compressed, checked with CRC-32 and encrypted with your passphrase."),
                     13, color=GREY)

        def export(e):
            status.value = m.export_backup(self.pass_field.value or "")
            status.update()

        items.append(card(ft.Column([
            txt(t("Encrypted backup (AES-256)"), 16, W600),
            self.pass_field,
            ft.Row([pill(t("Export"), export, height=44)]),
            status], spacing=8)))
        note = (t("On a laptop Harara reads the temperature Windows shares (when it does) and alerts from "
                  "{hot}°C, because laptops run hotter than phone batteries. Harara checks while it is open.",
                  hot=f"{LAPTOP_HOT_FROM:.0f}") if PLATFORM == "windows" else
                t("On iPhone, Apple only shares a heat level (Normal, Warm, Hot, Critical), not a temperature, "
                  "so there is no °C limit to set: Harara alerts at Hot or Critical. iPhone also pauses Harara "
                  "when you leave it, so checks and alerts happen while the app is open.")
                if ios else
                t("Harara checks and alerts while the app is open. When you leave the app, the phone may pause it, "
                  "so keep Harara open while you game or charge. On iPhone, Apple only shares a heat level "
                  "(Normal, Warm, Hot, Critical), so alerts use that level instead of a number."))
        if ios:
            items.append(self.shortcuts_card())
        def link(icon, title, screen):
            return card(ft.Row([ft.Icon(icon, color=TEAL), txt(t(title), 16, W600, expand=True),
                                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=GREY)]),
                        on_click=lambda e: self.go(screen), padding=14)
        items.append(link(ft.Icons.PRIVACY_TIP_OUTLINED, "Privacy and your data", "privacy"))
        items.append(link(ft.Icons.INFO_OUTLINE, "About and licences", "about"))
        return [txt(t("Settings"), 22, W700), *items, txt(note, 12, color=GREY)]

    # ---------- 5b. التقرير الأسبوعي والتصدير ----------
    def report_view(self):
        m = self.m
        ios = PLATFORM == "ios"
        rep = m.weekly()
        cur = rep["this"]
        verdicts = {"better": (t("Cooler than last week"), TEAL), "worse": (t("Hotter than last week"), ORANGE),
                    "same": (t("About the same as last week"), NAVY),
                    "first_week": (t("Your first week with Harara"), NAVY),
                    "no_data": (t("No readings this week yet"), GREY)}
        head, head_color = verdicts[rep["verdict"]]
        sub = []
        if rep["avg_change"] is not None:
            sub.append(t("Average {avg} ({change} against last week).", avg=format_temp(cur["avg"], m.unit),
                         change=i18n.ltr(f"{rep['avg_change']:+.1f}°")))
        sub.append(t("{n} readings · {alerts} alerts (last week {prev}).", n=f"{cur['readings']:,}",
                     alerts=rep["alerts"], prev=rep["alerts_prev"]))
        if ios:
            values = [None if d["level"] is None else LEVEL_ORDER.index(d["level"]) + 1 for d in rep["days"]]
            lo, hi, limit = 0, 4, 3
            stats = [(t("Hottest level"), level_label(cur["peak_level"]) if cur["peak_level"] else "--"),
                     (t("Time hot"), "--" if cur["hot_share"] is None else f"{cur['hot_share'] * 100:.0f}%"),
                     (t("Alerts"), str(rep["alerts"]))]
        else:
            values = [d["peak"] for d in rep["days"]]
            lo, hi, limit = ((30, 100, LAPTOP_HOT_FROM) if PLATFORM == "windows" else (25, 50, m.policy.limit_c))
            stats = [(t("Peak"), format_temp(cur["peak"], m.unit, False) if cur["peak"] else "--"),
                     (t("Average"), format_temp(cur["avg"], m.unit, False) if cur["avg"] else "--"),
                     (t("Alerts"), str(rep["alerts"]))]
        pct = lambda x: "--" if x is None else f"{x * 100:.0f}%"
        days = [t(datetime.fromtimestamp(d["start"] + 43200).strftime("%a")) for d in rep["days"]]
        self.export_status = getattr(self, "export_status", "")
        return [
            self.header(t("Weekly report"), back_to="log"),
            ft.Row([card(ft.Column([txt(head, 20, W700, head_color), *[txt(x, 13, color=GREY) for x in sub]],
                                   spacing=4), bgcolor=SURFACE, border=ft.Border.all(1, BORDER), expand=True)]),
            card(ft.Column([
                txt(t("Hottest moment each day") if not ios else t("Hottest level each day"), 13, color=GREY),
                self.bar_chart(values, lo, hi, limit, height=130),
                ft.Row([txt(d, 11, color=GREY, expand=True, text_align=ft.TextAlign.CENTER) for d in days],
                       spacing=5)], spacing=6), bgcolor=SURFACE, padding=16, border=ft.Border.all(1, BORDER)),
            ft.Row([stat(label, value) for label, value in stats], spacing=10),
            ft.Row([stat(t("Time warm or hotter"), pct(cur["warm_share"])),
                    stat(t("Of that on the charger"), pct(cur["warm_on_charger"]))], spacing=10),
            card(ft.Column([
                txt(t("Export your readings"), 16, W600),
                txt(t("Every reading from the last 30 days as a CSV file, for Excel or Google Sheets."), 13, color=GREY),
                ft.Row([pill(t("Export CSV"), self.export_csv, height=44)]),
                *([txt(self.export_status, 13, color=GREY)] if self.export_status else []),
            ], spacing=8), bgcolor=MINT),
        ]

    async def export_csv(self, e=None):
        name, data, n = self.m.export_csv()
        if not n:
            self.toast(t("No readings to export yet."))
            return
        try:
            if PLATFORM in ("android", "ios"):
                self._share = ft.Share()
                await self._share.share_files([ft.ShareFile.from_bytes(data, mime_type="text/csv", name=name)],
                                              subject=t("Harara readings"))
                self.export_status = t("Exported {n} readings.", n=f"{n:,}")
            else:
                folder = os.path.join(os.path.expanduser("~"), "Documents", "Harara") if PLATFORM == "windows" else data_dir()
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, name)
                with open(path, "wb") as fh:
                    fh.write(data)
                self.export_status = t("Saved {n} readings to {path}", n=f"{n:,}", path=path)
                if PLATFORM == "windows":
                    os.startfile(folder)          # noqa: S606  (shows the file in Explorer)
        except Exception as ex:  # noqa: BLE001
            print(f"export error: {ex}")
            self.export_status = t("Export did not work on this device.")
        self.render()

    # ---------- 8. الخصوصية وبياناتك (TM260 المحاضرة 4) ----------
    def privacy_view(self):
        c = self.store.data_counts()
        since = (datetime.fromtimestamp(c["since"]).strftime("%Y-%m-%d") if c["since"] else "--")
        rows = [
            ("Readings", c["readings"], "Time, temperature or heat level, battery and charger. Kept 30 days."),
            ("Alerts", c["alerts"], "Alerts Harara sent. Kept 30 days."),
            ("App sessions", c["sessions"], "Names you typed and their heat and battery. Kept 30 days."),
        ]
        cards = [card(ft.Row([
            ft.Column([txt(t(name), 16, W600), txt(t(why), 13, color=GREY)], spacing=2, expand=True),
            txt(f"{n:,}", 20, W700, ORANGE_TEXT)], vertical_alignment=ft.CrossAxisAlignment.CENTER))
            for name, n, why in rows]
        tracking = t("On") if self.store.get_bool("tracking_allowed") else t("Off")
        return [
            self.header(t("Privacy and your data"), back_to="settings"),
            txt(t("Everything stays on this device. Harara has no account and no server, and sends your readings nowhere."),
                15),
            *cards,
            card(ft.Column([
                txt(t("Never stored"), 16, W600),
                txt(t("Your name, phone number, location, contacts, photos or advertising ID."), 13, color=GREY),
                txt(t("App-session tracking: {state}", state=tracking), 13, color=GREY),
                txt(t("Oldest reading: {date}", date=since), 13, color=GREY),
            ], spacing=4), bgcolor=MINT),
            ft.Row([pill(t("Delete all my data"), self.ask_delete, bg=LEVEL_COLOR["critical"], fg=WHITE, height=48)]),
            txt(t("Deletes readings, alerts and sessions now. Your settings stay."), 12, color=GREY,
                text_align=ft.TextAlign.CENTER),
        ]

    def ask_delete(self, e=None):
        def answer(yes):
            def handler(ev):
                self.page.pop_dialog()
                if yes:
                    self.store.delete_all_data()
                    self.m.window = RollingWindow(span_s=600)
                    self.toast(t("All your data was deleted."))
                self.render()
            return handler
        self.page.show_dialog(ft.AlertDialog(
            modal=True, bgcolor=SURFACE,
            title=txt(t("Delete all your data?"), 18, W700),
            content=txt(t("This erases every reading, alert and session on this device. It cannot be undone."), 14, color=GREY),
            actions=[ft.TextButton(t("Cancel"), on_click=answer(False)),
                     ft.FilledButton(t("Delete"), on_click=answer(True),
                                     style=ft.ButtonStyle(bgcolor=LEVEL_COLOR["critical"], color=WHITE))],
            actions_alignment=ft.MainAxisAlignment.END))

    # ---------- 9. عن حرارة والتراخيص (TM260 المحاضرتان 5 و6) ----------
    def about_view(self):
        return [
            self.header(t("About and licences"), back_to="settings"),
            ft.Row([self.logo(64), ft.Column([txt(t("Harara"), 22, W700),
                                               txt(t("Version {v}", v=APP_VERSION), 13, color=GREY)], spacing=2)],
                   spacing=12),
            card(ft.Column([
                txt(t("Our promise"), 16, W600),
                txt(t("Harara shows only what your device really measures. It never claims to cool your device, "
                      "and it says so when a reading is not available."), 13, color=GREY)], spacing=4)),
            card(ft.Column([
                txt(t("Not a safety device"), 16, W600, ORANGE_TEXT),
                txt(t("Harara helps you notice heat. It is not a safety device and comes with no warranty. "
                      "If your device is very hot, swollen or smells of burning, stop using it and contact the maker."),
                    13, color=ORANGE_TEXT)], spacing=4), bgcolor=WARM_CARD),
            txt(t("Open-source licences"), 17, W700),
            txt(t("Harara is built with these open-source parts. Thank you to their authors."), 13, color=GREY),
            *[card(ft.Row([ft.Column([txt(name, 15, W600), txt(lic, 13, color=GREY)], spacing=2, expand=True)]),
                   padding=12) for name, lic in LICENCES],
            txt(t("Student project, Arab Open University."), 12, color=GREY, text_align=ft.TextAlign.CENTER),
        ]

    def shortcuts_card(self):
        """iPhone: Apple's Shortcuts app can open Harara at the moments phones heat up."""
        steps = [t(x) for x in [
            "Open the Shortcuts app › Automation › +.",
            "Choose Charger › Is Connected (or Battery Level › Falls Below 20%).",
            "Choose Run Immediately, then add the action Open App › Harara.",
        ]]
        return card(ft.Column([
            txt(t("Open Harara automatically"), 16, W600),
            txt(t("iPhone pauses Harara when you leave it. A Shortcuts automation can open it "
                  "for you when you plug in the charger, when the phone often gets hot."), 13, color=GREY),
            *[ft.Row([txt(f"{i}.", 13, W600, width=18), txt(step, 13, expand=True)],
                     vertical_alignment=ft.CrossAxisAlignment.START)
              for i, step in enumerate(steps, 1)],
        ], spacing=6))


class NoNotifications:
    """Used when the notifications extension is missing on this platform."""

    async def show(self, *a, **kw):
        print("notification (not shown):", kw.get("title"))

    async def schedule(self, *a, **kw):
        pass

    async def cancel(self, *a, **kw):
        pass

    async def request_permissions(self):
        return False


def data_dir() -> str:
    path = os.environ.get("FLET_APP_STORAGE_DATA") or os.path.join(os.path.expanduser("~"), ".harara")
    os.makedirs(path, exist_ok=True)
    return path


def error_view(page: ft.Page, err: str):
    page.add(ft.SafeArea(content=ft.Column(
        [ft.Text("Harara could not start:", size=18, weight=W700),
         ft.Text(err, size=11, selectable=True)], scroll=ft.ScrollMode.AUTO, expand=True)))
    page.update()


async def main(page: ft.Page):
    try:
        folder = data_dir()
        store = Store(os.path.join(folder, "harara.db"))
        store.prune(30)
        monitor = Monitor(store, make_sensor(), PLATFORM, folder)
        try:
            notifications = ftn.Notifications() if ftn else NoNotifications()
        except Exception:  # noqa: BLE001
            notifications = NoNotifications()
        app = HararaApp(page, monitor, notifications)
        app.start()
        page.run_task(app.monitor_loop)
    except Exception:  # noqa: BLE001
        error_view(page, traceback.format_exc())


if __name__ == "__main__":
    ft.run(main)
