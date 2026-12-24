# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluation of driving times, breaks and rest periods.

Legal basis:
  * Regulation (EC) No 561/2006 as amended by Regulation (EU) 2020/1054 (mobility package)
  * Categories of seriousness: Annex III Directive 2006/22/EC as replaced by
    Delegated Directive (EU) 2024/846
      MSI = most serious, VSI = very serious, SI = serious, MI = minor infringement
  * German Arbeitszeitgesetz (ArbZG) §§ 3, 4, 21a for employed drivers

All calculations use UTC, like the tachograph itself.
"""
from __future__ import annotations

from ..i18n import _

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..model import (Segment, REST, AVAILABLE, WORK, DRIVE, UNKNOWN, merge_segments, fill_gaps,
                     fmt_minutes, DriverData)

H = 60  # minutes per hour


@dataclass
class Settings:
    unknown_as_rest: bool = True          # card not inserted / no data counts as rest
    availability_as_break: bool = False   # 561/2006: availability is not a break
    shift_end_rest_min: int = 7 * H       # a rest of this length ends a working day
    check_arbzg: bool = True
    international_derogation: bool = False  # Art. 8(6) 2nd subpara: 2 reduced weekly rests abroad
    establishment: str = ""               # state of the employer's establishment ("" = card issuing state)
    passenger_12day: bool = False         # Art. 8(6a): int. occasional passenger transport, 12 x 24 h
    download_interval_days: int = 28
    departure_check_min: int = 10         # other work before the first drive of a shift; 0 = off
    loading_break_hint: bool = True       # hint at breaks booked while loading/unloading
    local_tz: str = "Europe/Berlin"       # for the 22:00–06:00 night period of Art. 8(6a)(d)


@dataclass
class Violation:
    rule: str
    title: str
    start: datetime
    end: datetime | None
    value: int            # minutes (actual)
    limit: int            # minutes (limit)
    category: str         # MSI / VSI / SI / MI / INFO / ArbZG
    legal: str
    text: str = ""

    @property
    def is_info(self) -> bool:
        return self.category == "INFO"


@dataclass
class RestBlock:
    start: datetime
    end: datetime
    rest: int             # minutes actually rested (ferry interruptions excluded)
    interrupted: int = 0  # number of ferry/train interruptions

    @property
    def span(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass
class Shift:
    start: datetime
    end: datetime                  # start of the closing rest (or end of data)
    rest: RestBlock | None         # closing daily/weekly rest
    driving: int = 0
    work: int = 0
    available: int = 0
    breaks: int = 0
    crew: bool = False
    rest_in_window: int = 0
    rest_type: str = ""            # regulär / reduziert / geteilt / wöchentlich regulär / ...
    split_first: RestBlock | None = None
    extended_driving: bool = False


@dataclass
class WeekSummary:
    monday: datetime
    driving: int = 0
    work: int = 0
    available: int = 0
    rest: int = 0
    extensions: int = 0


@dataclass
class Analysis:
    driver: DriverData
    segments: list[Segment]
    shifts: list[Shift] = field(default_factory=list)
    weekly_rests: list[RestBlock] = field(default_factory=list)
    weeks: list[WeekSummary] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    period: tuple | None = None

    def counts(self) -> dict:
        c = {}
        for v in self.violations:
            c[v.category] = c.get(v.category, 0) + 1
        return c


# ---------------------------------------------------------------------------
def monday_of(t: datetime) -> datetime:
    d = t.replace(hour=0, minute=0, second=0, microsecond=0)
    return d - timedelta(days=d.weekday())


def minutes_between(a: datetime, b: datetime) -> int:
    return int((b - a).total_seconds() // 60)


def sum_activity(segs: list[Segment], acts: set, a: datetime, b: datetime) -> int:
    total = 0
    for s in segs:
        if s.end <= a or s.start >= b:
            continue
        if s.activity in acts:
            total += minutes_between(max(s.start, a), min(s.end, b))
    return total


def cat_above(x: int, si: float, vsi: float, msi: float | None = None) -> str:
    """Category for a limit that was exceeded (x in minutes, thresholds in hours)."""
    if msi is not None and x >= msi * H:
        return "MSI"
    if x >= vsi * H:
        return "VSI"
    if x >= si * H:
        return "SI"
    return "MI"


def cat_below(x: int, si_from: float, vsi_below: float) -> str:
    """Category for a minimum that was not reached: SI if x >= si_from, VSI below vsi_below."""
    if x < vsi_below * H:
        return "VSI"
    if x < si_from * H:
        return "SI"
    return "MI"


# ---------------------------------------------------------------------------
def prepare_segments(driver: DriverData, st: Settings) -> list[Segment]:
    segs = fill_gaps(driver.segments())
    # out of scope (specific condition 1/2): driving is recorded as other work
    oos = []
    begin = None
    for c in sorted(driver.conditions, key=lambda c: c.time):
        if c.code == 1:
            begin = c.time
        elif c.code == 2 and begin is not None:
            oos.append((begin, c.time))
            begin = None
    if oos:
        out = []
        for s in segs:
            if s.activity == DRIVE and any(a <= s.start and s.end <= b for a, b in oos):
                s = Segment(s.start, s.end, WORK, s.crew, s.slot, s.card_inserted, s.manual, s.vehicle)
            out.append(s)
        segs = merge_segments(out)
    return segs


def is_rest(s: Segment, st: Settings) -> bool:
    if s.activity == REST:
        return True
    if s.activity == UNKNOWN and st.unknown_as_rest:
        return True
    return False


def rest_blocks(segs: list[Segment], st: Settings, ferries: list[datetime]) -> list[RestBlock]:
    blocks: list[RestBlock] = []
    for s in segs:
        if not is_rest(s, st):
            continue
        if blocks and blocks[-1].end == s.start:
            b = blocks[-1]
            blocks[-1] = RestBlock(b.start, s.end, b.rest + s.minutes, b.interrupted)
        else:
            blocks.append(RestBlock(s.start, s.end, s.minutes))
    if not ferries:
        return blocks
    # Art. 9: daily rest on ferry/train may be interrupted max. twice, total max. 1 hour
    merged: list[RestBlock] = []
    for b in blocks:
        if merged:
            p = merged[-1]
            gap = minutes_between(p.end, b.start)
            ferry_near = any(p.start - timedelta(hours=2) <= f <= b.end for f in ferries)
            used = p.span - p.rest
            if ferry_near and p.interrupted < 2 and used + gap <= 60:
                merged[-1] = RestBlock(p.start, b.end, p.rest + b.rest, p.interrupted + 1)
                continue
        merged.append(b)
    return merged


def select_weekly(blocks: list[RestBlock], st: Settings, origin: datetime) -> list[RestBlock]:
    """Rests that count as weekly rest periods.

    Every rest of 45 h or more is a regular weekly rest. A rest of 24 to 45 h is a reduced weekly
    rest only if it is needed for Art. 8(6): if the next rest of 24 h or more still begins within
    six 24-hour periods of the end of the previous weekly rest (or of the start of the data), the
    shorter rest was just a long daily rest and needs no compensation.
    """
    cands = [b for b in blocks if b.rest >= 24 * H]
    out: list[RestBlock] = []
    ref_end, ref = origin, None
    for i, c in enumerate(cands):
        if c.rest < 45 * H and i + 1 < len(cands):
            limit = 288 * H if st.passenger_12day and ref is not None and ref.rest >= 45 * H else 144 * H
            if minutes_between(ref_end, cands[i + 1].start) <= limit:
                continue
        out.append(c)
        ref_end, ref = c.end, c
    return out


# ---------------------------------------------------------------------------
def analyse(driver: DriverData, st: Settings | None = None, now: datetime | None = None) -> Analysis:
    st = st or Settings()
    segs = prepare_segments(driver, st)
    an = Analysis(driver=driver, segments=segs)
    if not segs:
        return an
    an.period = (segs[0].start, segs[-1].end)
    data_end = segs[-1].end
    dl = getattr(driver, "download_time", None)
    if dl and segs[0].start < dl < data_end:
        data_end = dl      # the card day runs to midnight, but nothing is known after the download
        an.period = (segs[0].start, data_end)
    ferries = [c.time for c in driver.conditions if c.code in (3, 4)]
    blocks = rest_blocks(segs, st, ferries)
    first = next((s for s in segs if not is_rest(s, st)), segs[0])
    an.weekly_rests = select_weekly(blocks, st, first.start)

    check_breaks(an, segs, st)
    build_shifts(an, segs, blocks, st, data_end)
    check_weekly(an, segs, blocks, st, data_end)
    if st.check_arbzg:
        check_arbzg(an, segs, st)
    check_data(an, segs, st, now)
    if st.departure_check_min > 0:
        check_departure(an, segs, st)
    if st.passenger_12day:
        check_night_12day(an, segs, st)
    if st.loading_break_hint:
        check_loading_breaks(an, segs, st)
    an.violations.sort(key=lambda v: (v.start, v.rule))
    return an


# --- Art. 7: breaks ------------------------------------------------------------
def check_breaks(an: Analysis, segs: list[Segment], st: Settings):
    acc = 0
    first15 = False
    block_start = None
    reported = False
    exceeded_at = None

    def close(at: datetime):
        nonlocal reported
        if reported and block_start is not None:
            an.violations.append(Violation(
                "561-7", _("Lenkzeitunterbrechung nicht eingehalten"), block_start, at, acc, 270,
                cat_above(acc, 5, 6),
                _("Art. 7 VO (EG) 561/2006"),
                _('{0} h Lenkzeit ohne ausreichende Pause (max. 4:30 h, dann 45 min oder 15 + 30 min). Überschritten ab {1:%d.%m.%Y %H:%M} UTC.').format(fmt_minutes(acc), exceeded_at)))
        reported = False

    for s in segs:
        if s.activity == DRIVE:
            if block_start is None:
                block_start = s.start
            new = acc + s.minutes
            if new > 270 and not reported:
                reported = True
                exceeded_at = s.start + timedelta(minutes=270 - acc)
            acc = new
            continue
        breakish = is_rest(s, st) or (st.availability_as_break and s.activity == AVAILABLE)
        if not breakish:
            continue
        m = s.minutes
        if m >= 45 or (first15 and m >= 30):
            close(s.start)
            acc, first15, block_start = 0, False, None
        elif m >= 15:
            first15 = True
    close(segs[-1].end)


# --- Art. 6 / Art. 8: daily driving and daily rest ----------------------------
def build_shifts(an: Analysis, segs: list[Segment], blocks: list[RestBlock], st: Settings,
                 data_end: datetime):
    # first activity that is not rest
    first = next((s for s in segs if not is_rest(s, st)), None)
    if first is None:
        return
    shift_start = first.start
    split_first = None
    ext_per_week: dict[datetime, int] = {}
    reduced_since_weekly = 0
    for b in blocks:
        if b.end <= shift_start:
            continue
        if b.start <= shift_start:
            continue
        if b.rest < st.shift_end_rest_min:
            if b.rest >= 3 * H and split_first is None:
                split_first = b
            continue
        sh = Shift(start=shift_start, end=b.start, rest=b, split_first=split_first)
        reduced_since_weekly = finish_shift(an, segs, sh, st, ext_per_week, reduced_since_weekly, data_end)
        an.shifts.append(sh)
        shift_start = b.end
        split_first = None
        if shift_start >= data_end:
            break
    if shift_start < data_end:
        last = Shift(start=shift_start, end=data_end, rest=None, split_first=split_first)
        fill_totals(segs, last, st)
        if last.driving or last.work:
            limit_h = 30 if last.crew else 24
            if minutes_between(shift_start, data_end) > limit_h * H:
                an.violations.append(Violation(
                    "561-8.2", _("Keine tägliche Ruhezeit innerhalb von 24 Stunden"), shift_start, data_end,
                    0, 11 * H, "VSI", _("Art. 8 Abs. 2 VO (EG) 561/2006"),
                    _('Seit Ende der letzten Ruhezeit am {0:%d.%m.%Y %H:%M} UTC wurde keine tägliche Ruhezeit von mindestens 9 Stunden aufgezeichnet.').format(shift_start)))
            check_daily_driving(an, last, ext_per_week)
            an.shifts.append(last)


def fill_totals(segs: list[Segment], sh: Shift, st: Settings):
    crew_min = total = 0
    for s in segs:
        if s.end <= sh.start or s.start >= sh.end:
            continue
        m = minutes_between(max(s.start, sh.start), min(s.end, sh.end))
        if s.activity == DRIVE:
            sh.driving += m
        elif s.activity == WORK:
            sh.work += m
        elif s.activity == AVAILABLE:
            sh.available += m
        else:
            sh.breaks += m
        if s.activity in (DRIVE, WORK, AVAILABLE):
            total += m
            if s.crew:
                crew_min += m
    sh.crew = total > 0 and crew_min >= 0.8 * total and sh.driving > 0


def check_daily_driving(an: Analysis, sh: Shift, ext_per_week: dict):
    if sh.driving <= 9 * H:
        return
    wk = monday_of(sh.start)
    used = ext_per_week.get(wk, 0)
    if sh.driving <= 10 * H and used < 2:
        ext_per_week[wk] = used + 1
        sh.extended_driving = True
        return
    if sh.driving <= 10 * H:
        an.violations.append(Violation(
            "561-6.1", _("Tageslenkzeit: mehr als zwei Verlängerungen pro Woche"), sh.start, sh.end,
            sh.driving, 9 * H, cat_above(sh.driving, 10, 11, 13.5), _("Art. 6 Abs. 1 VO (EG) 561/2006"),
            _('Tageslenkzeit {0} h. Die Verlängerung auf 10 h ist nur zweimal je Woche erlaubt und wurde in dieser Woche bereits {1}× genutzt.').format(fmt_minutes(sh.driving), used)))
        return
    if used < 2:
        ext_per_week[wk] = used + 1
        an.violations.append(Violation(
            "561-6.1", _("Tageslenkzeit überschritten"), sh.start, sh.end, sh.driving, 10 * H,
            cat_above(sh.driving, 11, 12, 15), _("Art. 6 Abs. 1 VO (EG) 561/2006"),
            _('Tageslenkzeit {0} h (max. 9 h, zweimal pro Woche 10 h).').format(fmt_minutes(sh.driving))))
    else:
        an.violations.append(Violation(
            "561-6.1", _("Tageslenkzeit überschritten"), sh.start, sh.end, sh.driving, 9 * H,
            cat_above(sh.driving, 10, 11, 13.5), _("Art. 6 Abs. 1 VO (EG) 561/2006"),
            _('Tageslenkzeit {0} h (max. 9 h, Verlängerungen dieser Woche bereits ausgeschöpft).').format(fmt_minutes(sh.driving))))


def finish_shift(an: Analysis, segs, sh: Shift, st: Settings, ext_per_week: dict,
                 reduced_since_weekly: int, data_end: datetime | None = None) -> int:
    fill_totals(segs, sh, st)
    check_daily_driving(an, sh, ext_per_week)
    b = sh.rest
    window_h = 30 if sh.crew else 24
    window_end = sh.start + timedelta(hours=window_h)
    # rest portion inside the 24 h (30 h) period
    if b.start >= window_end:
        in_win = 0
    else:
        rest_end = min(b.end, data_end) if data_end is not None else b.end
        in_win = min(b.rest, minutes_between(b.start, min(rest_end, window_end)))
    sh.rest_in_window = in_win
    weekly = any(w is b for w in an.weekly_rests)
    legal = _("Art. 8 Abs. 2 VO (EG) 561/2006")
    if sh.crew:
        if in_win >= 9 * H:
            sh.rest_type = _("Mehrfahrerbetrieb (9 h)")
        else:
            sh.rest_type = _("zu kurz")
            an.violations.append(Violation(
                "561-8.5", _("Tägliche Ruhezeit im Mehrfahrerbetrieb zu kurz"), b.start, b.end, in_win, 9 * H,
                cat_below(in_win, 8, 7), _("Art. 8 Abs. 5 VO (EG) 561/2006"),
                _('Innerhalb von 30 h nach Schichtbeginn nur {0} h Ruhezeit (min. 9 h).').format(fmt_minutes(in_win))))
    elif sh.split_first is not None and in_win >= 9 * H:
        sh.rest_type = _("geteilt (3 + 9 h)")
    elif data_end is not None and b.end >= data_end and window_end > data_end and in_win < 11 * H:
        # rest still running when the data ends (e.g. card downloaded after the shift): not judged yet
        sh.rest_type = _("offen")
    elif in_win >= 11 * H:
        sh.rest_type = _("regulär")
    elif in_win >= 9 * H and sh.split_first is None:
        reduced_since_weekly += 1
        sh.rest_type = _('reduziert ({0}.)').format(reduced_since_weekly)
        if reduced_since_weekly > 3:
            an.violations.append(Violation(
                "561-8.4", _("Mehr als drei reduzierte tägliche Ruhezeiten"), b.start, b.end, in_win, 11 * H,
                cat_below(in_win, 10, 8.5), _("Art. 8 Abs. 4 VO (EG) 561/2006"),
                _('{0}. reduzierte tägliche Ruhezeit ({1} h) zwischen zwei wöchentlichen Ruhezeiten; erlaubt sind höchstens drei.').format(reduced_since_weekly, fmt_minutes(in_win))))
    else:
        sh.rest_type = _("zu kurz")
        if sh.split_first is not None:
            title, limit, cat = _("Geteilte tägliche Ruhezeit zu kurz (3 + 9 h)"), 9 * H, cat_below(in_win, 8, 7)
            txt = (_('Erster Teil {0} h, zweiter Teil innerhalb 24 h nur {1} h (min. 9 h).').format(fmt_minutes(sh.split_first.rest), fmt_minutes(in_win)))
        elif reduced_since_weekly >= 3:
            title, limit, cat = _("Tägliche Ruhezeit zu kurz"), 11 * H, cat_below(in_win, 10, 8.5)
            txt = (_('Nur {0} h Ruhezeit innerhalb von 24 h; die drei erlaubten Reduzierungen sind bereits verbraucht (min. 11 h).').format(fmt_minutes(in_win)))
        else:
            title, limit, cat = _("Reduzierte tägliche Ruhezeit zu kurz"), 9 * H, cat_below(in_win, 8, 7)
            txt = _('Nur {0} h Ruhezeit innerhalb von 24 h nach Schichtbeginn (min. 9 h).').format(fmt_minutes(in_win))
        an.violations.append(Violation("561-8.2", title, b.start, b.end, in_win, limit, cat, legal, txt))
    if weekly:
        sh.rest_type = (_("wöchentlich regulär") if b.rest >= 45 * H else _("wöchentlich reduziert")) + \
            ("" if sh.rest_type in (_("regulär"), _("geteilt (3 + 9 h)")) or sh.rest_type.startswith(_("reduziert"))
             or sh.rest_type.startswith("Mehr") else " – " + sh.rest_type)
        reduced_since_weekly = 0
    return reduced_since_weekly


# --- Art. 6 (2),(3) and Art. 8 (6): weeks -------------------------------------
def check_weekly(an: Analysis, segs: list[Segment], blocks: list[RestBlock], st: Settings,
                 data_end: datetime):
    start = monday_of(segs[0].start)
    weeks = []
    w = start
    while w < data_end:
        e = w + timedelta(days=7)
        ws = WeekSummary(monday=w,
                         driving=sum_activity(segs, {DRIVE}, w, e),
                         work=sum_activity(segs, {WORK}, w, e),
                         available=sum_activity(segs, {AVAILABLE}, w, e),
                         rest=sum_activity(segs, {REST}, w, e))
        weeks.append(ws)
        w = e
    for sh in an.shifts:
        if sh.extended_driving:
            for ws in weeks:
                if ws.monday == monday_of(sh.start):
                    ws.extensions += 1
    an.weeks = weeks
    for ws in weeks:
        if ws.driving > 56 * H:
            an.violations.append(Violation(
                "561-6.2", _("Wöchentliche Lenkzeit überschritten"), ws.monday, ws.monday + timedelta(days=7),
                ws.driving, 56 * H, cat_above(ws.driving, 60, 65, 70), _("Art. 6 Abs. 2 VO (EG) 561/2006"),
                _('Lenkzeit in der Woche ab {0:%d.%m.%Y}: {1} h (max. 56 h).').format(ws.monday, fmt_minutes(ws.driving))))
    for a, b in zip(weeks, weeks[1:]):
        tot = a.driving + b.driving
        if tot > 90 * H:
            an.violations.append(Violation(
                "561-6.3", _("Lenkzeit in zwei Wochen überschritten"), a.monday, b.monday + timedelta(days=7),
                tot, 90 * H, cat_above(tot, 100, 105, 112.5), _("Art. 6 Abs. 3 VO (EG) 561/2006"),
                _('Wochen ab {0:%d.%m.%Y} und {1:%d.%m.%Y}: zusammen {2} h (max. 90 h).').format(a.monday, b.monday, fmt_minutes(tot))))

    weekly = an.weekly_rests
    legal = _("Art. 8 Abs. 6 VO (EG) 561/2006")
    # six 24-hour periods (Art. 8(6a): twelve in international occasional passenger transport)
    def limit_after(prev: RestBlock) -> int:
        return 288 * H if st.passenger_12day and prev.rest >= 45 * H else 144 * H

    for i, (prev, nxt) in enumerate(zip(weekly, weekly[1:])):
        gap = minutes_between(prev.end, nxt.start)
        lim = limit_after(prev)
        if gap > lim:
            ex = gap - lim
            days = lim // (24 * H)
            an.violations.append(Violation(
                "561-8.6", _('Wöchentliche Ruhezeit zu spät begonnen ({0}×24 h)').format(days), prev.end, nxt.start, gap,
                lim, "VSI" if ex >= 12 * H else ("SI" if ex >= 3 * H else "MI"),
                legal if days == 6 else _("Art. 8 Abs. 6a VO (EG) 561/2006"),
                _('Zwischen dem Ende der wöchentlichen Ruhezeit ({0:%d.%m.%Y %H:%M}) und dem Beginn der nächsten liegen {1} h (max. {2} h = {3} 24-Stunden-Zeiträume).').format(prev.end, fmt_minutes(gap), lim // H, days)))
        elif gap > 144 * H:
            # 12-day rule used: afterwards two regular weekly rests, or one regular + one reduced
            # with compensation – checked here as: 69 h at once, or two regular ones in a row
            after = weekly[i + 2] if i + 2 < len(weekly) else None
            ok = nxt.rest >= 69 * H or (nxt.rest >= 45 * H and (after is None or after.rest >= 45 * H))
            if not ok:
                an.violations.append(Violation(
                    "561-8.6a", _("12-Tage-Regel: Ruhezeit danach zu kurz"), nxt.start, nxt.end, nxt.rest, 69 * H,
                    "MI" if nxt.rest > 67 * H else ("SI" if nxt.rest > 65 * H else "VSI"),
                    _("Art. 8 Abs. 6a VO (EG) 561/2006"),
                    _('Nach {0} h ohne Wochenruhe (12-Tage-Regel) müssen zwei regelmäßige wöchentliche Ruhezeiten folgen (oder eine regelmäßige und eine reduzierte mit Ausgleich). Aufgezeichnet: {1} h.').format(fmt_minutes(gap), fmt_minutes(nxt.rest))))
    if weekly and minutes_between(weekly[-1].end, data_end) > limit_after(weekly[-1]):
        last = weekly[-1]
        gap = minutes_between(last.end, data_end)
        lim = limit_after(last)
        ex = gap - lim
        an.violations.append(Violation(
            "561-8.6", _('Wöchentliche Ruhezeit überfällig ({0}×24 h)').format(lim // (24 * H)), last.end, data_end, gap, lim,
            "VSI" if ex >= 12 * H else ("SI" if ex >= 3 * H else "MI"), legal,
            _('Seit {0:%d.%m.%Y %H:%M} keine wöchentliche Ruhezeit (mind. 24 h) aufgezeichnet.').format(last.end)))
    # two reduced weekly rests in a row
    for i, (prev, nxt) in enumerate(zip(weekly, weekly[1:])):
        if prev.rest < 45 * H and nxt.rest < 45 * H:
            if st.international_derogation:
                hint = derogation_check(an, weekly, blocks, i, st, data_end)
                if hint is None:
                    continue
                if hint.category == "INFO":
                    an.violations.append(hint)
                    continue
                reason = hint.text
            else:
                reason = _("(Ausnahme für den grenzüberschreitenden Güterverkehr in Extras › Regelwerke wählen.)")
            an.violations.append(Violation(
                "561-8.6", _("Zwei reduzierte wöchentliche Ruhezeiten hintereinander"), nxt.start, nxt.end,
                nxt.rest, 45 * H, cat_below(nxt.rest, 42, 36) if nxt.rest < 42 * H else "MI", legal,
                _('Wöchentliche Ruhezeiten {0} h und {1} h: in zwei aufeinanderfolgenden Wochen ist mindestens eine regelmäßige Ruhezeit (45 h) vorgeschrieben.').format(fmt_minutes(prev.rest), fmt_minutes(nxt.rest)) + " " + reason))
    # compensation of reduced weekly rests: before the end of the third following week
    for wr in weekly:
        if wr.rest >= 45 * H:
            continue
        deficit = 45 * H - wr.rest
        deadline = monday_of(wr.start) + timedelta(weeks=4)
        ok = False
        for b in blocks:
            if b.start <= wr.start or b.end > deadline:
                continue
            if b.rest >= 45 * H:
                excess = b.rest - 45 * H
            elif any(w is b for w in weekly):
                excess = 0
            elif b.rest >= 9 * H:
                excess = b.rest - 11 * H
            else:
                continue
            if excess >= deficit:
                ok = True
                break
        if ok:
            continue
        if deadline > data_end:
            an.violations.append(Violation(
                "561-8.6b", _("Ausgleich für reduzierte Wochenruhezeit noch offen"), wr.start, deadline,
                deficit, 0, "INFO", _("Art. 8 Abs. 6 Unterabs. 3 VO (EG) 561/2006"),
                _('Reduzierte wöchentliche Ruhezeit ({0} h): {1} h müssen bis {2:%d.%m.%Y} an eine Ruhezeit von mind. 9 h angehängt werden.').format(fmt_minutes(wr.rest), fmt_minutes(deficit), deadline)))
        else:
            an.violations.append(Violation(
                "561-8.6b", _("Reduzierte wöchentliche Ruhezeit nicht ausgeglichen"), wr.start, deadline,
                deficit, 0, "SI", _("Art. 8 Abs. 6 Unterabs. 3 VO (EG) 561/2006"),
                _('Für die reduzierte wöchentliche Ruhezeit vom {0:%d.%m.%Y} ({1} h) wurde der Ausgleich von {2} h nicht bis {3:%d.%m.%Y} genommen.').format(wr.start, fmt_minutes(wr.rest), fmt_minutes(deficit), deadline)))


# --- Art. 8(6) 2nd subparagraph: two reduced weekly rests abroad ----------------
DEROGATION_FROM = datetime(2020, 8, 20, tzinfo=timezone.utc)   # Regulation (EU) 2020/1054
COUNTRY_MAX_AGE = timedelta(days=3)


def country_at(driver: DriverData, t: datetime) -> str | None:
    """Country recorded last before t (place entry or border crossing), None if unknown."""
    found = None
    for when, country in driver.countries:
        if when > t + timedelta(minutes=30):    # end-of-day entry is made right when the rest starts
            break
        found = (when, country)
    if found is None or t - found[0] > COUNTRY_MAX_AGE:
        return None
    return found[1]


def derogation_check(an: Analysis, weekly: list[RestBlock], blocks: list[RestBlock], i: int, st: Settings,
                     data_end: datetime) -> Violation | None:
    """Checks the derogation for the reduced weekly rests weekly[i] and weekly[i + 1].

    None: derogation applies. INFO violation: cannot be decided (yet). Other category: the reason
    in its text why the derogation does not apply.
    """
    prev, nxt = weekly[i], weekly[i + 1]
    legal = _("Art. 8 Abs. 6 Unterabs. 2 und Abs. 6b VO (EG) 561/2006")

    def fail(text):
        return Violation("561-8.6", "", nxt.start, nxt.end, 0, 0, "SI", legal, text)

    def info(text):
        return Violation("561-8.6x", _("Zwei reduzierte Wochenruhezeiten: Ausnahme nicht prüfbar"), nxt.start,
                         nxt.end, nxt.rest, 45 * H, "INFO", legal, text)

    if prev.start < DEROGATION_FROM:
        return fail(_("Die Ausnahme für den grenzüberschreitenden Güterverkehr gilt erst seit dem 20.08.2020."))
    home = {c for c in (an.driver.nation, st.establishment) if c}
    where = [country_at(an.driver, prev.start), country_at(an.driver, nxt.start)]
    if None in where or not home:
        return info(_('Wöchentliche Ruhezeiten {0} h und {1} h hintereinander. Die Ausnahme für den '
                      'grenzüberschreitenden Güterverkehr kann nicht geprüft werden, weil die Karte für den Beginn '
                      'der Ruhezeiten kein Land enthält. Gilt die Ausnahme nicht, ist das ein Verstoß gegen '
                      'Art. 8 Abs. 6.').format(fmt_minutes(prev.rest), fmt_minutes(nxt.rest)))
    inside = [c for c in where if c in home]
    if inside:
        return fail(_('Die Ausnahme gilt nur, wenn beide Ruhezeiten außerhalb des Niederlassungs- und Wohnsitzstaats '
                      'beginnen; Beginn hier: {0} und {1}.').format(where[0], where[1]))
    # every four consecutive weeks containing both rests: at least four weekly rests, two of them regular
    pending = False
    w0 = monday_of(nxt.start) - timedelta(weeks=3)
    while w0 <= monday_of(prev.start):
        w1 = w0 + timedelta(weeks=4)
        if w1 > data_end or w0 < monday_of(an.period[0]):
            pending = True
        else:
            inside_w = [b for b in weekly if w0 <= b.start < w1]
            if len(inside_w) < 4 or sum(1 for b in inside_w if b.rest >= 45 * H) < 2:
                return fail(_('In den vier Wochen ab {0:%d.%m.%Y} liegen {1} wöchentliche Ruhezeiten, davon {2} '
                              'regelmäßige; nötig sind mindestens vier, davon zwei regelmäßige.').format(
                    w0, len(inside_w), sum(1 for b in inside_w if b.rest >= 45 * H)))
        w0 += timedelta(weeks=1)
    # Art. 8(6b): compensation for both before the next weekly rest (may be attached to it)
    deficit = (45 * H - prev.rest) + (45 * H - nxt.rest)
    following = weekly[i + 2] if i + 2 < len(weekly) else None
    if following is None:
        return info(_('Wöchentliche Ruhezeiten {0} h und {1} h im Ausland ({2}, {3}): der Ausgleich von {4} h muss vor '
                      'der nächsten wöchentlichen Ruhezeit genommen werden – noch offen.').format(
            fmt_minutes(prev.rest), fmt_minutes(nxt.rest), where[0], where[1], fmt_minutes(deficit)))
    extra = max(0, following.rest - 45 * H)
    for b in blocks:
        if nxt.end <= b.start and b.end <= following.start and b.rest >= 9 * H:
            extra += max(0, b.rest - 11 * H)
    if extra < deficit:
        return fail(_('Der Ausgleich von {0} h für beide reduzierten Ruhezeiten muss vor der nächsten wöchentlichen '
                      'Ruhezeit genommen werden (Art. 8 Abs. 6b); genommen: {1} h.').format(
            fmt_minutes(deficit), fmt_minutes(extra)))
    if pending:
        return info(_('Wöchentliche Ruhezeiten {0} h und {1} h im Ausland ({2}, {3}). Ob in vier aufeinanderfolgenden '
                      'Wochen vier Wochenruhen (davon zwei regelmäßige) liegen, ist mit den vorhandenen Daten noch '
                      'nicht entscheidbar.').format(fmt_minutes(prev.rest), fmt_minutes(nxt.rest), where[0], where[1]))
    return None


# --- Art. 8(6a)(d): night driving under the 12-day derogation ------------------
def night_minutes(s: Segment, tz) -> int:
    """Minutes of a segment between 22:00 and 06:00 local time."""
    tot, t = 0, s.start
    while t < s.end:
        loc = t.astimezone(tz)
        if loc.hour >= 22 or loc.hour < 6:
            day = loc.date() + timedelta(days=1) if loc.hour >= 22 else loc.date()
            nxt, night = datetime(day.year, day.month, day.day, 6, tzinfo=tz), True
        else:
            nxt, night = datetime(loc.year, loc.month, loc.day, 22, tzinfo=tz), False
        stop = min(s.end, nxt.astimezone(timezone.utc))
        if night:
            tot += minutes_between(t, stop)
        t = stop
    return tot


def check_night_12day(an: Analysis, segs: list[Segment], st: Settings):
    """While the 12-day derogation is used, a single driver may drive at most 3 h between 22:00 and 06:00
    before taking a break (45 min, or 15 + 30 min as in Art. 7)."""
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(st.local_tz)
    except Exception:
        tz = timezone.utc
    weekly = an.weekly_rests
    for a, b in zip(weekly, weekly[1:]):
        if minutes_between(a.end, b.start) <= 144 * H:
            continue
        acc, first15, start, flagged = 0, False, None, False
        for s in segs:
            if s.end <= a.end or s.start >= b.start:
                continue
            if s.activity == DRIVE and not s.crew:
                n = night_minutes(s, tz)
                if n and start is None:
                    start = s.start
                acc += n
                if acc > 3 * H and not flagged:
                    flagged = True
                    an.violations.append(Violation(
                        "561-8.6a", _("12-Tage-Regel: nachts mehr als 3 h ohne Pause gelenkt"), start, s.end, acc,
                        3 * H, "VSI" if acc >= 4.5 * H else "SI", _("Art. 8 Abs. 6a Buchst. d VO (EG) 561/2006"),
                        _('Bei Anwendung der 12-Tage-Regel sind zwischen 22 und 6 Uhr höchstens 3 h Lenkzeit vor '
                          'einer Pause erlaubt; gelenkt: {0} h.').format(fmt_minutes(acc))))
            elif is_rest(s, st):
                if s.minutes >= 45 or (first15 and s.minutes >= 30):
                    acc, first15, start, flagged = 0, False, None, False
                elif s.minutes >= 15:
                    first15 = True


# --- breaks booked while loading or unloading --------------------------------------
def _break_problems(segs: list[Segment], sh: Shift, st: Settings, driver) -> int:
    tmp = Analysis(driver=driver, segments=[])
    check_breaks(tmp, segs, st)
    if st.check_arbzg:
        tmp.shifts = [sh]
        check_arbzg(tmp, segs, st)
    return sum(1 for v in tmp.violations if v.rule in ("561-7", "ArbZG-4"))


def check_loading_breaks(an: Analysis, segs: list[Segment], st: Settings):
    """Art. 4(d): a break is used exclusively for recovery.  Drivers often switch to 'break' while the
    vehicle is loaded or unloaded.  Hint at such breaks:
    * always, when a load/unload entry of the card falls into the break (Smart Tacho 2),
    * when the break lies between two blocks of other work and the break rules would fail without it."""
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(st.local_tz)
    except Exception:
        tz = timezone.utc
    loads = getattr(an.driver, "loads", []) or []
    for sh in an.shifts:
        inside = [s for s in segs if s.end > sh.start and s.start < sh.end]
        if not any(s.activity == WORK for s in inside):
            continue
        base = None
        for i, s in enumerate(inside):
            if s.activity != REST or s.minutes < 15:
                continue
            prev = next((x for x in reversed(inside[:i]) if not is_rest(x, st)), None)
            nxt = next((x for x in inside[i + 1:] if not is_rest(x, st)), None)
            if prev is None or nxt is None:
                continue
            hit = next((t for t, _op in loads if s.start <= t < s.end), None)
            op = next((o for t, o in loads if t == hit), "") if hit else ""
            framed = prev.activity == WORK and nxt.activity == WORK
            if hit is None and not framed:
                continue
            if base is None:
                base = _break_problems(inside, sh, st, an.driver)
            changed = [x if x is not s else Segment(s.start, s.end, WORK, s.crew, s.slot, s.card_inserted,
                                                    s.manual, s.vehicle) for x in inside]
            sh2 = Shift(**{**sh.__dict__, "work": sh.work + s.minutes})
            needed = _break_problems(changed, sh2, st, an.driver) > base
            if hit is None and not needed:
                continue
            a, b = s.start.astimezone(tz), s.end.astimezone(tz)
            if hit is not None:
                title = _("Pause während Be-/Entladen gebucht")
                why = _('Laut Karte um {0:%H:%M} Uhr: {1}.').format(hit.astimezone(tz), op or _("Be-/Entladen"))
            else:
                title = _("Pause zwischen zwei Arbeitsblöcken – war das Be-/Entladen?")
                why = _("Davor und danach ist „Andere Arbeit“ gebucht, typisch für Be- und Entladen.")
            if needed:
                cons = _("Diese Pause wird gebraucht: War es in Wahrheit Arbeit, ist die vorgeschriebene Pause "
                         "nicht eingehalten (Lenkzeitunterbrechung nach Art. 7 VO 561/2006 oder Ruhepause nach "
                         "§ 4 ArbZG).")
            else:
                cons = _("Die Pausenregeln wären auch ohne diese Pause eingehalten.")
            an.violations.append(Violation(
                "PAUSE-LADEN", title, s.start, s.end, s.minutes, 0, "INFO",
                _("Art. 4 Buchst. d VO (EG) 561/2006"),
                _('{0:%d.%m.%Y} {0:%H:%M}–{1:%H:%M} Uhr: {2} min Pause gebucht. {3} Wer in dieser Zeit be- oder '
                  'entlädt, die Ladung sichert oder überwacht oder Papiere macht, arbeitet. Das ist keine Pause '
                  'und muss als „Andere Arbeit“ gebucht werden. {4}').format(a, b, s.minutes, why, cons)))


# --- ArbZG -------------------------------------------------------------------
def check_arbzg(an: Analysis, segs: list[Segment], st: Settings):
    for sh in an.shifts:
        work = sh.driving + sh.work
        if work == 0:
            continue
        # breaks of at least 15 minutes between first and last work
        inside = [s for s in segs if s.end > sh.start and s.start < sh.end]
        work_idx = [i for i, s in enumerate(inside) if s.activity in (DRIVE, WORK)]
        if not work_idx:
            continue
        span = inside[work_idx[0]:work_idx[-1] + 1]
        brk = sum(s.minutes for s in span if is_rest(s, st) and s.minutes >= 15)
        need = 45 if work > 9 * H else (30 if work > 6 * H else 0)
        if brk < need:
            an.violations.append(Violation(
                "ArbZG-4", _("Ruhepausen nach ArbZG zu kurz"), sh.start, sh.end, brk, need, "ArbZG",
                _("§ 4 ArbZG"),
                _('Arbeitszeit {0} h, Pausen (≥ 15 min) nur {1} min, erforderlich {2} min.').format(fmt_minutes(work), brk, need)))
        # max 6 hours of work without a break of at least 15 min
        run = 0
        run_start = None
        flagged = False
        for s in span:
            if s.activity in (DRIVE, WORK, AVAILABLE):
                if run_start is None:
                    run_start = s.start
                if s.activity != AVAILABLE:
                    run += s.minutes
                if run > 6 * H and not flagged:
                    flagged = True
                    an.violations.append(Violation(
                        "ArbZG-4", _("Länger als 6 Stunden ohne Ruhepause gearbeitet"), run_start, s.end, run,
                        6 * H, "ArbZG", _("§ 4 Satz 3 ArbZG"),
                        _("Länger als sechs Stunden hintereinander ohne Ruhepause (≥ 15 min) beschäftigt.")))
            elif is_rest(s, st) and s.minutes >= 15:
                run, run_start, flagged = 0, None, False
        if work > 10 * H:
            an.violations.append(Violation(
                "ArbZG-3", _("Tägliche Arbeitszeit über 10 Stunden"), sh.start, sh.end, work, 10 * H, "ArbZG",
                _("§ 3, § 21a Abs. 4 ArbZG"),
                _('Arbeitszeit (Lenken + andere Arbeit) {0} h in der Schicht (max. 10 h).').format(fmt_minutes(work))))
    for ws in an.weeks:
        work = ws.driving + ws.work
        if work > 60 * H:
            an.violations.append(Violation(
                "ArbZG-21a", _("Wöchentliche Arbeitszeit über 60 Stunden"), ws.monday,
                ws.monday + timedelta(days=7), work, 60 * H, "ArbZG", _("§ 21a Abs. 4 ArbZG"),
                _('Arbeitszeit in der Woche ab {0:%d.%m.%Y}: {1} h (max. 60 h).').format(ws.monday, fmt_minutes(work))))
    if len(an.weeks) >= 16:
        for i in range(len(an.weeks) - 15):
            win = an.weeks[i:i + 16]
            avg = sum(w.driving + w.work for w in win) / 16
            if avg > 48 * H:
                an.violations.append(Violation(
                    "ArbZG-21a", _("Durchschnittliche Wochenarbeitszeit über 48 Stunden"), win[0].monday,
                    win[-1].monday + timedelta(days=7), int(avg), 48 * H, "ArbZG", _("§ 21a Abs. 4 ArbZG"),
                    _('Durchschnitt über 16 Wochen: {0} h pro Woche (max. 48 h).').format(fmt_minutes(avg))))
                break


# --- departure check (§ 23 StVO, § 36 DGUV Vorschrift 70) -----------------------
def check_departure(an: Analysis, segs: list[Segment], st: Settings):
    # Neither law fixes a duration, so this is only a hint: before the first drive of a shift and
    # after a change of vehicle there should be some other work for the departure check.
    need = st.departure_check_min
    for sh in an.shifts:
        window = sh.start
        vehicle = None
        checked = False
        for s in segs:
            if s.end <= sh.start or s.start >= sh.end:
                continue
            if s.activity != DRIVE or s.slot != 0:
                continue
            changed = checked and s.vehicle and vehicle and s.vehicle != vehicle
            if not checked or changed:
                work = sum_activity(segs, {WORK}, window, s.start)
                if work < need:
                    if changed:
                        txt = _('Nach dem Fahrzeugwechsel auf {0} sind vor der ersten Fahrt nur {1} min andere Arbeit '
                                'gebucht. Eine feste Dauer schreibt das Gesetz nicht vor, empfohlen sind 10 bis 15 '
                                'Minuten für die Abfahrtskontrolle.').format(s.vehicle, work)
                    else:
                        txt = _('Vor der ersten Fahrt der Schicht sind nur {0} min andere Arbeit gebucht. Eine feste '
                                'Dauer schreibt das Gesetz nicht vor, empfohlen sind 10 bis 15 Minuten für die '
                                'Abfahrtskontrolle.').format(work)
                    an.violations.append(Violation(
                        "ABF", _("Abfahrtskontrolle möglicherweise nicht gebucht"), window, s.start, work, need,
                        "INFO", _("§ 23 Abs. 1 StVO, § 36 DGUV Vorschrift 70"), txt))
                checked = True
            vehicle = s.vehicle or vehicle
            window = s.end


# --- data quality ---------------------------------------------------------------
def check_data(an: Analysis, segs: list[Segment], st: Settings, now: datetime | None):
    for s in segs:
        if s.activity == UNKNOWN and s.minutes >= 60 and s is not segs[0] and s is not segs[-1]:
            an.violations.append(Violation(
                "DATA-GAP", _("Zeitraum ohne Aufzeichnung"), s.start, s.end, s.minutes, 0, "INFO",
                _("Art. 34 Abs. 3 VO (EU) 165/2014"),
                _('{0} h ohne Kartendaten und ohne Nachtrag. Wird als Ruhezeit gewertet.').format(fmt_minutes(s.minutes))
                if st.unknown_as_rest else _('{0} h ohne Kartendaten.').format(fmt_minutes(s.minutes))))
    drv = an.driver
    if drv.source == _("Fahrerkarte") and drv.last_download:
        if drv.download_time and drv.download_time > drv.last_download:
            ref, when = drv.download_time, _('beim Auslesen am {0:%d.%m.%Y}').format(drv.download_time)
        else:
            ref, when = (now or datetime.now(timezone.utc)), _("heute")
        age = (ref - drv.last_download).days
        if age > st.download_interval_days:
            an.violations.append(Violation(
                "DL-28", _("Fahrerkarte nicht rechtzeitig ausgelesen"), drv.last_download, ref, age * 24 * H,
                st.download_interval_days * 24 * H, "INFO", _("§ 2 Abs. 5 FPersV"),
                _('Vorheriger Download am {0:%d.%m.%Y}, {1} also {2} Tage später (spätestens alle {3} Tage).').format(drv.last_download, when, age, st.download_interval_days)))
    if drv.card_number == "" and drv.source.startswith("Fahrtenschreiber"):
        total = sum(s.minutes for s in segs if s.activity == DRIVE)
        if total:
            an.violations.append(Violation(
                "165-34", _("Fahrten ohne gesteckte Fahrerkarte"), segs[0].start, segs[-1].end, total, 0, "VSI",
                _("Art. 34 Abs. 1 VO (EU) 165/2014"),
                _('Der Fahrtenschreiber hat {0} h Lenkzeit ohne Fahrerkarte aufgezeichnet.').format(fmt_minutes(total))))
