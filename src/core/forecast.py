"""Heat forecast: where the temperature is heading in the next 10 minutes.

A small machine-learning model, trained on the device itself: ordinary least-squares
linear regression over the last 10 minutes of readings (temperature against time).
The fitted slope says how fast the device is heating; extending the line 10 minutes
gives the forecast, and the spread of the readings around the line gives an honest
margin (± one standard error of the prediction, at least 0.5°).

Pure Python, no phone needed: unit-tested in tests/test_v06.py.
Cost: O(n) for n readings in the window (n is about 20 at one reading every 30 s).
"""
from dataclasses import dataclass
from math import sqrt

MIN_POINTS = 5            # fewer readings say too little about a trend
MIN_SPAN_S = 120          # and they must cover at least 2 minutes
MAX_CHANGE_C = 10.0       # a device does not change more than this in 10 minutes
STEADY_PER_MIN = 0.1      # slower than 0.1° a minute counts as steady


@dataclass
class Forecast:
    now_c: float            # the fitted value at the newest reading
    predicted_c: float      # the forecast `ahead_s` seconds later
    per_min: float          # slope, °C per minute (positive = heating)
    margin_c: float         # ± margin of the forecast
    points: int

    @property
    def trend(self) -> str:
        if self.per_min >= STEADY_PER_MIN:
            return "rising"
        if self.per_min <= -STEADY_PER_MIN:
            return "falling"
        return "steady"

    def minutes_to(self, limit_c: float):
        """Minutes until the line reaches limit_c, or None if it is not heading there."""
        if self.now_c >= limit_c or self.per_min < STEADY_PER_MIN:
            return None
        return (limit_c - self.now_c) / self.per_min


def linear_forecast(points, ahead_s: float = 600.0):
    """points: (timestamp, °C) pairs, oldest first. Returns a Forecast or None."""
    pts = [(ts, v) for ts, v in points if v is not None]
    if len(pts) < MIN_POINTS or pts[-1][0] - pts[0][0] < MIN_SPAN_S:
        return None
    t0 = pts[0][0]
    xs = [(ts - t0) / 60.0 for ts, _ in pts]          # minutes since the first reading
    ys = [v for _, v in pts]
    n = len(pts)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    intercept = my - slope * mx
    x_now = xs[-1]
    x_next = x_now + ahead_s / 60.0
    now_fit = intercept + slope * x_now
    change = max(-MAX_CHANGE_C, min(MAX_CHANGE_C, slope * (x_next - x_now)))
    predicted = now_fit + change
    # standard error of a new prediction at x_next
    resid = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    s = sqrt(resid / (n - 2)) if n > 2 else 0.0
    se = s * sqrt(1 + 1 / n + (x_next - mx) ** 2 / sxx)
    return Forecast(now_c=round(now_fit, 2), predicted_c=round(predicted, 1),
                    per_min=round(slope, 3), margin_c=round(max(0.5, se), 1), points=n)
