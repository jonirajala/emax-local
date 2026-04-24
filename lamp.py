#!/usr/bin/env python3
"""Daily-use CLI for the Emax bulb. No cloud, no app, no account.

Usage:
    lamp.py on
    lamp.py off
    lamp.py status
    lamp.py bright <10-1000>
    lamp.py temp <0-1000>     # color temp, 0=warm, 1000=cool
    lamp.py rgb <r> <g> <b>   # 0-255 each
    lamp.py rediscover        # re-scan LAN if the lamp's IP changed
"""
import json, sys, os, tinytuya
import warnings
warnings.filterwarnings("ignore")

CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lamp.json")
CFG = json.load(open(CFG_PATH))


def device():
    d = tinytuya.OutletDevice(CFG["device_id"], CFG["ip"], CFG["local_key"], version=CFG["protocol_version"])
    d.set_socketTimeout(5)
    return d


def rediscover():
    """Find lamp by MAC and update lamp.json."""
    print("scanning LAN...")
    devices = tinytuya.scan(verbose=False, byID=True)
    for did, info in (devices or {}).items():
        if did == CFG["device_id"]:
            ip = info["ip"]
            print(f"found at {ip}")
            CFG["ip"] = ip
            json.dump(CFG, open(CFG_PATH, "w"), indent=2)
            return
    print("not found — is the lamp powered on and on the WiFi?")


def rgb_to_tuya_hsv(r, g, b):
    """Convert RGB(0-255) → Tuya 12-char HSV hex (HHHHSSSSVVVV)."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    H = int(h * 360)
    S = int(s * 1000)
    V = int(v * 1000)
    return f"{H:04x}{S:04x}{V:04x}"


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    cmd = sys.argv[1]
    d = device() if cmd != "rediscover" else None

    if cmd == "on":
        print(d.set_value(20, True))
    elif cmd == "off":
        print(d.set_value(20, False))
    elif cmd == "status":
        s = d.status()
        print(json.dumps(s, indent=2))
    elif cmd == "bright":
        print(d.set_multiple_values({21: "white", 22: int(sys.argv[2])}))
    elif cmd == "temp":
        print(d.set_multiple_values({21: "white", 23: int(sys.argv[2])}))
    elif cmd == "rgb":
        r, g, b = (int(x) for x in sys.argv[2:5])
        hsv = rgb_to_tuya_hsv(r, g, b)
        print(d.set_multiple_values({21: "colour", 24: hsv}))
    elif cmd == "rediscover":
        rediscover()
    else:
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main()
