# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stundenzettel (time sheet) from driver card data, written as LibreOffice Calc file (.ods).

One sheet per month in the layout of a classic Stundenzettel: date, begin, breaks,
availability and end of every shift, the month totals below the table. Begin and end
come from inserting and withdrawing the card; a fixed number of minutes before and after
can be added (preparation, way to the vehicle, paperwork).

The file is written with the standard library only (zip + XML), no extra package needed.
"""
from __future__ import annotations

import calendar
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape

from .i18n import _, N_, table
from .model import REST, AVAILABLE, DriverData

MONTH_NAMES = table([N_("Januar"), N_("Februar"), N_("März"), N_("April"), N_("Mai"), N_("Juni"), N_("Juli"),
               N_("August"), N_("September"), N_("Oktober"), N_("November"), N_("Dezember")])

# card withdrawn for less than this inside a shift = break, not the end of the shift
SHIFT_GAP = timedelta(hours=7)


@dataclass
class ShiftTimes:
    day: date
    card_in: datetime            # local time
    card_out: datetime           # local time
    breaks: int = 0              # minutes (rest while inserted + card withdrawn in between)
    available: int = 0           # minutes of availability (Bereitschaft)
    begin: datetime | None = None
    end: datetime | None = None

    @property
    def presence(self) -> int:
        return int((self.end - self.begin).total_seconds() // 60)


def shifts(driver: DriverData, tz, before: int = 0, after: int = 0) -> dict[date, ShiftTimes]:
    """Shifts by local start date. Rest or a withdrawn card of SHIFT_GAP or more ends a
    shift; shorter rests and withdrawals count as break. Begin and end are the insertion
    and withdrawal of the card, if the card was in for less than an hour of rest before
    the first or after the last activity."""
    segs = sorted((s for d in driver.days for s in d.segments if s.card_inserted and s.end > s.start),
                  key=lambda s: s.start)
    # timeline of (start, end, kind): "rest" (card in), "out" (card withdrawn), "avail", "work"
    line: list[list] = []
    for s in segs:
        if line and s.start > line[-1][1]:
            line.append([line[-1][1], s.start, "out"])
        kind = "rest" if s.activity == REST else "avail" if s.activity == AVAILABLE else "work"
        if line and line[-1][2] == kind and line[-1][1] == s.start:
            line[-1][1] = s.end
        else:
            line.append([s.start, s.end, kind])
    # split into shifts at pauses (rest + withdrawn card in a row) of SHIFT_GAP or more
    runs: list[tuple] = []          # (pause before, parts, pause after)
    cur: list = []
    lead: list = []
    pause: list = []
    for part in line:
        if part[2] in ("rest", "out"):
            pause.append(part)
            continue
        if cur and pause[-1:] and pause[-1][1] - pause[0][0] >= SHIFT_GAP:
            runs.append((lead, cur, pause))
            cur = []
        if cur:
            cur.extend(pause)
        else:
            lead = pause
        pause = []
        cur.append(part)
    if cur:
        runs.append((lead, cur, pause))
    out: dict[date, ShiftTimes] = {}
    hour = timedelta(hours=1)
    for lead, body, trail in runs:
        t_in, t_out = body[0][0], body[-1][1]
        # card inserted shortly before the first activity / withdrawn shortly after the last one
        if lead and lead[-1][2] == "rest" and lead[-1][1] - lead[-1][0] < hour:
            t_in = lead[-1][0]
        if trail and trail[0][2] == "rest" and trail[0][1] - trail[0][0] < hour:
            t_out = trail[0][1]
        mins = lambda kinds: sum(int((p[1] - p[0]).total_seconds() // 60) for p in body if p[2] in kinds)
        brk, avail = mins(("rest", "out")), mins(("avail",))
        t_in, t_out = t_in.astimezone(tz), t_out.astimezone(tz)
        day = t_in.date()
        if day in out:
            # second shift on the same day: one line from the first begin to the last end
            prev = out[day]
            gap = int((t_in - prev.card_out).total_seconds() // 60)
            prev.card_out, prev.breaks = t_out, prev.breaks + gap + brk
            prev.available += avail
        else:
            out[day] = ShiftTimes(day, t_in, t_out, brk, avail)
    for st in out.values():
        st.begin = st.card_in - timedelta(minutes=before)
        st.end = st.card_out + timedelta(minutes=after)
    return out


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = (h + l_ - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def holidays(year: int) -> list[tuple[str, date]]:
    """Public holidays (Germany, incl. Fronleichnam and Allerheiligen as in NRW)."""
    e = easter(year)
    return [
        (_("Neujahr"), date(year, 1, 1)),
        (_("Karfreitag"), e - timedelta(days=2)),
        (_("Ostersonntag"), e),
        (_("Ostermontag"), e + timedelta(days=1)),
        (_("Tag der Arbeit"), date(year, 5, 1)),
        (_("Christi Himmelfahrt"), e + timedelta(days=39)),
        (_("Pfingstmontag"), e + timedelta(days=50)),
        (_("Fronleichnam"), e + timedelta(days=60)),
        (_("Tag der Deutschen Einheit"), date(year, 10, 3)),
        (_("Allerheiligen"), date(year, 11, 1)),
        (_("1. Weihnachtstag"), date(year, 12, 25)),
        (_("2. Weihnachtstag"), date(year, 12, 26)),
    ]


# ---------------------------------------------------------------------------
# ODS writer

def _dur(minutes: int) -> str:
    return f"PT{minutes // 60:02d}H{minutes % 60:02d}M00S"


def _clock(t: datetime) -> str:
    return f"PT{t.hour:02d}H{t.minute:02d}M00S"


def _s(text: str, style: str = "") -> str:
    st = f' table:style-name="{style}"' if style else ""
    return (f'<table:table-cell{st} office:value-type="string"><text:p>{escape(text)}</text:p>'
            f'</table:table-cell>')


def _empty(style: str = "", n: int = 1) -> str:
    st = f' table:style-name="{style}"' if style else ""
    rep = f' table:number-columns-repeated="{n}"' if n > 1 else ""
    return f'<table:table-cell{st}{rep}/>'


def _time(value: str | None, style: str, formula: str = "") -> str:
    f = f' table:formula="{escape(formula)}"' if formula else ""
    if value is None:
        return f'<table:table-cell table:style-name="{style}"{f}/>'
    return (f'<table:table-cell table:style-name="{style}"{f} office:value-type="time" '
            f'office:time-value="{value}"/>')


def _num(value: float, style: str, formula: str = "") -> str:
    f = f' table:formula="{escape(formula)}"' if formula else ""
    return (f'<table:table-cell table:style-name="{style}"{f} office:value-type="float" '
            f'office:value="{value:g}"><text:p>{value:g}</text:p></table:table-cell>')


def _row(cells: str, style: str = "ro1") -> str:
    return f'<table:table-row table:style-name="{style}">{cells}</table:table-row>'


def _sheet_styles(sheet: str) -> str:
    """Cell styles of one month sheet. Conditional formats need the sheet in their base
    address, so every month gets its own set."""
    base = f"{sheet}.A4"
    hol = (f'<style:map style:condition="is-true-formula(COUNTIF($Feiertage.$B$2:$B$13;[.$A4])&gt;0)" '
           f'style:apply-style-name="Feiertag" style:base-cell-address="{base}"/>')
    we = (f'<style:map style:condition="is-true-formula(WEEKDAY([.$A4];2)&gt;5)" '
          f'style:apply-style-name="Wochenende" style:base-cell-address="{base}"/>')
    cell = ('<style:table-cell-properties fo:border="0.74pt solid #000000"/>'
            '<style:paragraph-properties fo:text-align="center"/>')
    grey = ('<style:table-cell-properties fo:background-color="#cccccc" fo:border="0.74pt solid #000000"/>'
            '<style:paragraph-properties fo:text-align="center"/>')
    p = sheet.replace(" ", "_")
    return (f'<style:style style:name="{p}_d" style:family="table-cell" style:parent-style-name="Default" '
            f'style:data-style-name="Ndate">{cell}{hol}{we}</style:style>'
            f'<style:style style:name="{p}_t" style:family="table-cell" style:parent-style-name="Default" '
            f'style:data-style-name="Ntime">{cell}{hol}</style:style>'
            f'<style:style style:name="{p}_g" style:family="table-cell" style:parent-style-name="Default" '
            f'style:data-style-name="Ndur">{grey}{hol}</style:style>')


def _month_sheet(year: int, month: int, sheet: str, title: str, days: dict[date, ShiftTimes]) -> str:
    p = sheet.replace(" ", "_")
    rows = [
        _row(f'<table:table-cell table:style-name="title" table:number-columns-spanned="5" '
             f'office:value-type="string"><text:p>{escape(title)}</text:p></table:table-cell>'
             + '<table:covered-table-cell table:number-columns-repeated="4"/>', "ro2"),
        _row(_empty("Default", 5)),
        _row("".join(_s(h, "head") for h in (_("Datum"), _("Beginn"), _("Pausen"), _("Bereitschaft"), _("Ende")))),
    ]
    n_days = calendar.monthrange(year, month)[1]
    tot_brk = tot_av = tot_pres = n_work = 0
    for d in range(1, 32):
        if d > n_days:
            rows.append(_row(_empty("plain_d") + _empty(f"{p}_t") + _empty(f"{p}_g", 2) + _empty(f"{p}_t")))
            continue
        day = date(year, month, d)
        st = days.get(day)
        cells = (f'<table:table-cell table:style-name="{p}_d" office:value-type="date" '
                 f'office:date-value="{day.isoformat()}"/>')
        if st:
            cells += (_time(_clock(st.begin), f"{p}_t") + _time(_dur(st.breaks), f"{p}_g")
                      + _time(_dur(st.available), f"{p}_g") + _time(_clock(st.end), f"{p}_t"))
            tot_brk += st.breaks
            tot_av += st.available
            tot_pres += st.presence
            n_work += 1
        else:
            cells += _empty(f"{p}_t") + _empty(f"{p}_g", 2) + _empty(f"{p}_t")
        rows.append(_row(cells))
    # row 35: sums of the columns
    rows.append(_row(_s(_("Gesamt"), "sum") + _empty("sum")
                     + _time(_dur(tot_brk), "sum_dur", "of:=SUM([.C4:.C34])")
                     + _time(_dur(tot_av), "sum_dur", "of:=SUM([.D4:.D34])") + _empty("sum")))
    rows.append(_row(_empty("Default", 5)))
    work = tot_pres - tot_brk - tot_av
    rows += [
        _row(_s(_("Gesamtzeiten"), "bold")),
        _row(_s(_("Arbeitstage")) + _empty(n=2) + _num(n_work, "right", "of:=COUNT([.B4:.B34])")),
        _row(_s(_("Anwesenheit (Beginn bis Ende)")) + _empty(n=2)
             + _time(_dur(tot_pres), "dur", "of:=SUMPRODUCT(MOD([.E4:.E34]-[.B4:.B34];1))")),
        _row(_s(_("Pausen")) + _empty(n=2) + _time(_dur(tot_brk), "dur", "of:=[.C35]")),
        _row(_s(_("Bereitschaft")) + _empty(n=2) + _time(_dur(tot_av), "dur", "of:=[.D35]")),
        _row(_s(_("Arbeitszeit (ohne Pausen und Bereitschaft)")) + _empty(n=2)
             + _time(_dur(work), "dur_bold", "of:=[.D39]-[.D40]-[.D41]")),
        _row(_empty()),
        _row(_s(_("Legende"))),
        _row(_s(_("Wochenende")) + _empty("lg_we")),
        _row(_s(_("Feiertag")) + _empty("lg_hol")),
        _row(_s(_("Urlaub")) + _empty("lg_vac")),
        _row(_s(_("Krank")) + _empty("lg_sick")),
        _row(_s(_("Dienstfrei")) + _empty("lg_off")),
    ]
    cols = ('<table:table-column table:style-name="co_date"/>'
            '<table:table-column table:style-name="co_val" table:number-columns-repeated="4"/>')
    return f'<table:table table:name="{escape(sheet)}" table:style-name="ta1">{cols}{"".join(rows)}</table:table>'


def _holiday_sheet(year: int) -> str:
    rows = [_row(_s(_("Feiertag"), "head") + _s(_("Datum"), "head"))]
    for name, d in holidays(year):
        rows.append(_row(_s(name, "box") + f'<table:table-cell table:style-name="box_date" office:value-type="date" '
                         f'office:date-value="{d.isoformat()}"/>'))
    cols = '<table:table-column table:style-name="co_wide"/><table:table-column table:style-name="co_val"/>'
    return f'<table:table table:name="Feiertage" table:style-name="ta1">{cols}{"".join(rows)}</table:table>'


_NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
       'xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0" '
       'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2" '
       'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
       'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
       'office:version="1.3"')

_BORDER = 'fo:border="0.74pt solid #000000"'

_COMMON = f'''<number:date-style style:name="Ndate"><number:day number:style="long"/><number:text>.</number:text><number:month number:style="long"/><number:text>.</number:text><number:year/></number:date-style>
<number:time-style style:name="Ntime"><number:hours number:style="long"/><number:text>:</number:text><number:minutes number:style="long"/></number:time-style>
<number:time-style style:name="Ndur" number:truncate-on-overflow="false"><number:hours number:style="long"/><number:text>:</number:text><number:minutes number:style="long"/></number:time-style>
<style:style style:name="co_date" style:family="table-column"><style:table-column-properties style:column-width="2.6cm"/></style:style>
<style:style style:name="co_val" style:family="table-column"><style:table-column-properties style:column-width="2.6cm"/></style:style>
<style:style style:name="co_wide" style:family="table-column"><style:table-column-properties style:column-width="5cm"/></style:style>
<style:style style:name="ro1" style:family="table-row"><style:table-row-properties style:row-height="0.452cm" style:use-optimal-row-height="true"/></style:style>
<style:style style:name="ro2" style:family="table-row"><style:table-row-properties style:row-height="0.631cm"/></style:style>
<style:style style:name="ta1" style:family="table"><style:table-properties table:display="true"/></style:style>
<style:style style:name="title" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties {_BORDER} style:vertical-align="middle"/><style:paragraph-properties fo:text-align="center"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="head" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties {_BORDER}/><style:paragraph-properties fo:text-align="center"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="box" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties {_BORDER}/></style:style>
<style:style style:name="box_date" style:family="table-cell" style:parent-style-name="Default" style:data-style-name="Ndate"><style:table-cell-properties {_BORDER}/><style:paragraph-properties fo:text-align="center"/></style:style>
<style:style style:name="plain_d" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties {_BORDER}/></style:style>
<style:style style:name="sum" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#ffaa95" {_BORDER}/><style:paragraph-properties fo:text-align="center"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="sum_dur" style:family="table-cell" style:parent-style-name="Default" style:data-style-name="Ndur"><style:table-cell-properties fo:background-color="#ffaa95" {_BORDER}/><style:paragraph-properties fo:text-align="center"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="bold" style:family="table-cell" style:parent-style-name="Default"><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="right" style:family="table-cell" style:parent-style-name="Default"><style:paragraph-properties fo:text-align="end"/></style:style>
<style:style style:name="dur" style:family="table-cell" style:parent-style-name="Default" style:data-style-name="Ndur"><style:paragraph-properties fo:text-align="end"/></style:style>
<style:style style:name="dur_bold" style:family="table-cell" style:parent-style-name="Default" style:data-style-name="Ndur"><style:paragraph-properties fo:text-align="end"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="lg_we" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#ffff00"/></style:style>
<style:style style:name="lg_hol" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#b4c7dc"/></style:style>
<style:style style:name="lg_vac" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#00a933"/></style:style>
<style:style style:name="lg_sick" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#ff3838"/></style:style>
<style:style style:name="lg_off" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#800080"/></style:style>'''

_STYLES = f'''<?xml version="1.0" encoding="UTF-8"?>
<office:document-styles {_NS}><office:styles>
<style:style style:name="Default" style:family="table-cell"/>
<style:style style:name="Feiertag" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#b4c7dc"/></style:style>
<style:style style:name="Wochenende" style:family="table-cell" style:parent-style-name="Default"><style:table-cell-properties fo:background-color="#ffff00"/></style:style>
</office:styles></office:document-styles>'''

_MANIFEST = '''<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">
<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/>
</manifest:manifest>'''


def write_ods(path, driver: DriverData, year: int, tz, before: int = 0, after: int = 0) -> int:
    """Write the time sheet of one year (12 month sheets + holidays). Returns the number of shifts."""
    all_days = {d: s for d, s in shifts(driver, tz, before, after).items() if d.year == year}
    name = driver.display_name
    styles, sheets = [], []
    for m in range(1, 13):
        sheet = MONTH_NAMES[m - 1]
        styles.append(_sheet_styles(sheet))
        title = _("Stundenzettel {0} {1} – {2}").format(sheet, year, name)
        sheets.append(_month_sheet(year, m, sheet, title, {d: s for d, s in all_days.items() if d.month == m}))
    sheets.append(_holiday_sheet(year))
    content = (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document-content {_NS}>'
               f'<office:automatic-styles>{_COMMON}{"".join(styles)}</office:automatic-styles>'
               f'<office:body><office:spreadsheet>{"".join(sheets)}</office:spreadsheet></office:body>'
               f'</office:document-content>')
    meta = (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document-meta {_NS}><office:meta>'
            f'<meta:generator>TuxoTacho</meta:generator>'
            f'<meta:creation-date>{datetime.now():%Y-%m-%dT%H:%M:%S}</meta:creation-date>'
            f'</office:meta></office:document-meta>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.spreadsheet",
                   compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml", _MANIFEST, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("styles.xml", _STYLES, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("meta.xml", meta, compress_type=zipfile.ZIP_DEFLATED)
    return len(all_days)
