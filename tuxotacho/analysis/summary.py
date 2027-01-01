# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Monthly and yearly totals of working days, times, distance and violations."""
from __future__ import annotations

from ..i18n import _, N_, table
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..model import REST, AVAILABLE, WORK, DRIVE
from .engine import Analysis

MONTHS = table([N_("Januar"), N_("Februar"), N_("März"), N_("April"), N_("Mai"), N_("Juni"), N_("Juli"), N_("August"), N_("September"),
          N_("Oktober"), N_("November"), N_("Dezember")])


@dataclass
class PeriodSummary:
    year: int
    month: int | None                    # None = whole year
    shifts: int = 0                      # working days (shifts starting in the period)
    active_days: set = field(default_factory=set)   # calendar days with any activity
    driving_days: set = field(default_factory=set)
    driving: int = 0
    work: int = 0
    available: int = 0
    shift_minutes: int = 0               # sum of shift lengths (begin to start of rest)
    longest_shift: int = 0
    distance: int = 0
    violations: dict = field(default_factory=dict)
    partial: bool = False                # month only partly contained in the data

    @property
    def label(self) -> str:
        return str(self.year) if self.month is None else f"{MONTHS[self.month - 1]} {self.year}"

    @property
    def working_time(self) -> int:
        return self.driving + self.work

    @property
    def avg_working_time(self) -> int:
        return self.working_time // self.shifts if self.shifts else 0

    @property
    def avg_shift(self) -> int:
        return self.shift_minutes // self.shifts if self.shifts else 0

    def count(self, *cats) -> int:
        return sum(self.violations.get(c, 0) for c in cats)


def _split_local(start: datetime, end: datetime, tz):
    """Yield (local date, minutes) pieces of an interval, split at local midnight."""
    cur = start
    while cur < end:
        loc = cur.astimezone(tz)
        nxt_local = datetime(loc.year, loc.month, loc.day, tzinfo=tz) + timedelta(days=1)
        nxt = min(end, nxt_local.astimezone(start.tzinfo))
        yield loc.date(), int((nxt - cur).total_seconds() // 60)
        cur = nxt


def summarise(an: Analysis, tz) -> tuple[list[PeriodSummary], list[PeriodSummary]]:
    """Return (months, years), oldest first. Times are split at local midnight."""
    months: dict[tuple, PeriodSummary] = {}
    years: dict[int, PeriodSummary] = {}

    def both(d) -> list[PeriodSummary]:
        m = months.setdefault((d.year, d.month), PeriodSummary(d.year, d.month))
        y = years.setdefault(d.year, PeriodSummary(d.year, None))
        return [m, y]

    for s in an.segments:
        if s.activity not in (DRIVE, WORK, AVAILABLE):
            continue
        for day, mins in _split_local(s.start, s.end, tz):
            for p in both(day):
                p.active_days.add(day)
                if s.activity == DRIVE:
                    p.driving += mins
                    p.driving_days.add(day)
                elif s.activity == WORK:
                    p.work += mins
                else:
                    p.available += mins

    for sh in an.shifts:
        length = int((sh.end - sh.start).total_seconds() // 60)
        for p in both(sh.start.astimezone(tz).date()):
            p.shifts += 1
            p.shift_minutes += length
            p.longest_shift = max(p.longest_shift, length)

    for d in an.driver.days:
        if d.distance and (d.distance < 9999):
            for p in both(d.date.date()):
                p.distance += d.distance

    for v in an.violations:
        for p in both(v.start.astimezone(tz).date()):
            p.violations[v.category] = p.violations.get(v.category, 0) + 1

    if an.period:
        a, b = an.period[0].astimezone(tz), an.period[1].astimezone(tz)
        for (y, m), p in months.items():
            first_full = (y, m) == (a.year, a.month) and a.day == 1 and a.hour == 0
            p.partial = (y, m) in ((a.year, a.month), (b.year, b.month)) and not (first_full and (y, m) != (b.year, b.month))
    return ([months[k] for k in sorted(months)], [years[k] for k in sorted(years)])


HEADERS = table([N_("Zeitraum"), N_("Arbeitstage"), N_("Lenktage"), N_("Lenken"), N_("Arbeit"), N_("Bereitschaft"), N_("Arbeitszeit"),
           N_("Ø Arbeitszeit/Tag"), N_("Ø Schicht"), N_("Längste Schicht"), "km", N_("Ø km/Arbeitstag"),
           N_("Verstöße (MSI/VSI/SI/MI)"), "ArbZG"])


def total(periods: list[PeriodSummary]) -> PeriodSummary:
    t = PeriodSummary(0, None)
    for p in periods:
        t.shifts += p.shifts
        t.active_days |= p.active_days
        t.driving_days |= p.driving_days
        t.driving += p.driving
        t.work += p.work
        t.available += p.available
        t.shift_minutes += p.shift_minutes
        t.longest_shift = max(t.longest_shift, p.longest_shift)
        t.distance += p.distance
        for k, v in p.violations.items():
            t.violations[k] = t.violations.get(k, 0) + v
    return t


def table_rows(an: Analysis, tz) -> list[tuple[str, list]]:
    """Rows for display: ("month"|"year"|"total", values). Months of a year are followed by its total."""
    from ..model import fmt_minutes
    months, years = summarise(an, tz)
    def partial(p):
        return p.partial

    def row(p, label):
        km = f"{p.distance:,}".replace(",", ".")
        return [label, p.shifts, len(p.driving_days), fmt_minutes(p.driving), fmt_minutes(p.work),
                fmt_minutes(p.available), fmt_minutes(p.working_time), fmt_minutes(p.avg_working_time),
                fmt_minutes(p.avg_shift), fmt_minutes(p.longest_shift), km,
                p.distance // p.shifts if p.shifts else 0,
                f"{p.count('MSI')}/{p.count('VSI')}/{p.count('SI')}/{p.count('MI')}", p.count("ArbZG")]

    out = []
    for y in years:
        for m in (m for m in months if m.year == y.year):
            out.append(("month", row(m, m.label + (" *" if partial(m) else ""))))
        out.append(("year", row(y, _('Jahr {0}').format(y.year))))
    if len(years) > 1:
        out.append(("total", row(total(years), _("Gesamt"))))
    return out


NOTE = (N_("Zeiten werden an Mitternacht (Ortszeit) aufgeteilt, Arbeitstage und Schichtlängen zählen zum Monat des "
        "Schichtbeginns. Arbeitszeit = Lenken + andere Arbeit. km laut Fahrerkarte (Tageskilometer). "
        "* = Monat nur teilweise in den Daten enthalten."))
