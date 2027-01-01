# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Common data model shared by parsers, analysis and GUI."""
from __future__ import annotations

from .i18n import _, N_, table
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

REST, AVAILABLE, WORK, DRIVE, UNKNOWN = 0, 1, 2, 3, 4
ACTIVITY_LABELS = table({REST: N_("Ruhe/Pause"), AVAILABLE: N_("Bereitschaft"), WORK: N_("Arbeit"),
                   DRIVE: N_("Lenken"), UNKNOWN: N_("Unbekannt")})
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
    nation: str = ""                        # card issuing state = state of normal residence
    history_days: int = 0                   # days taken over from older downloads in the archive
    history_files: int = 0
    signature: str = ""          # result of the signature check, as text
    loads: list = field(default_factory=list)   # (time, operation) of load/unload entries (Smart Tacho 2)
    countries: list = field(default_factory=list)   # (time, country) from places and border crossings

    @property
    def display_name(self) -> str:
        n = f"{self.surname}, {self.first_names}".strip(", ")
        return n or self.card_number or _("Unbekannt")

    def same_driver(self, other: "DriverData") -> bool:
        """Same card, a renewed/replaced card (same 14-character driver identification) or the same
        person (name and date of birth)."""
        a, b = self.card_number, other.card_number
        if a and b and (a == b or (len(a) >= 14 and a[:14] == b[:14])):
            return True
        return bool(self.surname and self.birth_date and (self.surname, self.first_names, self.birth_date)
                    == (other.surname, other.first_names, other.birth_date))

    def add_history(self, older: list["DriverData"]) -> int:
        """Complete this download with days from older downloads of the same card.

        The card keeps only about a year of activities (ring buffer), older days are overwritten.
        Days present here win (this file is the newest); missing days are taken from the newest
        older file that has them.  Returns the number of added days."""
        have = {d.date for d in self.days}
        first = min(have) if have else None
        added = 0
        used = 0
        for od in sorted(older, key=lambda x: x.download_time or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
            if not self.same_driver(od):
                continue
            new = [d for d in od.days if d.date not in have and (first is None or d.date < first)]
            if not new:
                continue
            used += 1
            for d in new:
                have.add(d.date)
                self.days.append(d)
            added += len(new)
            for attr in ("conditions", "countries", "loads"):
                cur = getattr(self, attr)
                seen = {(c.time, c.code) if attr == "conditions" else tuple(c) for c in cur}
                for c in getattr(od, attr):
                    k = (c.time, c.code) if attr == "conditions" else tuple(c)
                    if k not in seen:
                        seen.add(k)
                        cur.append(c)
        if added:
            self.days.sort(key=lambda d: d.date)
            self.conditions.sort(key=lambda c: c.time)
            self.countries.sort(key=lambda c: c[0])
            self.loads.sort(key=lambda c: c[0])
        self.history_days, self.history_files = added, used
        return added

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


WEEKDAYS = table([N_("Mo"), N_("Di"), N_("Mi"), N_("Do"), N_("Fr"), N_("Sa"), N_("So")])


def day_label(d, year_digits: int = 4) -> str:
    fmt = "%d.%m.%Y" if year_digits == 4 else "%d.%m.%y"
    return f"{WEEKDAYS[d.weekday()]} {d.strftime(fmt)}"
