###############################################################################
#
#  Minimed Monitor - shared core
#
#  Everything the two frontends have in common: the fault tables, the rules
#  for what is shown (reading age, alarms, messages) and every screen.
#    minimed-mon.py     M5Stack Fire (MicroPython / UIFlow2)
#    minimed-mon-pc.py  the same screens in a Tk window, for testing
#  A frontend only supplies the drawing target, HTTP, buttons and sound, so
#  a change made here is a change in both.
#
#  The rules are those of the Core Ink display and the desktop app in the
#  carelink-home-display project (docs/display-messages.md there); the logic
#  is ported from its desktop/minimed_desktop.py, GPL-3.0. Keep them in step.
#
#  This file must run unchanged on MicroPython and CPython:
#   * Times are whole seconds, never floats. The ESP32 has 32-bit floats,
#     which hold a present-day epoch only to about 2 minutes.
#   * "utc" times are Unix epochs. "local" times are the patient's wall clock
#     packed into the same kind of number; only to_local() converts.
#   * No str.zfill(), min(default=), datetime, strftime.
#
#  Copyright 2021-2025, Ondrej Wisniewski
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
###############################################################################

import json
import time

VERSION = "2.0"

# Fault ID mapping
faultIdMapping = {
   "002": "002",
   "003": "002",
   "004": "002",
   "013": "002",
   "014": "002",
   "015": "002",
   "016": "002",
   "017": "002",
   "018": "002",
   "019": "002",
   "020": "002",
   "022": "002",
   "023": "002",
   "026": "002",
   "027": "002",
   "028": "002",
   "030": "002",
   "031": "002",
   "033": "002",
   "034": "002",
   "044": "002",
   "045": "002",
   "046": "002",
   "049": "002",
   "053": "002",
   "054": "002",
   "060": "002",
   "063": "002",
   "064": "002",
   "065": "002",
   "067": "002",
   "068": "002",
   "074": "002",
   "075": "002",
   "076": "002",
   "079": "002",
   "080": "002",
   "081": "002",
   "082": "002",
   "117": "117",
   "817": "817",
   "805": "805",
   "819": "819",
   "820": "819",
   "012": "012",
   "807": "807",
   "808": "807",
   "814": "814",
   "103": "103",
   "829": "829",
   "830": "829",
   "831": "829",
   "100": "100",
   "051": "051",
   "775": "775",
   "776": "776",
   "869": "869",
   "832": "832",
   "812": "812",
   "777": "777",
   "778": "777",
   "789": "777",
   "833": "833",
   "024": "024",
   "035": "024",
   "040": "024",
   "047": "024",
   "048": "024",
   "050": "024",
   "055": "024",
   "131": "024",
   "052": "052",
   "007": "007",
   "008": "007",
   "140": "140",
   "801": "801",
   "816": "816",
   "823": "823",
   "824": "823",
   "058": "058",
   "069": "069",
   "780": "780",
   "781": "780",
   "795": "795",
   "815": "815",
   "802": "802",
   "803": "803",
   "822": "822",
   "821": "821",
   "107": "107",
   "066": "066",
   "796": "796",
   "057": "057",
   "006": "006",
   "084": "084",
   "061": "061",
   "037": "037",
   "038": "037",
   "039": "037",
   "041": "037",
   "042": "037",
   "043": "037",
   "025": "025",
   "029": "029",
   "077": "077",
   "779": "779",
   "870": "870",
   "011": "011",
   "073": "011",
   "104": "104",
   "113": "113",
   "105": "105",
   "106": "105",
   "130": "130",
   "797": "797",
   "798": "797",
   "794": "794",
   "109": "109",
   "784": "784",
   "110": "110",
   "810": "810",
   "811": "810",
   "809": "809",
   "062": "062",
   "070": "062",
   "071": "062",
   "072": "062",
   "108": "062",
   "114": "062",
   "786": "062",
   "787": "062",
   "788": "062",
   "799": "062",
   "806": "062",
   "825": "062",
   "828": "062",
   "827": "827",
}

# Fault ID table
faultIdTable = {
   "002": "Pump Error. Delivery Stopped",
   "006": "Pump Battery Out Limit",
   "007": "Delivery Stopped. Check BG",
   "011": "Replace Pump Battery Now",
   "012": "Auto Suspend Limit Reached. Delivery Stopped",
   "024": "Critical Pump Error. Stop Pump Use. Use Other Treatment",
   "025": "Pump Power Error. Record Settings",
   "029": "Pump Restarted. Delivery Stopped",
   "037": "Pump Motor Error. Delivery Stopped",
   "051": "Bolus Stopped",
   "052": "Delivery Limit Exceeded. Check BG",
   "057": "Pump Battery Not Compatible",
   "058": "Insert A New AA Battery",
   "061": "Pump Button Error. Delivery Stopped",
   "062": "New Notification Received From Pump",
   "066": "No Reservoir Detected During Infusion Set Change",
   "069": "Loading Incomplete During Infusion Set Change",
   "073": "Replace Pump Battery Now",
   "077": "Pump Settings Error. Delivery Stopped",
   "084": "Pump Battery Removed. Replace Battery",
   "100": "Bolus Entry Timed Out Before Delivery",
   "103": "BG Check Reminder",
   "104": "Replace Pump Battery Soon",
   "105": "Reservoir Low. Change Reservoir Soon",
   "107": "Missed Meal Bolus Reminder",
   "109": "Set Change Reminder",
   "110": "Silenced Sensor Alert. Check Alarm History",
   "113": "Reservoir Empty. Change Reservoir Now",
   "117": "Active Insulin Cleared",
   "130": "Rewind Required. Delivery Stopped",
   "140": "Delivery Suspended. Connect Infusion Set",
   "775": "Calibrate Now",
   "776": "Calibration Error",
   "777": "Change Sensor",
   "779": "Recharge Transmitter Now",
   "780": "Lost Sensor Signal",
   "784": "SG Rising Rapidly",
   "794": "Sensor Expired. Change Sensor",
   "795": "Lost Sensor Signal. Check Transmitter",
   "796": "No Sensor Signal",
   "797": "Sensor Connected",
   "801": "Do Not Calibrate. Wait Up To 3 Hours",
   "802": "Low Sensor Glucose",
   "803": "Low Sensor Glucose. Check BG",
   "805": "Alert Before Low. Check BG",
   "807": "Basal Delivery Resumed. Check BG",
   "809": "Suspend On Low. Delivery Stopped. Check BG",
   "810": "Suspend Before Low. Delivery Stopped. Check BG",
   "812": "Call Emergency Assistance",
   "814": "Basal Resumed. SG Still Under Low Limit. Check BG",
   "815": "Low Limit Changed. Basal Manually Resumed. Check BG",
   "816": "High Sensor Glucose",
   "817": "Alert Before High. Check BG",
   "819": "Auto Mode Exit. Basal Delivery Started. BG Required",
   "821": "Minimum Delivery Timeout. BG Required",
   "822": "Maximum Delivery Timeout. BG Required",
   "823": "High Sensor Glucose For Over 1 Hour",
   "827": "Urgent Low Sensor Glucose. Check BG",
   "829": "BG Required",
   "832": "Calibration Required",
   "833": "Correction Bolus Recommended",
   "869": "Calibration Reminder",
   "870": "Recharge Transmitter Soon",
}

# Glucose alarms that go stale once the reading recovers (canonical IDs)
LOW_GLUCOSE_IDS  = ("802", "803", "805", "809", "810", "814", "815", "827")
HIGH_GLUCOSE_IDS = ("816", "817", "823")

#################################################
#
# Constants
#
#################################################

HYPO_MGDL, HYPER_MGDL, TARGET_MGDL = 70, 180, 100
SG_FLOOR_MGDL, SG_CEIL_MGDL = 40, 400   # the sensor's scale: "<40", ">400"

FAIL_STREAK_SHOWN  = 3        # missed polls in a row before a link message
STALE_READING_S    = 20*60    # "No new reading for ..."
LAST_READING_BIG_S = 20*60    # the last reading stands in, in brackets
ALARM_RECENCY_S    = 15*60    # how long an alarm shows
ALARM_REPEAT_S     = 5*60     # and how often it sounds, until a button press
STATS_SUM_TOLERANCE = 2
RSSI_GOOD_DBM      = -67
TIME_VALID_EPOCH   = 1700000000

TREND_SLOTS     = 36          # /carelink/trend, 3 hours
TREND_SLOTS_12H = 144         # /carelink/trend12h; its last 36 are the 3 hours
TREND_STEP_S    = 300
POLL_HISTORY    = 8

API_DATA, API_TREND, API_TREND12H = "carelink/nohistory", "carelink/trend", "carelink/trend12h"
NEED_LOGIN_MARKER = "Valid token required"

LINK_OK, LINK_NO_SENSOR, LINK_PROXY_NO_DATA, LINK_PROXY_LOGIN, LINK_NO_PROXY, LINK_NO_WIFI = range(6)
LINK_TEXT = {
   LINK_NO_SENSOR:     "No sensor data",
   LINK_PROXY_NO_DATA: "Proxy has no data",
   LINK_PROXY_LOGIN:   "CareLink login needed",
   LINK_NO_PROXY:      "No link to proxy",
   LINK_NO_WIFI:       "No WiFi",
}
POLL_TEXT = {
   LINK_OK: "ok", LINK_NO_SENSOR: "ok, no reading", LINK_PROXY_NO_DATA: "proxy empty",
   LINK_PROXY_LOGIN: "login needed", LINK_NO_PROXY: "no proxy", LINK_NO_WIFI: "no WiFi",
}

# http_get() status when the device has no network at all
STATUS_NO_WIFI = -1


#################################################
#
# Time
#
#################################################

def to_epoch(y, mo, d, h=0, mi=0, s=0):
   # Days from civil date, integers only. Not time.mktime(): on a PC that
   # applies the computer's own time zone, on the Fire it does not.
   if mo <= 2:
      y -= 1
      mo += 12
   days = 365*y + y//4 - y//100 + y//400 + (153*(mo - 3) + 2)//5 + d - 719469
   return days*86400 + h*3600 + mi*60 + s


def parse_stamp(dt):
   """'yyyy-mm-ddThh:mm:ss...' -> local time; 0 on any failure. CareLink's
   digits are the pump's wall clock, whatever suffix follows them."""
   try:
      date, clock = dt.split("T")
      y, mo, d = [int(x) for x in date.split("-")]
      h, mi, s = [int(x) for x in clock[:8].split(":")]
      return to_epoch(y, mo, d, h, mi, s)
   except (AttributeError, ValueError, TypeError):
      return 0


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

def parse_http_date(v):
   """'Wed, 30 Dec 2026 13:29:17 GMT' -> utc, 0 on any failure."""
   try:
      p = v.split()
      h, mi, s = [int(x) for x in p[4].split(":")]
      return to_epoch(int(p[3]), MONTHS.index(p[2]) + 1, int(p[1]), h, mi, s)
   except (AttributeError, ValueError, IndexError):
      return 0


def hhmm(local):
   t = time.gmtime(local)
   return "%02d:%02d" % (t[3], t[4])


def ddmm_hhmm(local):
   t = time.gmtime(local)
   return "%02d/%02d %02d:%02d" % (t[2], t[1], t[3], t[4])


def age_text(age_s):
   m = age_s//60
   if m < 1:
      return "now"
   if m < 60:
      return "%d min" % m
   if m < 24*60:
      return "%d h %d min" % (m//60, m % 60)
   if m < 48*60:
      return "1 day"
   return "%d days" % (m//(24*60))


#################################################
#
# Parsing the proxy's answers
#
#################################################

def norm_fault_id(fault_id):
   # CareLink sends "84", the tables have "084"
   s = str(fault_id)
   return "%03d" % int(s) if s and s.isdigit() and len(s) < 3 else s


def fault_text(fault_id):
   fault_id = norm_fault_id(fault_id)
   return faultIdTable.get(faultIdMapping.get(fault_id, fault_id), "Unknown error code %s" % fault_id)


def get(d, *keys):
   for k in keys:
      if not isinstance(d, dict):
         return None
      d = d.get(k)
   return d


def num(v, default=None):
   return v if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def glucose_text(sg):
   if sg < SG_FLOOR_MGDL:
      return "<%d" % SG_FLOOR_MGDL
   if sg > SG_CEIL_MGDL:
      return ">%d" % SG_CEIL_MGDL
   return "%d" % sg


def stats_consistent(st):
   return min(st[:3]) >= 0 and abs(sum(st[:3]) - 100) <= STATS_SUM_TOLERANCE


def parse(doc):
   """The proxy's nohistory object -> the fields the screens show."""
   s = {}
   have = get(doc, "conduitInRange") is True and get(doc, "conduitMedicalDeviceInRange") is True
   s["haveData"] = have
   sg = int(num(get(doc, "lastSG", "sg"), 0))
   sg_state = get(doc, "lastSG", "sensorState")
   # Off the sensor's scale CareLink sends no number, only a state. Kept as
   # 39 or 401 so every rule sees a low or a high.
   if sg <= 0:
      sg = {"SG_BELOW_40_MGDL": SG_FLOOR_MGDL - 1,
            "SG_ABOVE_400_MGDL": SG_CEIL_MGDL + 1}.get(sg_state, 0)
   s["sg"] = sg
   s["warmUp"] = sg_state == "WARM_UP"

   ms = num(get(doc, "lastConduitUpdateServerDateTime"), 0)
   s["lastUpdate"] = int(ms)//1000 if ms > 0 else 0     # utc; never ms/1000
   tzname = get(doc, "clientTimeZoneName")
   s["dst"] = 1 if isinstance(tzname, str) and "summer" in tzname.lower() else 0
   s["readingStamp"] = parse_stamp(get(doc, "lastSG", "timestamp"))   # local

   s["autoMode"] = have and (get(doc, "therapyAlgorithmState", "autoModeShieldState") or "FEATURE_OFF") != "FEATURE_OFF"
   # The trend means something only with auto mode on; None = no arrow
   s["trend"] = (get(doc, "lastSGTrend") or "NONE") if s["autoMode"] else None
   def pump(*keys):
      return num(get(doc, *keys)) if have else None
   s["insulin"]       = pump("activeInsulin", "amount")
   s["battery"]       = pump("pumpBatteryLevelPercent")
   s["reservoir"]     = pump("reservoirRemainingUnits")
   s["reservoirPct"]  = pump("reservoirLevelPercent")
   s["reservoirSize"] = pump("reservoirAmount")
   s["sensorHours"]   = pump("sensorDurationHours")
   s["sensorMinutes"] = pump("sensorDurationMinutes")
   if s["sensorHours"] is None or not 0 <= s["sensorHours"] < 255:   # 255 = no sensor yet
      s["sensorHours"] = s["sensorMinutes"] = None
   s["sensorState"]   = get(doc, "sensorState") or ""
   s["sensorInRange"] = get(doc, "conduitSensorInRange") is True
   s["pumpInRange"]   = get(doc, "conduitMedicalDeviceInRange") is True
   s["calFree"]       = get(doc, "calFreeSensor") is True
   s["calHours"]      = num(get(doc, "timeToNextCalibHours"), 255)
   s["calStatus"]     = get(doc, "calibStatus")
   s["patient"]       = get(doc, "firstName") or ""

   # A pump banner (suspend, BG required) outranks the generic status line
   banner = get(doc, "systemStatusMessage")
   if not isinstance(banner, str) or banner == "NO_ERROR_MESSAGE":
      banner = ""
   s["bannerType"] = ""
   banners = get(doc, "pumpBannerState")
   if isinstance(banners, list) and banners and get(banners[0], "type"):
      banner = s["bannerType"] = str(banners[0]["type"])
   s["banner"] = "Pump suspended" if banner == "DELIVERY_SUSPEND" else banner.replace("_", " ")

   s["lastAlarm"] = get(doc, "lastAlarm")
   # None = a proxy too old to send it
   hist = get(doc, "alarmHistory")
   s["alarmHistory"] = [a for a in hist if isinstance(a, dict)] if isinstance(hist, list) else None

   # The three shares must add up to 100: with the phone offline CareLink
   # sends timeInRange 0 and leaves the others. Such a set is dropped.
   st = [num(get(doc, k), -1) for k in ("timeInRange", "aboveHyperLimit", "belowHypoLimit", "averageSG")]
   s["stats"] = st if stats_consistent(st) else None
   return s


def parse_trend(body, nslots):
   """-> {"end": local, "sg": [144 ints, oldest first, 0 = none], "long": bool} or None"""
   try:
      doc = json.loads(body)
   except ValueError:
      return None
   sgs, end = get(doc, "sg"), parse_stamp(get(doc, "end"))
   if get(doc, "step") != TREND_STEP_S or not isinstance(sgs, list) or len(sgs) != nslots or not end:
      return None
   return {"end": end, "long": nslots == TREND_SLOTS_12H,
           "sg": [0]*(TREND_SLOTS_12H - nslots) + [int(v) if num(v, 0) > 0 else 0 for v in sgs]}


def alarm_key(a):
   if not isinstance(a, dict):
      return None
   return a.get("GUID") or "%s@%s" % (norm_fault_id(a.get("faultId") or ""), a.get("dateTime"))


#################################################
#
# Model: what is known, and what should be shown
#
#################################################

class Model:

   def __init__(self, timezone):
      self.timezone = int(timezone)   # hours from UTC, standard time
      self.dst = 0
      self.skew = 0            # proxy clock minus ours
      self.state = None        # last parsed answer; None = none, or withdrawn
      self.link = LINK_OK      # the link state shown (after smoothing)
      self.fail_streak = 0
      self.last_good_sg = 0
      self.last_good_at = 0    # utc
      self.trend = None
      self.trend_for = None    # lastUpdate the trend was fetched at
      self.stats = None        # last set that added up
      self.gateway = None      # X-Gateway-Version; "" = before 1.1
      self.rssi = 0
      # Alarms
      self.alarm_seen = None         # key of the previous poll's lastAlarm
      self.alarm_seen_before = False
      self.sounded_key = None
      self.sounded_at = 0
      self.silenced = False
      # Debug counters, since start
      self.polls = self.polls_ok = 0
      self.poll_ms_sum = self.poll_ms_max = 0
      self.history = []        # (utc, LINK_*), newest first

   # ---- clock

   def now(self):
      return int(time.time()) + self.skew

   def clock_ok(self):
      return self.now() > TIME_VALID_EPOCH

   def offset(self):
      return (self.timezone + self.dst)*3600

   def to_local(self, utc):
      return utc + self.offset()

   def local_now(self):
      return self.to_local(self.now())

   # ---- polling

   def poll(self, http_get):
      """One update. http_get(path) -> (status, body, headers); status 0 =
      no answer, STATUS_NO_WIFI = not on any network."""
      status, body, headers = http_get(API_DATA)
      self.polls += 1
      if status != 200:
         self._note(LINK_NO_WIFI if status == STATUS_NO_WIFI else LINK_NO_PROXY)
         return
      self.gateway = headers.get("X-Gateway-Version", "")
      server = parse_http_date(headers.get("Date"))
      if server and abs(server - self.now()) >= 2:
         self.skew = server - int(time.time())
      try:
         doc = json.loads(body)
      except ValueError:
         doc = None
      # A proxy holding nothing answers with the JSON string "". It must
      # replace the old reading: the proxy no longer stands behind that.
      if not isinstance(doc, dict):
         status, body, headers = http_get("")
         if status == 200 and not isinstance(body, str):
            body = body.decode()
         login = status == 200 and NEED_LOGIN_MARKER in body
         self.state = None
         self._note(LINK_PROXY_LOGIN if login else LINK_PROXY_NO_DATA)
         return
      self.apply(parse(doc))
      # The trend moves only when the phone has uploaded something new
      if self.trend is None or self.trend_for != self.state["lastUpdate"]:
         self._fetch_trend(http_get)
      self._note(LINK_OK if self.state["sg"] else LINK_NO_SENSOR)

   def _fetch_trend(self, http_get):
      status, body, headers = http_get(API_TREND12H)
      n = TREND_SLOTS_12H
      if status == 404:        # a proxy without the 12-hour URL
         status, body, headers = http_get(API_TREND)
         n = TREND_SLOTS
      t = parse_trend(body, n) if status == 200 else None
      if t:                    # a failed fetch keeps the previous trend
         self.set_trend(t)

   def set_trend(self, t):
      self.trend = t
      self.trend_for = self.state["lastUpdate"] if self.state else None
      # No reading now: the trend's newest may be one no poll here ever saw
      if self.state and not self.state["sg"] and t["sg"][-1]:
         at = self._reading_utc(t["end"])
         if at > self.last_good_at:
            self.last_good_sg, self.last_good_at = t["sg"][-1], at

   def _reading_utc(self, stamp):
      # A reading's own time, never later than the upload that carried it
      up = self.state["lastUpdate"]
      if not stamp:
         return up
      utc = stamp - self.offset()
      return min(utc, up) if up else utc

   def apply(self, s):
      self.state = s
      self.dst = s["dst"]
      key = alarm_key(s["lastAlarm"])
      self.alarm_seen_before = key is not None and key == self.alarm_seen
      if key is not None:
         self.alarm_seen = key
      if s["sg"]:
         self.last_good_sg = s["sg"]
         self.last_good_at = self._reading_utc(s["readingStamp"])
      if s["stats"]:
         self.stats = s["stats"]

   def _note(self, link):
      self.history.insert(0, (self.now(), link))
      del self.history[POLL_HISTORY:]
      if link in (LINK_NO_PROXY, LINK_NO_WIFI):
         # One missed poll is a hiccup: keep the last reading, whose age
         # keeps counting on screen. With nothing on screen yet, say so now.
         self.fail_streak += 1
         if self.fail_streak >= FAIL_STREAK_SHOWN or not self.polls_ok:
            self.link = link
         return
      self.fail_streak = 0
      self.polls_ok += 1
      self.link = link

   def note_duration(self, ms):
      self.poll_ms_sum += ms
      self.poll_ms_max = max(self.poll_ms_max, ms)

   # ---- what to show

   def unreachable(self):
      return self.link in (LINK_NO_PROXY, LINK_NO_WIFI)

   def age(self):
      if not self.state or not self.state["lastUpdate"] or not self.clock_ok():
         return None
      return max(0, self.now() - self.state["lastUpdate"])

   def shown(self):
      """(text, value, current) of the big figure."""
      s = self.state
      if s and s["sg"] and not self.unreachable():
         return glucose_text(s["sg"]), s["sg"], True
      if (self.last_good_sg and self.last_good_at and self.clock_ok() and not (s and s["warmUp"])
          and -300 < self.now() - self.last_good_at < LAST_READING_BIG_S):
         return "[%s]" % glucose_text(self.last_good_sg), self.last_good_sg, False
      return "---", 0, False

   def arrow(self):
      """The trend to draw, or None: only with a current reading on the scale."""
      text, sg, current = self.shown()
      if not current or not SG_FLOOR_MGDL <= sg <= SG_CEIL_MGDL:
         return None
      return self.state["trend"]

   def reading_label(self):
      if not self.last_good_sg:
         return ""
      parts = [] if self.shown()[1] else ["[%s]" % glucose_text(self.last_good_sg)]
      if self.last_good_at and self.now() - self.last_good_at < 24*3600:
         parts.append(hhmm(self.to_local(self.last_good_at)))
      return " ".join(parts)

   def alarm(self):
      """(text, local, is_alarm, key) of a recent and still-current alarm, or None."""
      s = self.state
      a = s["lastAlarm"] if s else None
      if not isinstance(a, dict) or self.unreachable():
         return None
      # One the pump has cleared shows on the first poll that carries it only
      if a.get("cleared") is True and self.alarm_seen_before:
         return None
      at = parse_stamp(a.get("dateTime"))      # local, so compare with local
      if not at or at <= self.local_now() - ALARM_RECENCY_S:
         return None
      fault_id = norm_fault_id(a.get("faultId") or "")
      if not fault_id:
         return None
      canon = faultIdMapping.get(fault_id, fault_id)
      if s["sg"]:
         if canon in LOW_GLUCOSE_IDS and s["sg"] > HYPO_MGDL:
            return None
         if canon in HIGH_GLUCOSE_IDS and s["sg"] < HYPER_MGDL:
            return None
      return fault_text(fault_id), at, a.get("type") == "ALARM", alarm_key(a)

   def alarm_sound(self):
      """(is_alarm, is_new) when a sound is due now, else None. Repeats
      every ALARM_REPEAT_S while the alarm shows, until silence()."""
      a = self.alarm()
      if not a:
         return None
      new = a[3] != self.sounded_key
      if not new and (self.silenced or self.now() - self.sounded_at < ALARM_REPEAT_S):
         return None
      self.sounded_key, self.sounded_at = a[3], self.now()
      if new:
         self.silenced = False
      return a[2], new

   def silence(self):
      self.silenced = True

   def message(self):
      """(text, kind) for the strip; kind alarm/link/stale/pump, or ("", None).
      The order is that of docs/display-messages.md in carelink-home-display."""
      a = self.alarm()
      if a:
         return "%s (%s)" % (a[0], hhmm(a[1])), "alarm"
      s = self.state
      if self.link == LINK_NO_SENSOR:
         if s["banner"] and s["pumpInRange"]:
            return s["banner"], "pump"
         if self.shown()[1]:
            return "", None       # the bracketed figure and its time say it
         if self.last_good_at:
            gap = max(0, self.now() - self.last_good_at)
            if gap < 24*3600:
               return "No sensor data since %s" % hhmm(self.to_local(self.last_good_at)), "link"
            return "No sensor data for %s" % age_text(gap), "link"
      if self.link == LINK_NO_PROXY and self.rssi and self.rssi < RSSI_GOOD_DBM:
         return "Weak WiFi", "link"
      if self.link != LINK_OK:
         return LINK_TEXT[self.link], "link"
      age = self.age()
      if age is not None and age >= STALE_READING_S:
         return "No new reading for %s" % age_text(age), "stale"
      if s and s["banner"]:
         return s["banner"], "pump"
      return "", None


#################################################
#
# Drawing
#
# g is an M5 canvas on the Fire and a stand-in with the same methods on the
# PC (TkCanvas in minimed-mon-pc.py): fillScreen, fillRect, drawLine,
# drawPixel, fillTriangle, fillCircle, fillArc, drawImage, setFont,
# setTextColor, textWidth, fontHeight, drawString, push. A method used here
# for the first time must be added there too.
#
#################################################

W, H = 320, 240

BLACK, WHITE, GREY, DARK = 0x000000, 0xffffff, 0xa0a0a0, 0x404040
RED, GREEN, YELLOW, BLUE = 0xff4040, 0x45db49, 0xffc418, 0x89abeb
BAND     = 0x0c2c14       # the target range behind the trend
MSG_BG   = {"alarm": 0xc00000, "link": 0x9a5b00, "stale": 0x9a5b00, "pump": 0x2060a0}

BANNER_ICONS = ("BG_REQUIRED", "DELIVERY_SUSPEND", "SUSPENDED_ON_LOW", "TEMP_TARGET")
ARROWS = {"UP": (-1, 1), "UP_DOUBLE": (-1, 2), "UP_TRIPLE": (-1, 3), "NONE": (0, 1),
          "DOWN": (1, 1), "DOWN_DOUBLE": (1, 2), "DOWN_TRIPLE": (1, 3)}

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def trend_scale(lo, hi):
   """(ymin, ymax) for readings lo..hi (0 = none): always holds 70 and 180,
   widened by 10, rounded out to 20, within 40-400."""
   a = min(HYPO_MGDL, lo) if lo > 0 else HYPO_MGDL
   b = max(HYPER_MGDL, hi)
   return max((a - 10)//20*20, SG_FLOOR_MGDL), min(-(-(b + 10)//20)*20, SG_CEIL_MGDL)


def glucose_color(sg):
   if not sg:
      return WHITE
   return RED if sg < HYPO_MGDL else YELLOW if sg > HYPER_MGDL else WHITE


def reservoir_level(lvl):
   # The image to show: green, yellow, red, empty
   return 200 if lvl > 150 else 150 if lvl > 80 else 50 if lvl > 1 else 0


def battery_level(pct):
   return min(100, max(0, int(pct + 12)//25*25))


SCREEN_HOME, SCREEN_TREND, SCREEN_ALARMS, SCREEN_STATS, SCREEN_PUMP, SCREEN_DEVICE = range(6)
SCREEN_COUNT = 6
DEVICE_PAGES = 3              # device & network, debug counters, last polls


class UI:
   """The screens and the way through them.

   fonts: {12, 14, 16, 18, 24, 48: font for g.setFont()}
   info:  function -> [(label, value)] of the device, for the device screen
   debug: the same for the debug page"""

   def __init__(self, model, g, fonts, res_dir, info, debug):
      self.m, self.g, self.fonts, self.res = model, g, fonts, res_dir
      self.info, self.debug = info, debug
      self.screen = SCREEN_HOME
      self.trend_hours = 3
      self.alarm_top = self.alarm_next = 0
      self.device_page = 0
      self.confirm = False     # the "erase settings?" question is up

   # ---- buttons

   def button(self, name):
      """'A', 'B', 'C', 'holdA' or 'holdB'. Returns 'reset' when the user
      confirmed erasing the configuration."""
      self.m.silence()
      if self.confirm:
         if name in ("A", "C"):
            self.confirm = False
         return "reset" if name == "C" else None
      if name == "holdA":
         self.go(SCREEN_HOME)
      elif name == "holdB":
         self.confirm = self.screen == SCREEN_DEVICE
      elif name == "A":
         self.go((self.screen - 1) % SCREEN_COUNT)
      elif name == "C":
         self.go((self.screen + 1) % SCREEN_COUNT)
      elif self.screen == SCREEN_TREND:
         self.trend_hours = 12 if self.trend_hours == 3 else 3
      elif self.screen == SCREEN_ALARMS:
         self.alarm_top = self.alarm_next     # 0 after the last page
      elif self.screen == SCREEN_DEVICE:
         self.device_page = (self.device_page + 1) % DEVICE_PAGES
      return None

   def go(self, screen):
      self.screen = screen
      self.alarm_top = self.device_page = 0
      self.confirm = False

   # ---- helpers

   def text(self, s, x, y, size, color=WHITE, align="left"):
      g = self.g
      g.setFont(self.fonts[size])
      g.setTextColor(color, color)     # the same twice: no background box
      if align != "left":
         w = g.textWidth(s)
         x -= w if align == "right" else w//2
      g.drawString(s, x, y)

   def width(self, s, size):
      self.g.setFont(self.fonts[size])
      return self.g.textWidth(s)

   def fit(self, s, size, max_w):
      if self.width(s, size) <= max_w:
         return s
      while s and self.width(s + "...", size) > max_w:
         s = s[:-1]
      return s + "..."

   def wrap(self, s, size, max_w, max_lines):
      """Whole words over at most max_lines; the last one is cut to fit."""
      lines, line = [], ""
      words = s.split()
      for i, word in enumerate(words):
         new = line + " " + word if line else word
         if line and self.width(new, size) > max_w:
            if len(lines) == max_lines - 1:
               line = " ".join([line] + words[i:])
               break
            lines.append(line)
            line = word
         else:
            line = new
      lines.append(self.fit(line, size, max_w))
      return lines

   def image(self, name, x, y):
      self.g.drawImage(self.res + "/" + name + ".png", x, y)

   def header(self, title):
      self.g.fillScreen(BLACK)
      self.text(title, 8, 3, 18, GREEN)
      self.text(hhmm(self.m.local_now()) if self.m.clock_ok() else "--:--", 312, 3, 18, WHITE, "right")
      self.g.drawLine(8, 26, 311, 26, DARK)

   def footer(self, action=""):
      # Over the three buttons: previous, this screen's own action, next
      g, y = self.g, 231
      g.fillTriangle(60, y, 69, y - 6, 69, y + 6, GREY)
      g.fillTriangle(260, y, 251, y - 6, 251, y + 6, GREY)
      if action:
         self.text(action, 160, 223, 14, GREY, "center")

   def row(self, y, label, value, size=14, sub=""):
      self.text(label, 12, y, size, GREY)
      self.text(self.fit(value, size, 290 - self.width(label, size)), 308, y, size, WHITE, "right")
      if sub:
         self.text(sub, 308, y + size + 5, 14, BLUE, "right")

   # ---- screens

   def draw(self):
      if self.confirm:
         self.draw_confirm()
      else:
         (self.draw_home, self.draw_trend, self.draw_alarms, self.draw_stats,
          self.draw_pump, self.draw_device)[self.screen]()
      self.g.push(0, 0)

   def draw_home(self):
      m, g, s = self.m, self.g, self.m.state
      g.fillScreen(BLACK)
      have = s is not None and s["haveData"] and not m.unreachable()

      if have and s["autoMode"]:
         self.image("mm_shield_none", 65, 33)
      bat, res = (s["battery"], s["reservoir"]) if have else (None, None)
      self.image("mm_batt_unk" if bat is None else "mm_batt%d" % battery_level(bat), 6, 0)
      self.image("mm_tank_unk" if res is None else "mm_tank%d" % reservoir_level(res), 40, 0)
      ok = have and s["sensorInRange"]
      self.image("mm_sensor_connection_ok" if ok else "mm_sensor_connection_nok", 68, 0)
      self.draw_calibration(s if have else None)
      self.draw_sensor_age(s if have else None)

      if m.clock_ok():
         self.text(hhmm(m.local_now()), 316, 0, 24, WHITE, "right")

      text, sg, current = m.shown()
      self.text(text, 160, 90, 48, glucose_color(sg), "center")
      trend = m.arrow()
      if trend in ARROWS:
         self.draw_arrows(160, 80, *ARROWS[trend])
      label = m.reading_label()
      self.text("mg/dL" + ("  " + label if label else ""), 160, 145, 16, BLUE, "center")

      if have and s["bannerType"] in BANNER_ICONS:
         self.image("mm_banner_" + s["bannerType"].lower(), 40, 145)

      iob = s["insulin"] if have else None
      self.text("-- U" if iob is None else "%.1f U" % iob, 316, 173, 24, WHITE, "right")
      self.text("Act Insulin", 316, 202, 16, WHITE, "right")
      age = m.age()
      self.text("---" if age is None else "now" if age < 60 else age_text(age) + " ago", 160, 219, 18, WHITE, "center")
      g.fillTriangle(60, 231, 69, 225, 69, 237, DARK)
      g.fillTriangle(260, 231, 251, 225, 251, 237, DARK)

      msg, kind = m.message()
      if msg:
         size, lines = 18, [msg]
         if self.width(msg, 18) > 304:
            size, lines = 14, self.wrap(msg, 14, 304, 2)
         g.fillRect(0, 34, W, 36, MSG_BG[kind])
         y = 52 - len(lines)*(size + 2)//2
         for line in lines:
            self.text(line, 160, y, size, WHITE, "center")
            y += 17

   def draw_arrows(self, cx, cy, direction, count):
      """count arrows side by side, centred: -1 up, 0 steady, 1 down."""
      g = self.g
      if direction == 0:
         g.fillRect(cx - 14, cy - 2, 18, 5, WHITE)
         g.fillTriangle(cx + 14, cy, cx + 3, cy - 9, cx + 3, cy + 9, WHITE)
         return
      x = cx - (count - 1)*13
      for i in range(count):
         tip, tail = cy + 11*direction, cy - 11*direction
         neck = cy + direction
         g.fillTriangle(x, tip, x - 9, neck, x + 9, neck, WHITE)
         g.fillRect(x - 2, min(neck, tail), 5, 13, WHITE)
         x += 26

   def draw_calibration(self, s):
      """The drop with the time to the next calibration as a ring around it."""
      g, cx, cy, r0, r1 = self.g, 112, 17, 12, 16
      hours = s["calHours"] if s else 255
      if not s or ((hours == 255 or s["calStatus"] == "UNKNOWN") and not s["calFree"]):
         self.image("mm_drop_unk", 106, 8)
         g.fillArc(cx, cy, r0, r1, 0, 359, 0x00cccc)
         return
      if hours <= 0:
         if s["sensorState"] == "CALIBRATION_REQUIRED":
            self.image("mm_drop_red", 100, 0)
         else:
            self.image("mm_drop_white", 105, 8)
         return
      self.image("mm_drop_white", 105, 8)
      g.fillArc(cx, cy, r0, r1, 0, 359, 0x33cc00 if hours > 3 else 0xff0000)
      if hours < 12:
         g.fillArc(cx, cy, r0, r1, 0, int(30*(12 - hours)), BLACK)

   def draw_sensor_age(self, s):
      hours = s["sensorHours"] if s else None
      if s and s["sensorState"] == "CHANGE_SENSOR":
         self.image("mm_sage_expired", 135, 0)
      elif hours is None:
         self.image("mm_sage_unk", 135, 0)
      else:
         self.image("mm_sage_green" if hours > 9 else "mm_sage_red", 135, 0)
         self.text(str((hours + 12)//24 if hours > 9 else hours), 149, 8, 14, WHITE, "center")

   def draw_trend(self):
      m, g = self.m, self.g
      hours = self.trend_hours
      self.header("Last %d hours" % hours)
      text, sg, current = m.shown()
      self.text(text, 215, 3, 18, glucose_color(sg), "center")
      x0, x1, y0, y1 = 8, 278, 34, 200

      # The window ends NOW, so a line that stops short means no readings since
      t = m.trend
      wend = m.local_now() if m.clock_ok() else t["end"] if t else 0
      span = hours*3600
      wstart = wend - span
      have = t is not None and (t["long"] or hours == 3)
      points = []           # (local, value) of every slot in the window, 0 = none
      if have:
         for i, v in enumerate(t["sg"]):
            at = t["end"] - (TREND_SLOTS_12H - 1 - i)*TREND_STEP_S
            if wstart <= at <= wend:
               points.append((at, v))
      vals = [v for at, v in points if v]
      ymin, ymax = trend_scale(min(vals), max(vals)) if vals else trend_scale(0, 0)

      def ym(v):
         return y1 - (min(max(v, ymin), ymax) - ymin)*(y1 - y0)//(ymax - ymin)
      def xm(at):
         return x0 + (at - wstart)*(x1 - x0)//span

      g.fillRect(x0, ym(HYPER_MGDL), x1 - x0 + 1, ym(HYPO_MGDL) - ym(HYPER_MGDL), BAND)
      for v, dash, color in ((HYPO_MGDL, 4, RED), (HYPER_MGDL, 4, YELLOW), (TARGET_MGDL, 1, GREY)):
         y = ym(v)
         for x in range(x0, x1, dash + 4):
            g.drawLine(x, y, x + dash - 1, y, color)
         # the target's label gives way when it would run into the 70's
         if v != TARGET_MGDL or ym(HYPO_MGDL) - y >= 15:
            self.text(str(v), x1 + 6, y - 8, 14, color)
      if ymax > 200 and ym(HYPER_MGDL) - y0 >= 17:
         self.text(str(ymax), x1 + 6, y0 - 8, 14, GREY)
      g.drawLine(x0, y1, x1, y1, GREY)

      if wend:
         h = (wstart//3600 + 1)*3600
         while h <= wend:
            x = xm(h)
            g.drawLine(x, y1, x, y1 + 4, GREY)
            hour = h//3600 % 24
            if hours == 3 or hour % 3 == 0:
               self.text("%02d" % hour, min(max(x, 14), x1 - 6), y1 + 5, 14, GREY, "center")
            h += 3600

      # Broken wherever a slot has no reading; a lone reading is a dot
      last = None
      for at, v in points:
         if not v:
            last = None
            continue
         x, y, color = xm(at), ym(v), glucose_color(v)
         if last:
            for d in (-1, 0, 1):
               g.drawLine(last[0], last[1] + d, x, y + d, color)
         else:
            g.fillRect(x - 1, y - 1, 3, 3, color)
         last = (x, y, color)
      if last:
         g.fillCircle(last[0], last[1], 6, BLACK)
         g.fillCircle(last[0], last[1], 4, last[2])
      if not vals:
         self.text("No trend from proxy" if not t else "Proxy sends 3 h only" if not have
                   else "No readings in %d h" % hours, (x0 + x1)//2, 95, 18, WHITE, "center")
      self.footer("12 h" if hours == 3 else "3 h")

   def draw_alarms(self):
      self.header("Last alarms")
      hist = self.m.state["alarmHistory"] if self.m.state else []
      self.alarm_next = 0
      if not hist:
         msg = ("The proxy sends no alarm history. Update the proxy." if hist is None
                else "No alarms" if self.m.state else "No data")
         for i, line in enumerate(self.wrap(msg, 16, 300, 3)):
            self.text(line, 160, 90 + 20*i, 16, GREY, "center")
         self.footer()
         return
      n = len(hist)
      top = i = self.alarm_top if self.alarm_top < n else 0
      y = 31
      while i < n:
         a = hist[i]
         lines = self.wrap(fault_text(a.get("faultId") or ""), 16, 296, 2)
         need = 17 + 19*len(lines)
         if i > top and y + need > 220:
            break
         is_alarm = a.get("type") == "ALARM"
         at = parse_stamp(a.get("dateTime"))
         self.g.fillRect(4, y + 2, 4, need - 4, RED if is_alarm else YELLOW)
         self.text(ddmm_hhmm(at) if at else "--", 14, y, 14, GREY)
         self.text("alarm" if is_alarm else "alert", 312, y, 14, RED if is_alarm else YELLOW, "right")
         for k, line in enumerate(lines):
            self.text(line, 14, y + 16 + 19*k, 16)
         y += need + 5
         i += 1
      self.alarm_top = top
      self.alarm_next = i if i < n else 0
      paged = top > 0 or i < n
      self.footer("%d-%d of %d" % (top + 1, i, n) + ("  more" if i < n else "  top") if paged else "")

   def draw_stats(self):
      self.header("Last 24 hours")
      g, st = self.g, self.m.stats
      x, y, w, h = 12, 40, 296, 26
      if st:
         inr, above, below = st[0], st[1], st[2]
         total = inr + above + below
         wb, wi = int(w*below)//total, int(w*inr)//total
         g.fillRect(x, y, wb, h, RED)
         g.fillRect(x + wb, y, wi, h, GREEN)
         g.fillRect(x + wb + wi, y, w - wb - wi, h, YELLOW)
      else:
         inr = above = below = None
         g.fillRect(x, y, w, h, DARK)
      y = 80
      for label, v, color in (("Above %d" % HYPER_MGDL, above, YELLOW), ("In target", inr, GREEN),
                              ("Below %d" % HYPO_MGDL, below, RED)):
         self.text(label, 12, y + 4, 18, color)
         self.text("--" if v is None else "%d %%" % v, 308, y, 24, WHITE, "right")
         y += 34
      avg = st[3] if st and st[3] > 0 else None
      self.text("Average", 12, y + 4, 18, GREY)
      self.text("--" if avg is None else "%d mg/dL" % avg, 308, y, 24, WHITE, "right")
      self.footer()

   def draw_pump(self):
      m, s = self.m, self.m.state
      self.header("Pump & sensor")
      def f(key):
         return s[key] if s else None
      units, pct, size = f("reservoir"), f("reservoirPct"), f("reservoirSize")
      sub = ""
      if units is not None and pct is not None:
         sub = "%d%% of %d U" % (pct, size) if size else "%d%% full" % pct
      hours, sensor, sensor_sub = f("sensorHours"), "--", ""
      if s and s["haveData"] and s["sensorState"] == "CHANGE_SENSOR":
         sensor = "change now"
      elif hours is not None:
         sensor = "%dd %dh" % (hours//24, hours % 24) if hours >= 48 else "%d h" % hours
         if s["lastUpdate"]:
            mins = s["sensorMinutes"] if s["sensorMinutes"] is not None else hours*60
            t = time.gmtime(m.to_local(s["lastUpdate"] + int(mins)*60))
            sensor_sub = "change %s %02d:%02d" % (WEEKDAYS[t[6]], t[3], t[4])
      bat = f("battery")
      rows = (("Patient", (s["patient"] if s else "") or "--", ""),
              ("Insulin left", "--" if units is None else "%d U" % int(units + 0.5), sub),
              ("Sensor left", sensor, sensor_sub),
              ("Pump battery", "--" if bat is None else "%d %%" % bat, ""))
      y = 36
      for label, value, sub in rows:
         self.text(label, 12, y + 4, 18, GREY)
         self.text(self.fit(value, 24, 180), 308, y, 24, WHITE, "right")
         if sub:
            self.text(sub, 308, y + 27, 16, BLUE, "right")
         y += 56 if sub else 38
      self.footer()

   def draw_device(self):
      m = self.m
      if self.device_page == 0:
         self.header("Device & network")
         last = "--"
         if m.history:
            last = "%s %s" % (hhmm(m.to_local(m.history[0][0])), POLL_TEXT[m.history[0][1]])
         rows = [("Last poll", last)] + self.info() + [("Version", VERSION)]
         action = "debug"
      elif self.device_page == 1:
         self.header("Debug since start")
         avg = "%d / %d ms" % (m.poll_ms_sum//m.polls, m.poll_ms_max) if m.polls else "--"
         age = m.age()
         rows = [("Polls ok", "%d of %d" % (m.polls_ok, m.polls)), ("Poll time avg / max", avg),
                 ("Phone upload", "--" if age is None else age_text(age)),
                 ("Clock correction", "%d s" % m.skew),
                 ("Gateway", "--" if m.gateway is None else m.gateway or "before 1.1")] + self.debug()
         action = "last polls"
      else:
         self.header("Last polls")
         rows = [(hhmm(m.to_local(at)), POLL_TEXT[link]) for at, link in m.history]
         action = "device"
      step = min(22, 190//max(1, len(rows)))
      for i, (label, value) in enumerate(rows):
         self.row(32 + i*step, label, value)
      self.footer(action)

   def draw_confirm(self):
      self.header("Erase settings")
      for i, line in enumerate(self.wrap("Erase all settings, WiFi included, and restart in setup mode?", 18, 296, 4)):
         self.text(line, 160, 70 + 24*i, 18, WHITE, "center")
      self.text("No", 65, 215, 18, GREEN, "center")
      self.text("Erase", 255, 215, 18, RED, "center")
