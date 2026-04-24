# How we got the local_key

Quick recipe to extract a Tuya/Emax bulb's `local_key` without a Tuya cloud account, without flashing the bulb, and without rooting your phone.

Total time: ~1 hour.

## What you need

- Mac (works on Apple Silicon)
- Android Studio installed (for the emulator)
- The Emax APK ([apkpure.com](https://apkpure.com/emax-smart-home/com.Emax.Smart.Home/))
- Your existing Emax account credentials

## Steps

### 1. Find the bulb on your LAN

```bash
pip3 install --user --break-system-packages tinytuya
tinytuya scan
```

Note the **device id** (`bf...`) and **IP** for the next steps.

### 2. Make a rootable Android emulator

The Pixel default AVD is a Play Store image — not rootable. Clone it and swap to the AOSP image (which is rootable). Both images are arm64-v8a.

```bash
cd ~/.android/avd
cp -R Pixel_7.avd RootedAVD.avd
cp Pixel_7.ini RootedAVD.ini
sed -i '' 's|Pixel_7.avd|RootedAVD.avd|g' RootedAVD.ini
sed -i '' 's|google_apis_playstore|google_apis|g' RootedAVD.avd/config.ini
sed -i '' 's|Google Play|Google APIs|g' RootedAVD.avd/config.ini
rm -f RootedAVD.avd/userdata-qemu.img* RootedAVD.avd/snapshots.img
```

Boot it:

```bash
~/Library/Android/sdk/emulator/emulator -avd RootedAVD -writable-system &
adb wait-for-device
adb root          # should NOT say "production builds"
adb shell whoami  # should print 'root'
```

### 3. Install Emax + log in

```bash
adb install ~/Downloads/Emax\ Smart\ Home_*.apk
adb shell monkey -p com.Emax.Smart.Home -c android.intent.category.LAUNCHER 1
```

Log in via the emulator window with your existing credentials. Wait until the bulb appears in the device list.

### 4. Run Frida server in the emulator

```bash
pip3 install --user --break-system-packages frida-tools
FRIDA_VER=$(python3 -c 'import frida; print(frida.__version__)')
curl -sLo /tmp/frida-server.xz \
  "https://github.com/frida/frida/releases/download/${FRIDA_VER}/frida-server-${FRIDA_VER}-android-arm64.xz"
xz -df /tmp/frida-server.xz
adb push /tmp/frida-server /data/local/tmp/frida-server
adb shell chmod 755 /data/local/tmp/frida-server
adb shell "su 0 sh -c '/data/local/tmp/frida-server -D' &"
```

### 5. Memory-scan the app for your device id

Edit `scan_memory.js` and replace `TARGET` with your device id (from step 1). Then:

```bash
python3 run_frida.py scan_memory.js 30 > scan.log
```

Open `scan.log`. Search for your device id — it'll appear hundreds of times. Look for the hit near the strings `EMAX...` / `images.tuyaeu.com` / lat/lon coordinates. The **16-character ASCII string** sitting between latitude and longitude is your `local_key`.

Example (your bulb's data):
```
...60.19......'51S]fM(svRsIa$C...24.96......
        lat   ↑ local_key (16 chars) ↑   lon
```

### 6. Verify

```bash
python3 -c "
import tinytuya, json
d = tinytuya.OutletDevice('YOUR_DEV_ID', 'YOUR_IP', 'YOUR_KEY', version=3.3)
print(json.dumps(d.status(), indent=2))
"
```

If you get a `dps` response back, you have it. Save the key into `../lamp.json`.

## Why this works

The Tuya app keeps the local_key in encrypted MMKV storage on disk, but **at runtime it's plaintext in the app's heap** while the device list is loaded. We can't decrypt the on-disk store (key is in Android KeyStore + obfuscated), but we don't have to — Frida + a memory scan around the known device id finds it directly.

## Cleanup after extraction

You can delete `RootedAVD` (Android Studio → Device Manager) and uninstall the Emax APK. Daily control no longer needs any of it.
