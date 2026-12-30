###############################################################################
#
#  PC Minimed Monitor
#
#  Description:
#
#  The M5Stack Minimed Monitor's screens in a window, for testing without the
#  device. All rules and screens are in minimed_core.py, which the device runs
#  too; this file only stands in for the hardware (canvas, buttons, sound), so
#  the two cannot drift apart.
#
#    minimed-mon-pc.py                       the proxy set below
#    minimed-mon-pc.py --proxy 192.168.1.5   another one, optionally host:port
#    minimed-mon-pc.py --file case.json      a saved nohistory answer
#
#  Buttons A, B and C are under the window, or the keys a/b/c and the arrow
#  keys. Hold a button for the device's long press (or Shift with the key).
#
#  Python standard library only (Tk: apt install python3-tk).
#
#  Author:
#
#    Ondrej Wisniewski (ondrej.wisniewski *at* gmail.com)
#
#  Changelog:
#
#    30/05/2022 - Initial public release
#    09/01/2023 - Display alarm messages
#    17/01/2025 - Adapt to new Carelink data format
#    21/01/2025 - Display system status message
#    30/12/2026 - 2.0: runs the device's own screens from minimed_core.py
#
#  Copyright 2022-2025, Ondrej Wisniewski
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

import argparse
import os
import platform
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter
import tkinter.font
import urllib.error
import urllib.request

import minimed_core as core

proxyaddr = "pi.hole"    # Replace with your proxy's IP address or name
proxyport = 8081
timezone  = -time.timezone//3600     # this computer's, standard time

HERE = os.path.dirname(os.path.abspath(__file__))
RES_DIR = os.path.join(HERE, "res")
POLL_PERIOD_MS = 60*1000
HTTP_TIMEOUT_S = 10
HOLD_MS = 500


class TkCanvas:
   """The part of the M5 canvas that minimed_core draws with, on a Tk canvas.
   Same names, arguments and colours (0xRRGGBB)."""

   def __init__(self, parent):
      self.c = tkinter.Canvas(parent, width=core.W, height=core.H, highlightthickness=0, bg="black")
      self.images = {}
      self.font = None
      self.color = "white"

   @staticmethod
   def rgb(color):
      return "#%06x" % color

   def fillScreen(self, color):
      self.c.delete("all")
      self.c.configure(bg=self.rgb(color))

   def fillRect(self, x, y, w, h, color):
      if w > 0 and h > 0:
         self.c.create_rectangle(x, y, x + w, y + h, fill=self.rgb(color), width=0)

   def drawLine(self, x0, y0, x1, y1, color):
      if (x0, y0) == (x1, y1):       # Tk draws nothing for these
         self.fillRect(x0, y0, 1, 1, color)
         return
      self.c.create_line(x0, y0, x1, y1, fill=self.rgb(color), capstyle="projecting")

   def fillTriangle(self, x0, y0, x1, y1, x2, y2, color):
      self.c.create_polygon(x0, y0, x1, y1, x2, y2, fill=self.rgb(color))

   def fillCircle(self, x, y, r, color):
      self.c.create_oval(x - r, y - r, x + r, y + r, fill=self.rgb(color), width=0)

   def fillArc(self, x, y, r0, r1, angle0, angle1, color):
      # The device counts clockwise from 3 o'clock, Tk the other way round
      r, thick = (r0 + r1)/2, r1 - r0
      self.c.create_arc(x - r, y - r, x + r, y + r, start=-angle0, extent=-(angle1 - angle0),
                        style="arc", outline=self.rgb(color), width=thick)

   def drawImage(self, path, x, y):
      if path not in self.images:
         self.images[path] = tkinter.PhotoImage(file=path)
      self.c.create_image(x, y, image=self.images[path], anchor="nw")

   def setFont(self, font):
      self.font = font

   def setTextColor(self, color, bgcolor):
      self.color = self.rgb(color)

   def textWidth(self, s):
      return self.font.measure(s)

   def drawString(self, s, x, y):
      self.c.create_text(x, y, text=s, font=self.font, fill=self.color, anchor="nw")

   def push(self, x, y):
      self.c.update_idletasks()


class Sound:
   def play(self, name):
      path = os.path.join(RES_DIR, name)
      if sys.platform == "win32":
         import winsound
         winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
         return
      for player in ("afplay", "pw-play", "paplay", "aplay"):
         if shutil.which(player):
            subprocess.Popen([player, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
      print("No sound player found")


class App:

   def __init__(self, proxy, source_file=None):
      self.proxy, self.source_file = proxy, source_file
      self.started = time.time()
      self.root = tkinter.Tk()
      self.root.title("Minimed Monitor")
      self.root.configure(bg="black")
      self.root.resizable(False, False)
      self.icon = tkinter.PhotoImage(file=os.path.join(RES_DIR, "icon_mmm.png"))
      self.root.iconphoto(True, self.icon)
      # The device's own typeface if installed, else a wider one made
      # smaller: about the same line lengths. Negative sizes are pixels.
      family = "Montserrat" if "Montserrat" in tkinter.font.families(self.root) else "Helvetica"
      fonts = {n: tkinter.font.Font(root=self.root, family=family, size=-n) for n in (12, 14, 16, 18, 24, 48)}
      self.canvas = TkCanvas(self.root)
      self.canvas.c.pack(padx=20, pady=(20, 8))
      self.model = core.Model(timezone)
      self.ui = core.UI(self.model, self.canvas, fonts, RES_DIR, self.device_info, self.debug_info)
      self.sound = Sound()
      self.minute = None
      self.results = queue.Queue()

      bar = tkinter.Frame(self.root, bg="black")
      bar.pack(pady=(0, 12))
      for name in "ABC":
         b = tkinter.Button(bar, text=name, width=6)
         b.pack(side="left", padx=12)
         b.bind("<ButtonPress-1>", lambda e: setattr(self, "down_at", time.monotonic()))
         b.bind("<ButtonRelease-1>", lambda e, n=name: self.press(
            ("hold" if time.monotonic() - self.down_at > HOLD_MS/1000 else "") + n))
         self.root.bind(name.lower(), lambda e, n=name: self.press(n))
         self.root.bind(name, lambda e, n=name: self.press("hold" + n))
      for key, name in (("<Left>", "A"), ("<Down>", "B"), ("<Right>", "C")):
         self.root.bind(key, lambda e, n=name: self.press(n))

   # ---- what the device screens show here

   def device_info(self):
      return [("Computer", platform.node()), ("Proxy", self.source_file or self.proxy),
              ("Time zone", "%d%s" % (self.model.timezone, " + summer time" if self.model.dst else ""))]

   def debug_info(self):
      return [("Runtime", core.age_text(int(time.time() - self.started))),
              ("Python", platform.python_version())]

   # ---- polling, off the window's thread

   def http_get(self, path):
      if self.source_file:
         if path != core.API_DATA:
            return 404, b"", {}
         with open(self.source_file, "rb") as f:
            return 200, f.read(), {}
      try:
         with urllib.request.urlopen("http://%s/%s" % (self.proxy, path), timeout=HTTP_TIMEOUT_S) as r:
            return r.status, r.read(), r.headers
      except urllib.error.HTTPError as e:
         return e.code, b"", e.headers
      except (OSError, ValueError) as e:
         print("fetch %s: %s" % (path, e))
         return 0, b"", {}

   def poll(self):
      def work():
         # Fetch here, hand the model the answers in the window's thread
         t0, answers = time.monotonic(), {}
         for path in (core.API_DATA, core.API_TREND12H, core.API_TREND, ""):
            if path == core.API_TREND and answers[core.API_TREND12H][0] != 404:
               continue
            answers[path] = self.http_get(path)
            if answers[path][0] != 200 and path == core.API_DATA:
               break
         self.results.put((answers, int((time.monotonic() - t0)*1000)))
      threading.Thread(target=work, daemon=True).start()
      self.root.after(POLL_PERIOD_MS, self.poll)

   # ---- the window's clock

   def press(self, name):
      if self.ui.button(name) == "reset":
         print("The device would now erase its settings and restart in setup mode")
         self.ui.go(core.SCREEN_HOME)
      self.ui.draw()

   def tick(self):
      redraw = False
      while not self.results.empty():
         answers, ms = self.results.get()
         self.model.poll(lambda path: answers.get(path, (0, b"", {})))
         self.model.note_duration(ms)
         redraw = True
      sound = self.model.alarm_sound()
      if sound:
         self.sound.play("sound_alarm.wav" if sound[0] else "sound_alert.wav")
         if sound[1]:
            self.ui.go(core.SCREEN_HOME)
         redraw = True
      if redraw or self.model.now()//60 != self.minute:
         self.minute = self.model.now()//60
         self.ui.draw()
      self.root.after(200, self.tick)

   def run(self):
      self.poll()
      self.tick()
      self.root.mainloop()


if __name__ == "__main__":
   p = argparse.ArgumentParser(description="The M5Stack Minimed Monitor's screens in a window")
   p.add_argument("--proxy", default="%s:%d" % (proxyaddr, proxyport), help="host or host:port")
   p.add_argument("--file", help="show a saved carelink/nohistory answer instead")
   a = p.parse_args()
   App(a.proxy if ":" in a.proxy else "%s:%d" % (a.proxy, proxyport), a.file).run()
