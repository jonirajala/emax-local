// Memory scan: find every occurrence of the device ID in the app's heap,
// dump 600 bytes around each match. The local_key is stored adjacent to
// devId in DeviceBean / JSON / Map structures.

var TARGET = "bfb4c69574f2d58133wqff";
var pattern = "";
for (var i = 0; i < TARGET.length; i++) {
    var hex = TARGET.charCodeAt(i).toString(16).padStart(2, "0");
    pattern += hex + " ";
}
pattern = pattern.trim();

console.log("[+] Scanning all RW memory for device ID ASCII bytes...");
console.log("[+] Pattern: " + pattern);

var hits = 0;
var ranges = Process.enumerateRanges({ protection: "rw-", coalesce: true });
console.log("[+] " + ranges.length + " RW ranges to scan");

ranges.forEach(function (r) {
    try {
        Memory.scanSync(r.base, r.size, pattern).forEach(function (m) {
            hits++;
            var start = m.address.sub(150);
            var size = 600;
            try {
                var bytes = start.readByteArray(size);
                var view = new Uint8Array(bytes);
                // Build printable string
                var s = "";
                for (var i = 0; i < view.length; i++) {
                    var c = view[i];
                    s += (c >= 32 && c < 127) ? String.fromCharCode(c) : ".";
                }
                console.log("\n========== HIT " + hits + " at " + m.address + " ==========");
                console.log(s);
                console.log("==========================================\n");
            } catch (e) {
                console.log("read err at " + m.address + ": " + e);
            }
        });
    } catch (e) { /* range went away */ }
});

console.log("[+] Done. Total hits: " + hits);
