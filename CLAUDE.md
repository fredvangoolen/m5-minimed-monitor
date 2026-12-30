# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A remote monitor for the Medtronic Minimed 770G/780G insulin pump, for caregivers of a Type-1 Diabetes patient. It polls a **Carelink proxy** (the gateway of the sibling project `~/carelink-home-display`, a simple REST API) and displays glucose/pump/sensor status. Three files:

- `minimed_core.py` — everything the two frontends share: fault tables, the rules for what is shown, and every screen. Runs unchanged on MicroPython and CPython.
- `minimed-mon.py` — the **M5Stack Fire** part (MicroPython, UIFlow2): setup mode, WiFi, clock, buttons, sound, main loop.
- `minimed-mon-pc.py` — the same screens in a Tk window, for testing without the device: a stand-in for the canvas, buttons and sound.

There is no build step or package manifest. `test_core.py` checks the rules in the core.

## Running

**PC version** (standard library and Tk only):
```
./run-pc-monitor.sh                                   # the proxy set near the top of the file
python3 minimed-mon-pc.py --proxy 192.168.1.5         # another one
python3 minimed-mon-pc.py --file case.json            # a saved nohistory answer (patient data: never commit)
```

**Checks**, after any change to the core, on both (32-bit floats and missing `str` methods only show on the device):
```
python3 test_core.py
uvx mpremote connect /dev/ttyUSB0 cp minimed_core.py minimed-mon.py :/flash/apps/
uvx mpremote connect /dev/ttyUSB0 run test_core.py
```
With `mpremote resume` the board keeps the old `minimed_core` in `sys.modules`; reset after copying.

**M5Stack Fire**: copy `res/` to `/flash/res/`, and `minimed-mon.py` **and** `minimed_core.py` to `/flash/apps/`. `/flash/main.py` runs `apps/minimed-mon.py`. Requires UIFlow2 firmware. Without a config it opens a setup hotspot (SSID `M5_MINIMED_MON`, password `123456789`, `http://192.168.4.1`) for WiFi, NTP server, time zone and proxy; stored as JSON in `/flash/minimed_config.json`. A WiFi failure must **never** open it: that would strand a working monitor over a router restart. To get there again: hold B on the device screen and confirm.

## Architecture

### `minimed_core.py`

Fault tables → constants → time → parsing → `Model` (what is known; what should be shown) → `UI` (navigation and drawing).

- **Times are integers.** The ESP32's floats are 32 bits and hold a present-day epoch only to about 2 minutes: `ms/1000` was off by up to 126 s. "utc" values are Unix epochs, "local" ones the patient's wall clock in the same form; only `Model.to_local()` converts. CareLink's `lastSG.timestamp`, `lastAlarm.dateTime` and the trend's `end` are local; `lastConduitUpdateServerDateTime` is utc.
- **DST** comes from `clientTimeZoneName` containing "summer"; easy to get subtly wrong.
- **The rules** (reading age, brackets, alarm window, message order) are those of `~/carelink-home-display/docs/display-messages.md`, shared with its firmware, desktop app and web page. The logic is ported from its `desktop/minimed_desktop.py`. Do not change them here alone.
- **Fault tables** (`faultIdMapping`, `faultIdTable`) are data: extend, do not restructure. CareLink sends `"84"` for `"084"`; look up through `fault_text()`.
- **Drawing**: each screen composes the whole 320x240 canvas and pushes it in one go. A canvas method used here for the first time must be added to `TkCanvas` in the PC version too. Avoid MicroPython gaps: no `zfill`, `strftime`, `datetime`, `min(default=)`.
- **Screens**: home, trend, alarms, 24 h, pump & sensor, device (with debug pages). A/C = previous/next, B = the screen's own action, hold A = home, hold B on the device screen = erase settings (asks first).

### `minimed-mon.py`

Read the port notes at its top before touching GUI, HTTP, NTP or sound. Button callbacks only queue a name; the main loop handles it. Buttons do not respond during a fetch, hence the short `HTTP_TIMEOUT_S`. The device's own battery (`M5.Power`, steps of 25 %) is not the pump's (`pumpBatteryLevelPercent`).

### Data source

`/carelink/nohistory` every minute; `/carelink/trend12h` (404: `/carelink/trend`) when the phone has uploaded something new. The contract is in `~/carelink-home-display/CLAUDE.md`. The older proxy in `~/carelink-python-client` works too, without trend and alarm list.

## Investigated: direct-to-Carelink from the M5 device (skip the proxy)

Explored (2026-08-21) whether `minimed-mon.py` could import `carelink_client2.py` directly and poll Medtronic's Carelink Cloud from the M5Stack Fire itself, dropping the LAN-hosted proxy dependency for true anywhere-with-WiFi portability. **Conclusion: not fully achievable, and not worth attempting as a rewrite.**

The blocker isn't the ongoing polling — `carelink_client2.py`'s runtime calls (refresh token, fetch data) are plain HTTPS REST, and UIFlow2's `requests2` does support HTTPS. The blocker is **token bootstrap**: `carelink_carepartner_api_login.py` (in `~/carelink-python-client`) drives a real Firefox browser via Selenium through Medtronic's OAuth/social-login flow, requires a **human to solve a reCAPTCHA**, and generates a 2048-bit RSA keypair + X.509 CSR for Medtronic's device-registration step. None of that can run on ESP32 MicroPython — no browser, no CAPTCHA-solving on this hardware, no CSR/X.509 tooling. Even the proxy's own "recover without redeploy" web GUI (`carelink_client2_proxy.py`'s `do_POST`) just accepts a *pasted* `logindata.json` produced by that same PC+Selenium flow — the whole project already assumes a PC is needed periodically for auth, so there's no shortcut being carried unused.

A hybrid is technically possible — bootstrap/re-auth stays a manual PC+Selenium step, but the device polls Medtronic directly once it has a token, so it isn't tied to a specific LAN. That would still require porting ~300 lines of `carelink_client2.py` logic to MicroPython, verifying ESP32 mbedTLS behaves against three separate Medtronic hosts, and storing a live CareLink account session in flash on a small, physically-loseable device (a materially bigger exposure than the WiFi password already stored there today). Not pursued given the effort and the fact that it doesn't remove the human/PC dependency, just makes it rarer.
