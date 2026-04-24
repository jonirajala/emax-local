#!/usr/bin/env python3
"""
Tuya EZ-mode (smartconfig) broadcaster.

Adapted from ct-Open-Source/tuya-convert (kueblc, 2019).
- Original used pycryptodome; this version uses `cryptography` (already installed).
- Original bound to a tuya-convert-served AP (10.42.42.1); this version binds to
  whatever IP your Mac has on its current WiFi (auto-detected).

Use case: Mac is on home WiFi. Lamp is in fast-blink EZ-mode (factory reset).
We broadcast the WiFi credentials encoded as UDP packet sizes; the lamp's WiFi
chip sniffs the air and decodes them, then joins the named network.

Usage:
  /usr/bin/python3 smartconfig.py --ssid TP-Link_CE0A --passwd 11670582
"""

import argparse, socket, sys, time, subprocess
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


# ---------- CRC (from kueblc/tuya-convert) ----------

def crc_8_byte(b):
    r = 0
    for _ in range(8):
        if (r ^ b) & 1:
            r ^= 0x18
            r >>= 1
            r |= 0x80
        else:
            r >>= 1
        b >>= 1
    return r


def crc_8(a):
    r = 0
    for b in a:
        r = crc_8_byte(r ^ b)
    return r


CRC32_TABLE = [
    0, 1996959894, -301047508, -1727442502, 124634137, 1886057615, -379345611, -1637575261,
    249268274, 2044508324, -522852066, -1747789432, 162941995, 2125561021, -407360249, -1866523247,
    498536548, 1789927666, -205950648, -2067906082, 450548861, 1843258603, -187386543, -2083289657,
    325883990, 1684777152, -43845254, -1973040660, 335633487, 1661365465, -99664541, -1928851979,
    997073096, 1281953886, -715111964, -1570279054, 1006888145, 1258607687, -770865667, -1526024853,
    901097722, 1119000684, -608450090, -1396901568, 853044451, 1172266101, -589951537, -1412350631,
    651767980, 1373503546, -925412992, -1076862698, 565507253, 1454621731, -809855591, -1195530993,
    671266974, 1594198024, -972236366, -1324619484, 795835527, 1483230225, -1050600021, -1234817731,
    1994146192, 31158534, -1731059524, -271249366, 1907459465, 112637215, -1614814043, -390540237,
    2013776290, 251722036, -1777751922, -519137256, 2137656763, 141376813, -1855689577, -429695999,
    1802195444, 476864866, -2056965928, -228458418, 1812370925, 453092731, -2113342271, -183516073,
    1706088902, 314042704, -1950435094, -54949764, 1658658271, 366619977, -1932296973, -69972891,
    1303535960, 984961486, -1547960204, -725929758, 1256170817, 1037604311, -1529756563, -740887301,
    1131014506, 879679996, -1385723834, -631195440, 1141124467, 855842277, -1442165665, -586318647,
    1342533948, 654459306, -1106571248, -921952122, 1466479909, 544179635, -1184443383, -832445281,
    1591671054, 702138776, -1328506846, -942167884, 1504918807, 783551873, -1212326853, -1061524307,
    -306674912, -1698712650, 62317068, 1957810842, -355121351, -1647151185, 81470997, 1943803523,
    -480048366, -1805370492, 225274430, 2053790376, -468791541, -1828061283, 167816743, 2097651377,
    -267414716, -2029476910, 503444072, 1762050814, -144550051, -2140837941, 426522225, 1852507879,
    -19653770, -1982649376, 282753626, 1742555852, -105259153, -1900089351, 397917763, 1622183637,
    -690576408, -1580100738, 953729732, 1340076626, -776247311, -1497606297, 1068828381, 1219638859,
    -670225446, -1358292148, 906185462, 1090812512, -547295293, -1469587627, 829329135, 1181335161,
    -882789492, -1134132454, 628085408, 1382605366, -871598187, -1156888829, 570562233, 1426400815,
    -977650754, -1296233688, 733239954, 1555261956, -1026031705, -1244606671, 752459403, 1541320221,
    -1687895376, -328994266, 1969922972, 40735498, -1677130071, -351390145, 1913087877, 83908371,
    -1782625662, -491226604, 2075208622, 213261112, -1831694693, -438977011, 2094854071, 198958881,
    -2032938284, -237706686, 1759359992, 534414190, -2118248755, -155638181, 1873836001, 414664567,
    -2012718362, -15766928, 1711684554, 285281116, -1889165569, -127750551, 1634467795, 376229701,
    -1609899400, -686959890, 1308918612, 956543938, -1486412191, -799009033, 1231636301, 1047427035,
    -1362007478, -640263460, 1088359270, 936918000, -1447252397, -558129467, 1202900863, 817233897,
    -1111625188, -893730166, 1404277552, 615818150, -1160759803, -841546093, 1423857449, 601450431,
    -1285129682, -1000256840, 1567103746, 711928724, -1274298825, -1022587231, 1510334235, 755167117,
]


def crc_32(a):
    r = -1
    for b in a:
        r = ((r & 0xFFFFFFFF) >> 8) ^ CRC32_TABLE[(r ^ b) & 255]
    return r ^ -1


# ---------- Broadcast encoding ----------

BROADCAST_HEAD = [1, 3, 6, 10]


def encode_broadcast_body(password, ssid, token_group):
    r = []
    r.append(len(password))
    r.extend(ord(c) for c in password)
    r.append(len(token_group))
    r.extend(ord(c) for c in token_group)
    r.extend(ord(c) for c in ssid)

    e = []
    length = len(r)
    length_crc = crc_8([length])
    e.append((length >> 4) | 16)
    e.append((length & 0xF) | 32)
    e.append((length_crc >> 4) | 48)
    e.append((length_crc & 0xF) | 64)

    sequence = 0
    i = 0
    for i in range(0, length, 4):
        group = [sequence]
        group.extend(r[i:i + 4])
        group.extend([0] * (5 - len(group)))
        group_crc = crc_8(group)
        e.append((group_crc & 0x7F) | 128)
        e.append(sequence | 128)
        e.extend((b | 256) for b in r[i:i + 4])
        sequence += 1
    e.extend([256] * (length - i))
    return e


# ---------- Multicast encoding ----------

MULTICAST_AES_KEY = b"a3c6794oiu876t54"


def aes_ecb_pad_zero(data_str):
    """ECB-AES with zero-padding to 16-byte blocks (matches upstream behavior)."""
    data = data_str.encode()
    pad = (16 - (len(data) % 16)) % 16
    padded = data + b"\x00" * pad
    enc = Cipher(algorithms.AES(MULTICAST_AES_KEY), modes.ECB()).encryptor()
    return enc.update(padded) + enc.finalize()


def encode_pw(pw):
    r = []
    pw_bytes = [ord(c) for c in pw]
    encrypted_pw = aes_ecb_pad_zero(pw)
    crc = crc_32(pw_bytes)
    r.append(len(pw))
    r.append(len(pw))
    r.extend((crc >> i) & 255 for i in range(0, 32, 8))
    r.extend(encrypted_pw)
    return r


def encode_plain(s):
    r = []
    s_bytes = [ord(c) for c in s]
    crc = crc_32(s_bytes)
    r.append(len(s))
    r.append(len(s))
    r.extend((crc >> i) & 255 for i in range(0, 32, 8))
    r.extend(s_bytes)
    return r


def bytes_to_ips(data, sequence):
    if len(data) & 1:
        data = list(data) + [0]
    r = []
    for i in range(0, len(data), 2):
        r.append(f"226.{sequence}.{data[i + 1]}.{data[i]}")
        sequence += 1
    return r


MULTICAST_HEAD = bytes_to_ips([ord(c) for c in "TYST01"], 120)


def encode_multicast_body(password, ssid, token_group):
    r = []
    r.extend(bytes_to_ips(encode_plain(ssid), 64))
    r.extend(bytes_to_ips(encode_pw(password), 0))
    r.extend(bytes_to_ips(encode_plain(token_group), 32))
    return r


# ---------- Sender ----------

class Broadcaster:
    def __init__(self, bind_addr, gap=0.005):
        self.gap = gap
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        try:
            self.s.bind((bind_addr, 0))
        except OSError as e:
            raise SystemExit(f"Could not bind to {bind_addr}: {e}\n"
                             f"Make sure that's your Mac's WiFi IP.")

    def send_broadcast(self, data):
        for length in data:
            self.s.sendto(b"\x00" * length, ("255.255.255.255", 30011))
            time.sleep(self.gap)

    def send_multicast(self, data):
        for ip in data:
            self.s.sendto(b"\x00", (ip, 30012))
            time.sleep(self.gap)


def get_iface_ip(iface="en0"):
    try:
        out = subprocess.check_output(["ipconfig", "getifaddr", iface], text=True).strip()
        return out or None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ssid", required=True)
    ap.add_argument("--passwd", required=True)
    ap.add_argument("--region", default="AY")
    ap.add_argument("--token", default="00000000",
                    help="8-char dummy activation token (any value)")
    ap.add_argument("--secret", default="0101", help="4-char secret (any value)")
    ap.add_argument("--bind", default=None,
                    help="IP to bind from (defaults to en0's IP)")
    ap.add_argument("--head-iters", type=int, default=40,
                    help="Header iteration count (upstream: 143)")
    ap.add_argument("--body-iters", type=int, default=10,
                    help="Body iteration count (upstream: 30)")
    args = ap.parse_args()

    bind_addr = args.bind or get_iface_ip("en0")
    if not bind_addr:
        print("ERROR: couldn't determine en0 IP. Are you on WiFi?", file=sys.stderr)
        sys.exit(1)
    print(f"[+] Binding to {bind_addr}")
    print(f"[+] Broadcasting credentials for SSID={args.ssid!r}")

    sock = Broadcaster(bind_addr)
    token_group = args.region + args.token + args.secret
    bbody = encode_broadcast_body(args.passwd, args.ssid, token_group)
    mbody = encode_multicast_body(args.passwd, args.ssid, token_group)

    print(f"[+] Sending header for {args.head_iters} iterations...")
    for _ in range(args.head_iters):
        sock.send_multicast(MULTICAST_HEAD)
        sock.send_broadcast(BROADCAST_HEAD)

    print(f"[+] Sending body for {args.body_iters} iterations...")
    for i in range(args.body_iters):
        print(f"  iter {i + 1}/{args.body_iters}", flush=True)
        sock.send_multicast(MULTICAST_HEAD)
        sock.send_multicast(mbody)
        sock.send_broadcast(bbody)

    print("[+] Done broadcasting. The lamp should join the network within ~30s.")
    print("[+] Watch with: tinytuya scan   (or: arp -a -n | grep '10:d5:61')")


if __name__ == "__main__":
    main()
