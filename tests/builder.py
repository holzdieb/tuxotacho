# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds synthetic driver card and VU download files for tests and demos."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def tr(t: datetime | None) -> bytes:
    return (0 if t is None else int(t.timestamp())).to_bytes(4, "big")


def name(s: str, n: int = 36) -> bytes:
    return bytes([1]) + s.encode("latin-1").ljust(n - 1, b" ")


def vreg(nation: int, number: str) -> bytes:
    return bytes([nation]) + name(number, 14)


def fcn(ctype: int, nation: int, number: str) -> bytes:
    return bytes([ctype, nation]) + number.encode().ljust(16, b" ")


def bcd2(v: int) -> bytes:
    s = f"{v:04d}"
    return bytes([int(s[0]) << 4 | int(s[1]), int(s[2]) << 4 | int(s[3])])


def aci(minute: int, act: int, slot: int = 0, crew: int = 0, p: int = 0) -> int:
    return (slot << 15) | (crew << 14) | (p << 13) | (act << 11) | minute


def day_changes(intervals, day: datetime):
    """intervals: list of (start_dt, end_dt, activity); returns ActivityChangeInfo list for `day`."""
    day_end = day + timedelta(days=1)
    changes = []
    cur = day
    for s, e, a in intervals:
        if e <= day or s >= day_end:
            continue
        s2, e2 = max(s, day), min(e, day_end)
        if s2 > cur:
            changes.append(aci(int((cur - day).total_seconds() // 60), 0, p=1, crew=0))  # unknown
        changes.append(aci(int((s2 - day).total_seconds() // 60), a))
        cur = e2
    if cur < day_end:
        changes.append(aci(int((cur - day).total_seconds() // 60), 0, p=1))
    if not changes:
        changes.append(aci(0, 0, p=1))
    return changes


def schedule(start: datetime, plan: list[tuple[str, float]]):
    """plan: list of (activity letter, hours). L=drive A=work B=avail R=rest."""
    m = {"R": 0, "B": 1, "A": 2, "L": 3}
    t = start
    out = []
    for a, h in plan:
        e = t + timedelta(minutes=round(h * 60))
        out.append((t, e, m[a]))
        t = e
    return out


def card_file(intervals, surname="Mustermann", first="Max", card_no="DF00000012345601",
              last_download: datetime | None = None, gen2: bool = False,
              expiry: datetime | None = None) -> bytes:
    out = bytearray()

    def tlv(fid, app, val):
        out.extend(fid.to_bytes(2, "big") + bytes([app]) + len(val).to_bytes(2, "big") + val)
        if app in (0, 2) and fid not in (0x0002, 0x0005, 0xC100, 0xC108):
            out.extend(fid.to_bytes(2, "big") + bytes([app + 1]) + (128).to_bytes(2, "big") + b"\x00" * 128)

    tlv(0x0002, 0, bytes([0]) + b"\x00\x00\x00\x01" + b"\x01\x24" + b"\x01\x40" + b"e1234567" + b"\x40" +
        b"DE" + b"\x00\x01" + b"\x00" + b"\x00\x00")
    tlv(0x0005, 0, b"\x01\x02\x03\x04\x05\x06\x07\x08")
    tlv(0xC100, 0, b"\x00" * 194)
    tlv(0xC108, 0, b"\x00" * 194)
    act_len = 13776
    app = bytes([1]) + b"\x00\x01" + bytes([12, 24]) + act_len.to_bytes(2, "big") + (84).to_bytes(2, "big") + bytes([112])
    tlv(0x0501, 0, app)
    ident = (bytes([0x0D]) + card_no.encode() + name("KBA Flensburg") + tr(datetime(2022, 1, 1, tzinfo=UTC)) +
             tr(datetime(2022, 1, 1, tzinfo=UTC)) + tr(expiry or datetime(2027, 1, 1, tzinfo=UTC)) +
             name(surname) + name(first) + b"\x19\x80\x05\x17" + b"de")
    tlv(0x0520, 0, ident)
    # events: 6 types x 12 records x 24 bytes, one "driving without card" event
    ev = bytearray(6 * 12 * 24)
    if intervals:
        t0 = intervals[0][0]
        ev[0:24] = bytes([0x04]) + tr(t0) + tr(t0 + timedelta(minutes=5)) + vreg(0x0D, "B-XY 123")
    tlv(0x0502, 0, bytes(ev))
    tlv(0x0503, 0, bytes(2 * 24 * 24))
    # activity: cyclic buffer
    days = []
    if intervals:
        d = intervals[0][0].replace(hour=0, minute=0, second=0, microsecond=0)
        end = intervals[-1][1]
        while d < end:
            days.append(d)
            d += timedelta(days=1)
    buf = bytearray()
    prev = 0
    positions = []
    for i, d in enumerate(days):
        ch = day_changes(intervals, d)
        rec_len = 12 + 2 * len(ch)
        rec = prev.to_bytes(2, "big") + rec_len.to_bytes(2, "big") + tr(d) + bcd2(i + 1) + (350).to_bytes(2, "big")
        rec += b"".join(c.to_bytes(2, "big") for c in ch)
        positions.append(len(buf))
        buf += rec
        prev = rec_len
    newest = positions[-1] if positions else 0
    buf = buf.ljust(act_len, b"\x00")
    tlv(0x0504, 0, (0).to_bytes(2, "big") + newest.to_bytes(2, "big") + bytes(buf))
    veh = bytearray()
    if intervals:
        veh += (100000).to_bytes(3, "big") + (101500).to_bytes(3, "big") + tr(intervals[0][0]) + \
            tr(intervals[-1][1]) + vreg(0x0D, "B-XY 123") + b"\x00\x01"
    tlv(0x0505, 0, (0).to_bytes(2, "big") + bytes(veh).ljust(84 * 31, b"\x00"))
    tlv(0x0506, 0, bytes([0]) + bytes(112 * 10))
    tlv(0x0507, 0, tr(None) + vreg(0, ""))
    tlv(0x0508, 0, bytes(46))
    tlv(0x050E, 0, tr(last_download))
    tlv(0x0521, 0, name("KBA") + bytes([0x0D]) + b"B072RRE2I55".ljust(16, b" "))
    tlv(0x0522, 0, bytes(56 * 5))
    return bytes(out)


def vu_gen1(intervals, card_no="DF00000012345601", surname="Mustermann", first="Max",
            no_card_drive: tuple | None = None) -> bytes:
    out = bytearray()
    # overview
    ov = b"\x00" * 388 + b"WDB9634031L123456" + vreg(0x0D, "B-XY 123") + tr(intervals[-1][1]) + \
        tr(intervals[0][0]) + tr(intervals[-1][1]) + b"\x01" + tr(None) + fcn(0, 0, "") + name("") + \
        b"\x00" + b"\x00" + b"\x00" * 128
    out += b"\x76\x01" + ov
    d = intervals[0][0].replace(hour=0, minute=0, second=0, microsecond=0)
    while d < intervals[-1][1]:
        ch = day_changes(intervals, d)
        # convert card "unknown" (p=1) into VU withdrawn state; slot 1 always without card
        changes = list(ch) + [aci(0, 0, slot=1, p=1)]
        if no_card_drive and no_card_drive[0].date() == d.date():
            s, e = no_card_drive
            changes = [c for c in changes]
        iw = (name(surname) + name(first) + fcn(1, 0x0D, card_no) + tr(datetime(2027, 1, 1, tzinfo=UTC)) +
              tr(d) + (100000).to_bytes(3, "big") + b"\x00" + tr(d + timedelta(days=1) - timedelta(seconds=1)) +
              (100350).to_bytes(3, "big") + vreg(0, "") + tr(None) + b"\x00")
        assert len(iw) == 129
        blk = tr(d) + (100000).to_bytes(3, "big") + (1).to_bytes(2, "big") + iw + \
            len(changes).to_bytes(2, "big") + b"".join(c.to_bytes(2, "big") for c in changes) + \
            b"\x00" + (0).to_bytes(2, "big") + b"\x00" * 128
        out += b"\x76\x02" + blk
        d += timedelta(days=1)
    # events: one fault, one event
    evt = (b"\x31\x00" + tr(intervals[0][0]) + tr(intervals[0][0] + timedelta(minutes=3)) +
           fcn(0, 0, "") * 4)
    ev = bytes([1]) + evt + bytes([1]) + (b"\x07\x00" + tr(intervals[0][0]) + tr(intervals[0][0]) +
                                         fcn(1, 0x0D, card_no) + fcn(0, 0, "") * 3 + b"\x01")
    ev += tr(None) + tr(None) + b"\x00" + b"\x00" + b"\x00" + b"\x00" * 128
    out += b"\x76\x03" + ev
    out += b"\x76\x04" + (0).to_bytes(2, "big") + b"\x00" * 128
    ident = name("Continental Automotive GmbH") + name("Villingen") + b"1381.1234567890 " + \
        b"\x00\x01\x02\x03\x01\x24\x06\xA1" + b"0400" + tr(datetime(2020, 1, 1, tzinfo=UTC)) + \
        tr(datetime(2019, 1, 1, tzinfo=UTC)) + b"e1-84   "
    assert len(ident) == 116
    tech = ident + b"\x00" * 8 + b"e1-123  " + tr(datetime(2020, 1, 1, tzinfo=UTC)) + b"\x00" + b"\x00" * 128
    out += b"\x76\x05" + tech
    return bytes(out)


def vu_gen2(intervals, card_no="DF00000012345601", surname="Mustermann", first="Max") -> bytes:
    out = bytearray()

    def arr(rtype, recs):
        size = len(recs[0]) if recs else 0
        return bytes([rtype]) + size.to_bytes(2, "big") + len(recs).to_bytes(2, "big") + b"".join(recs)

    sig = arr(0x08, [b"\x00" * 64])
    ov = (arr(0x04, [b"\x00" * 205]) + arr(0x0F, [b"\x00" * 205]) + arr(0x0A, [b"WDB9634031L654321"]) +
          arr(0x0B, [name("M-AB 4711", 14)]) + arr(0x03, [tr(intervals[-1][1])]) +
          arr(0x13, [tr(intervals[0][0]) + tr(intervals[-1][1])]) + arr(0x02, [b"\x01"]) +
          arr(0x14, [tr(None) + fcn(0, 0, "") + b"\x00" + name("")]) + arr(0x10, []) + arr(0x11, []) + sig)
    out += b"\x76\x21" + ov
    d = intervals[0][0].replace(hour=0, minute=0, second=0, microsecond=0)
    while d < intervals[-1][1]:
        ch = day_changes(intervals, d) + [aci(0, 0, slot=1, p=1)]
        iw = (name(surname) + name(first) + fcn(1, 0x0D, card_no) + b"\x02" + tr(datetime(2027, 1, 1, tzinfo=UTC)) +
              tr(d) + (100000).to_bytes(3, "big") + b"\x00" + tr(d + timedelta(days=1) - timedelta(seconds=1)) +
              (100350).to_bytes(3, "big") + vreg(0, "") + tr(None) + b"\x02" + b"\x00")
        assert len(iw) == 131
        blk = (arr(0x06, [tr(d)]) + arr(0x05, [(100000).to_bytes(3, "big")]) + arr(0x0D, [iw]) +
               arr(0x01, [c.to_bytes(2, "big") for c in ch]) + arr(0x1C, []) + arr(0x16, []) +
               arr(0x09, []) + sig)
        out += b"\x76\x22" + blk
        d += timedelta(days=1)
    ident = name("Stoneridge Electronics AB") + name("Stockholm") + b"SE5000-8.0      " + \
        b"\x00\x01\x02\x03\x01\x24\x06\xA2" + b"0800" + tr(datetime(2023, 1, 1, tzinfo=UTC)) + \
        tr(datetime(2022, 1, 1, tzinfo=UTC)) + b"e5-0001         " + b"\x02\x00"
    tech = (arr(0x19, [ident]) + arr(0x20, [b"\x00" * 8 + b"e5-77".ljust(16, b" ") + tr(None)]) +
            arr(0x21, []) + arr(0x0C, []) + arr(0x0E, []) + arr(0x17, []) + arr(0x1F, []) + sig)
    out += b"\x76\x25" + tech
    return bytes(out)
