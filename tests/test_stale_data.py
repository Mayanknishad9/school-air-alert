"""Old or missing inputs must never produce a forecast that looks current.
Run: python -m unittest discover tests   (the website check needs node)"""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import forecast_job as job  # noqa: E402

CFG = job.STATIONS["rk_puram"]
NOW = pd.Timestamp.now(tz="UTC").floor("h")
TODAY = pd.Timestamp.now(tz=job.IST).normalize().tz_localize(None)
HOURS = pd.date_range(NOW - pd.Timedelta(days=3), NOW + pd.Timedelta(days=3), freq="h")
NO_FIRES = pd.Series(0.0, index=pd.date_range(TODAY - pd.Timedelta(days=8), TODAY))


def pm(age_hours=0, value=80.0):
    t = pd.date_range(end=NOW - pd.Timedelta(hours=age_hours), periods=72, freq="h")
    return pd.DataFrame({"time": t, "pm25": value})


def weather(*_):
    return pd.DataFrame({"time": HOURS, **{v: 10.0 for v in job.WEATHER_VARS}})


def cams(*_):
    return pd.DataFrame({"time": HOURS, "cams_pm25": 70.0})


def forecast(readings, wx=weather, cm=cams, fires=NO_FIRES):
    day = TODAY - pd.Timedelta(days=1)

    class Clock(job.datetime):   # job's "today" = yesterday, so tests pass at any hour
        @classmethod
        def now(cls, tz=None):
            return job.datetime(day.year, day.month, day.day, 18, tzinfo=tz)
    with mock.patch.object(job, "pm25_recent", lambda *_: readings), \
         mock.patch.object(job, "weather_forecast", wx), \
         mock.patch.object(job, "cams_forecast", cm), \
         mock.patch.object(job, "BACKUPS", {}), mock.patch.object(job, "datetime", Clock):
        return job.forecast_station("rk_puram", CFG, fires)


class JobTest(unittest.TestCase):
    def test_fresh_inputs_give_forecast(self):
        self.assertEqual(forecast(pm())["status"], "ok")

    def test_old_readings_give_none(self):
        self.assertEqual(forecast(pm(age_hours=10))["status"], "no_live_data")

    def test_recent_glitches_do_not_count_as_fresh(self):
        readings = pd.concat([pm(age_hours=10), pm().tail(3).assign(pm25=-999.0)])
        self.assertEqual(forecast(readings)["status"], "no_live_data")

    def test_missing_weather_or_cams_gives_none(self):
        def no_wind(*_):
            return weather().assign(wind_speed_10m=float("nan"))

        def no_cams(*_):
            return cams().assign(cams_pm25=float("nan"))

        self.assertEqual(forecast(pm(), wx=no_wind)["status"], "no_forecast_inputs")
        self.assertEqual(forecast(pm(), cm=no_cams)["status"], "no_forecast_inputs")

    def test_missing_fire_data_is_said_not_zero(self):
        f = forecast(pm(), fires=None)
        self.assertIsNone(f["fires_last_3_days"])
        self.assertIn("fire data was unavailable", job.message(f))

    def test_firms_error_text_is_not_zero_fires(self):
        with mock.patch.dict(os.environ, {"FIRMS_MAP_KEY": "test"}), \
             mock.patch.object(job, "_get", lambda *_, **__: mock.Mock(text="Invalid MAP_KEY.")):
            self.assertIsNone(job.fires_recent())


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebsiteTest(unittest.TestCase):
    def test_old_forecast_is_not_current(self):
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        fn = re.search(r"function isCurrent\(.*?\n}", html, re.S).group(0)
        # 12:30 UTC = 6 PM IST on 10 Jan; 08:30 UTC = 2 PM IST on 11 Jan
        js = fn + """
          const at = (d, t) => isCurrent(d, new Date(t));
          console.log(JSON.stringify([
            at("2026-01-11", "2026-01-10T12:30:00Z"), at("2026-01-10", "2026-01-10T12:30:00Z"),
            at("2026-01-11", "2026-01-11T08:29:00Z"), at("2026-01-11", "2026-01-11T08:30:00Z"),
            at("2026-01-04", "2026-01-10T12:30:00Z"), at(undefined, "2026-01-10T12:30:00Z")]))"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "[true,false,true,false,false,false]")


if __name__ == "__main__":
    unittest.main()
