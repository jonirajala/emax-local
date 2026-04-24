#!/usr/bin/env python3
"""Local web dashboard for the Emax bulb. Run on the Mac, open browser.

Serves on http://localhost:8080 (also reachable from any device on your LAN
via http://<mac-ip>:8080 if you want it later).
"""
import json, os, colorsys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import warnings
warnings.filterwarnings("ignore")
import tinytuya

PORT = 8080
HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "lamp.json")
CFG = json.load(open(CFG_PATH))


def device():
    d = tinytuya.OutletDevice(CFG["device_id"], CFG["ip"], CFG["local_key"], version=CFG["protocol_version"])
    d.set_socketTimeout(3)
    return d


def rediscover():
    devs = tinytuya.scan(verbose=False, byID=True)
    for did, info in (devs or {}).items():
        if did == CFG["device_id"]:
            CFG["ip"] = info["ip"]
            json.dump(CFG, open(CFG_PATH, "w"), indent=2)
            return CFG["ip"]
    return None


def rgb_to_tuya_hsv(r, g, b, brightness_pct=100):
    """RGB→HSV12 hex. brightness_pct controls V (0-100); H/S come from RGB."""
    h, s, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    v = max(10, min(1000, int(brightness_pct * 10)))
    return f"{int(h * 360):04x}{int(s * 1000):04x}{v:04x}"


def kelvin_to_tuya(k):
    """Map Kelvin (2700-6500) → Tuya temp scale 0-1000."""
    return max(0, min(1000, round((k - 2700) / (6500 - 2700) * 1000)))


# Presets — each is a list of DP changes applied atomically.
# Brightness in 10-1000, temp in 0-1000 (0=warm 2700K, 1000=cool 6500K).
PRESETS = {
    "wake":   {"emoji": "🌅", "label": "wake",      "dps": {"20": True, "21": "white",  "22": 300,  "23": kelvin_to_tuya(3000)}},
    "focus":  {"emoji": "☀️", "label": "focus",     "dps": {"20": True, "21": "white",  "22": 1000, "23": kelvin_to_tuya(5500)}},
    "dinner": {"emoji": "🍷", "label": "dinner",    "dps": {"20": True, "21": "white",  "22": 500,  "23": kelvin_to_tuya(2700)}},
    "wind":   {"emoji": "🌙", "label": "wind down", "dps": {"20": True, "21": "white",  "22": 80,   "23": kelvin_to_tuya(2700)}},
    "night":  {"emoji": "🚽", "label": "night",     "dps": {"20": True, "21": "colour", "24": rgb_to_tuya_hsv(255, 0, 0, 8)}},
    "mood":   {"emoji": "❤️", "label": "mood",      "dps": {"20": True, "21": "colour", "24": rgb_to_tuya_hsv(220, 30, 80, 25)}},
}


HTML = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>lamp</title>
<style>
  :root { color-scheme: dark; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif;
         background: #111; color: #eee; max-width: 460px;
         margin: 2em auto; padding: 1em; }
  h1 { font-weight: 300; margin: 0 0 1em; opacity: 0.85; }
  .card { background: #1e1e1e; padding: 1em 1.4em; border-radius: 14px; margin: 0.7em 0; }
  button.power { width: 100%; padding: 1.4em; font-size: 1.4em; font-weight: 500;
                 border: none; border-radius: 12px; cursor: pointer;
                 transition: background 0.15s, transform 0.05s; }
  button.power:active { transform: scale(0.98); }
  button.on { background: #facc15; color: #1a1a1a; }
  button.off { background: #2f2f2f; color: #888; }
  .row { display: flex; align-items: center; gap: 0.8em; margin: 0.4em 0; }
  .label { min-width: 80px; font-size: 0.85em; color: #999; }
  .val { min-width: 50px; text-align: right; font-variant-numeric: tabular-nums; color: #ccc; }
  input[type=range] { flex: 1; accent-color: #facc15; }
  input[type=color] { width: 50px; height: 40px; border: none; background: none; cursor: pointer; }
  .swatches { display: flex; gap: 0.5em; flex-wrap: wrap; margin: 0.5em 0 0.7em; }
  .swatch { width: 36px; height: 36px; border-radius: 50%; cursor: pointer;
            border: 2px solid #333; transition: transform 0.1s; }
  .swatch:hover { transform: scale(1.12); }
  .presets { display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.5em; margin: 0.5em 0 0.2em; }
  .preset { background: #2a2a2a; border: none; border-radius: 10px; padding: 0.7em 0.4em;
            color: #ccc; cursor: pointer; font-size: 0.7em; transition: background 0.15s; }
  .preset:hover { background: #3a3a3a; }
  .preset:active { transform: scale(0.96); }
  .preset .em { font-size: 1.4em; display: block; margin-bottom: 0.15em; }
  .status { font-size: 0.78em; color: #666; padding-top: 0.5em; }
  .status a { color: #888; }
</style>
</head><body>
<h1>lamp</h1>

<div class="card">
  <button id="power" class="power off" onclick="togglePower()">…</button>
</div>

<div class="card">
  <div class="row">
    <span class="label">brightness</span>
    <input type="range" id="bright" min="10" max="1000" value="500" oninput="onBright(this.value)">
    <span class="val" id="bright-val">—</span>
  </div>
  <div class="row">
    <span class="label">temp</span>
    <input type="range" id="temp" min="0" max="1000" value="500" oninput="onTemp(this.value)">
    <span class="val" id="temp-val">—</span>
  </div>
</div>

<div class="card">
  <div class="label">presets</div>
  <div class="presets" id="presets"></div>
</div>

<div class="card">
  <div class="label">color</div>
  <div class="swatches" id="swatches"></div>
  <div class="row">
    <input type="color" id="custom" value="#ffaa00" onchange="setColorHex(this.value)">
    <span class="label" style="min-width:auto;">custom</span>
  </div>
</div>

<div class="card status" id="status">
  loading… &nbsp;<a href="#" onclick="rediscover();return false;">rediscover</a>
</div>

<script>
const COLORS = [
  "#ff0000","#ff7700","#ffcc00","#7fff00","#00ff77",
  "#00ddff","#0066ff","#aa00ff","#ff00aa","#ffffff"
];
const swEl = document.getElementById("swatches");
COLORS.forEach(c => {
  const s = document.createElement("div");
  s.className = "swatch"; s.style.background = c;
  s.onclick = () => setColorHex(c);
  swEl.appendChild(s);
});

(async () => {
  const r = await fetch("/presets");
  const list = await r.json();
  const el = document.getElementById("presets");
  list.forEach(p => {
    const b = document.createElement("button");
    b.className = "preset";
    b.innerHTML = `<span class="em">${p.emoji}</span>${p.label}`;
    b.onclick = () => applyPreset(p.name);
    el.appendChild(b);
  });
})();

async function applyPreset(name) {
  await api("POST", "/preset", { name });
  refresh();
}

let power = false;
async function api(method, path, body) {
  const r = await fetch(path, {
    method, headers: {"Content-Type":"application/json"},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function refresh() {
  try {
    const j = await api("GET", "/status");
    const dps = j.dps || {};
    power = dps["20"] === true;
    const btn = document.getElementById("power");
    btn.textContent = power ? "ON" : "OFF";
    btn.className = "power " + (power ? "on" : "off");
    if (dps["22"] != null) {
      document.getElementById("bright").value = dps["22"];
      document.getElementById("bright-val").textContent = dps["22"];
    }
    if (dps["23"] != null) {
      document.getElementById("temp").value = dps["23"];
      document.getElementById("temp-val").textContent = dps["23"];
    }
    document.getElementById("status").innerHTML =
      `ip ${j.ip} · mode ${dps["21"] || "?"} &nbsp;&nbsp;` +
      `<a href="#" onclick="rediscover();return false;">rediscover</a>`;
  } catch (e) {
    document.getElementById("status").innerHTML =
      `error: ${e.message} &nbsp;&nbsp;` +
      `<a href="#" onclick="rediscover();return false;">rediscover</a>`;
  }
}

async function togglePower() { await api("POST", "/power", { on: !power }); refresh(); }
let bDeb, tDeb;
function onBright(v) {
  document.getElementById("bright-val").textContent = v;
  clearTimeout(bDeb); bDeb = setTimeout(() => api("POST", "/bright", { v: +v }), 200);
}
function onTemp(v) {
  document.getElementById("temp-val").textContent = v;
  clearTimeout(tDeb); tDeb = setTimeout(() => api("POST", "/temp", { v: +v }), 200);
}
async function setColorHex(hex) {
  const n = parseInt(hex.slice(1), 16);
  await api("POST", "/rgb", { r:(n>>16)&255, g:(n>>8)&255, b:n&255 });
  refresh();
}
async function rediscover() {
  document.getElementById("status").textContent = "scanning LAN…";
  try {
    const j = await api("POST", "/rediscover", {});
    setTimeout(refresh, 500);
  } catch (e) {
    document.getElementById("status").textContent = "scan failed: " + e.message;
  }
}

refresh();
setInterval(refresh, 5000);
</script>
</body></html>
"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a, **kw): pass  # silence access log

    def _send(self, code, body, ct="application/json"):
        if isinstance(body, str): body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        ln = int(self.headers.get("Content-Length", 0) or 0)
        return json.loads(self.rfile.read(ln) or b"{}")

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self._send(200, HTML, "text/html; charset=utf-8")
        elif self.path == "/status":
            try:
                s = device().status()
                self._send(200, json.dumps({**s, "ip": CFG["ip"]}))
            except Exception as e:
                self._send(500, json.dumps({"error": str(e), "ip": CFG["ip"]}))
        elif self.path == "/presets":
            self._send(200, json.dumps([
                {"name": k, "emoji": v["emoji"], "label": v["label"]}
                for k, v in PRESETS.items()
            ]))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        try:
            body = self._read_json()
            if self.path == "/rediscover":
                ip = rediscover()
                self._send(200 if ip else 404, json.dumps({"ip": ip}))
                return
            d = device()
            if self.path == "/power":
                d.set_value(20, bool(body.get("on")))
            elif self.path == "/bright":
                d.set_value("21", "white")
                d.set_value("22", int(body["v"]))
            elif self.path == "/temp":
                d.set_value("21", "white")
                d.set_value("23", int(body["v"]))
            elif self.path == "/rgb":
                hsv = rgb_to_tuya_hsv(int(body["r"]), int(body["g"]), int(body["b"]),
                                      brightness_pct=int(body.get("v", 100)))
                d.set_value("21", "colour")
                d.set_value("24", hsv)
            elif self.path == "/preset":
                name = body.get("name")
                if name not in PRESETS:
                    self._send(404, json.dumps({"error": "unknown preset"}))
                    return
                dps = dict(PRESETS[name]["dps"])
                # This lamp won't change DP 21 (mode) inside set_multiple_values
                # if other DPs are present — push it on its own first, then the rest.
                if "21" in dps:
                    d.set_value("21", dps.pop("21"))
                if "20" in dps:
                    d.set_value("20", dps.pop("20"))
                if dps:
                    d.set_multiple_values(dps)
            else:
                self._send(404, json.dumps({"error": "not found"}))
                return
            self._send(200, json.dumps({"ok": True}))
        except Exception as e:
            self._send(500, json.dumps({"error": str(e)}))


if __name__ == "__main__":
    print(f"dashboard: http://localhost:{PORT}/")
    print("(also reachable on your LAN via http://<mac-ip>:%d/)" % PORT)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
