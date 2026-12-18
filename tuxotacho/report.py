# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""HTML report (also used for PDF export through Qt)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

from . import __version__, __copyright__
from .analysis.engine import Analysis
from .model import fmt_minutes, REST, AVAILABLE, WORK, DRIVE, UNKNOWN, ACTIVITY_LABELS, day_label

COLORS = {DRIVE: "#e4572e", WORK: "#2e86ab", AVAILABLE: "#f2c14e", REST: "#8fbc8f", UNKNOWN: "#d9d9d9"}
CAT_COLORS = {"MSI": "#7b0000", "VSI": "#c0392b", "SI": "#e67e22", "MI": "#d4ac0d",
              "ArbZG": "#5d6d7e", "INFO": "#7f8c8d"}
CAT_LABELS = {"MSI": "schwerster Verstoß", "VSI": "sehr schwer", "SI": "schwer", "MI": "geringfügig",
              "ArbZG": "Arbeitszeitgesetz", "INFO": "Hinweis"}


def tzinfo(name: str | None):
    if not name or name == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(name)
    except Exception:
        return timezone.utc


def fdt(t, tz, fmt="%d.%m.%Y %H:%M") -> str:
    if t is None:
        return "-"
    if isinstance(t, datetime):
        return t.astimezone(tz).strftime(fmt)
    return t.strftime("%d.%m.%Y")


def day_bar(an: Analysis, day: datetime, tz, cells: int = 96) -> str:
    """Table row with coloured cells for one local day (15 minute resolution)."""
    start = day
    step = timedelta(minutes=1440 // cells)
    tds = []
    segs = an.segments
    i = 0
    for c in range(cells):
        a, b = start + c * step, start + (c + 1) * step
        best, best_m = None, 0
        acc = {}
        while i < len(segs) and segs[i].end <= a:
            i += 1
        j = i
        while j < len(segs) and segs[j].start < b:
            s = segs[j]
            m = (min(s.end, b) - max(s.start, a)).total_seconds()
            if m > 0:
                acc[s.activity] = acc.get(s.activity, 0) + m
            j += 1
        if acc:
            # driving wins if it covers at least a third of the cell
            if acc.get(DRIVE, 0) >= step.total_seconds() / 3:
                best = DRIVE
            else:
                best = max(acc, key=acc.get)
        color = COLORS.get(best, "#ffffff")
        tds.append(f'<td style="background:{color}" bgcolor="{color}" width="1%">&nbsp;</td>')
    return "".join(tds)


def html_report(an: Analysis, tz_name: str = "Europe/Berlin", title_extra: str = "",
                include_days: bool = True) -> str:
    tz = tzinfo(tz_name)
    d = an.driver
    p0, p1 = an.period if an.period else (None, None)
    counts = an.counts()
    css = """
    body{font-family:'DejaVu Sans',Arial,sans-serif;font-size:9pt;color:#222}
    h1{font-size:15pt;color:#0b4f6c;margin-bottom:2px} h2{font-size:11.5pt;color:#0b4f6c;border-bottom:1px solid #0b4f6c;margin-top:16px}
    table{border-collapse:collapse;width:100%} th{background:#0b4f6c;color:white;text-align:left;padding:3px}
    td{padding:2px 3px;border-bottom:1px solid #ddd;vertical-align:top} .num{text-align:right}
    .cat{color:white;font-weight:bold;padding:1px 4px} .small{font-size:7.5pt;color:#555}
    .bar td{border:none;padding:0;height:12px}
    """
    h = [f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>"]
    h.append(f"<h1>Auswertung Lenk- und Ruhezeiten {escape(title_extra)}</h1>")
    h.append(f"<p class='small'>Erstellt {datetime.now(tz):%d.%m.%Y %H:%M} mit TuxoTacho {__version__} Beta ({__copyright__}) – nicht amtlich geprüft · "
             f"Zeitangaben in {escape(str(tz_name))} · Berechnung in UTC wie im Fahrtenschreiber</p>")
    h.append("<table width='100%' cellspacing='0'>")
    rows = [("Fahrer", d.display_name), ("Kartennummer", d.card_number or "-"),
            ("Geburtsdatum", fdt(d.birth_date, tz) if d.birth_date else "-"),
            ("Datenquelle", d.source), ("Zeitraum", f"{fdt(p0, tz)} – {fdt(p1, tz)}"),
            ("Letzter Karten-Download", fdt(d.last_download, tz) if d.last_download else "-")]
    for k, v in rows:
        h.append(f"<tr><td width='30%'><b>{escape(k)}</b></td><td>{escape(str(v))}</td></tr>")
    h.append("</table>")

    h.append("<h2>Zusammenfassung</h2><table width='100%' cellspacing='0'><tr>")
    for cat in ("MSI", "VSI", "SI", "MI", "ArbZG", "INFO"):
        h.append(f"<td><span class='cat' style='background:{CAT_COLORS[cat]}'>{cat}</span> "
                 f"{CAT_LABELS[cat]}: <b>{counts.get(cat, 0)}</b></td>")
    h.append("</tr></table>")

    h.append("<h2>Verstöße und Hinweise</h2>")
    if not an.violations:
        h.append("<p>Keine Verstöße festgestellt.</p>")
    else:
        h.append("<table width='100%' cellspacing='0'><tr><th>Beginn</th><th>Ende</th><th>Kat.</th><th>Verstoß</th><th>Ist</th>"
                 "<th>Soll</th><th>Rechtsgrundlage</th></tr>")
        for v in an.violations:
            h.append(f"<tr><td>{fdt(v.start, tz)}</td><td>{fdt(v.end, tz)}</td>"
                     f"<td><span class='cat' style='background:{CAT_COLORS.get(v.category, '#555')}'>"
                     f"{v.category}</span></td><td><b>{escape(v.title)}</b><br/>"
                     f"<span class='small'>{escape(v.text)}</span></td>"
                     f"<td class='num'>{fmt_minutes(v.value) if v.rule != 'DL-28' else str(v.value // 1440) + ' T'}</td>"
                     f"<td class='num'>{fmt_minutes(v.limit) if v.limit and v.rule != 'DL-28' else ('28 T' if v.rule == 'DL-28' else '-')}</td>"
                     f"<td class='small'>{escape(v.legal)}</td></tr>")
        h.append("</table>")

    h.append("<h2>Wochenübersicht (Montag 00:00 UTC)</h2><table width='100%' cellspacing='0'><tr><th>Woche ab</th><th class='num'>Lenken</th>"
             "<th class='num'>Arbeit</th><th class='num'>Bereitschaft</th><th class='num'>Ruhe</th>"
             "<th class='num'>10-h-Tage</th></tr>")
    for w in an.weeks:
        h.append(f"<tr><td>{w.monday:%d.%m.%Y} (KW {w.monday.isocalendar()[1]})</td>"
                 f"<td class='num'>{fmt_minutes(w.driving)}</td><td class='num'>{fmt_minutes(w.work)}</td>"
                 f"<td class='num'>{fmt_minutes(w.available)}</td><td class='num'>{fmt_minutes(w.rest)}</td>"
                 f"<td class='num'>{w.extensions}</td></tr>")
    h.append("</table>")

    from .analysis.summary import table_rows, HEADERS, NOTE
    h.append("<h2>Monats- und Jahresübersicht</h2><table width='100%' cellspacing='0'><tr>"
             + "".join(f"<th{'' if i == 0 else ' class=num'}>{escape(x)}</th>" for i, x in enumerate(HEADERS)) + "</tr>")
    for kind, row in table_rows(an, tz):
        st = "" if kind == "month" else " style='font-weight:bold;background:#e8f0f3'"
        h.append(f"<tr{st}>" + "".join(f"<td{'' if i == 0 else ' class=num'}>{escape(str(x))}</td>"
                                       for i, x in enumerate(row)) + "</tr>")
    h.append(f"</table><p class='small'>{escape(NOTE)}</p>")

    h.append("<h2>Arbeitstage (Schichten)</h2><table width='100%' cellspacing='0'><tr><th>Beginn</th><th>Ende</th><th class='num'>Lenken</th>"
             "<th class='num'>Arbeit</th><th class='num'>Bereitsch.</th><th class='num'>Pausen</th>"
             "<th>Folgende Ruhezeit</th></tr>")
    for s in an.shifts:
        rest = f"{fmt_minutes(s.rest.rest)} h, {s.rest_type}" if s.rest else "offen"
        h.append(f"<tr><td>{fdt(s.start, tz)}</td><td>{fdt(s.end, tz)}</td><td class='num'>{fmt_minutes(s.driving)}</td>"
                 f"<td class='num'>{fmt_minutes(s.work)}</td><td class='num'>{fmt_minutes(s.available)}</td>"
                 f"<td class='num'>{fmt_minutes(s.breaks)}</td><td>{escape(rest)}"
                 f"{' · Mehrfahrer' if s.crew else ''}</td></tr>")
    h.append("</table>")

    if include_days and an.period:
        h.append("<h2>Tagesdiagramme</h2><p class='small'>")
        for act in (DRIVE, WORK, AVAILABLE, REST, UNKNOWN):
            h.append(f"<span style='background:{COLORS[act]}'>&nbsp;&nbsp;&nbsp;&nbsp;</span> "
                     f"{ACTIVITY_LABELS[act]} &nbsp; ")
        h.append("· 0–24 Uhr, 15-Minuten-Raster</p><table width='100%' cellspacing='0'>")
        day = p0.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        end = p1.astimezone(tz)
        while day < end:
            seg_day = [s for s in an.segments if s.end > day and s.start < day + timedelta(days=1)]
            tot = {k: 0 for k in COLORS}
            for s in seg_day:
                m = int((min(s.end, day + timedelta(days=1)) - max(s.start, day)).total_seconds() // 60)
                tot[s.activity] += m
            h.append(f"<tr><td width='14%'>{day_label(day, 2)}</td><td><table class='bar' width='100%' cellspacing='0'><tr>"
                     f"{day_bar(an, day.astimezone(timezone.utc), tz)}</tr></table></td>"
                     f"<td width='16%' class='small'>L {fmt_minutes(tot[DRIVE])} · A {fmt_minutes(tot[WORK])}</td></tr>")
            day = (day + timedelta(days=1, hours=2)).replace(hour=0)
        h.append("</table>")
    h.append("<p class='small'>Die Auswertung ist eine Hilfe für Fahrer und Unternehmen und ersetzt keine "
             "rechtliche Prüfung. Kategorien nach Anhang III RL 2006/22/EG (VO (EU) 2016/403).</p>")
    h.append("</body></html>")
    return "".join(h)
