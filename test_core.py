# Checks of the rules in minimed_core.py. Runs on a PC and on the device:
#   python3 test_core.py
#   mpremote run test_core.py      (with minimed_core.py in /flash/apps)
import json
import sys
sys.path.append("/flash/apps")
import minimed_core as core

NOW = core.to_epoch(2026, 12, 30, 13, 30)        # utc; local is one hour later


def case(sg=120, upload=NOW - 60, stamp="2026-12-30T14:29:00", **kw):
   d = {"lastSG": {"sg": sg, "sensorState": "NO_ERROR_MESSAGE", "timestamp": stamp},
        "lastConduitUpdateServerDateTime": upload*1000 + 752, "lastSGTrend": "UP",
        "clientTimeZoneName": "Central European Standard Time",
        "conduitInRange": True, "conduitMedicalDeviceInRange": True, "conduitSensorInRange": True,
        "therapyAlgorithmState": {"autoModeShieldState": "AUTO_BASAL"},
        "timeInRange": 91, "aboveHyperLimit": 6, "belowHypoLimit": 3, "averageSG": 117,
        "systemStatusMessage": "NO_ERROR_MESSAGE", "pumpBannerState": []}
   d.update(kw)
   return d


def alarm(fault="84", at="2026-12-30T14:25:00", **kw):
   a = {"faultId": fault, "GUID": "g" + at, "dateTime": at, "type": "ALARM"}
   a.update(kw)
   return a


class Fixed(core.Model):
   t = NOW
   def now(self):
      return self.t


def model(doc=None, m=None, trend=None):
   m = m or Fixed(1)
   def http_get(path):
      if path == core.API_DATA:
         return (0, b"", {}) if doc is None else (200, json.dumps(doc), {})
      if path == core.API_TREND12H and trend:
         return 200, json.dumps(trend), {}
      if path == "":
         return 200, "Valid token required", {}
      return 404, b"", {}
   m.poll(http_get)
   return m


def eq(got, want):
   if got != want:
      raise AssertionError("got %r, want %r" % (got, want))


def test_time():
   eq(core.to_epoch(1970, 1, 1), 0)
   eq(core.to_epoch(2024, 2, 29, 12), 1709208000)
   eq(core.parse_http_date("Wed, 30 Dec 2026 13:30:00 GMT"), NOW)
   eq(core.parse_http_date(None), 0)
   eq(core.parse_stamp("2026-12-30T14:30:00.000-00:00"), NOW + 3600)
   eq(core.parse_stamp("nonsense"), 0)
   eq(core.age_text(65*60), "1 h 5 min")
   # to the second, on 32-bit floats too
   eq(core.parse(case())["lastUpdate"], NOW - 60)


def test_reading():
   m = model(case())
   eq(m.shown(), ("120", 120, True))
   eq((m.arrow(), m.age(), m.reading_label(), m.message()), ("UP", 60, "14:29", ("", None)))
   # 65 minutes and a day old used to read "5 min ago"
   m = model(case(upload=NOW - 65*60))
   eq((m.age(), m.message()[0]), (65*60, "No new reading for 1 h 5 min"))
   eq(model(case(upload=NOW - 86700)).age(), 86700)
   # summer time
   m = model(case(clientTimeZoneName="Central European Summer Time", stamp="2026-12-30T15:29:00"))
   eq((m.offset(), m.last_good_at), (7200, NOW - 60))


def test_off_scale():
   for state, text in (("SG_BELOW_40_MGDL", "<40"), ("SG_ABOVE_400_MGDL", ">400")):
      m = model(case(lastSG={"sg": 0, "sensorState": state, "timestamp": "2026-12-30T14:29:00"}))
      eq((m.shown()[0], m.shown()[2], m.arrow()), (text, True, None))


def test_gap():
   m = model(case(132))
   m.t = NOW + 10*60
   model(case(0, upload=m.t - 60), m)
   eq((m.shown(), m.arrow(), m.message()[0]), (("[132]", 132, False), None, ""))
   m.t = NOW + 25*60
   model(case(0, upload=m.t - 60), m)
   eq((m.shown()[0], m.reading_label(), m.message()[0]), ("---", "[132] 14:29", "No sensor data since 14:29"))
   model(case(0, upload=m.t - 60, pumpBannerState=[{"type": "DELIVERY_SUSPEND"}]), m)
   eq(m.message(), ("Pump suspended", "pump"))


def test_manual_mode():
   eq(model(case(therapyAlgorithmState={"autoModeShieldState": "FEATURE_OFF"})).arrow(), None)
   eq(model(case(lastSGTrend="NONE")).arrow(), "NONE")


def test_links():
   eq(model(None).message()[0], "No link to proxy")     # nothing to show yet
   m = model(case())
   model(None, m)
   model(None, m)
   eq(m.message()[0], "")
   model(None, m)
   eq((m.message()[0], m.shown()[0]), ("No link to proxy", "[120]"))
   m.rssi = -80
   eq(m.message()[0], "Weak WiFi")
   model(case(), m)
   eq(m.message()[0], "")
   model("", m)                        # the proxy holds nothing
   eq((m.message()[0], m.state), ("CareLink login needed", None))


def test_alarms():
   m = model(case(lastAlarm=alarm()))
   eq(m.message(), ("Pump Battery Removed. Replace Battery (14:25)", "alarm"))
   eq(m.alarm_sound(), (True, True))
   eq(m.alarm_sound(), None)
   m.t = NOW + 301
   eq(m.alarm_sound(), (True, False))  # repeats...
   m.silence()
   m.t = NOW + 700 - 100               # ... until a button press
   eq(m.alarm_sound(), None)
   m.t = NOW + 10*60                   # 15 minutes after the alarm
   eq(m.alarm(), None)
   # over 15 minutes old by the local clock, though not by a naive utc one
   eq(model(case(lastAlarm=alarm(at="2026-12-30T14:10:00"))).alarm(), None)
   # low and high go once the reading recovers
   eq(model(case(120, lastAlarm=alarm("802"))).alarm(), None)
   eq(model(case(61, lastAlarm=alarm("802"))).alarm() is None, False)
   eq(model(case(120, lastAlarm=alarm("816"))).alarm(), None)
   # cleared: on the first poll only
   m = model(case(lastAlarm=alarm(cleared=True)))
   eq(m.alarm() is None, False)
   eq(model(case(lastAlarm=alarm(cleared=True)), m).alarm(), None)
   eq(core.fault_text("999"), "Unknown error code 999")


def test_stats():
   m = model(case())
   model(case(timeInRange=0), m)       # does not add up: keep the last set
   eq(m.stats, [91, 6, 3, 117])


def test_trend():
   eq((core.trend_scale(0, 0), core.trend_scale(55, 310)), ((60, 200), (40, 320)))
   t = {"end": "2026-12-30T14:29:00", "step": 300, "sg": [100]*143 + [140]}
   m = model(case(0), trend=t)         # a reading no poll here saw
   eq((m.trend["long"], m.shown()[0]), (True, "[140]"))
   eq(core.parse_trend(json.dumps(dict(t, sg=[1]*36)), 36)["sg"][107:109], [0, 1])
   eq(core.parse_trend("nope", 36), None)


class NullCanvas:
   def __getattr__(self, name):
      return (lambda s: 8*len(s)) if name == "textWidth" else lambda *a: None


def test_screens():
   hist = [{"faultId": str(800 + i), "dateTime": "2026-12-30T01:37:23", "type": "ALERT"} for i in range(10)]
   fonts = {n: n for n in (12, 14, 16, 18, 24, 48)}
   for doc in (None, "", case(), case(0), case(alarmHistory=hist), case(sensorDurationHours=255)):
      ui = core.UI(model(doc), NullCanvas(), fonts, "", lambda: [], lambda: [])
      for i in range(core.SCREEN_COUNT):
         eq(ui.screen, i)
         for k in range(4):
            ui.draw()
            ui.button("B")
         ui.button("C")
      eq(ui.screen, core.SCREEN_HOME)
   # erasing takes a hold of B on the device screen, then C
   eq((ui.button("holdB"), ui.confirm), (None, False))
   ui.button("A")
   ui.button("holdB")
   ui.draw()
   eq((ui.button("A"), ui.confirm, ui.screen), (None, False, core.SCREEN_DEVICE))
   ui.button("holdB")
   eq(ui.button("C"), "reset")
   # the alarm pages cover every alarm once, then start over
   ui = core.UI(model(case(alarmHistory=hist)), NullCanvas(), fonts, "", lambda: [], lambda: [])
   ui.go(core.SCREEN_ALARMS)
   tops = []
   while ui.alarm_top not in tops:
      tops.append(ui.alarm_top)
      ui.draw()
      ui.button("B")
   eq((ui.alarm_top, len(tops) > 1), (0, True))


for name, f in sorted(list(globals().items())):
   if name.startswith("test_"):
      f()
      print("ok", name)
