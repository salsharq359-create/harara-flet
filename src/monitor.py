"""منطق حرارة بدون أي واجهة: يقرأ الحساس، يخزّن، ويقرر النصوص والتنبيهات.

مأخوذ من HararaApp الأصلية (Kivy)، وصار مستقل عن الواجهة عشان نختبره بدون جوال.
"""
import os
import time

from core import packet, usage
from core.algorithms import RollingWindow
from core.causes import detect_causes
from core.risk import assess, risk_label
from core.forecast import linear_forecast
from core.report import csv_bytes, weekly_report
from core.i18n import level_label, ltr, t
from core.insights import tips_from_history
from core.rules import (LAPTOP_HOT_FROM, LEVEL_ORDER, WARM, AlertPolicy,
                        format_temp, is_over_limit, suggestions_for)
from core.sessions import summarize

SAFE_CHARGE_PCT = 80       # وضع الشحن الآمن: تذكير بفصل الشاحن عند 80%

FAST_RISE_C = 5.0          # ارتفاع 5° خلال 10 دقايق = تحذير مبكر


class Monitor:
    def __init__(self, store, sensor, platform: str, data_dir: str):
        self.store = store
        self.sensor = sensor
        self.platform = platform
        self.data_dir = data_dir
        self.policy = AlertPolicy(limit_c=store.get_float("limit_c"),
                                  alert_while_charging=store.get_bool("alert_while_charging"))
        self.unit = store.get("unit")
        self.window = RollingWindow(span_s=600)
        self.last = None
        self.actions_start = None
        self.brightness_lowered = False
        self.backup_status = ""
        # نصوص الواجهة
        self.temp_text = "--"
        self.level = "normal"
        self.level_text = "Normal"
        self.battery_text = "--"
        self.charger_text = "--"
        self.change_label = "Last hour"
        self.change_text = "--"
        self.tip_text = ""
        self.gauge_frac = 0.0
        self.alert_big = "--"
        self.alert_title = ""
        self.alert_body = ""
        self._full_noticed = False          # the 80% reminder was sent for this charge
        self._warm_charge_ts = -1e18        # last "warm while charging" warning
        # 0.6: forecast, causes, processor
        self.forecast = None
        self.forecast_value = "--"
        self.forecast_text = ""
        self.causes = []
        self.cause_text = ""
        self.cpu_text = "--"
        self.recent_app = None              # Android: (app, minutes) in the last 10 minutes
        self._recent_app_ts = -1e18
        self.top_program = None             # Windows: (program, %) set by the screen
        self._forecast_ts = -1e18           # last early warning from the forecast
        # 0.7: danger level
        self.risk = assess(None)

    @property
    def is_ios(self) -> bool:
        return self.platform == "ios"

    @property
    def is_windows(self) -> bool:
        return self.platform == "windows"

    @property
    def limit_text(self) -> str:
        return format_temp(self.policy.limit_c, self.unit)

    @property
    def hot_from(self) -> float:
        """The temperature the forecast watches: the user's limit, or the laptop's hot band."""
        return LAPTOP_HOT_FROM if self.is_windows else self.policy.limit_c

    # ---------- حلقة المراقبة ----------
    def tick(self):
        """قراءة وحدة. يرجع Reading إذا لازم نرسل تنبيه، وإلا None."""
        r = self.sensor.read()
        self.last = r
        self.store.add_reading(r)
        self.window.push(r.timestamp, r.temp_c)
        self._refresh_recent_app(r)
        self.update_texts(r)
        return r if self.policy.should_alert(r) else None

    def _refresh_recent_app(self, r):
        """Android: which app was on screen most in the last 10 minutes, when heat matters.
        Asked at most once a minute."""
        hotish = LEVEL_ORDER.index(r.level) >= LEVEL_ORDER.index(WARM)
        rise = self.window.rise()
        if self.platform not in ("android", "desktop") or not (hotish or (rise or 0) >= 3):
            return
        if r.timestamp - self._recent_app_ts >= 60:
            self._recent_app_ts = r.timestamp
            self.recent_app = usage.recent_top_app(600)

    def update_texts(self, r=None):
        """Screen texts for reading r, in the current language (also after a language change)."""
        r = r or self.last
        if r is None:
            return
        self.level = r.level
        self.level_text = level_label(r.level)
        no_laptop_temp = self.is_windows and r.temp_c is None
        if no_laptop_temp:
            self.level_text = t("Unknown")      # never pretend: Windows did not share a temperature
        self.temp_text = (format_temp(r.temp_c, self.unit, False) if r.temp_c is not None
                          else "--" if no_laptop_temp else self.level_text)
        low, span = (30, 65.0) if self.is_windows else (25, 25.0)
        self.gauge_frac = (min(max((r.temp_c - low) / span, 0.04), 1) if r.temp_c is not None
                           else 0.0 if no_laptop_temp
                           else [0.25, 0.5, 0.75, 1.0][LEVEL_ORDER.index(r.level)])
        self.battery_text = f"{r.battery_pct}%" if r.battery_pct is not None else "--"
        self.charger_text = t("Plugged") if r.charging else t("Battery")
        if self.is_ios:
            peak = self.store.level_stats(time.time() - 3600)["peak"]
            self.change_label = t("Hottest (1h)")
            self.change_text = level_label(peak) if peak else "--"
        else:
            self.change_label = t("Last hour")
            change = self.store.temp_change(3600)
            self.change_text = "--" if change is None else ltr(f"{change:+.0f}°")
        rise = self.window.rise()
        self.cpu_text = f"{r.cpu_pct:.0f}%" if r.cpu_pct is not None else "--"
        self.update_forecast(r)
        self.update_causes(r, rise)
        self.update_risk(r, rise)
        tips = suggestions_for(r, self.brightness_lowered)
        if no_laptop_temp:
            self.tip_text = t("This laptop does not share its temperature with apps, so Harara shows "
                              "battery and charger only. Running Harara as administrator may help.")
        elif is_over_limit(r, self.policy.limit_c):
            self.tip_text = f"{t(tips[0].title)}. {t(tips[0].detail)}"
        elif rise is not None and rise >= FAST_RISE_C:
            self.tip_text = t("Heating fast: +{rise}° in 10 min. {action} before it reaches {limit}.",
                              rise=f"{rise:.0f}", action=t(tips[0].title), limit=self.limit_text)
        elif r.charging and self.store.get_bool("safe_charging") and r.battery_pct is not None:
            self.tip_text = t("Safe charging is on: Harara reminds you to unplug at {pct}%.",
                              pct=SAFE_CHARGE_PCT)
        else:
            self.tip_text = t("All good. Harara checks every 30 seconds while it is open.")

    # ---------- 0.6: forecast ----------
    def update_forecast(self, r):
        no_number = r.temp_c is None
        self.forecast = None if no_number else linear_forecast(list(self.window.items), 600)
        f = self.forecast
        if self.is_ios:
            self.forecast_value = "--"
            self.forecast_text = t("iPhone shares only a heat level, not a number, so Harara cannot forecast it.")
            return
        if no_number:
            self.forecast_value = "--"
            self.forecast_text = t("This laptop does not share its temperature, so there is no forecast.")
            return
        if f is None:
            self.forecast_value = "--"
            self.forecast_text = t("Harara needs a few minutes of readings to forecast.")
            return
        self.forecast_value = format_temp(f.predicted_c, self.unit, False)
        pred = format_temp(f.predicted_c, self.unit)
        minutes = f.minutes_to(self.hot_from)
        if minutes is not None and minutes <= 10:
            per_min = f.per_min * 9 / 5 if self.unit == "F" else f.per_min
            self.forecast_text = t("Rising {rate} a minute: it may reach {limit} in about {m} min.",
                                   rate=f"{per_min:.1f}°{self.unit}", limit=format_temp(self.hot_from, self.unit),
                                   m=f"{max(1, round(minutes))}")
        elif f.trend == "rising":
            self.forecast_text = t("Rising: about {temp} in 10 minutes.", temp=pred)
        elif f.trend == "falling":
            self.forecast_text = t("Cooling down: about {temp} in 10 minutes.", temp=pred)
        else:
            self.forecast_text = t("Steady: about {temp} in 10 minutes.", temp=pred)

    def forecast_notice(self, r=None, now=None):
        """(title, body) when the forecast says the limit is near and no alert came yet."""
        r = r or self.last
        f = self.forecast
        if r is None or f is None or not self.store.get_bool("forecast_alerts"):
            return None
        now = r.timestamp if now is None else now
        if is_over_limit(r, self.policy.limit_c) or now - self.policy.last_alert_ts < 600:
            return None
        minutes = f.minutes_to(self.hot_from)
        if minutes is None or minutes > 10 or now - self._forecast_ts < 900:
            return None
        self._forecast_ts = now
        device = t("laptop") if self.is_windows else t("phone")
        body = t("At this pace your {device} may reach {limit} in about {m} min.", device=device,
                 limit=format_temp(self.hot_from, self.unit), m=f"{max(1, round(minutes))}")
        if self.cause_text:
            body += " " + self.cause_text
        return t("Heat forecast: getting hot"), body

    # ---------- 0.6: why is it hot? ----------
    def update_causes(self, r, rise=None):
        active = self.store.active_session()
        self.causes = detect_causes(r, rise=rise, session_app=active[1] if active else None,
                                    top_app=self.recent_app if self.platform in ("android", "desktop") else None,
                                    cpu_pct=r.cpu_pct, top_program=self.top_program,
                                    platform=self.platform)
        if not self.causes:
            self.cause_text = ""
            return
        labels = [cause_label(k, v) for k, v in self.causes]
        self.cause_text = t("Likely cause: {causes}.", causes=" + ".join(labels))

    # ---------- 0.7: danger level ----------
    def update_risk(self, r, rise=None):
        f = self.forecast
        minutes = f.minutes_to(self.hot_from) if f is not None else None
        self.risk = assess(r, rise=rise, forecast_minutes=minutes, causes=self.causes, platform=self.platform)

    @property
    def risk_text(self) -> str:
        return t("Danger level: {level}", level=risk_label(self.risk.level))

    # ---------- 0.6: weekly report and export ----------
    def weekly(self, now=None) -> dict:
        now = time.time() if now is None else now
        week = 7 * 86400
        return weekly_report(self.store.readings_since(now - 2 * week),
                             self.store.alert_count(now - week),
                             self.store.alert_count(now - 2 * week, now - week), now)

    def export_csv(self):
        """(file name, CSV bytes, number of readings) of every reading kept (30 days)."""
        rows = self.store.readings_since(0)
        return time.strftime("harara-readings-%Y%m%d.csv"), csv_bytes(rows), len(rows)

    # ---------- وضع الشحن الآمن ----------
    def charging_notice(self, r=None, now=None):
        """(title, body) when the safe-charging mode should speak up, else None.

        At 80% once per charge, and when the device is Warm on the charger (before the
        normal limit alert), at most once every 10 minutes."""
        r = r or self.last
        if r is None or not self.store.get_bool("safe_charging"):
            return None
        now = r.timestamp if now is None else now
        if not r.charging:
            self._full_noticed = False
            return None
        # Only "Warm": a Hot or Critical reading already gets the normal alert (or is in its 10-minute pause).
        warm_only = r.level == WARM and not is_over_limit(r, self.policy.limit_c)
        if warm_only and now - self._warm_charge_ts >= 600:
            self._warm_charge_ts = now
            return (t("Warm while charging"),
                    t("Your device is getting warm on the charger. Unplug it for a while to protect the battery."))
        if r.battery_pct is not None and r.battery_pct >= SAFE_CHARGE_PCT and not self._full_noticed:
            self._full_noticed = True
            return (t("Battery at {pct}%", pct=r.battery_pct),
                    t("Unplug now to protect the battery. Charging to 100% often wears it faster."))
        return None

    # ---------- نصائح حسب الاستخدام ----------
    def usage_tips(self, days: int = 7, now=None) -> list:
        now = time.time() if now is None else now
        rows = self.store.readings_since(now - days * 86400)
        sessions = [summarize(s["name"], s["start"], s["end"], s["start_temp"], s["end_temp"],
                              s["peak"], s["start_batt"], s["end_batt"], s["charged"])
                    for s in self.store.recent_sessions(20)]
        return [tip_text(key, values, self.platform) for key, values in tips_from_history(rows, sessions)]

    def after_text(self) -> str:
        r = self.last
        if self.actions_start is not None and r is not None and r.temp_c is not None:
            return t("Started at {start}, now {now}", start=format_temp(self.actions_start, self.unit),
                     now=format_temp(r.temp_c, self.unit))
        if self.is_windows and (r is None or r.temp_c is None):
            return t("This laptop does not share its temperature, so Harara cannot show the change here.")
        if self.is_ios:
            return t("Apply the actions and watch the heat level here.")
        return t("Apply the actions and watch the temperature drop here.")

    def make_alert(self, r):
        """يجهّز نص التنبيه ويسجله. يرجع (العنوان، النص)."""
        self.policy.mark_sent(r.timestamp)
        self.store.add_alert(r)
        self.alert_big = (format_temp(r.temp_c, self.unit, False) if r.temp_c is not None
                          else level_label(r.level))
        if r.temp_c is not None and self.is_windows:
            self.alert_title = t("Your laptop is hot: {temp}", temp=format_temp(r.temp_c, self.unit))
            self.alert_body = t("Heat level {level} (hot from {hot}°C). Close heavy programs and keep the vents clear.",
                                level=level_label(r.level), hot=f"{LAPTOP_HOT_FROM:.0f}")
        elif r.temp_c is not None:
            self.alert_title = t("Your phone is hot: {temp}", temp=format_temp(r.temp_c, self.unit))
            self.alert_body = t("Above the safe limit ({limit}). Open Harara for suggested actions.",
                                limit=self.limit_text)
        else:
            self.alert_title = t("Heat level: {level}", level=level_label(r.level))
            self.alert_body = t("Your iPhone is running hot. Open Harara for suggested actions.")
        if self.cause_text:
            self.alert_body += " " + self.cause_text
        if self.risk.score is not None:
            self.alert_body = f"{self.risk_text} ({self.risk.score}/100). " + self.alert_body
        return self.alert_title, self.alert_body

    # ---------- إجراءات المستخدم ----------
    def set_limit(self, value) -> None:
        value = round(value)
        self.store.set("limit_c", value)
        self.policy.limit_c = value

    def set_setting(self, key: str, value) -> None:
        self.store.set(key, bool(value))
        if key == "alert_while_charging":
            self.policy.alert_while_charging = bool(value)
        if key == "tracking_allowed":
            self.store.set("tracking_asked", True)
            active = self.store.active_session()
            if not value and active:            # turning tracking off ends a running session
                r = self.sensor.read()
                self.store.add_reading(r)
                self.store.end_session(active[0], r)

    def set_unit(self, unit: str) -> None:
        self.unit = unit
        self.store.set("unit", unit)

    def toggle_session(self, name: str) -> str:
        """يبدأ جلسة للتطبيق المكتوب أو يوقف الشغالة. يرجع رسالة الحالة."""
        active = self.store.active_session()
        if active:
            r = self.sensor.read()
            self.store.add_reading(r)
            self.store.end_session(active[0], r)
            return t("Session saved.")
        name = (name or "").strip()
        if not name:
            return t("Type the app name first, then start.")
        if not self.store.get_bool("tracking_allowed"):
            return t("Allow tracking first.")
        r = self.sensor.read()
        self.store.add_reading(r)
        self.store.start_session(name, r)
        return t("Started: {app}. Keep Harara open while you use it.", app=name)

    def session_lines(self, limit: int = 6) -> list:
        out = []
        for s in self.store.recent_sessions(limit):
            m = summarize(s["name"], s["start"], s["end"], s["start_temp"], s["end_temp"],
                          s["peak"], s["start_batt"], s["end_batt"], s["charged"])
            parts = [t("{n} min", n=f"{m.minutes:.0f}")]
            if m.temp_rise is not None:
                parts.append(t("heat {rise}°", rise=ltr(f"{m.temp_rise:+.1f}")))
            if m.peak_temp is not None:
                parts.append(t("peak {peak}°", peak=f"{m.peak_temp:.0f}"))
            elif s["start_temp"] is None:
                parts.append(t("iPhone: heat as level only"))
            if m.drain_per_hour is not None:
                parts.append(t("battery -{rate}%/h", rate=f"{m.drain_per_hour:.0f}"))
            elif m.battery_drop is None:
                parts.append(t("charged during session"))
            out.append((m.name, " · ".join(parts)))
        return out

    def export_backup(self, passphrase: str) -> str:
        if len(passphrase) < 8:
            self.backup_status = t("Use a passphrase of at least 8 characters.")
            return self.backup_status
        rows = self.store.db.execute(
            "SELECT CAST(ts AS INTEGER), temp_c, battery, charging FROM readings ORDER BY ts").fetchall()
        seen, readings = set(), []
        for ts, temp, batt, chg in rows:
            if ts not in seen:
                seen.add(ts)
                readings.append((ts, temp, batt, bool(chg)))
        path = os.path.join(self.data_dir, time.strftime("harara-backup-%Y%m%d.harara"))
        try:
            size = packet.export_backup(readings, passphrase, path)
        except ImportError:
            self.backup_status = t("Encrypted backup is not available in this build.")
            return self.backup_status
        self.backup_status = t("Saved {n} readings in {kb} KB: {file}", n=f"{len(readings):,}",
                               kb=f"{size / 1024:.1f}", file=os.path.basename(path))
        return self.backup_status


def tip_text(key: str, v: dict, platform: str):
    """(title, detail) for one usage tip, in the current language."""
    device = t("laptop") if platform == "windows" else t("phone")
    if key == "need_data":
        return (t("Tips are on the way"),
                t("Harara needs a few days of readings to learn your habits ({count} of {need} so far).",
                  count=v["count"], need=v["need"]))
    if key == "hot_charging":
        return (t("Most heat comes while charging"),
                t("{pct}% of your warm moments were on the charger. Charge out of the sun, without a case, and avoid gaming while charging.",
                  pct=v["pct"]))
    if key == "hot_hour":
        h = v["hour"]
        return (t("Your hot hour: around {hour}", hour=_hour_label(h)),
                t("Your {device} is most often warm at this time. Plan heavy use and charging for cooler hours.",
                  device=device))
    if key == "full_on_charger":
        return (t("Long time at 100%"),
                t("{pct}% of your charging time was at 100%. Unplug sooner; safe charging mode reminds you at 80%.",
                  pct=v["pct"]))
    if key == "night_charging":
        return (t("You charge at night"),
                t("Most of your charging happens after midnight. Turn on Optimized Charging so the battery waits at 80%."))
    if key == "hot_app":
        return (t("{app} heats your {device} most", app=v["app"], device=device),
                t("Up to +{rise}° in one session. Take breaks and lower the brightness while using it.", rise=v["rise"]))
    if key == "drain_app":
        return (t("{app} drains the battery fastest", app=v["app"]),
                t("About {rate}% per hour. Lower the brightness and close it fully when you finish.", rate=v["rate"]))
    return (t("Healthy habits"), t("No heat pattern stands out this week. Keep it up."))


def cause_label(key: str, v: dict) -> str:
    """Short words for one detected cause, in the current language."""
    labels = {
        "charging": lambda: t("charging"),
        "charging_full": lambda: t("charging near full ({pct}%)", pct=v["pct"]),
        "busy_program": lambda: t("{app} using {cpu}% of the processor", app=v["app"], cpu=v["cpu"]),
        "busy_cpu": lambda: t("a busy processor ({cpu}%)", cpu=v["cpu"]),
        "session_app": lambda: t("using {app}", app=v["app"]),
        "heavy_app": lambda: t("{app} ({min} min on screen)", app=v["app"], min=v["min"]),
        "heavy_use": lambda: t("heavy use (games, camera or video)"),
        "use_or_surroundings": lambda: t("heavy use or hot surroundings"),
        "surroundings": lambda: t("hot surroundings (sun or a hot car)"),
    }
    return labels[key]()


def _hour_label(h: int) -> str:
    hour = h % 12 or 12
    return t("{h} am", h=hour) if h < 12 else t("{h} pm", h=hour)
