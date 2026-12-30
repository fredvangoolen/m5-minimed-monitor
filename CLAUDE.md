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

## Investigated: direct to CareLink, without the proxy

**Status (2026-12-30): feasible, not started.** This replaces the 2026-08-21 conclusion ("not worth attempting"). The first login must still happen on a PC (Firefox, a human, a reCAPTCHA, an RSA key and CSR); after that the Fire could renew the token and poll CareLink itself.

**Measured on the Fire**, with the public discovery document only, no credentials:

- TLS to `clcloud.minimed.eu`: handshake 514-554 ms, 3 of 3 worked; the 21 KB document took another 0.4-0.5 s. Internal heap stayed above 100 KB free.
- `json.loads` of a synthetic 132 KB answer: 884 ms. The real full answer was 133 KB (`/carelink/nohistory` is 4 KB). About 3.7 MB of heap free.

**Not tested:** certificate verification (the test used `CERT_NONE`; a real version must verify), the SSO/token host and the other CareLink hosts, token refresh, fetching real data, and TLS while the full app runs. Buttons will not respond during a fetch, probably some seconds every 5 minutes.

**Constraints**

- One live session per care-partner account, and the refresh token rotates: the Fire and the gateway cannot share a login. Running both needs a second care-partner account (not checked whether one can be created).
- The refresh token expires after about a week unused: a Fire left off that long needs a new PC login. Otherwise the sibling's runbook expects a renewal about twice a year.
- Power loss while saving a rotated token can lose the login: write a temporary file, then rename.
- A live CareLink login would sit unencrypted in flash on a small, easily lost device.
- The gateway also feeds the Core Ink display and keeps the history and alarm log. CareLink itself holds only 24 hours.

**Proposal:** a second data source next to the gateway, chosen in setup: the gateway at home, CareLink directly elsewhere. Not worth it if the Fire is only used at home.

**Next steps**

1. Decide on the second care-partner account.
2. A small test on the Fire: load a `logindata.json`, refresh, fetch once, with certificates verified. Never use the gateway's own login for this: it would end the gateway's session.
3. If that works, port `proxy/carelink_client2.py` and, from `proxy/carelink_client2_proxy.py`, `get_essential_data`, `get_trend_data`, the alarm list and the retry rules (all in `~/carelink-home-display`). Mind that code's AGPL-3.0 licence.
