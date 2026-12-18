# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""File type detection and loading."""
from __future__ import annotations

from pathlib import Path

from ..binreader import ParseError
from .card import CardFile, parse_card_file
from .vu import VuFile, parse_vu_file

VU_TREPS = {0x01, 0x02, 0x03, 0x04, 0x05, 0x21, 0x22, 0x23, 0x24, 0x25, 0x31, 0x32, 0x33, 0x35}


def detect(raw: bytes) -> str:
    if len(raw) >= 2 and raw[0] == 0x76 and raw[1] in VU_TREPS:
        return "vu"
    if len(raw) >= 5:
        fid = int.from_bytes(raw[0:2], "big")
        if fid in (0x0002, 0x0005, 0x0501, 0x0520, 0xC100, 0xC108) and raw[2] in (0, 1, 2, 3):
            return "card"
    raise ParseError("Dateiformat nicht erkannt (weder Fahrerkarte noch Fahrtenschreiber)")


def load_bytes(raw: bytes) -> CardFile | VuFile:
    kind = detect(raw)
    return parse_card_file(raw) if kind == "card" else parse_vu_file(raw)


def download_time_from_name(name: str):
    """C_YYYYMMDD_HHMM_... / M_YYYYMMDD_HHMM_... (usual naming, also GloboFleet)."""
    import re
    from datetime import datetime, timezone
    m = re.match(r"[CMcm]_(\d{8})_(\d{4})", Path(name).name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def load_file(path: str | Path) -> CardFile | VuFile:
    p = load_bytes(Path(path).read_bytes())
    p.download_time = download_time_from_name(str(path))
    return p


__all__ = ["CardFile", "VuFile", "load_file", "load_bytes", "detect", "ParseError"]
