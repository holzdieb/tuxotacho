# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Card download protocol against a simulated tachograph card."""
from datetime import datetime, timezone

from tuxotacho.card.reader import CardSession, AID_G1, AID_G2
from tuxotacho.parsers import load_bytes
from tuxotacho.parsers.card import parse_card_file

from builder import card_file, schedule

UTC = timezone.utc


class FakeCard:
    """Answers APDUs like a driver card. Files come from a .DDD built by the test builder."""

    def __init__(self, ddd: bytes, gen2: bool = False, max_le: int = 0xFF, strict: bool = False):
        cf = parse_card_file(ddd)
        self.mf = {fid: v for (fid, g), v in cf.blocks.items() if fid in (0x0002, 0x0005)}
        self.dfs = {AID_G1: {fid: bytearray(v) for (fid, g), v in cf.blocks.items() if fid not in self.mf}}
        if gen2:
            self.dfs[AID_G2] = {fid: bytearray(v) for fid, v in self.dfs[AID_G1].items()}
        self.cur_df = None
        self.cur_ef = None
        self.hashed = False
        self.max_le = max_le
        self.strict = strict          # behave like the real Smart-Tacho card seen on an Identiv reader
        if strict and gen2:
            self.dfs[AID_G2][0x0540] = bytearray(b"\x00" * 20)
        self.apdus = []

    def getATR(self):
        return [0x3B]

    def disconnect(self):
        pass

    def transmit(self, apdu):
        a = bytes(apdu)
        self.apdus.append(a)
        cla, ins, p1, p2 = a[:4]
        if ins == 0xA4:
            if p1 == 0x04:
                aid = a[5:5 + a[4]]
                if aid in self.dfs:
                    self.cur_df, self.cur_ef = aid, None
                    return [], 0x90, 0x00
                return [], 0x6A, 0x82
            if p1 == 0x00:
                self.cur_df, self.cur_ef = None, None
                return [], 0x90, 0x00
            fid = int.from_bytes(a[5:7], "big")
            files = self.mf if self.cur_df is None else self.dfs[self.cur_df]
            if fid in files:
                self.cur_ef = files[fid]
                self.hashed = False
                return [], 0x90, 0x00
            return [], 0x6A, 0x82
        if ins == 0xB0:
            off = (p1 << 8) | p2
            le = a[4] or 256
            if le > self.max_le:
                return [], 0x67, 0x00
            data = bytes(self.cur_ef)
            if self.strict and data is not None and self.cur_df == AID_G2 and \
                    self.cur_ef is self.dfs[AID_G2].get(0x0540):
                return [], 0x69, 0x82
            if off >= len(data):
                return [], 0x6B, 0x00
            if self.strict and off + le > len(data):
                return [], 0x67, 0x00
            chunk = data[off:off + le]
            if len(chunk) < le:
                return list(chunk), 0x62, 0x82
            return list(chunk), 0x90, 0x00
        if ins == 0x2A and cla == 0x80:
            self.hashed = True
            return [], 0x90, 0x00
        if ins == 0x2A and p1 == 0x9E:
            if not self.hashed:
                return [], 0x69, 0x85
            n = 128 if self.cur_df == AID_G1 else 64
            if self.strict and a[4] != n:
                return [], 0x67, 0x00
            return [0xAB] * n, 0x90, 0x00
        if ins == 0xD6:
            off = (p1 << 8) | p2
            data = a[5:5 + a[4]]
            self.cur_ef[off:off + len(data)] = data
            return [], 0x90, 0x00
        return [], 0x6D, 0x00


def make_card(gen2=False, max_le=0xFF, strict=False):
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), [("L", 4), ("R", 0.75), ("L", 4), ("R", 15)])
    return FakeCard(card_file(iv, last_download=datetime(2026, 10, 1, tzinfo=UTC)), gen2, max_le, strict)


def test_download_gen1_and_mark():
    card = make_card()
    s = CardSession(connection=card)
    res = s.download(mark_download=True)
    assert res.generation == 1
    cf = load_bytes(res.data)
    assert not cf.errors
    assert cf.identification["holder"]["surname"] == "Mustermann"
    assert (0x0504, 1) in cf.signatures and len(cf.signatures[(0x0504, 1)]) == 128
    assert res.download_marked == {"G1": True}
    stamp = int.from_bytes(card.dfs[AID_G1][0x050E], "big")
    assert stamp == int(res.timestamp.timestamp())


def test_download_without_mark():
    card = make_card()
    before = bytes(card.dfs[AID_G1][0x050E])
    res = CardSession(connection=card).download(mark_download=False)
    assert res.download_marked == {}
    assert bytes(card.dfs[AID_G1][0x050E]) == before


def test_download_gen2_small_reader_buffer():
    card = make_card(gen2=True, max_le=0x80)
    res = CardSession(connection=card).download(mark_download=True)
    assert res.generation == 2
    cf = load_bytes(res.data)
    assert cf.generation == 2
    assert len(cf.signatures[(0x0504, 2)]) == 64
    assert res.download_marked == {"G1": True, "G2": True}
    days = cf.best("Driver_Activity_Data")["days"]
    assert len(days) == 2


def test_quick_check_reads_without_writing():
    from tuxotacho.card.reader import quick_check
    card = make_card(gen2=True)
    before = bytes(card.dfs[AID_G1][0x050E])
    info = quick_check(None, connection=card)
    assert info["generation"] == 2
    assert info["surname"] == "Mustermann"
    assert info["card_number"] == "DF00000012345601"
    assert info["last_download"].year == 2026
    assert bytes(card.dfs[AID_G1][0x050E]) == before
    assert not any(a[1] == 0xD6 for a in card.apdus)


def test_download_strict_card_exact_lengths():
    card = make_card(gen2=True, strict=True)
    res = CardSession(connection=card).download(mark_download=False)
    cf = load_bytes(res.data)
    for (fid, g), v in cf.blocks.items():           # every file read completely
        src = card.mf.get(fid) if fid in (2, 5) else card.dfs[AID_G1 if g == 1 else AID_G2][fid]
        assert bytes(v) == bytes(src), hex(fid)
    assert len(cf.signatures[(0x0504, 2)]) == 64
    assert len(cf.signatures[(0x0504, 1)]) == 128
    assert not any(a[1] == 0xA4 and a[5:7] == b"\x05\x40" for a in card.apdus)
    assert not [w for w in res.warnings if "Signatur" in w]
    days = cf.best("Driver_Activity_Data")["days"]
    assert len(days) == 2
