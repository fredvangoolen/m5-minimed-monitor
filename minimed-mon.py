###############################################################################
#
#  M5Stack Minimed Monitor
#
#  Description:
#
#  This is an application for the M5Stack Fire device. It implements a remote
#  monitor for the Medtronic Minimed 770G/780G insulin pump system to be used
#  by caregivers of Type-1 Diabetes patients wearing the pump.
#
#  This file is the device part: setup mode, WiFi, clock, buttons, sound and
#  the main loop. What is shown and how it is drawn is in minimed_core.py,
#  shared with minimed-mon-pc.py. Copy BOTH files to the device.
#
#  Dependencies:
#
#  The gateway (proxy) of the carelink-home-display project, version 1.3 or
#  later for every screen, which holds the CareLink login and serves the data.
#  An older proxy works too; the trend and alarm screens then say what is
#  missing.
#
#  Author:
#
#    Ondrej Wisniewski (ondrej.wisniewski *at* gmail.com)
#
#  Changelog:
#
#    28/06/2021 - Initial public release
#    20/11/2021 - Handle DST (quick'n'dirty)
#    21/11/2021 - Handle alarm notifications
#    03/04/2022 - Add AP mode for configuration
#    01/02/2022 - Improve error handling
#    23/02/2022 - Handle pump banner, shield state, device in range
#    27/03/2022 - Add sensor age icon
#    02/11/2022 - Fix DST handling
#    09/01/2023 - Improve alarm handling
#    12/02/2023 - Add configuration screen
#    12/02/2023 - Fix a regression in AP handling from 0.7 release
#    17/01/2025 - Adapt to new Carelink data format
#    21/01/2025 - Display system status message
#    11/02/2025 - Adapt alarm handling to new data format
#    31/03/2025 - Fix regression bug in DST handling
#    16/08/2026 - Port from M5Stack Core2 (UIFlow1) to M5Stack Fire (UIFlow2)
#    30/12/2026 - 2.0: trend, alarm list, pump and debug screens, trend arrows,
#                 the rules of carelink-home-display, shared minimed_core.py
#
#  Fire port notes (UIFlow2, https://github.com/m5stack/uiflow_micropython):
#
#  * GUI: every screen is composed on one 320x240 canvas in PSRAM and pushed
#         in one go (about 35 ms). No Widgets: those draw straight to the
#         LCD, never repaint themselves, and keep a raw pointer to their
#         previous text, which all needed workarounds before 2.0.
#  * Text: setTextColor(fg, bg) with bg equal to fg draws no background box;
#         leaving bg out means black, not transparent.
#  * Fonts: Montserrat 12/14/16/18/24/40/44/48 only.
#  * Buttons: BtnA/B/C callbacks run from M5.update(), so not during a fetch.
#  * HTTP: requests2, with timeout= and response headers in r.headers.
#  * Clock: the RTC runs on UTC, set by ntptime and corrected from the
#         gateway's Date header. The epoch is 1970.
#  * Numbers: floats are 32 bits. Never divide a time in ms with "/".
#  * Config storage: a JSON file, /flash/minimed_config.json.
#
#  Deployment: copy res/ to /flash/res/, and this script and minimed_core.py
#  to /flash/apps/.
#
#  Copyright 2021-2025, Ondrej Wisniewski
#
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
#  You should have received a copy of the GNU General Public License
#  along with crelay.  If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################

import gc
import json
import os
import socket
import sys
import time

import machine
import network
import ntptime
import requests2 as requests

import M5
from M5 import *

if "/flash/apps" not in sys.path:
   sys.path.append("/flash/apps")
import minimed_core as core

# Constants
CONFIG_FILE = "/flash/minimed_config.json"
RES_DIR     = "/flash/res"

# Default configuration parameters
DEFAULT_NTP_SERVER = "pool.ntp.org"
DEFAULT_TIME_ZONE  = "1"
DEFAULT_PROXY_PORT = "8081"

# Access point parameters
AP_SSID     = "M5_MINIMED_MON"
AP_ADDR     = "192.168.4.1"

BRIGHTNESS_DIM, BRIGHTNESS_FULL = 40, 100
HTTP_TIMEOUT_S = 5        # the buttons do not respond during a fetch
WIFI_WAIT_S    = 15       # at boot; after that the screens run without WiFi

# Task periods (seconds)
NTP_PERIOD_S        = 1200
NTP_RETRY_S         = 60
POLL_PERIOD_S       = 60
BRIGHT_PERIOD_S     = 10
WIFI_RETRY_PERIOD_S = 60


#################################################
#
# Configuration storage
#
#################################################

def nvs_write_config(cfg: dict):
   try:
      with open(CONFIG_FILE, "w") as f:
         json.dump(cfg, f)
   except OSError as e:
      print("Failed to write config file: %s" % e)


def nvs_read_config():
   try:
      with open(CONFIG_FILE) as f:
         return json.load(f)
   except (OSError, ValueError):
      return {}


def nvs_erase_config():
   try:
      os.remove(CONFIG_FILE)
   except OSError:
      pass


#################################################
#
# WIFI Access Point functions
#
#################################################

def web_page_config(ntpserver,timezone,proxyport):
   html =  '<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.w3.org/TR/html4/strict.dtd"> \n \
            <html><head><title>M5 Minimed Mon</title></head> \n \
            <body><table style="text-align: left; width: 400px; background-color: #2196F3; font-family: Helvetica,Arial,sans-serif; font-weight: bold; color: white;" border="0" cellpadding="2" cellspacing="2"> \n \
            <tbody><tr><td> \n \
            <span style="vertical-align: top; font-size: 48px;">M5 Minimed Mon</span><br> \n \
            <span style="font-size: 20px; color: rgb(204, 255, 255);">Configuration</span> \n \
            </td></tr></tbody></table><br> \n \
            <form action="/m5config"> \n \
            <table style="text-align: left; width: 400px; background-color: white; font-family: Helvetica,Arial,sans-serif; font-weight: bold; font-size: 14px;" border="0" cellpadding="2" cellspacing="3"><tbody> \n \
            <tr style="font-size: 18px; background-color: lightgrey"> \n \
            <td style="width: 200px;">Wifi parameters</td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">SSID<br><input type="text" id="fwifissid" name="fwifissid"></td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">Password<br><input type="text" id="fwifipass" name="fwifipass"></td> \n \
            </tbody></table><br> \n \
            <table style="text-align: left; width: 400px; background-color: white; font-family: Helvetica,Arial,sans-serif; font-weight: bold; font-size: 14px;" border="0" cellpadding="2" cellspacing="3"><tbody> \n \
            <tr style="font-size: 18px; background-color: lightgrey"> \n \
            <td style="width: 200px;">Time and date</td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">NTP server address<br><input type="text" id="fntpserver" name="fntpserver" value=%s></td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">Time Zone (h)<br><input type="text" id="ftimezone" name="ftimezone" value=%s></td> \n \
            </tbody></table><br> \n \
            <table style="text-align: left; width: 400px; background-color: white; font-family: Helvetica,Arial,sans-serif; font-weight: bold; font-size: 14px;" border="0" cellpadding="2" cellspacing="3"><tbody> \n \
            <tr style="font-size: 18px; background-color: lightgrey"> \n \
            <td style="width: 200px;">Carelink proxy</td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">IP address<br><input type="text" id="fproxyaddr" name="fproxyaddr"></td> \n \
            <tr style="vertical-align: top; background-color: rgb(230, 230, 255);"> \n \
            <td style="width: 300px;">Port<br><input type="text" id="fproxyport" name="fproxyport" value=%s></td> \n \
            </tbody></table><br> \n \
            <input type="submit" value="Save"> \n \
            </form></body></html>' % (ntpserver,timezone,proxyport)
   return html


def web_page_success():
   html =  '<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.w3.org/TR/html4/strict.dtd"> \n \
            <html><head><title>M5 Minimed Mon</title></head> \n \
            <body><table style="text-align: left; width: 400px; background-color: #2196F3; font-family: Helvetica,Arial,sans-serif; font-weight: bold; color: white;" border="0" cellpadding="2" cellspacing="2"> \n \
            <tbody><tr><td> \n \
            <span style="vertical-align: top; font-size: 48px;">M5 Minimed Mon</span><br> \n \
            <span style="font-size: 20px; color: rgb(204, 255, 255);">Configuration</span> \n \
            </td></tr></tbody></table><br> \n \
            <table style="text-align: left; width: 400px; background-color: rgb(230, 230, 255); font-family: Helvetica,Arial,sans-serif; font-weight: bold; font-size: 14px;" border="0" cellpadding="2" cellspacing="3"><tbody> \n \
            <tr><td style="color: green; font-size: 18px;">Parameters updated successfully</td> \n \
            <tr><td style="color: grey">Restarting device with new configuration ...</td> \n \
            </tbody></table></body></html>'
   return html


def get_url_param(url,param):
   try:
      value = url.split("?")[1].split(param+"=")[1].split("&")[0]
   except IndexError:
      value = None
   return value


def do_ap_msg(msg):
   M5.Lcd.fillRect(0, 80, 320, 80, 0x2196F3)
   M5.Lcd.setFont(M5.Lcd.FONTS.Montserrat14)
   M5.Lcd.setTextColor(0xffffff, 0x2196F3)
   y = 90
   for line in msg.split("\n"):
      M5.Lcd.drawString(line, 8, y)
      y += 20
   M5.Speaker.playWavFile(RES_DIR + "/sound_alert.wav")


def do_access_point(ntpserver,timezone,proxyport):
   # Start access point
   ap = network.WLAN(network.AP_IF)
   ap.active(True)
   ap.config(essid=AP_SSID)
   ap.config(authmode=3, password='123456789')
   ap.config(max_clients=1)
   do_ap_msg("Device configuration needed\nConnect to WIFI network\n%s" %(AP_SSID))

   # Wait for client to connect
   while ap.isconnected() == False:
       pass
   do_ap_msg("WIFI connection established\nLoad address %s in web browser" % (AP_ADDR))

   # Get WIFI credentials via Web GUI
   s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
   s.bind((AP_ADDR, 80))
   s.listen(5)

   while True:
      # Get request
      conn,addr = s.accept()
      request = str(conn.recv(1024))
      rmethod  = request.split()[0]
      rurl     = request.split()[1]
      rheaders = request.split()[2]
      #print("rmethod: %s\n" % (rmethod))

      # Send response headers
      conn.send('HTTP/1.1 200 OK\n')
      conn.send('Content-Type: text/html\n')
      conn.send('Connection: close\n\n')

      if rurl.find("/m5config") != -1:
         # Get input parameters from request
         wifissid  = get_url_param(rurl, "fwifissid")
         wifipass  = get_url_param(rurl, "fwifipass")
         ntpserver = get_url_param(rurl, "fntpserver")
         timezone  = get_url_param(rurl, "ftimezone")
         proxyaddr = get_url_param(rurl, "fproxyaddr")
         proxyport = get_url_param(rurl, "fproxyport")
         if wifissid  != None and wifissid  != "" and \
            wifipass  != None and wifipass  != "" and \
            ntpserver != None and ntpserver != "" and \
            timezone  != None and timezone  != "" and \
            proxyaddr != None and proxyaddr != "" and \
            proxyport != None and proxyport != "":

            print("New configuration parameters received\n")
            # Send reboot page
            conn.sendall(web_page_success())
            conn.close()
            break

      # Send setup page
      conn.sendall(web_page_config(ntpserver,timezone,proxyport))
      conn.close()

   # Write WIFI credentials to config file
   nvs_write_config({
      "wifissid":  wifissid,
      "wifipass":  wifipass,
      "ntpserver": ntpserver,
      "timezone":  timezone,
      "proxyaddr": proxyaddr,
      "proxyport": proxyport,
   })
   print("New configuration parameters stored in config file\n")
   do_ap_msg("New configuration parameters stored\nResetting device ...")

   # Reset device
   time.sleep_ms(8000)
   machine.reset()


#################################################
#
# Configuration and network
#
#################################################

def read_config():
   # Without WiFi credentials or proxy address this opens the setup hotspot,
   # which ends in a reset. To get there again: erase the settings from the
   # device screen (hold B).
   cfg = nvs_read_config()
   cfg["proxyport"] = cfg.get("proxyport") or DEFAULT_PROXY_PORT
   cfg["ntpserver"] = cfg.get("ntpserver") or DEFAULT_NTP_SERVER
   cfg["timezone"]  = cfg.get("timezone") or DEFAULT_TIME_ZONE
   if cfg.get("wifissid") == None or cfg.get("wifipass") == None or cfg.get("proxyaddr") == None:
      do_access_point(cfg["ntpserver"], cfg["timezone"], cfg["proxyport"])
   return cfg


def wifi_start():
   try:
      wlan.active(True)
      wlan.connect(config["wifissid"], config["wifipass"])
   except OSError as e:
      print("WiFi: %s" % e)


def wifi_check():
   # A lost network must never end in setup mode: that would strand a working
   # monitor over a router restart. Start over instead.
   if not wlan.isconnected():
      print("WiFi: not connected, trying again")
      try:
         wlan.disconnect()
      except OSError:
         pass
      wifi_start()


def rssi():
   try:
      return wlan.status("rssi") if wlan.isconnected() else 0
   except Exception:
      return 0


def ntp_sync():
   if not wlan.isconnected():
      return False
   try:
      ntptime.host = config["ntpserver"]
      ntptime.settime()          # sets the RTC to UTC
      model.skew = 0             # measured against the clock before this
      return True
   except Exception as e:
      print("NTP sync failed: %s" % e)
      return False


def http_get(path):
   if not wlan.isconnected():
      return core.STATUS_NO_WIFI, b"", {}
   r = None
   try:
      r = requests.request(method="GET", timeout=HTTP_TIMEOUT_S, headers={},
                           url="http://%s:%s/%s" % (config["proxyaddr"], config["proxyport"], path))
      return r.status_code, r.content, r.headers
   except Exception as e:
      print("fetch %s: %s" % (path, e))
      return 0, b"", {}
   finally:
      if r is not None:
         r.close()


#################################################
#
# Device information for the device and debug screens
#
#################################################

RESET_CAUSES = {machine.PWRON_RESET: "power on", machine.HARD_RESET: "hard", machine.WDT_RESET: "watchdog",
                machine.DEEPSLEEP_RESET: "deep sleep", machine.SOFT_RESET: "soft"}

def device_info():
   dbm = rssi()
   word = "good" if dbm >= core.RSSI_GOOD_DBM else "fair" if dbm >= -75 else "weak"
   return [("WiFi", config["wifissid"] if wlan.isconnected() else "none"),
           ("Signal", "%d dBm %s" % (dbm, word) if dbm else "--"),
           ("IP address", wlan.ifconfig()[0]),
           ("Proxy", "%s:%s" % (config["proxyaddr"], config["proxyport"])),
           ("NTP server", config["ntpserver"]),
           ("Time zone", "%s%s" % (config["timezone"], " + summer time" if model.dst else "")),
           # The IP5306 reports in steps of 25 %
           ("Battery", "%d %%%s" % (M5.Power.getBatteryLevel(), ", charging" if M5.Power.isCharging() else ""))]


def debug_info():
   gc.collect()
   return [("Runtime", core.age_text(time.ticks_diff(time.ticks_ms(), started)//1000)),
           ("Last reset", RESET_CAUSES.get(machine.reset_cause(), "?")),
           ("Free memory", "%d kB" % (gc.mem_free()//1024)),
           ("MAC", ":".join(["%02X" % b for b in wlan.config("mac")]))]


#################################################
#
# Buttons: only noted here, handled in the main loop
#
#################################################

pressed = []

def on_button(button, name, kind):
   button.setCallback(type=kind, cb=lambda state: pressed.append(name))


#################################################
#
# Init
#
#################################################

M5.begin()
M5.Lcd.setBrightness(BRIGHTNESS_DIM)
M5.Lcd.fillScreen(0x000000)
M5.Lcd.setTextColor(0xffffff, 0x000000)
M5.Lcd.setFont(M5.Lcd.FONTS.Montserrat24)
M5.Lcd.drawString("Minimed Mon, ver %s" % core.VERSION, 0, 0)
print("Minimed Mon, ver %s" % core.VERSION)

config = read_config()
model  = core.Model(config["timezone"])
wlan   = network.WLAN(network.STA_IF)
started = time.ticks_ms()

if not wlan.isconnected():
   wifi_start()
for i in range(WIFI_WAIT_S*2):
   if wlan.isconnected():
      break
   time.sleep_ms(500)
clock_set = ntp_sync()     # if not, the gateway's first answer sets it

F = M5.Lcd.FONTS
fonts = {12: F.Montserrat12, 14: F.Montserrat14, 16: F.Montserrat16,
         18: F.Montserrat18, 24: F.Montserrat24, 48: F.Montserrat48}
canvas = M5.Lcd.newCanvas(320, 240, 16, True)
ui = core.UI(model, canvas, fonts, RES_DIR, device_info, debug_info)

for button, letter in ((BtnA, "A"), (BtnB, "B"), (BtnC, "C")):
   on_button(button, letter, button.CB_TYPE.WAS_CLICKED)
   on_button(button, "hold" + letter, button.CB_TYPE.WAS_HOLD)


#################################################
#
# Main loop
#
#################################################

def due(deadline):
   return time.ticks_diff(time.ticks_ms(), deadline) >= 0

def after(seconds):
   return time.ticks_add(time.ticks_ms(), seconds*1000)


def main():
   next_poll = after(0)
   next_ntp  = after(NTP_PERIOD_S if clock_set else NTP_RETRY_S)
   next_wifi = after(WIFI_RETRY_PERIOD_S)
   dim_at    = None
   minute    = None
   online    = wlan.isconnected()
   while True:
      M5.update()             # runs the button callbacks
      redraw = False

      if wlan.isconnected() != online:
         online = not online
         if online:
            next_poll = after(0)

      while pressed:
         if ui.button(pressed.pop(0)) == "reset":
            nvs_erase_config()
            machine.reset()
         M5.Lcd.setBrightness(BRIGHTNESS_FULL)
         dim_at = after(BRIGHT_PERIOD_S)
         redraw = True

      if not redraw and due(next_poll):      # a waiting button goes first
         t0 = time.ticks_ms()
         model.rssi = rssi()
         model.poll(http_get)
         model.note_duration(time.ticks_diff(time.ticks_ms(), t0))
         next_poll = after(POLL_PERIOD_S)
         redraw = True

      if due(next_ntp):
         next_ntp = after(NTP_PERIOD_S if ntp_sync() else NTP_RETRY_S)
      if due(next_wifi):
         wifi_check()
         next_wifi = after(WIFI_RETRY_PERIOD_S)

      sound = model.alarm_sound()
      if sound:
         M5.Speaker.playWavFile(RES_DIR + ("/sound_alarm.wav" if sound[0] else "/sound_alert.wav"))
         if sound[1]:         # a new alarm: bring its text up, whatever was on
            ui.go(core.SCREEN_HOME)
            M5.Lcd.setBrightness(BRIGHTNESS_FULL)
            dim_at = after(BRIGHT_PERIOD_S)
         redraw = True

      if dim_at is not None and due(dim_at):
         M5.Lcd.setBrightness(BRIGHTNESS_DIM)
         dim_at = None

      if model.now()//60 != minute:
         redraw = True
      if redraw:
         minute = model.now()//60
         ui.draw()
      time.sleep_ms(20)


main()
