# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""HTML report (also used for PDF export through Qt)."""
from __future__ import annotations

from .i18n import _, N_, table
from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

from . import __version__, __copyright__
from .analysis.engine import Analysis
from .model import fmt_minutes, REST, AVAILABLE, WORK, DRIVE, UNKNOWN, ACTIVITY_LABELS, day_label

COLORS = {DRIVE: "#e4572e", WORK: "#2e86ab", AVAILABLE: "#f2c14e", REST: "#8fbc8f", UNKNOWN: "#d9d9d9"}
CAT_COLORS = {"MSI": "#7b0000", "VSI": "#c0392b", "SI": "#e67e22", "MI": "#d4ac0d",
              "ArbZG": "#5d6d7e", "INFO": "#7f8c8d"}
CAT_LABELS = table({"MSI": N_("schwerster Verstoß"), "VSI": N_("sehr schwer"), "SI": N_("schwer"), "MI": N_("geringfügig"),
              "ArbZG": N_("Arbeitszeitgesetz"), "INFO": N_("Hinweis")})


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
        tds.append(_('<td style="background:{0}" bgcolor="{1}" width="1%">&nbsp;</td>').format(color, color))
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
    h = [_("<html><head><meta charset='utf-8'><style>{0}</style></head><body>").format(css)]
    h.append(_('<h1>Auswertung Lenk- und Ruhezeiten {0}</h1>').format(escape(title_extra)))
    h.append(_("<p class='small'>Erstellt {0:%d.%m.%Y %H:%M} mit TuxoTacho {1} Beta ({2}) – nicht amtlich geprüft · Zeitangaben in {3} · Berechnung in UTC wie im Fahrtenschreiber</p>").format(datetime.now(tz), __version__, __copyright__, escape(str(tz_name))))
    h.append(_("<table width='100%' cellspacing='0'>"))
    rows = [(_("Fahrer"), d.display_name), (_("Kartennummer"), d.card_number or "-"),
            (_("Geburtsdatum"), fdt(d.birth_date, tz) if d.birth_date else "-"),
            (_("Datenquelle"), d.source), (_("Zeitraum"), f"{fdt(p0, tz)} – {fdt(p1, tz)}"),
            (_("Letzter Karten-Download"), fdt(d.last_download, tz) if d.last_download else "-")]
    if d.signature:
        rows.append((_("Signaturen der Datei"), d.signature))
    for k, v in rows:
        h.append(_("<tr><td width='30%'><b>{0}</b></td><td>{1}</td></tr>").format(escape(k), escape(str(v))))
    h.append("</table>")

    h.append(_("<h2>Zusammenfassung</h2><table width='100%' cellspacing='0'><tr>"))
    for cat in ("MSI", "VSI", "SI", "MI", "ArbZG", "INFO"):
        h.append(_("<td><span class='cat' style='background:{0}'>{1}</span> {2}: <b>{3}</b></td>").format(CAT_COLORS[cat], cat, CAT_LABELS[cat], counts.get(cat, 0)))
    h.append("</tr></table>")

    h.append(_("<h2>Verstöße und Hinweise</h2>"))
    if not an.violations:
        h.append(_("<p>Keine Verstöße festgestellt.</p>"))
    else:
        h.append(_("<table width='100%' cellspacing='0'><tr><th>Beginn</th><th>Ende</th><th>Kat.</th><th>Verstoß</th><th>Ist</th>"
                 "<th>Soll</th><th>Rechtsgrundlage</th></tr>"))
        for v in an.violations:
            h.append(_("<tr><td>{0}</td><td>{1}</td><td><span class='cat' style='background:{2}'>{3}</span></td><td><b>{4}</b><br/><span class='small'>{5}</span></td><td class='num'>{6}</td><td class='num'>{7}</td><td class='small'>{8}</td></tr>").format(fdt(v.start, tz), fdt(v.end, tz), CAT_COLORS.get(v.category, '#555'), v.category, escape(v.title), escape(v.text), fmt_minutes(v.value) if v.rule != 'DL-28' else str(v.value // 1440) + ' T', fmt_minutes(v.limit) if v.limit and v.rule != 'DL-28' else ('28 T' if v.rule == 'DL-28' else '-'), escape(v.legal)))
        h.append("</table>")

    h.append(_("<h2>Wochenübersicht (Montag 00:00 UTC)</h2><table width='100%' cellspacing='0'><tr><th>Woche ab</th><th class='num'>Lenken</th>"
             "<th class='num'>Arbeit</th><th class='num'>Bereitschaft</th><th class='num'>Ruhe</th>"
             "<th class='num'>10-h-Tage</th></tr>"))
    for w in an.weeks:
        h.append(_("<tr><td>{0:%d.%m.%Y} (KW {1})</td><td class='num'>{2}</td><td class='num'>{3}</td><td class='num'>{4}</td><td class='num'>{5}</td><td class='num'>{6}</td></tr>").format(w.monday, w.monday.isocalendar()[1], fmt_minutes(w.driving), fmt_minutes(w.work), fmt_minutes(w.available), fmt_minutes(w.rest), w.extensions))
    h.append("</table>")

    from .analysis.summary import table_rows, HEADERS, NOTE
    h.append(_("<h2>Monats- und Jahresübersicht</h2><table width='100%' cellspacing='0'><tr>")
             + "".join(f"<th{'' if i == 0 else ' class=num'}>{escape(x)}</th>" for i, x in enumerate(HEADERS)) + "</tr>")
    for kind, row in table_rows(an, tz):
        st = "" if kind == "month" else " style='font-weight:bold;background:#e8f0f3'"
        h.append(f"<tr{st}>" + "".join(f"<td{'' if i == 0 else ' class=num'}>{escape(str(x))}</td>"
                                       for i, x in enumerate(row)) + "</tr>")
    h.append(_("</table><p class='small'>{0}</p>").format(escape(_(NOTE))))

    h.append(_("<h2>Arbeitstage (Schichten)</h2><table width='100%' cellspacing='0'><tr><th>Beginn</th><th>Ende</th><th class='num'>Lenken</th>"
             "<th class='num'>Arbeit</th><th class='num'>Bereitsch.</th><th class='num'>Pausen</th>"
             "<th>Folgende Ruhezeit</th></tr>"))
    for s in an.shifts:
        rest = f"{fmt_minutes(s.rest.rest)} h, {s.rest_type}" if s.rest else _("offen")
        h.append(_("<tr><td>{0}</td><td>{1}</td><td class='num'>{2}</td><td class='num'>{3}</td><td class='num'>{4}</td><td class='num'>{5}</td><td>{6}{7}</td></tr>").format(fdt(s.start, tz), fdt(s.end, tz), fmt_minutes(s.driving), fmt_minutes(s.work), fmt_minutes(s.available), fmt_minutes(s.breaks), escape(rest), ' · Mehrfahrer' if s.crew else ''))
    h.append("</table>")

    if include_days and an.period:
        h.append(_("<h2>Tagesdiagramme</h2><p class='small'>"))
        for act in (DRIVE, WORK, AVAILABLE, REST, UNKNOWN):
            h.append(_("<span style='background:{0}'>&nbsp;&nbsp;&nbsp;&nbsp;</span> {1} &nbsp; ").format(COLORS[act], ACTIVITY_LABELS[act]))
        h.append(_("· 0–24 Uhr, 15-Minuten-Raster</p><table width='100%' cellspacing='0'>"))
        day = p0.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        end = p1.astimezone(tz)
        while day < end:
            seg_day = [s for s in an.segments if s.end > day and s.start < day + timedelta(days=1)]
            tot = {k: 0 for k in COLORS}
            for s in seg_day:
                m = int((min(s.end, day + timedelta(days=1)) - max(s.start, day)).total_seconds() // 60)
                tot[s.activity] += m
            h.append(_("<tr><td width='14%'>{0}</td><td><table class='bar' width='100%' cellspacing='0'><tr>{1}</tr></table></td><td width='16%' class='small'>L {2} · A {3}</td></tr>").format(day_label(day, 2), day_bar(an, day.astimezone(timezone.utc), tz), fmt_minutes(tot[DRIVE]), fmt_minutes(tot[WORK])))
            day = (day + timedelta(days=1, hours=2)).replace(hour=0)
        h.append("</table>")
    h.append(_("<p class='small'>Die Auswertung ist eine Hilfe für Fahrer und Unternehmen und ersetzt keine "
             "rechtliche Prüfung. Kategorien nach Anhang III RL 2006/22/EG in der Fassung der Delegierten RL (EU) 2024/846.</p>"))
    h.append("</body></html>")
    return "".join(h)
