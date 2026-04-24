#!/usr/bin/env python3
"""Run a Frida script against the Emax app and print all messages."""
import sys, time, frida

PKG = "com.Emax.Smart.Home"
script_path = sys.argv[1] if len(sys.argv) > 1 else "scan_memory.js"
duration = float(sys.argv[2]) if len(sys.argv) > 2 else 30

def on_message(message, data):
    if message["type"] == "send":
        print("[send]", message["payload"], flush=True)
    elif message["type"] == "error":
        print("[err]", message.get("description", message), flush=True)
    elif message["type"] == "log":
        print(message.get("payload", ""), flush=True)

device = frida.get_usb_device()
print(f"[+] Device: {device.name}", flush=True)

# Find the app process
procs = [p for p in device.enumerate_processes() if p.name in (PKG, "Emax Smart Home")]
if not procs:
    print(f"ERROR: {PKG} is not running", file=sys.stderr)
    sys.exit(1)
target = procs[0]
print(f"[+] Attaching to PID {target.pid} ({target.name})", flush=True)

session = device.attach(target.pid)
src = open(script_path).read()
script = session.create_script(src, runtime="v8")
script.on("message", on_message)
script.load()

print(f"[+] Script loaded. Running for {duration}s...", flush=True)
time.sleep(duration)
print("[+] Done", flush=True)
session.detach()
