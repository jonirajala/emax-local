# emax

> When you buy a fucking lamp, you should be able to fucking control it as you wish.

Ridicilous that i need to sign up to an app to be able to control my led.

Local-only control of an Emax (Tuya) WiFi bulb from the Mac. No cloud, no Emax/Tuya app, no account at runtime.

## What's in here

| File | Purpose |
| --- | --- |
| `lamp.json` | Bulb credentials: device id, **local_key**, IP, MAC. Extracted once via Frida. Gitignored. |
| `lamp.example.json` | Schema template — copy to `lamp.json` and fill in for a new bulb. |
| `dashboard.py` | Web UI on `http://localhost:8080`. Power, brightness, temperature, color picker, presets. |
| `lamp.py` | Same controls as a CLI: `./lamp.py on / off / status / bright N / temp N / rgb R G B / rediscover`. |
| `extraction/` | One-time tools used to pull the `local_key` from the Emax app on a rooted Android emulator. Reusable for future Tuya devices — see `extraction/run_frida.py` + `extraction/scan_memory.js`. |

## Usage

Start the dashboard:

```bash
/usr/bin/python3 dashboard.py
```

Then open `http://localhost:8080` in any browser, or `http://<mac-ip>:8080` from any device on the same WiFi.

CLI examples:

```bash
./lamp.py on
./lamp.py off
./lamp.py bright 500
./lamp.py temp 0          # warmest
./lamp.py rgb 255 0 0     # red
./lamp.py status
./lamp.py rediscover      # if DHCP gave the bulb a new IP
```

## How it works

The bulb speaks the **Tuya v3.3** local protocol on TCP `:6668`, with every payload AES-128-ECB-encrypted using a per-device 16-character `local_key`. Tinytuya does the framing; the key in `lamp.json` is what unlocks it.

The Tuya cloud is bypassed entirely. The bulb still phones home (you can't stop that without flashing OpenBeken), but our control path doesn't go through it.

## Quirks

- **DHCP shuffling** — the bulb sometimes gets a new IP on power cycle. Either run `./lamp.py rediscover` (or click "rediscover" in the dashboard footer), or pin the bulb to a static lease in your router (TP-Link admin → DHCP → Address Reservation, bind MAC `10:d5:61:e8:5a:0e`).
- **Mode switching** — the bulb's firmware reverts mode (DP 21) to `white` if you set DP 22 (brightness) and DP 24 (color) in the same call. The dashboard sends mode on its own first, then the rest. Don't change this without testing.
- **Dashboard requires the Mac to be awake.** For 24/7 control without the Mac, host the same code on a Raspberry Pi or move to Home Assistant.

## Bulb internals

- Model: Emax 9W E27 RGB+CCT (`EMAX8784 LED Light G95/E27, 9W, RGB+CCT`)
- Chip: Beken **BK7231N** (typical for Emax/Tuya 2024 vintage)
- Protocol: Tuya v3.3
- Data points:
  - `20` power (bool)
  - `21` mode: `white | colour | scene | music`
  - `22` brightness (10–1000)
  - `23` color temperature (0=2700K warm → 1000=6500K cool)
  - `24` HSV hex (`HHHHSSSSVVVV`, 4 hex chars each)
  - `25` active scene
  - `26` countdown timer