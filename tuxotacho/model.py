# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Common data model shared by parsers, analysis and GUI."""
from __future__ import annotations

from .i18n import _

from dataclasses import dataclass, field
from datetime import datetime, timedelta

REST, AVAILABLE, WORK, DRIVE, UNKNOWN = 0, 1, 2, 3, 4
ACTIVITY_LABELS = {REST: _("Ruhe/Pause"), AVAILABLE: _("Bereitschaft"), WORK: _("Arbeit"),
                   DRIVE: _("Lenken"), UNKNOWN: _("Unbekannt")}
ACTIVITY_SHORT = {REST: "R", AVAILABLE: "B", WORK: "A", DRIVE: "L", UNKNOWN: "?"}


@dataclass
class Segment:
    start: datetime
    end: datetime
    activity: int
    crew: bool = False
    slot: int = 0            # 0 driver, 1 co-driver
    card_inserted: bool = True
    manual: bool = False
    vehicle: str = ""

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass
class DayRecord:
    date: datetime
    presence_counter: int | None
    distance: int
    segments: list[Segment] = field(default_factory=list)

    def totals(self) -> dict[int, int]:
        t = {REST: 0, AVAILABLE: 0, WORK: 0, DRIVE: 0, UNKNOWN: 0}
        for s in self.segments:
            t[s.activity] += s.minutes
        return t


@dataclass
class SpecialCondition:
    time: datetime
    code: int


@dataclass
class DriverData:
    """Normalised driver view (from a driver card or from a VU file for one card)."""
    card_number: str = ""
    surname: str = ""
    first_names: str = ""
    birth_date: object = None
    days: list[DayRecord] = field(default_factory=list)
    conditions: list[SpecialCondition] = field(default_factory=list)
    source: str = ""
    last_download: datetime | None = None
    download_time: datetime | None = None   # when this file was downloaded (from file name), if known
    nation: str = ""
    signature: str = ""          # result of the signature check, as text
    loads: list = field(default_factory=list)   # (time, operation) of load/unload entries (Smart Tacho 2)                        # card issuing state = state of normal residence
    countries: list = field(default_factory=list)   # (time, country) from places and border crossings

    @property
    def display_name(self) -> str:
        n = f"{self.surname}, {self.first_names}".strip(", ")
        return n or self.card_number or _("Unbekannt")

    def segments(self) -> list[Segment]:
        segs = [s for d in sorted(self.days, key=lambda d: d.date) for s in d.segments]
        return merge_segments(segs)


def merge_segments(segs: list[Segment]) -> list[Segment]:
    """Sort and merge adjacent segments with the same activity; drop overlaps."""
    segs = sorted((s for s in segs if s.end > s.start), key=lambda s: s.start)
    out: list[Segment] = []
    for s in segs:
        if out and s.start < out[-1].end:
            if s.end <= out[-1].end:
                continue
            s = Segment(out[-1].end, s.end, s.activity, s.crew, s.slot, s.card_inserted, s.manual, s.vehicle)
        if (out and out[-1].end == s.start and out[-1].activity == s.activity
                and out[-1].crew == s.crew and out[-1].card_inserted == s.card_inserted):
            out[-1] = Segment(out[-1].start, s.end, s.activity, s.crew, s.slot, s.card_inserted,
                              out[-1].manual and s.manual, out[-1].vehicle or s.vehicle)
        else:
            out.append(Segment(s.start, s.end, s.activity, s.crew, s.slot, s.card_inserted, s.manual, s.vehicle))
    return out


def fill_gaps(segs: list[Segment]) -> list[Segment]:
    """Insert UNKNOWN segments where no data exists between recorded segments."""
    out: list[Segment] = []
    for s in segs:
        if out and s.start > out[-1].end:
            out.append(Segment(out[-1].end, s.start, UNKNOWN, card_inserted=False))
        out.append(s)
    return out


def fmt_minutes(m: int | float) -> str:
    m = int(round(m))
    sign = "-" if m < 0 else ""
    m = abs(m)
    return f"{sign}{m // 60}:{m % 60:02d}"


def td_minutes(td: timedelta) -> int:
    return int(td.total_seconds() // 60)


WEEKDAYS = [_("Mo"), _("Di"), _("Mi"), _("Do"), _("Fr"), _("Sa"), _("So")]


def day_label(d, year_digits: int = 4) -> str:
    fmt = "%d.%m.%Y" if year_digits == 4 else "%d.%m.%y"
    return f"{WEEKDAYS[d.weekday()]} {d.strftime(fmt)}"
