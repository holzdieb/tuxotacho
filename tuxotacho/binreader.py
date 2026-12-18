# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Low level decoding of the data types from Annex 1B/1C Appendix 1."""
from __future__ import annotations

import struct
from datetime import datetime, timezone, timedelta, date

from . import codes

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class ParseError(Exception):
    pass


class Reader:
    """Sequential big-endian reader over a bytes object."""

    def __init__(self, data: bytes, pos: int = 0, end: int | None = None):
        self.data = data
        self.pos = pos
        self.end = len(data) if end is None else end

    @property
    def remaining(self) -> int:
        return self.end - self.pos

    def bytes(self, n: int) -> bytes:
        if n < 0 or self.pos + n > self.end:
            raise ParseError(f"Datenende erreicht (benötigt {n}, vorhanden {self.remaining})")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def skip(self, n: int) -> None:
        self.bytes(n)

    def u8(self) -> int:
        return self.bytes(1)[0]

    def u16(self) -> int:
        return struct.unpack(">H", self.bytes(2))[0]

    def u24(self) -> int:
        return int.from_bytes(self.bytes(3), "big")

    def u32(self) -> int:
        return struct.unpack(">I", self.bytes(4))[0]

    def sub(self, n: int) -> "Reader":
        r = Reader(self.data, self.pos, self.pos + n)
        self.skip(n)
        return r

    # --- tachograph types -------------------------------------------------
    def time_real(self) -> datetime | None:
        return time_real(self.bytes(4))

    def name(self) -> str:
        return decode_string(self.bytes(36))

    def address(self) -> str:
        return decode_string(self.bytes(36))

    def ia5(self, n: int) -> str:
        return ia5(self.bytes(n))

    def holder_name(self) -> dict:
        return {"surname": self.name(), "first_names": self.name()}

    def vehicle_registration(self) -> dict:
        nation = self.u8()
        number = decode_string(self.bytes(14))
        return {"nation": codes.nation(nation), "number": number}

    def vehicle_registration_number(self) -> str:
        return decode_string(self.bytes(14))

    def full_card_number(self) -> dict | None:
        ctype = self.u8()
        nation = self.u8()
        number = ia5(self.bytes(16))
        if ctype in (0, 0xFF) and not number.strip():
            return None
        return {"type": codes.EQUIPMENT.get(ctype, str(ctype)), "type_code": ctype,
                "nation": codes.nation(nation), "number": number}

    def full_card_number_gen(self) -> dict | None:
        fcn = self.full_card_number()
        gen = self.u8()
        if fcn is not None:
            fcn["generation"] = gen
        return fcn

    def odometer(self) -> int:
        return self.u24()

    def datef(self) -> date | None:
        b = self.bytes(4)
        try:
            y = bcd(b[0:2])
            m = bcd(b[2:3])
            d = bcd(b[3:4])
            if y == 0:
                return None
            return date(y, m, d)
        except ValueError:
            return None

    def extended_serial(self) -> dict:
        serial = self.u32()
        my = self.bytes(2)
        etype = self.u8()
        manu = self.u8()
        try:
            month_year = f"{bcd(my[0:1]):02d}/20{bcd(my[1:2]):02d}"
        except ValueError:
            month_year = my.hex()
        return {"serial": serial, "month_year": month_year,
                "type": codes.EQUIPMENT.get(etype, str(etype)),
                "manufacturer": codes.manufacturer(manu)}


def time_real(b: bytes) -> datetime | None:
    v = int.from_bytes(b, "big")
    if v == 0 or v == 0xFFFFFFFF:
        return None
    return EPOCH + timedelta(seconds=v)


def bcd(b: bytes) -> int:
    v = 0
    for byte in b:
        hi, lo = byte >> 4, byte & 0x0F
        if hi > 9 or lo > 9:
            raise ValueError("invalid BCD")
        v = v * 100 + hi * 10 + lo
    return v


def ia5(b: bytes) -> str:
    return b.replace(b"\x00", b" ").replace(b"\xff", b" ").decode("latin-1").strip()


def decode_string(b: bytes) -> str:
    """Name/Address/VehicleRegistrationNumber: first byte is the ISO 8859 code page."""
    if not b:
        return ""
    cp, raw = b[0], b[1:]
    raw = raw.replace(b"\x00", b" ").replace(b"\xff", b" ")
    enc = f"iso8859_{cp}" if 1 <= cp <= 16 and cp != 12 else "latin-1"
    try:
        return raw.decode(enc).strip()
    except (LookupError, UnicodeDecodeError):
        return raw.decode("latin-1", "replace").strip()


def to_jsonable(obj):
    """Convert nested parse results to JSON-friendly values."""
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, bytes):
        return obj.hex()
    return obj
