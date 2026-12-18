# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Remaining driving and working times at a given moment (forecast for the driver)."""
from __future__ import annotations

from ..i18n import _

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..model import Segment, DRIVE, WORK, AVAILABLE
from .engine import Analysis, Settings, is_rest, rest_blocks, monday_of

H = 60


@dataclass
class Remaining:
    label: str
    legal: str
    measured: int          # minutes
    allowed: int           # minutes

    @property
    def left(self) -> int:
        return self.allowed - self.measured


def _clip(segs: list[Segment], a: datetime, b: datetime) -> list[Segment]:
    out = []
    for s in segs:
        if s.end <= a or s.start >= b:
            continue
        out.append(Segment(max(s.start, a), min(s.end, b), s.activity, s.crew, s.slot, s.card_inserted,
                           s.manual, s.vehicle))
    return out


def _sum(segs, acts, a, b) -> int:
    return sum(s.minutes for s in _clip(segs, a, b) if s.activity in acts)


def remaining_times(an: Analysis, at: datetime, st: Settings, tz) -> list[Remaining]:
    segs = _clip(an.segments, an.segments[0].start, at) if an.segments else []
    if not segs:
        return []
    begin = segs[0].start
    blocks = rest_blocks(segs, st, [])

    # end of the last daily (>= 9 h) and weekly (>= 24 h) rest before 'at'; a rest at the very
    # beginning of the data may have started earlier, so it counts as the reference point too
    first = blocks[0].end if blocks and blocks[0].start == begin else begin
    daily_end = max((b.end for b in blocks if b.rest >= 9 * H), default=first)
    weekly = [b for b in blocks if b.rest >= 24 * H]
    weekly_end = weekly[-1].end if weekly else first
    weekly_limit = 288 * H if st.passenger_12day and weekly and weekly[-1].rest >= 45 * H else 144 * H

    # Art. 6(1): 10 h allowed twice a week
    mon = monday_of(at)
    ext_used = sum(1 for sh in an.shifts if sh.extended_driving and monday_of(sh.start) == mon
                   and sh.start < daily_end)
    day_allowed = 10 * H if ext_used < 2 else 9 * H

    # Art. 7: driving since the last qualifying break (45 min or 15 + 30)
    reset, had15 = daily_end, False
    for b in blocks:
        if b.end <= daily_end:
            continue
        if b.rest >= 45 or (had15 and b.rest >= 30):
            reset, had15 = b.end, False
        elif b.rest >= 15:
            had15 = True

    # Directive 2002/15/EC Art. 5: working time without a break of at least 15 min
    work_reset = daily_end
    cur = None
    for s in segs:
        if s.start < daily_end:
            continue
        if is_rest(s, st) or s.activity == AVAILABLE:
            cur = s.start if cur is None else cur
            if (s.end - cur) >= timedelta(minutes=15):
                work_reset = s.end
        else:
            cur = None

    # Art. 7 Directive 2002/15/EC: night work (00-04 h local) limits the daily working time to 10 h
    night = False
    for s in segs:
        if s.end <= daily_end or s.activity not in (DRIVE, WORK):
            continue
        t = max(s.start, daily_end)
        while t < s.end:
            if t.astimezone(tz).hour < 4:
                night = True
                break
            t += timedelta(minutes=15)
        if night:
            break
    shift_work = _sum(segs, {DRIVE, WORK}, daily_end, at)

    # weeks (Monday 00:00 UTC, as the tachograph counts)
    week_drive = _sum(segs, {DRIVE}, mon, at)
    week_work = _sum(segs, {DRIVE, WORK}, mon, at)
    prev_drive = _sum(segs, {DRIVE}, mon - timedelta(days=7), mon)
    # average working time over 4 months (17 weeks), only weeks covered by the data
    start17 = max(mon - timedelta(weeks=16), monday_of(begin))
    weeks = max(1, ((mon - start17).days // 7) + 1)
    avg_work = _sum(segs, {DRIVE, WORK}, start17, at) // weeks

    vo, rl = _("VO 561/2006"), _("Richtlinie 2002/15/EG")
    return [
        Remaining(_("Tägliche Lenkzeit"), vo, _sum(segs, {DRIVE}, daily_end, at), day_allowed),
        Remaining(_("Lenkzeit ohne Unterbrechung"), vo, _sum(segs, {DRIVE}, reset, at), 4 * H + 30),
        Remaining(_("Zeit bis zur nächsten Tagesruhezeit (allein fahrend)"), vo,
                  int((at - daily_end).total_seconds() // 60), 15 * H),
        Remaining(_("Arbeitszeit ohne Unterbrechung"), rl, _sum(segs, {DRIVE, WORK}, work_reset, at), 6 * H),
        Remaining(_("Tägliche Arbeitszeit bei Nachtarbeit"), rl, shift_work if night else 0, 10 * H),
        Remaining(_("Wöchentliche Arbeitszeit"), rl, week_work, 60 * H),
        Remaining(_("Wöchentliche Lenkzeit"), vo, week_drive, 56 * H),
        Remaining(_("Durchschnittliche wöchentliche Arbeitszeit (4 Monate)"), rl, avg_work, 48 * H),
        Remaining(_("Lenkzeit in der Doppelwoche"), vo, week_drive + prev_drive, 90 * H),
        Remaining(_("Zeit bis zur nächsten Wochenruhezeit"), vo,
                  int((at - weekly_end).total_seconds() // 60), weekly_limit),
    ]


def default_moment(an: Analysis) -> datetime | None:
    """End of the last activity that is not rest (like a check on the road right now)."""
    for s in reversed(an.segments):
        if s.activity in (DRIVE, WORK, AVAILABLE):
            return s.end
    return an.period[1] if an.period else None
