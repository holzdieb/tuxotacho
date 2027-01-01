# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Demo driver card "Mustermann, Max" with invented data (Smart-Tacho 2 layout).

Eight weeks of goods transport tours through Germany and the Netherlands, GNSS positions,
border crossings, two trucks, one roadside check and a handful of typical infringements.
Used for screenshots and as an example file:

    python3 tests/demo.py examples/
"""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from builder import aci, bcd2, name, tr, vreg  # noqa: E402

UTC = timezone.utc
D, NL = 0x0D, 0x26
DOWNLOAD = datetime(2026, 12, 17, 16, 30, tzinfo=UTC)
FILE_NAME = "C_20261217_1630_M_Mustermann_DF00001234567800.ddd"

CITY = {
    "Kassel": (51.3127, 9.4797), "Hamburg": (53.5511, 9.9937), "Hannover": (52.3759, 9.7320),
    "Köln": (50.9375, 6.9603), "Frankfurt": (50.1109, 8.6821), "Nürnberg": (49.4521, 11.0767),
    "München": (48.1351, 11.5820), "Bremen": (53.0793, 8.8017), "Dortmund": (51.5136, 7.4653),
    "Rotterdam": (51.9244, 4.4777), "Venlo": (51.3704, 6.1724), "Erfurt": (50.9848, 11.0299),
    "Leipzig": (51.3397, 12.3731), "Würzburg": (49.7913, 9.9534), "Mannheim": (49.4875, 8.4660),
}
BORDER = (51.3550, 6.2300)   # A61/A74 near Venlo

# one week = five tours (start, destination); the truck stays overnight at the destination
WEEKS = [
    [("Kassel", "Hamburg"), ("Hamburg", "Bremen"), ("Bremen", "Dortmund"), ("Dortmund", "Frankfurt"),
     ("Frankfurt", "Kassel")],
    [("Kassel", "München"), ("München", "Nürnberg"), ("Nürnberg", "Leipzig"), ("Leipzig", "Hannover"),
     ("Hannover", "Kassel")],
    [("Kassel", "Köln"), ("Köln", "Rotterdam"), ("Rotterdam", "Dortmund"), ("Dortmund", "Würzburg"),
     ("Würzburg", "Kassel")],
    [("Kassel", "Hamburg"), ("Hamburg", "Hannover"), ("Hannover", "Mannheim"), ("Mannheim", "Erfurt"),
     ("Erfurt", "Kassel")],
    [("Kassel", "Rotterdam"), ("Rotterdam", "Venlo"), ("Venlo", "Nürnberg"), ("Nürnberg", "Frankfurt"),
     ("Frankfurt", "Kassel")],
    [("Kassel", "Leipzig"), ("Leipzig", "München"), ("München", "Würzburg"), ("Würzburg", "Bremen"),
     ("Bremen", "Kassel")],
    [("Kassel", "Dortmund"), ("Dortmund", "Venlo"), ("Venlo", "Hamburg"), ("Hamburg", "Erfurt"),
     ("Erfurt", "Kassel")],
    [("Kassel", "Frankfurt"), ("Frankfurt", "München"), ("München", "Hannover"), ("Hannover", "Kassel")],
]
# (week, weekday) -> special case that produces a typical infringement
SPECIAL = {(2, 2): "long_stint", (4, 3): "long_day", (5, 0): "late", (5, 1): "short_rest", (6, 0): "ten", (6, 1): "ten",
           (6, 2): "ten"}


def tour_plan(rng: random.Random, kind: str | None) -> list[tuple[str, float]]:
    """Activities of one shift: L=drive A=work B=availability R=break."""
    a = [("A", rng.choice((0.25, 0.25, 0.5)))]
    first = 5.6 if kind == "long_stint" else rng.uniform(3.3, 4.2)
    a += [("L", first), ("R", 0.75), ("A", rng.uniform(0.3, 0.8)), ("L", rng.uniform(2.2, 3.3))]
    if kind == "last":
        return a + [("A", 0.25)]
    if rng.random() < 0.4:
        a += [("B", rng.uniform(0.3, 0.8))]
    a += [("R", 0.25), ("A", 0.2), ("R", 0.5)] if rng.random() < 0.3 else [("R", 0.75)]
    a += [("L", rng.uniform(0.6, 1.3))]
    if kind in ("long_day", "ten"):
        drive = sum(h for x, h in a if x == "L")
        a[-1] = ("L", a[-1][1] + (10.6 if kind == "long_day" else 9.8) - drive)
    a += [("A", rng.uniform(0.25, 0.5))]
    if kind == "load_pause":
        # typical operating error: the driver switches to "break" while the truck is loaded/unloaded
        a[0] = ("A", 0.25)
        a.insert(1, ("r", 0.5))
        a.insert(2, ("A", 0.25))
        a[-1] = ("A", 0.25)
        a += [("u", 0.6), ("A", 0.3)]
    return a


def build_intervals():
    rng = random.Random(4711)
    m = {"R": 0, "B": 1, "A": 2, "L": 3, "r": 0, "u": 0}
    first_monday = DOWNLOAD - timedelta(days=DOWNLOAD.weekday() + 7 * (len(WEEKS) - 1))
    first_monday = first_monday.replace(hour=0, minute=0, second=0, microsecond=0)
    t = first_monday - timedelta(days=2)       # weekend rest before the first week
    out = []
    shifts = []
    for w, week in enumerate(WEEKS):
        monday = first_monday + timedelta(weeks=w)
        for d, (src, dst) in enumerate(week):
            kind = SPECIAL.get((w, d)) or ("load_pause" if (w * 5 + d) % 7 == 3 else None)
            if w == len(WEEKS) - 1 and d == len(week) - 1:
                kind = "last"
            day = monday + timedelta(days=d)
            start = day + timedelta(hours=4, minutes=rng.choice((0, 15, 30, 45, 60, 90)))
            if kind == "late":
                start = day + timedelta(hours=9, minutes=30)
            if kind == "short_rest":
                start = t + timedelta(hours=8, minutes=15)
            if start < t + timedelta(hours=11) and kind != "short_rest":
                start = t + timedelta(hours=11, minutes=15)
            out.append((t, start, 0))
            t = start
            shift = {"start": start, "src": src, "dst": dst, "parts": [], "loads": []}
            for act, h in tour_plan(rng, kind):
                e = t + timedelta(minutes=round(h * 60))
                if act in "ru":
                    shift["loads"].append((t + timedelta(minutes=5), 1 if act == "r" else 2))
                out.append((t, e, m[act]))
                shift["parts"].append((t, e, m[act]))
                t = e
            shift["end"] = t
            if not shift["loads"]:
                # loaded at the start, unloaded at the end of the tour (while working)
                works = [p for p in shift["parts"] if p[2] == 2]
                shift["loads"] = [(works[0][0] + timedelta(minutes=5), 1), (works[-1][0] + timedelta(minutes=5), 2)]
            shifts.append(shift)
            if t >= DOWNLOAD - timedelta(hours=1):
                break
    if t < DOWNLOAD:
        out.append((t, DOWNLOAD, 0))
    return out, shifts


def coord(v: float) -> bytes:
    deg = int(abs(v))
    minutes = (abs(v) - deg) * 60
    raw = deg * 1000 + round(minutes * 10)
    return (raw if v >= 0 else -raw).to_bytes(3, "big", signed=True)


def gnss(t: datetime, lat: float, lon: float) -> bytes:
    return tr(t) + bytes([2]) + coord(lat) + coord(lon)


def route(src: str, dst: str) -> list[tuple[float, float]]:
    pts = [CITY[src]]
    if "Rotterdam" in (src, dst) or "Venlo" in (src, dst):
        if dst in ("Rotterdam", "Venlo"):
            pts.append(BORDER)
        elif src in ("Rotterdam",):
            pts.append(BORDER)
    pts.append(CITY[dst])
    return pts


def along(pts, f: float) -> tuple[float, float]:
    seg = len(pts) - 1
    i = min(int(f * seg), seg - 1)
    g = f * seg - i
    (a1, o1), (a2, o2) = pts[i], pts[i + 1]
    return a1 + (a2 - a1) * g, o1 + (o2 - o1) * g


def day_records(intervals, km_by_day):
    days = []
    d = intervals[0][0].replace(hour=0, minute=0)
    while d < intervals[-1][1]:
        days.append(d)
        d += timedelta(days=1)
    buf, prev, newest = bytearray(), 0, 0
    for i, d in enumerate(days):
        end = d + timedelta(days=1)
        ch, cur = [], d
        for s, e, a in intervals:
            if e <= d or s >= end:
                continue
            s2 = max(s, d)
            if not ch or (ch[-1] >> 11) & 3 != a:
                ch.append(aci(int((s2 - d).total_seconds() // 60), a))
            cur = min(e, end)
        if cur < end:
            ch.append(aci(int((cur - d).total_seconds() // 60), 0, p=1))
        rec_len = 12 + 2 * len(ch)
        rec = prev.to_bytes(2, "big") + rec_len.to_bytes(2, "big") + tr(d) + bcd2(310 + i) + \
            km_by_day.get(d.date(), 0).to_bytes(2, "big") + b"".join(c.to_bytes(2, "big") for c in ch)
        newest = len(buf)
        buf += rec
        prev = rec_len
    return newest, bytes(buf)


def demo_card() -> bytes:
    intervals, shifts = build_intervals()
    out = bytearray()

    def tlv(fid, gen, val):
        app = 0 if gen == 1 else 2
        out.extend(fid.to_bytes(2, "big") + bytes([app]) + len(val).to_bytes(2, "big") + val)
        if fid not in (0x0002, 0x0005, 0xC100, 0xC108, 0xC101, 0xC109, 0x0501, 0x0525):
            sig = 128 if gen == 1 else 64
            out.extend(fid.to_bytes(2, "big") + bytes([app + 1]) + sig.to_bytes(2, "big") + bytes(sig))

    trucks = [("MU-ST 4711", "WDB9634031L123456"), ("MU-ST 815", "WMA06XZZ7KM654321")]
    odo = {trucks[0][0]: 412_380, trucks[1][0]: 268_904}
    km_by_day, vehicles, places, gps, borders, loads = {}, [], [], [], [], []
    controls = []
    for n, s in enumerate(shifts):
        reg, vin = trucks[(n // 5) % 2 if n < 30 else 1]
        drive_h = sum((e - b).total_seconds() for b, e, a in s["parts"] if a == 3) / 3600
        km = round(drive_h * random.Random(n).uniform(66, 74))
        km_by_day[s["start"].date()] = km_by_day.get(s["start"].date(), 0) + km
        o0 = odo[reg]
        odo[reg] += km
        if vehicles and vehicles[-1]["reg"] == reg:
            vehicles[-1].update(o1=odo[reg], last=s["end"])
        else:
            vehicles.append({"reg": reg, "vin": vin, "o0": o0, "o1": odo[reg], "first": s["start"], "last": s["end"]})
        pts = route(s["src"], s["dst"])
        nat0 = NL if s["src"] in ("Rotterdam", "Venlo") else D
        nat1 = NL if s["dst"] in ("Rotterdam", "Venlo") else D
        for t, op in s["loads"]:
            loads.append((t, op, pts[0] if op == 1 else pts[-1], o0 if op == 1 else odo[reg]))
        places.append((s["start"], 0, nat0, o0, pts[0]))
        places.append((s["end"], 1, nat1, odo[reg], pts[-1]))
        driven = 0.0
        for b, e, a in s["parts"]:
            if a != 3:
                continue
            t = b
            while t < e:
                step = min(e, t + timedelta(minutes=15))
                before = driven
                driven += (step - t).total_seconds() / 3600
                if int(driven // 3) > int(before // 3):
                    lat, lon = along(pts, min(1.0, driven / drive_h))
                    gps.append((step, lat, lon, o0 + round(km * driven / drive_h)))
                t = step
        if nat0 != nat1:
            mid = s["parts"][1][0] + timedelta(hours=1.6)
            borders.append((mid, nat0, nat1, o0 + round(km * 0.45)))
        if n == 22:
            controls.append((s["parts"][2][0] + timedelta(minutes=10), reg))

    tlv(0x0002, 1, bytes([0]) + b"\x00\x0a\x2b\x3c" + b"\x05\x26" + b"\x0b\x40" + b"e1234567" + b"\x40" +
        b"DE" + b"\x00\x01" + b"\x00" + b"\x00\x00")
    tlv(0x0005, 1, b"\x01\x02\x03\x04\x05\x06\x07\x08")
    act_len = 13776
    for gen in (1, 2):
        if gen == 1:
            tlv(0x0501, 1, bytes([1]) + b"\x00\x01" + bytes([12, 24]) + act_len.to_bytes(2, "big") +
                (84).to_bytes(2, "big") + bytes([112]))
        else:
            tlv(0x0501, 2, bytes([1]) + b"\x01\x01" + bytes([12, 24]) + act_len.to_bytes(2, "big") +
                (84).to_bytes(2, "big") + (112).to_bytes(2, "big") + (252).to_bytes(2, "big") +
                (56).to_bytes(2, "big") + (200).to_bytes(2, "big"))
            tlv(0x0525, 2, (10).to_bytes(2, "big") + (1120).to_bytes(2, "big") + (1624).to_bytes(2, "big") +
                (336).to_bytes(2, "big") + (0).to_bytes(2, "big"))
        ident = (bytes([D]) + b"DF00001234567800" + name("Landratsamt Musterstadt") +
                 tr(datetime(2025, 3, 3, tzinfo=UTC)) + tr(datetime(2025, 3, 10, tzinfo=UTC)) +
                 tr(datetime(2030, 3, 9, tzinfo=UTC)) + name("Mustermann") + name("Max") +
                 b"\x19\x85\x03\x14" + b"de")
        tlv(0x0520, gen, ident)
        n_types = 6 if gen == 1 else 11
        ev = bytearray(n_types * 12 * 24)
        t_ev = shifts[9]["parts"][1][0] + timedelta(minutes=3)
        ev[0:24] = bytes([0x05]) + tr(t_ev) + tr(t_ev + timedelta(minutes=1)) + vreg(D, trucks[1][0])
        ev[3 * 12 * 24:3 * 12 * 24 + 24] = bytes([0x07]) + tr(t_ev + timedelta(days=15)) + \
            tr(t_ev + timedelta(days=15, minutes=2)) + vreg(D, trucks[0][0])
        tlv(0x0502, gen, bytes(ev))
        flt = bytearray(2 * 24 * 24)
        t_f = shifts[17]["start"] + timedelta(minutes=40)
        flt[0:24] = bytes([0x30]) + tr(t_f) + tr(t_f + timedelta(minutes=4)) + vreg(D, trucks[1][0])
        tlv(0x0503, gen, bytes(flt))
        newest, buf = day_records(intervals, km_by_day)
        tlv(0x0504, gen, (0).to_bytes(2, "big") + newest.to_bytes(2, "big") + buf.ljust(act_len, b"\x00"))
        size = 31 if gen == 1 else 48
        veh = b""
        for v in vehicles:
            r = (v["o0"].to_bytes(3, "big") + v["o1"].to_bytes(3, "big") + tr(v["first"]) + tr(v["last"]) +
                 vreg(D, v["reg"]) + b"\x00\x01")
            if gen == 2:
                r += v["vin"].encode()
            veh += r
        tlv(0x0505, gen, (len(vehicles) - 1).to_bytes(2, "big") + veh.ljust(84 * size, b"\x00"))
        pl = b""
        for t, entry, nat, o, (lat, lon) in places:
            r = tr(t) + bytes([entry, nat, 0]) + o.to_bytes(3, "big")
            if gen == 2:
                r += gnss(t, lat, lon)
            pl += r
        if gen == 1:
            tlv(0x0506, 1, bytes([min(len(places), 112) - 1]) + pl[-112 * 10:].ljust(112 * 10, b"\x00"))
        else:
            tlv(0x0506, 2, (len(places) - 1).to_bytes(2, "big") + pl.ljust(112 * 21, b"\x00"))
        tlv(0x0507, gen, tr(DOWNLOAD - timedelta(minutes=20)) + vreg(D, trucks[1][0]))
        ct, creg = controls[0]
        tlv(0x0508, gen, bytes([0x38]) + tr(ct) + bytes([0x03, D]) + b"D000000ABC123401" + vreg(D, creg) +
            bytes(8))
        tlv(0x050E, gen, tr(datetime(2026, 11, 19, 15, 42, tzinfo=UTC)))
        tlv(0x0521, gen, name("Landratsamt Musterstadt") + bytes([D]) + b"MUSTER0815X".ljust(16, b" "))
        tlv(0x0522, gen, (b"" if gen == 1 else (0).to_bytes(2, "big")) + bytes(56 * 5))
        if gen == 2:
            tlv(0x0523, 2, (0).to_bytes(2, "big") + (tr(shifts[0]["start"]) + bytes([0x21, 1]) + b"0403").ljust(
                200 * 10, b"\x00"))
            g = b"".join(gnss(t, lat, lon) + o.to_bytes(3, "big") for t, lat, lon, o in gps)
            tlv(0x0524, 2, (len(gps) - 1).to_bytes(2, "big") + g.ljust(252 * 18, b"\x00"))
            bc = b"".join(bytes([a, b]) + tr(t) + bytes([2]) + coord(BORDER[0]) + coord(BORDER[1]) + b"\x01" +
                          o.to_bytes(3, "big") for t, a, b, o in borders)
            tlv(0x0528, 2, (len(borders) - 1).to_bytes(2, "big") + bc.ljust(1120 * 17, b"\x00"))
            lu = b"".join(tr(t) + bytes([op]) + tr(t) + bytes([2]) + coord(lat) + coord(lon) + b"\x01" +
                          o.to_bytes(3, "big") for t, op, (lat, lon), o in loads[-1624:])
            tlv(0x0529, 2, (min(len(loads), 1624) - 1).to_bytes(2, "big") + lu.ljust(1624 * 20, b"\x00"))
    return bytes(out)


def long_version(weeks: int, download: datetime):
    """Same driver over more weeks (whole months, e.g. for the minimum wage screenshots)."""
    global DOWNLOAD, FILE_NAME, WEEKS
    DOWNLOAD = download
    FILE_NAME = f"C_{download:%Y%m%d_%H%M}_M_Mustermann_DF00001234567800.ddd"
    WEEKS = [WEEKS[i % (len(WEEKS) - 1)] for i in range(weeks - 1)] + [WEEKS[-1]]


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    target.mkdir(parents=True, exist_ok=True)
    if "--long" in sys.argv:
        # end of August 2026 to the end of the year, downloaded on 4 January 2027
        long_version(19, datetime(2027, 1, 4, 15, 0, tzinfo=UTC))
    p = target / FILE_NAME
    p.write_bytes(demo_card())
    print(p)
