# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt main window of TuxoTacho."""
from __future__ import annotations

from .. import i18n
from ..i18n import _, N_
import os
import sys
import traceback
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QObject, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPalette, QFont, QTextDocument, QPageLayout, QPageSize
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView, QLabel, QFileDialog, QMessageBox,
    QSplitter, QToolBar, QDialog, QFormLayout, QComboBox, QCheckBox, QPushButton, QProgressBar,
    QDialogButtonBox, QRadioButton, QScrollArea, QListWidget, QListWidgetItem, QFrame, QGridLayout, QTextBrowser,
    QStyle, QSpinBox, QDoubleSpinBox, QLineEdit, QSystemTrayIcon, QCalendarWidget, QInputDialog,
)
from PySide6.QtCore import QDate, QLocale
from PySide6.QtGui import QTextCharFormat

from .. import __version__, __copyright__, archive
from ..errorlog import log, log_file, setup as setup_errorlog
from ..analysis.engine import analyse, Settings, Analysis
from ..analysis.summary import summarise, MONTHS
from ..binreader import to_jsonable
from ..model import fmt_minutes, DriverData, DayRecord
from ..parsers import load_file, load_bytes, CardFile, VuFile, ParseError
from ..parsers.card import FILE_TITLES
from ..parsers.vu import BLOCK_TITLES
from ..report import html_report, CAT_COLORS, CAT_LABELS, tzinfo, fdt
from ..signature import verify as verify_signatures, VALID as SIG_VALID, INVALID as SIG_INVALID
from html import escape
from .widgets import TimelineWidget, SpeedChart, OverviewStrip, SpanChart

ACCENT = "#0b7a75"
TIMEOUT_MS = 65000


# ---------------------------------------------------------------------------
def make_settings(cfg: dict) -> Settings:
    st = Settings()
    st.unknown_as_rest = cfg.get("unknown_as_rest", True)
    st.check_arbzg = cfg.get("check_arbzg", True)
    st.international_derogation = cfg.get("international", False)
    st.establishment = cfg.get("establishment", "")
    st.availability_as_break = cfg.get("availability_as_break", False)
    st.passenger_12day = cfg.get("transport", "goods") == "passenger_int"
    st.departure_check_min = int(cfg.get("departure_check", 10))
    st.loading_break_hint = cfg.get("loading_hint", True)
    st.local_tz = cfg.get("tz", "Europe/Berlin")
    if st.passenger_12day:
        st.international_derogation = False
    return st


def table(headers: list[str], rows: list[list], colors: dict | None = None) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setAlternatingRowColors(True)
    t.setWordWrap(True)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            it = QTableWidgetItem("" if val is None else str(val))
            if colors and (r, c) in colors:
                it.setBackground(QColor(colors[(r, c)]))
                it.setForeground(QColor("white"))
            t.setItem(r, c, it)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def day_detail_widget(an: Analysis, day, tz) -> QWidget:
    """Activities, totals and violations of one local calendar day."""
    from ..model import ACTIVITY_LABELS, Segment
    start = datetime(day.year, day.month, day.day, tzinfo=tz)
    end = start + timedelta(days=1)
    segs = []
    for s_ in an.segments:
        a, b = max(s_.start, start), min(s_.end, end)
        if b > a:
            segs.append((a, b, s_))
    tot = {}
    rows = []
    for a, b, s_ in segs:
        m = int((b - a).total_seconds() // 60)
        tot[s_.activity] = tot.get(s_.activity, 0) + m
        flags = []
        if s_.manual:
            flags.append(_("nachgetragen"))
        if s_.crew:
            flags.append(_("Mehrfahrer"))
        if not s_.card_inserted:
            flags.append(_("ohne Karte"))
        rows.append([a.astimezone(tz).strftime("%H:%M"),
                     "24:00" if b == end else b.astimezone(tz).strftime("%H:%M"),
                     fmt_minutes(m), ACTIVITY_LABELS.get(s_.activity, "?"), s_.vehicle or "", ", ".join(flags)])
    km = sum(d.distance for d in an.driver.days if d.date.date() == day and d.distance < 9999)
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    summ = (_('Lenken <b>{0}</b> · Arbeit <b>{1}</b> · Bereitschaft <b>{2}</b> · Ruhe/Pause <b>{3}</b> · Arbeitszeit <b>{4}</b> · <b>{5} km</b>').format(fmt_minutes(tot.get(3, 0)), fmt_minutes(tot.get(2, 0)), fmt_minutes(tot.get(1, 0)), fmt_minutes(tot.get(0, 0)), fmt_minutes(tot.get(3, 0) + tot.get(2, 0)), km))
    shifts = [sh for sh in an.shifts if sh.start < end and sh.end > start]
    for sh in shifts:
        summ += (_('<br>Schicht {0} – {1}: Lenken {2}, Ruhezeit danach {3}').format(fdt(sh.start, tz), fdt(sh.end, tz), fmt_minutes(sh.driving), fmt_minutes(sh.rest.rest) + ' (' + sh.rest_type + ')' if sh.rest else _('offen')))
    lab = QLabel(summ)
    lab.setWordWrap(True)
    v.addWidget(lab)
    tabs = QTabWidget()
    tabs.addTab(table([_("Von"), _("Bis"), _("Dauer"), _("Tätigkeit"), _("Fahrzeug"), _("Hinweis")], rows), _("Tätigkeiten des Tages"))
    vis = [x for x in an.violations if x.start < end and x.end > start]
    vrows, colors = [], {}
    for i, x in enumerate(vis):
        vrows.append([fdt(x.start, tz), fdt(x.end, tz), x.category, x.title, x.text, x.legal])
        colors[(i, 2)] = CAT_COLORS.get(x.category, "#555")
    n = len([x for x in vis if not x.is_info])
    if len(vis) - n == 1:
        tab_title = _('Verstöße an diesem Tag ({0}, {1} Hinweis)').format(n, 1)
    elif len(vis) > n:
        tab_title = _('Verstöße an diesem Tag ({0}, {1} Hinweise)').format(n, len(vis) - n)
    else:
        tab_title = _('Verstöße an diesem Tag ({0})').format(n)
    tabs.addTab(table([_("Beginn"), _("Ende"), _("Kat."), _("Verstoß"), _("Details"), _("Rechtsgrundlage")], vrows, colors),
                tab_title)
    v.addWidget(tabs, 1)
    return w


def summary_tab(an: Analysis, tz) -> QWidget:
    from ..analysis.summary import table_rows, HEADERS, NOTE
    rows = table_rows(an, tz)
    t = table(HEADERS, [r for _k, r in rows])
    hl = t.palette().color(QPalette.AlternateBase)
    for i, (kind, _r) in enumerate(rows):
        if kind == "month":
            continue
        for c in range(t.columnCount()):
            it = t.item(i, c)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            if kind == "total":
                it.setBackground(QColor("#0b4f6c"))
                it.setForeground(QColor("white"))
    for c in range(1, t.columnCount()):
        for i in range(t.rowCount()):
            t.item(i, c).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.addWidget(t, 1)
    n = QLabel(_(NOTE))
    n.setWordWrap(True)
    n.setStyleSheet("color: palette(placeholder-text); padding: 4px;")
    v.addWidget(n)
    return w


def fmt_value(v, tz) -> str:
    if isinstance(v, datetime):
        return v.astimezone(tz).strftime("%d.%m.%Y %H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%d.%m.%Y")
    if v is None:
        return "-"
    if isinstance(v, bool):
        return _("ja") if v else _("nein")
    s = str(v)
    return s if len(s) < 120 else s[:117] + "…"


def vehicles_tree(uses: list, tz, on_day) -> tuple[QTreeWidget, int]:
    """Vehicles grouped by registration; each group lists its single uses (double click opens the day)."""
    groups: dict[str, list] = {}
    for x in uses:
        plate = f"{x['vehicle']['nation']} {x['vehicle']['number']}".strip()
        groups.setdefault(plate, []).append(x)
    tree = QTreeWidget()
    tree.setHeaderLabels([_("Kennzeichen"), _("Nutzungen"), _("Tage"), _("Erste Nutzung"), _("Letzte Nutzung"),
                          _("Strecke"), _("km Beginn"), _("km Ende"), _("FIN")])
    tree.setAlternatingRowColors(True)
    tree.setRootIsDecorated(True)
    tree.setToolTip(_("Pfeil oder Doppelklick auf ein Fahrzeug zeigt die einzelnen Nutzungen, "
                      "Doppelklick auf eine Nutzung öffnet den Tag"))

    def stamp(x, key):
        return x.get(key) or datetime.min.replace(tzinfo=timezone.utc)

    def km(x):
        d = x.get("distance")
        return d if isinstance(d, int) and 0 <= d < 10000 else 0

    order = sorted(groups.items(), key=lambda kv: max(stamp(x, "last_use") for x in kv[1]), reverse=True)
    for plate, xs in order:
        xs.sort(key=lambda x: stamp(x, "first_use"), reverse=True)
        days = {x["first_use"].astimezone(tz).date() for x in xs if x.get("first_use")}
        vin = next((x.get("vin") for x in xs if x.get("vin")), "")
        top = QTreeWidgetItem([plate, str(len(xs)), str(len(days)), fdt(xs[-1].get("first_use"), tz),
                               fdt(xs[0].get("last_use"), tz), f"{sum(km(x) for x in xs)} km", "", "", vin])
        f = top.font(0)
        f.setBold(True)
        top.setFont(0, f)
        for x in xs:
            child = QTreeWidgetItem(["", "", "", fdt(x.get("first_use"), tz), fdt(x.get("last_use"), tz),
                                     f"{km(x)} km", str(x.get("odometer_begin", "")), str(x.get("odometer_end", "")),
                                     x.get("vin", "")])
            if x.get("first_use"):
                child.setData(0, Qt.UserRole, x["first_use"].astimezone(tz).date())
            top.addChild(child)
        tree.addTopLevelItem(top)
    for c in range(tree.columnCount()):
        tree.resizeColumnToContents(c)

    def activated(item, _col):
        d = item.data(0, Qt.UserRole)
        if d:
            on_day(d)
    tree.itemDoubleClicked.connect(activated)
    return tree, len(groups)


def fill_tree(parent: QTreeWidgetItem, value, tz, depth=0):
    if isinstance(value, dict):
        for k, v in value.items():
            if k.startswith("_"):
                continue
            it = QTreeWidgetItem([str(k), "" if isinstance(v, (dict, list)) else fmt_value(v, tz)])
            parent.addChild(it)
            fill_tree(it, v, tz, depth + 1)
    elif isinstance(value, list):
        parent.setText(1, _('{0} Einträge').format(len(value)))
        for i, v in enumerate(value[:2000]):
            if isinstance(v, DayRecord):
                tot = v.totals()
                it = QTreeWidgetItem([v.date.strftime("%d.%m.%Y"),
                                      _('Lenken {0}, Arbeit {1}, {2} km, {3} Abschnitte').format(fmt_minutes(tot[3]), fmt_minutes(tot[2]), v.distance, len(v.segments))])
                parent.addChild(it)
                continue
            if isinstance(v, (tuple,)) and len(v) == 2 and isinstance(v[0], datetime):
                it = QTreeWidgetItem([fmt_value(v[0], tz), _('{0} Sekundenwerte, max {1} km/h').format(len(v[1]), max(v[1]))])
                parent.addChild(it)
                continue
            it = QTreeWidgetItem([f"[{i + 1}]", "" if isinstance(v, (dict, list)) else fmt_value(v, tz)])
            parent.addChild(it)
            fill_tree(it, v, tz, depth + 1)


def info_panel(title: str, subtitle: str, pairs: list[tuple[str, str]], on_link=None) -> QWidget:
    """Stammdaten für die Seitenleiste: Abschnitte ("## Titel") mit zweispaltigen Zeilen."""
    w = QFrame()
    w.setObjectName("card")
    v = QVBoxLayout(w)
    v.setSpacing(2)
    head = QLabel(_("<b style='font-size:12pt'>{0}</b><br><span>{1}</span>").format(title, subtitle))
    head.setWordWrap(True)
    v.addWidget(head)
    grid = None
    row = 0
    for k, val in pairs:
        if k.startswith("## "):
            sec = QLabel(f"<b>{k[3:]}</b>")
            sec.setStyleSheet("margin-top:8px; border-bottom:1px solid palette(mid); padding-bottom:2px;")
            v.addWidget(sec)
            grid = None
            continue
        if grid is None:
            gw = QWidget()
            grid = QGridLayout(gw)
            grid.setContentsMargins(0, 2, 0, 0)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(1)
            grid.setColumnStretch(1, 1)
            v.addWidget(gw)
            row = 0
        lk = QLabel(k + ":" if k else "")
        lk.setStyleSheet("color: palette(placeholder-text);")
        lv = QLabel(val or "-")
        lv.setWordWrap(True)
        if "<a href" in (val or "") and on_link is not None:
            lv.linkActivated.connect(on_link)
        else:
            lv.setTextInteractionFlags(Qt.TextSelectableByMouse)
        grid.addWidget(lk, row, 0, Qt.AlignTop)
        grid.addWidget(lv, row, 1)
        row += 1
    v.addStretch(1)
    return w


def info_grid(pairs: list[tuple[str, str]]) -> QWidget:
    w = QFrame()
    w.setObjectName("card")
    g = QGridLayout(w)
    for i, (k, v) in enumerate(pairs):
        lk = QLabel(k)
        lk.setStyleSheet("color: palette(placeholder-text); font-weight: 600;")
        lv = QLabel(v)
        lv.setTextInteractionFlags(Qt.TextSelectableByMouse)
        g.addWidget(lk, i, 0, Qt.AlignTop)
        g.addWidget(lv, i, 1, Qt.AlignTop)
    g.setColumnStretch(1, 1)
    return w


class Badge(QLabel):
    def __init__(self, text, on_click=None):
        super().__init__(text)
        self.on_click = on_click
        if on_click:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(_("Klicken: nur diese Beanstandungen anzeigen"))

    def mousePressEvent(self, ev):
        if self.on_click:
            self.on_click()


def badge_row(counts: dict, on_click=None) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for cat in ("MSI", "VSI", "SI", "MI", "ArbZG", "INFO"):
        n = counts.get(cat, 0)
        lab = Badge(_("<div style='font-size:20pt;font-weight:700'>{0}</div><div>{1} · {2}</div>").format(n, cat, CAT_LABELS[cat]),
                    (lambda c=cat: on_click(c)) if on_click and n else None)
        lab.setAlignment(Qt.AlignCenter)
        col = CAT_COLORS[cat] if n else "#9aa5ab"
        lab.setStyleSheet(f"background:{col};color:white;border-radius:8px;padding:8px 12px;")
        h.addWidget(lab)
    return w


def changelog_section(version: str) -> str:
    """The section of CHANGELOG.md for a version, if the file is installed (source install)."""
    for p in (Path(__file__).resolve().parents[2] / "CHANGELOG.md", Path(sys.prefix) / "share" / "doc" / "tuxotacho" / "CHANGELOG.md"):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        out, on = [], False
        for line in text.splitlines():
            if line.startswith("## "):
                if on:
                    break
                on = (line[3:].split() or [""])[0] == version
                continue
            if on:
                out.append(line)
        return "\n".join(out).strip()
    return ""


def sig_pairs(obj) -> list:
    """Info rows for the signature check (card or vehicle unit file)."""
    sig = verify_signatures(obj)
    rows = [(_("Signaturen"), sig.label)]
    if sig.status != SIG_VALID and sig.detail:
        rows.append((_("Hinweis"), sig.detail))
    return rows


def objection_text(v) -> str:
    """What exactly is objected: actual vs. allowed value."""
    if v.rule == "DL-28":
        return _('Ist: <b>{0} Tage</b> · erlaubt: höchstens 28 Tage').format(v.value // 1440)
    if v.rule == "ABF":
        return _('Ist: <b>{0} min</b> · keine feste Vorschrift, empfohlen 10–15 min · Einstellung: {1} min').format(v.value, v.limit)
    if not v.limit:
        return ""
    if v.value > v.limit:
        return (_("Ist: <b>{0} h</b> · erlaubt: höchstens {1} h · <span style='color:#c0392b'><b>{2} h zu viel</b></span>").format(fmt_minutes(v.value), fmt_minutes(v.limit), fmt_minutes(v.value - v.limit)))
    return (_("Ist: <b>{0} h</b> · vorgeschrieben: mindestens {1} h · <span style='color:#c0392b'><b>{2} h zu wenig</b></span>").format(fmt_minutes(v.value), fmt_minutes(v.limit), fmt_minutes(v.limit - v.value)))


class TipsDialog(QDialog):
    """Plain-language summary for the driver: what was noticed and what to do better."""

    COLORS = {"good": "#2e7d32", "note": "#5d6d7e", "warn": "#c0392b"}

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setWindowTitle(_('Auswertung und Tipps – {0}').format(view.driver.display_name))
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel(_("Zeitraum:")))
        self.scope = QComboBox()
        if view.since:
            self.scope.addItem(_('seit dem letzten Download ({0})').format(fdt(view.since, view.win.tz, '%d.%m.%Y')), view.since)
        self.scope.addItem(_("gesamter Zeitraum der Datei"), None)
        top.addWidget(self.scope)
        top.addStretch(1)
        lay.addLayout(top)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(self.open_rule)
        lay.addWidget(self.text, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close)
        lay.addWidget(bb)
        self.scope.currentIndexChanged.connect(self.fill)
        self.fill()

    def fill(self, *_a):
        from ..analysis.tips import tips
        self.tips = tips(self.view.analysis, self.scope.currentData())
        h = [_("<p>Was in der Auswertung aufgefallen ist und was du besser machen kannst. Die Hinweise ersetzen "
               "keine rechtliche Beratung.</p>")]
        for i, t in enumerate(self.tips):
            col = self.COLORS.get(t.level, "#5d6d7e")
            h.append(f"<div style='border-left:5px solid {col};padding-left:8px;margin:10px 0'>"
                     f"<b style='color:{col};font-size:12pt'>{escape(t.title)}</b><br>{escape(t.text)}")
            if t.rules and t.count:
                h.append(" <a href='tip:{0}'>{1}</a>".format(i, escape(_("Fundstellen anzeigen"))))
            h.append("</div>")
        self.text.setHtml("".join(h))

    def open_rule(self, url):
        t = self.tips[int(url.toString().split(":", 1)[1])]
        ViolationsDialog(self.view, None, self.scope.currentData(), rules=set(t.rules), title=t.title).show()


class ViolationsDialog(QDialog):
    """Nur die Beanstandungen einer Kategorie – mit genau dem betroffenen Zeitraum."""

    def __init__(self, view, category: str, since=None, rules=None, title: str = ""):
        super().__init__(view)
        self.view, self.tz = view, view.win.tz
        self.items = [v for v in view.analysis.violations if (category is None or v.category == category)
                      and (rules is None or v.rule in rules)
                      and (since is None or (v.end or v.start) > since)]
        if title:
            self.setWindowTitle(_('{0} – {1} Fundstellen').format(title, len(self.items)))
        else:
            self.setWindowTitle(_('{0} · {1} – {2} Beanstandungen').format(category, CAT_LABELS[category], len(self.items)))
        self.resize(1100, 640)
        lay = QHBoxLayout(self)
        self.list = QListWidget()
        self.list.setMaximumWidth(420)
        self.list.setWordWrap(True)
        for v in self.items:
            it = QListWidgetItem(f"{fdt(v.start, self.tz, '%d.%m.%Y %H:%M')}\n{v.title}")
            self.list.addItem(it)
        lay.addWidget(self.list)
        self.detail = QScrollArea()
        self.detail.setWidgetResizable(True)
        lay.addWidget(self.detail, 1)
        self.list.currentRowChanged.connect(self.show_item)
        if self.items:
            self.list.setCurrentRow(0)

    def show_item(self, row):
        if row < 0:
            return
        v = self.items[row]
        tz = self.tz
        end = v.end or v.start
        w = QWidget()
        lay = QVBoxLayout(w)
        col = CAT_COLORS.get(v.category, "#555")
        head = QLabel(_("<span style='background:{0};color:white;padding:2px 6px'><b>{1}</b></span> <b style='font-size:13pt'>{2}</b>").format(col, v.category, v.title))
        lay.addWidget(head)
        info = QLabel(
            _("<p>Zeitraum: <b>{0} – {1}</b></p><p>{2}</p><p>{3}</p><p style='color:gray'>Rechtsgrundlage: {4}</p>").format(fdt(v.start, tz), fdt(end, tz), objection_text(v), v.text, v.legal))
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(info)
        if end > v.start:
            lay.addWidget(SpanChart(self.view.analysis.segments, v.start, end, tz))
            from ..model import ACTIVITY_LABELS
            rows = []
            for s_ in self.view.analysis.segments:
                a, b = max(s_.start, v.start), min(s_.end, end)
                if b <= a:
                    continue
                rows.append([fdt(a, tz), fdt(b, tz), fmt_minutes(int((b - a).total_seconds() // 60)),
                             ACTIVITY_LABELS.get(s_.activity, "?"), s_.vehicle or ""])
            lay.addWidget(QLabel(_('<b>Tätigkeiten im beanstandeten Zeitraum ({0})</b>').format(len(rows))))
            lay.addWidget(table([_("Von"), _("Bis"), _("Dauer"), _("Tätigkeit"), _("Fahrzeug")], rows), 1)
        else:
            lay.addStretch(1)
        self.detail.setWidget(w)


# ---------------------------------------------------------------------------
class DriverView(QWidget):
    """Analysis of one driver: overview, timeline, violations, weeks, shifts, card data."""

    def __init__(self, driver: DriverData, window: "MainWindow", card: CardFile | None = None):
        super().__init__()
        self.driver = driver
        self.card = card
        self.win = window
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.strip = OverviewStrip(on_day=lambda d: self.goto_day(d))
        self.strip.setToolTip(_("Übersicht der letzten 8 Wochen – Klick öffnet den Tag, Mausrad blättert"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.strip)
        lay.addWidget(self.tabs)
        self.refresh()

    def refresh(self):
        tz = self.win.tz
        cur = self.tabs.currentIndex()
        self.tabs.clear()
        self.analysis = an = analyse(self.driver, self.win.settings)
        d = self.driver

        # overview
        ov = QWidget()
        v = QVBoxLayout(ov)
        head = QLabel(_("<h2 style='margin:0'>{0}</h2><span>{1}</span>").format(d.display_name, d.source))
        v.addWidget(head)
        lang = {"de": _("Deutsch"), "en": _("Englisch"), "pl": _("Polnisch"), "fr": _("Französisch"), "nl": _("Niederländisch"),
                "cs": _("Tschechisch"), "ro": _("Rumänisch"), "it": _("Italienisch"), "es": _("Spanisch")}
        pairs = [(_("## Karteninhaber"), ""), (_("Nachname"), d.surname or "-"), (_("Vorname"), d.first_names or "-"),
                 (_("Geburtstag"), fmt_value(d.birth_date, tz) if d.birth_date else "-")]
        if self.card is not None:
            ident = self.card.identification
            c = ident.get("card", {})
            lg = (ident.get("holder", {}) or {}).get("language")
            if lg:
                pairs.append((_("Sprache"), lang.get(str(lg).lower(), lg)))
            pairs += [(_("## Fahrerkarte"), ""), (_("Nummer"), d.card_number or "-"),
                      (_("Behörde"), c.get("issuing_authority", "-")), (_("Land"), c.get("issuing_state", "-")),
                      (_("Ausgestellt"), fmt_value(c.get("issue_date"), tz)[:10]),
                      (_("Gültig seit"), fmt_value(c.get("validity_begin"), tz)[:10]),
                      (_("Gültig bis"), fmt_value(c.get("expiry_date"), tz)[:10]),
                      (_("Generation"), self.card.generation_label)]
            if d.history_days:
                pairs.append((_("Aus dem Archiv"), _('+{0} ältere Tage aus {1} früheren Downloads').format(
                    d.history_days, d.history_files)))
            pairs += sig_pairs(self.card)
            lic = self.card.best("Driving_Licence_Info") or {}
            if lic:
                pairs += [(_("## Führerschein"), ""), (_("Nummer"), lic.get("number", "-")),
                          (_("Behörde"), lic.get("issuing_authority", "-")), (_("Land"), lic.get("issuing_nation", "-"))]
            pairs += [(_("## Letzter Download"), ""),
                      (_("Datum"), fmt_value(d.last_download, tz) if d.last_download else "-")]
        else:
            pairs.append((_("Kartennummer"), d.card_number or "-"))
        self.base_pairs = pairs
        self.months, self.years = summarise(an, tz)
        from ..analysis.posting import posting_by_month
        try:
            home = self.win.cfg.get("establishment") or d.nation or "D"
            self.postings = posting_by_month(an, home, tz)
        except Exception:
            log.exception("Auslandszeiten nicht ermittelt")
            self.postings = {}
        if not hasattr(self, "side_period"):
            self.side_period = (self.years[-1].year, None) if self.years else None
        self.info_pairs = self.side_pairs()
        self.info_title = (d.display_name, d.source)
        since = self.since = self.badge_since()
        recent = {}
        for x in an.violations:
            if since is None or (x.end or x.start) > since:
                recent[x.category] = recent.get(x.category, 0) + 1
        v.addWidget(QLabel(_("<b>Verstöße seit dem letzten Download</b> (ab {0})").format(fdt(since, tz, '%d.%m.%Y %H:%M'))
                           if since else _("<b>Ergebnis der Auswertung</b>")))
        v.addWidget(badge_row(recent, lambda cat: ViolationsDialog(self, cat, self.since).show()))
        from ..analysis.tips import tips as _tips, WARN
        tl = _tips(an, since)
        nw = sum(1 for t in tl if t.level == WARN)
        tb = QPushButton("💡  " + (_("Auswertung und Tipps anzeigen – {0} Verbesserungsvorschläge").format(len(tl))
                                    if nw else _("Auswertung und Tipps anzeigen")))
        tb.setToolTip(_("Was ist aufgefallen und was kann der Fahrer besser machen – in einfachen Worten."))
        tb.setCursor(Qt.PointingHandCursor)
        col = "#d35400" if nw else "#1e8a7a"
        tb.setStyleSheet(f"QPushButton{{background:{col};color:white;font-weight:bold;font-size:12pt;"
                         "border:none;border-radius:8px;padding:10px 16px;text-align:left}"
                         "QPushButton:hover{background:#e67e22}" if nw else
                         f"QPushButton{{background:{col};color:white;font-weight:bold;font-size:12pt;"
                         "border:none;border-radius:8px;padding:10px 16px;text-align:left}"
                         "QPushButton:hover{background:#26a69a}")
        tb.clicked.connect(self.show_tips)
        v.addWidget(tb)
        low = [m for m in self.months if self.wage_check(m).status == "low"]
        if low:
            w_ = QLabel("<b>" + _("Mindestlohn unterschritten: {0}").format(
                ", ".join(m.label for m in low)) + "</b>")
            w_.setWordWrap(True)
            w_.setStyleSheet("background:#c0392b;color:white;border-radius:6px;padding:8px;")
            v.addWidget(w_)
        if an.segments:
            from .remaining_view import RemainingSummary
            v.addWidget(RemainingSummary(self))
        if self.card is not None:
            exp = self.card.identification.get("card", {}).get("expiry_date")
            try:
                succ = archive.successor_card(d.card_number, d.display_name, exp)
            except Exception:
                succ = None
            if succ is None and isinstance(exp, datetime) and exp - datetime.now(timezone.utc) <= timedelta(days=archive.EXPIRY_WARN_DAYS):
                left = (exp - datetime.now(timezone.utc)).days
                msg = (_('Fahrerkarte abgelaufen seit {0}').format(fdt(exp, tz, '%d.%m.%Y')) if left < 0 else
                       _('Fahrerkarte läuft am {0} ab (noch {1} Tage) – neue Karte spätestens 15 Werktage vorher beantragen.').format(fdt(exp, tz, '%d.%m.%Y'), left))
                w_ = QLabel(f"<b>{msg}</b>")
                w_.setStyleSheet("background:#c0392b;color:white;border-radius:6px;padding:8px;")
                v.addWidget(w_)
        if self.card is not None and self.card.errors:
            v.addWidget(QLabel(_("<span style='color:#c0392b'>Lesefehler: ") + "; ".join(self.card.errors) + "</span>"))
        v.addStretch(1)
        self.tabs.addTab(ov, _("Übersicht"))
        self.strip.set_data(an.segments, tz)
        if an.segments:
            from .remaining_view import RemainingPanel
            self.remaining = RemainingPanel(self)
            self.tabs.addTab(self.remaining, _("Restzeiten"))

        # timeline
        tl = TimelineWidget()
        tl.set_data(an.segments, an.violations, tz)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(tl)
        legend = QLabel("  ".join(
            f"<span style='background:{c}'>&nbsp;&nbsp;&nbsp;&nbsp;</span> {n}" for c, n in
            (("#e4572e", _("Lenken")), ("#2e86ab", _("Arbeit")), ("#f2c14e", _("Bereitschaft")),
             ("#8fbc8f", _("Ruhe")), ("#d9d9d9", _("keine Daten")))) + _("   ▼ Verstoß  · gemustert = nachgetragen"))
        box = QWidget()
        bl = QVBoxLayout(box)
        # day navigation (visible in single-day mode)
        self.day_nav = QWidget()
        nl = QHBoxLayout(self.day_nav)
        nl.setContentsMargins(0, 0, 0, 0)
        prev_b, next_b = QPushButton(_("◀ Vortag")), QPushButton(_("Folgetag ▶"))
        self.day_title = QLabel()
        all_b = QPushButton(_("Alle Tage anzeigen"))
        prev_b.clicked.connect(lambda: self.step_day(-1))
        next_b.clicked.connect(lambda: self.step_day(1))
        all_b.clicked.connect(lambda: self.show_day(None))
        nl.addWidget(prev_b)
        nl.addWidget(self.day_title, 1, Qt.AlignCenter)
        nl.addWidget(next_b)
        nl.addWidget(all_b)
        self.day_nav.hide()
        bl.addWidget(self.day_nav)
        bl.addWidget(legend)
        bl.addWidget(sc, 1)
        self.day_detail = QWidget()
        self.day_detail_lay = QVBoxLayout(self.day_detail)
        self.day_detail_lay.setContentsMargins(0, 0, 0, 0)
        self.day_detail.hide()
        bl.addWidget(self.day_detail, 3)
        self.timeline, self.timeline_scroll = tl, sc
        self.current_day = None
        self.timeline_tab = self.tabs.addTab(box, _("Tätigkeiten"))
        # calendar data: local date -> (driving, work, worst category)
        self.day_info = {}
        for s_ in an.segments:
            dday = s_.start.astimezone(tz).date()
            dr, wk, cat = self.day_info.get(dday, (0, 0, None))
            if s_.activity == 3:
                dr += s_.minutes
            elif s_.activity == 2:
                wk += s_.minutes
            self.day_info[dday] = (dr, wk, cat)
        order = ["MSI", "VSI", "SI", "MI", "ArbZG"]
        for vi in an.violations:
            if vi.category not in order:
                continue
            dday = vi.start.astimezone(tz).date()
            dr, wk, cat = self.day_info.get(dday, (0, 0, None))
            if cat is None or order.index(vi.category) < order.index(cat):
                self.day_info[dday] = (dr, wk, vi.category)

        # violations (all, or only those of the day chosen in the calendar)
        t = table([_("Beginn"), _("Ende"), _("Kat."), _("Verstoß"), _("Details"), _("Rechtsgrundlage")], [])
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(3, QHeaderView.Interactive)
        t.setColumnWidth(3, 300)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        t.horizontalHeader().sectionResized.connect(lambda *a: t.resizeRowsToContents())
        self.viol_table = t
        self.viol_tab = self.tabs.addTab(t, "")
        self.fill_violations(None)

        # weeks
        rows = [[_('KW {0}/{1}').format(w.monday.isocalendar()[1], w.monday.isocalendar()[0]), w.monday.strftime("%d.%m.%Y"),
                 fmt_minutes(w.driving), fmt_minutes(w.work), fmt_minutes(w.available),
                 fmt_minutes(w.driving + w.work), w.extensions] for w in an.weeks]
        colors = {}
        for i, w in enumerate(an.weeks):
            if w.driving > 56 * 60:
                colors[(i, 2)] = "#c0392b"
            if w.driving + w.work > 60 * 60:
                colors[(i, 5)] = "#5d6d7e"
        self.tabs.addTab(table([_("Woche"), _("ab Montag"), _("Lenken"), _("Arbeit"), _("Bereitschaft"), _("Arbeitszeit (ArbZG)"),
                                "10-h-Tage"], rows, colors), _("Wochen"))

        # shifts
        rows = []
        for s in an.shifts:
            rows.append([fdt(s.start, tz), fdt(s.end, tz), fmt_minutes(s.driving), fmt_minutes(s.work),
                         fmt_minutes(s.available), fmt_minutes(s.breaks),
                         _('{0} ({1} in 24 h)').format(fmt_minutes(s.rest.rest), fmt_minutes(s.rest_in_window)) if s.rest else _("offen"),
                         s.rest_type, _("ja") if s.crew else ""])
        self.tabs.addTab(table([_("Beginn"), _("Ende"), _("Lenken"), _("Arbeit"), _("Bereitsch."), _("Pausen"), _("Ruhezeit danach"),
                                _("Art der Ruhezeit"), _("Mehrfahrer")], rows), _("Arbeitstage"))
        self.tabs.addTab(summary_tab(an, tz), _("Monate / Jahre"))

        if self.card is not None:
            self._card_tabs(tz)
        if 0 <= cur < self.tabs.count():
            self.tabs.setCurrentIndex(cur)

    def _card_tabs(self, tz):
        cf = self.card
        ev = cf.best("Events_Data") or []
        self.tabs.addTab(table([_("Beginn"), _("Ende"), _("Ereignis"), _("Fahrzeug")],
                               [[fdt(e["begin"], tz), fdt(e["end"], tz), e["description"],
                                 f"{e['vehicle']['nation']} {e['vehicle']['number']}"] for e in ev]),
                         _('Ereignisse ({0})').format(len(ev)))
        fa = cf.best("Faults_Data") or []
        self.tabs.addTab(table([_("Beginn"), _("Ende"), _("Störung"), _("Fahrzeug")],
                               [[fdt(e["begin"], tz), fdt(e["end"], tz), e["description"],
                                 f"{e['vehicle']['nation']} {e['vehicle']['number']}"] for e in fa]),
                         _('Störungen ({0})').format(len(fa)))
        ve = cf.best("Vehicles_Used") or []
        tree, plates = vehicles_tree(ve, tz, lambda d: self.goto_day(d))
        self.tabs.addTab(tree, _('Fahrzeuge ({0})').format(plates))
        ca = cf.best("Control_Activity_Data") or {}
        ca = [ca] if isinstance(ca, dict) and ca.get("time") else (ca if isinstance(ca, list) else [])
        rows = []
        for x in ca:
            bits = x.get("control_bits")
            txt = x.get("control_type", "")
            has = (lambda bit, word: "✔" if (bits & bit if bits is not None else word in txt) else "")
            t = x.get("time")
            cc = x.get("control_card") or {}
            veh = x.get("vehicle") or {}
            rows.append([t.astimezone(tz).isocalendar()[1] if t else "", fdt(t, tz),
                         f"{veh.get('nation', '')} {veh.get('number', '')}".strip(),
                         has(0x80, _("Karte heruntergeladen")), has(0x40, _("FE heruntergeladen")),
                         has(0x10, _("Anzeige")), has(0x20, _("Ausdruck")), has(0x08, _("Straßenkontrolle")),
                         cc.get("type", ""), f"{cc.get('nation', '')} {cc.get('number', '')}".strip(),
                         (f"{fdt(x['download_begin'], tz, '%d.%m.%Y')} – {fdt(x['download_end'], tz, '%d.%m.%Y')}"
                          if x.get("download_begin") else "")])
        kt = table(["KW", _("Datum"), _("Fahrzeug"), _("Download Karte"), _("Download Speicher"), _("Anzeige"), _("Drucken"),
                    _("Straßenkontrolle"), _("Kartentyp"), _("Kartennummer"), _("Heruntergeladener Zeitraum")], rows)
        for r_ in range(kt.rowCount()):
            for c_ in range(3, 8):
                kt.item(r_, c_).setTextAlignment(Qt.AlignCenter)
                kt.item(r_, c_).setForeground(QColor("#0b7a75"))
        self.tabs.addTab(kt, _('Kontrollen ({0})').format(len(ca)))
        sc_ = cf.best("Specific_Conditions") or []
        self.tabs.addTab(table([_("Zeit"), _("Sonderfall")],
                               [[fdt(x["time"], tz), x.get("description", "")] for x in reversed(sc_)]),
                         _('Sonderfälle ({0})').format(len(sc_)))
        pl = cf.best("Places") or []
        self.tabs.addTab(table([_("Zeit"), _("Eintrag"), _("Land"), _("Region"), _("km-Stand"), "GNSS"],
                               [[fdt(x["time"], tz), x["entry"], x["country"], x["region"], x["odometer"],
                                 (f"{x['gnss'].get('lat')}, {x['gnss'].get('lon')}" if x.get("gnss") else "")]
                                for x in reversed(pl)]), _('Orte ({0})').format(len(pl)))
        # all raw data as tree
        tree = QTreeWidget()
        tree.setHeaderLabels([_("Datenelement"), _("Wert")])
        tree.setAlternatingRowColors(True)
        for gen in (1, 2):
            data = cf.data.get(gen) or {}
            if not data:
                continue
            root = QTreeWidgetItem([_('Anwendung Generation {0}').format(gen), ""])
            tree.addTopLevelItem(root)
            for name, val in data.items():
                it = QTreeWidgetItem([FILE_TITLES.get(name, name), ""])
                it.setToolTip(0, name)
                root.addChild(it)
                fill_tree(it, val, tz)
            root.setExpanded(True)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        try:
            from .mapview import MapPanel, points_from_card
        except ImportError as e:      # QtNetwork needs system libraries (e.g. libgssapi_krb5)
            log.warning("Karte nicht verfügbar: %s", e)
            self.map_panel, self.map_tab = None, -1
        else:
            pts = points_from_card(cf)
            self.map_panel = MapPanel(pts, tz)
            self.map_tab = self.tabs.addTab(self.map_panel, _('Karte ({0})').format(len(pts)))
        self.tabs.addTab(tree, _("Alle Kartendaten"))

    def show_tips(self):
        TipsDialog(self).show()

    def badge_since(self):
        """Start of the period since the previous download (the badges show only this period)."""
        d = self.driver
        end = d.download_time or (self.analysis.period[1] if self.analysis.period else None)
        if end is None:
            return None
        last = d.last_download
        if last and last < end - timedelta(hours=1):
            return last
        return end - timedelta(days=28)

    def show_all_violations(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(_("Verstöße im gesamten Zeitraum"))
        lay = QVBoxLayout(dlg)
        an = self.analysis
        lay.addWidget(QLabel(_("<b>{0}</b> · {1} – {2}").format(
            self.driver.display_name, fdt(an.period[0], self.win.tz, '%d.%m.%Y'),
            fdt(an.period[1], self.win.tz, '%d.%m.%Y')) if an.period else self.driver.display_name))
        lay.addWidget(badge_row(an.counts(), lambda cat: ViolationsDialog(self, cat).show()))
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(1000, 160)
        dlg.show()

    def pay(self) -> dict:
        own = (self.win.cfg.get("pay") or {}).get(self.driver.card_number or self.driver.display_name)
        return own if own else (self.win.cfg.get("pay_default") or {})

    def wage_check(self, p):
        from ..analysis.wage import check
        posting = self.postings.get((p.year, p.month)) if p.month else None
        return check(self.pay(), p.year, p.month, p.driving + p.work + p.available, p.partial, posting,
                     self.win.cfg.get("pln_eur"))

    def side_pairs(self) -> list:
        """Card data plus the performance of the selected year or month."""
        pairs = []
        if not self.side_period:
            return list(self.base_pairs)
        year, month = self.side_period
        if month is None:
            p = next((y for y in self.years if y.year == year), None)
            title = _("## Jahr {0}").format(year)
        else:
            p = next((m for m in self.months if m.year == year and m.month == month), None)
            title = "## " + MONTHS[month - 1] + f" {year}"
        pairs.append((title, ""))
        if p is None:
            pairs.append((_("Arbeitstage"), "0"))
        else:
            pairs += [(_("Arbeitstage"), str(p.shifts)),
                      (_("Arbeitszeit"), fmt_minutes(p.working_time) + " h"),
                      (_("Lenkzeit"), fmt_minutes(p.driving) + " h"),
                      (_("Bereitschaft"), fmt_minutes(p.available) + " h"),
                      (_("Gefahren"), f"{p.distance:,} km".replace(",", "."))]
            if month is None:
                months = [m for m in self.months if m.year == year]
                checks = [self.wage_check(m) for m in months]
                if any(c.status in ("ok", "low") for c in checks):
                    low = [m.label for m, c in zip(months, checks) if c.status == "low"]
                    pairs.append((_("Mindestlohn"), ("<span style='color:#c0392b'><b>" + _("✘ unterschritten: {0}").format(
                        ", ".join(low)) + "</b></span>") if low else
                        "<span style='color:#27ae60'><b>" + _("✔ in allen Monaten eingehalten") + "</b></span>"))
                    unsure = [m.label for m, c in zip(months, checks) if c.hint]
                    if unsure:
                        pairs.append(("", "<span style='color:#d35400'>" + _(
                            "Hinweis: Auslandszeiten nicht eindeutig in {0} – Monat anklicken für Details").format(
                            ", ".join(unsure)) + "</span>"))
            else:
                c = self.wage_check(p)
                if c.status != "none":
                    col = {"ok": "#27ae60", "low": "#c0392b"}.get(c.status, "gray")
                    pairs.append((_("Mindestlohn"), f"<span style='color:{col}'><b>{c.text}</b></span>"))
                    if c.hint:
                        pairs.append(("", f"<span style='color:#d35400'>{c.hint}</span>"))
                mp = self.postings.get((year, month))
                if c.abroad is None and mp is not None and mp.foreign():
                    from ..analysis.posting import country_lines
                    c.abroad = country_lines(mp, date(year, month, 1))
                for line in c.abroad or []:
                    pairs.append((_("Ausland"), line))
                for line in c.tariffs or []:
                    pairs.append(("", f"<span style='color:#d35400'>{line}</span>"))
        links = ["<a href='pay'>" + _("Lohn eintragen …") + "</a>"]
        if month is not None:
            links.append("<a href='year'>" + _("ganzes Jahr") + "</a>")
        pairs.append(("", " · ".join(links)))
        return pairs + list(self.base_pairs)

    def set_side_period(self, year: int, month: int | None):
        if self.side_period != (year, month):
            self.side_period = (year, month)
            self.info_pairs = self.side_pairs()
            self.win.update_side_info()

    def side_link(self, href: str):
        if href == "year" and self.side_period:
            self.set_side_period(self.side_period[0], None)
        elif href == "pay":
            dlg = PayDialog(self, self.pay())
            if dlg.exec() == QDialog.Accepted:
                key = self.driver.card_number or self.driver.display_name
                self.win.cfg.setdefault("pay", {})[key] = dlg.values()
                archive.save_config(self.win.cfg)
                self.refresh()
                self.win.update_side_info()

    def goto_day(self, day, prefer_map: bool = False):
        self.set_side_period(day.year, day.month)
        self.strip.show_until(day)
        mp = getattr(self, "map_panel", None)
        if mp is not None:
            i = mp.day.findData(day)
            if i >= 0:
                mp.day.setCurrentIndex(i)
        if prefer_map and mp is not None and self.tabs.currentIndex() == self.map_tab:
            return
        self.tabs.setCurrentIndex(self.timeline_tab)
        self.show_day(day)

    def step_day(self, delta):
        days = [d.date() for d in self.timeline.all_days]
        if self.current_day in days:
            i = days.index(self.current_day) + delta
            if 0 <= i < len(days):
                self.show_day(days[i])
                self.win.calendar.setSelectedDate(QDate(days[i].year, days[i].month, days[i].day))

    def fill_violations(self, day):
        """Violations tab: all violations, or only those touching the local calendar day."""
        an, tz, t = self.analysis, self.win.tz, self.viol_table
        vis = an.violations
        if day is not None:
            start = datetime(day.year, day.month, day.day, tzinfo=tz)
            end = start + timedelta(days=1)
            vis = [x for x in vis if x.start < end and (x.end or x.start) >= start]
        t.setRowCount(len(vis))
        for r, vi in enumerate(vis):
            for c, val in enumerate([fdt(vi.start, tz), fdt(vi.end, tz), vi.category, vi.title, vi.text, vi.legal]):
                it = QTableWidgetItem("" if val is None else str(val))
                if c == 2:
                    it.setBackground(QColor(CAT_COLORS.get(vi.category, "#555")))
                    it.setForeground(QColor("white"))
                t.setItem(r, c, it)
        QTimer.singleShot(0, t.resizeRowsToContents)
        n = len([x for x in vis if not x.is_info])
        hints = len(vis) - n
        if day is None:
            title = _('Verstöße ({0})').format(n)
        elif hints:
            title = (_('Verstöße am {0:%d.%m.} ({1}, {2} Hinweis)') if hints == 1
                     else _('Verstöße am {0:%d.%m.} ({1}, {2} Hinweise)')).format(day, n, hints)
        else:
            title = _('Verstöße am {0:%d.%m.} ({1})').format(day, n)
        self.tabs.setTabText(self.viol_tab, title)

    def show_day(self, day):
        """Single-day view of the activities tab (day=None: all days)."""
        self.current_day = day
        self.fill_violations(day)
        self.timeline.highlight = None
        self.timeline.show_only(day)
        self.timeline_scroll.verticalScrollBar().setValue(0)
        self.day_nav.setVisible(day is not None)
        self.day_detail.setVisible(day is not None)
        self.timeline_scroll.setMaximumHeight(self.timeline.sizeHint().height() + 6 if day else 16777215)
        while self.day_detail_lay.count():
            it = self.day_detail_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if day is None:
            return
        self.day_detail_lay.addWidget(day_detail_widget(self.analysis, day, self.win.tz))
        names = [_("Montag"), _("Dienstag"), _("Mittwoch"), _("Donnerstag"), _("Freitag"), _("Samstag"), _("Sonntag")]
        self.day_title.setText(f"<b>{names[day.weekday()]}, {day:%d.%m.%Y}</b>")

    def report_html(self) -> str:
        return html_report(self.analysis, self.win.tz_name)


class VuView(QWidget):
    def __init__(self, vu: VuFile, window: "MainWindow"):
        super().__init__()
        self.vu = vu
        self.win = window
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.tabs)
        self.refresh()

    def refresh(self):
        tz = self.win.tz
        vu = self.vu
        self.tabs.clear()
        o, t = vu.overview, vu.technical
        ident = t.get("identification", {})
        ov = QWidget()
        v = QVBoxLayout(ov)
        v.addWidget(QLabel(_("<h2 style='margin:0'>Fahrzeug {0}</h2><span>Massenspeicher · {1}</span>").format(vu.vehicle, vu.generation_label)))
        pairs = [(_("Hersteller"), ident.get("manufacturer_name", "-")),
                 (_("Teilenummer"), ident.get("part_number", "-")),
                 (_("Seriennummer"), str((ident.get("serial") or {}).get("serial", "-"))),
                 (_("Software"), _('{0} (installiert {1})').format(ident.get('software_version', ''), fmt_value(ident.get('software_installation'), tz))),
                 (_("Bauartgenehmigung"), ident.get("approval_number", "-")),
                 (_("FIN"), o.get("vin", "-")),
                 (_("Datum/Uhrzeit FE"), fmt_value(o.get("current_time"), tz)),
                 (_("Daten verfügbar"), f"{fmt_value(o.get('downloadable_from'), tz)} – {fmt_value(o.get('downloadable_to'), tz)}"),
                 (_("Letzter Download"), fmt_value((o.get("last_download") or {}).get("time"), tz) + " " +
                  str((o.get("last_download") or {}).get("company", ""))),
                 (_("Gesteckte Karten"), _('Fahrer: {0}, Beifahrer: {1}').format((o.get('card_slots') or {}).get('driver', '-'), (o.get('card_slots') or {}).get('codriver', '-')))]
        pairs += sig_pairs(vu)
        cal = t.get("calibrations") or []
        if cal:
            last = cal[-1]
            pairs.append((_("Nächste Prüfung (§ 57b StVZO)"), fmt_value(last.get("next_calibration"), tz)))
        self.info_pairs = pairs
        self.info_title = (_('Fahrzeug {0}').format(vu.vehicle), _('Massenspeicher · {0}').format(vu.generation_label))
        if vu.errors:
            v.addWidget(QLabel(_("<span style='color:#c0392b'>Lesefehler: ") + "; ".join(vu.errors) + "</span>"))
        sig = verify_signatures(vu)
        sl = QLabel(_("<b>Signaturen:</b> {0}").format(escape(sig.label)) + "<br><span style='color:#555'>" + escape(sig.detail) + "</span>")
        sl.setWordWrap(True)
        if sig.status == SIG_INVALID:
            sl.setStyleSheet("color:#c0392b")
        v.addWidget(sl)
        v.addStretch(1)
        self.tabs.addTab(ov, _("Übersicht"))

        # drivers
        dl = QListWidget()
        self.drivers = vu.drivers()
        for d in self.drivers:
            an = analyse(d, self.win.settings)
            c = an.counts()
            n = sum(v for k, v in c.items() if k != "INFO")
            it = QListWidgetItem(_('{0}  –  {1}  –  {2} Verstöße').format(d.display_name, d.card_number or 'ohne Karte', n))
            it.setData(Qt.UserRole, d)
            if not d.card_number:
                it.setForeground(QColor("#c0392b"))
            dl.addItem(it)
        dl.itemDoubleClicked.connect(lambda it: self.win.open_driver(it.data(Qt.UserRole)))
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.addWidget(QLabel(_("Doppelklick öffnet die Auswertung des Fahrers aus den Fahrtenschreiberdaten.")))
        bl.addWidget(dl)
        self.tabs.addTab(box, _('Fahrer ({0})').format(len(self.drivers)))

        # card insertions
        rows = []
        for day in vu.activities:
            for iw in day.get("card_iw", []):
                rows.append([fdt(iw.get("insertion"), tz), fdt(iw.get("withdrawal"), tz),
                             f"{iw['holder']['surname']}, {iw['holder']['first_names']}",
                             (iw.get("card") or {}).get("number", ""), "Fahrer" if iw.get("slot") == 0 else _("Beifahrer"),
                             iw.get("odometer_insertion"), iw.get("odometer_withdrawal"),
                             _("ja") if iw.get("manual_input") else ""])
        self.tabs.addTab(table([_("Gesteckt"), _("Gezogen"), _("Name"), _("Karte"), _("Steckplatz"), _("km ein"), _("km aus"),
                                _("Nachtrag")], rows), _('Kartenvorgänge ({0})').format(len(rows)))

        ev = vu.events
        rows = [[fdt(e["begin"], tz), fdt(e["end"], tz), e["description"], e.get("purpose", ""),
                 (e.get("card_driver_begin") or {}).get("number", "")] for e in ev["events"]]
        rows += [[fdt(e["begin"], tz), fdt(e["end"], tz), e["description"] + _(' (max {0} km/h, Ø {1} km/h)').format(e['max_speed'], e['avg_speed']), e.get("purpose", ""), (e.get("card") or {}).get("number", "")]
                 for e in ev["overspeed"]]
        rows.sort(key=lambda r: r[0], reverse=True)
        self.tabs.addTab(table([_("Beginn"), _("Ende"), _("Ereignis"), _("Grund der Speicherung"), _("Fahrerkarte")], rows),
                         _('Ereignisse ({0})').format(len(rows)))
        rows = [[fdt(e["begin"], tz), fdt(e["end"], tz), e["description"], e.get("purpose", "")]
                for e in ev["faults"]]
        self.tabs.addTab(table([_("Beginn"), _("Ende"), _("Störung"), _("Grund der Speicherung")], rows),
                         _('Störungen ({0})').format(len(rows)))
        rows = [[c.get("purpose"), c.get("workshop"), fmt_value(c.get("new_time"), tz),
                 fmt_value(c.get("next_calibration"), tz), c.get("w"), c.get("k"), c.get("l_mm"),
                 c.get("tyre_size"), c.get("authorised_speed"), c.get("new_odometer")] for c in cal]
        rows += [[_("Zeiteinstellung"), a.get("workshop"), fmt_value(a.get("new_time"), tz),
                  f"alt: {fmt_value(a.get('old_time'), tz)}", "", "", "", "", "", ""]
                 for a in ev["time_adjustments"]]
        self.tabs.addTab(table([_("Anlass"), _("Werkstatt"), _("Datum"), _("Nächste Prüfung"), "w", "k", _("l (mm)"), _("Reifen"),
                                _("v max"), "km-Stand"], rows), _("Kalibrierungen"))

        # speed
        if vu.speed_blocks:
            box = QWidget()
            bl = QVBoxLayout(box)
            combo = QComboBox()
            days = sorted({b[0].astimezone(tz).date() for b in vu.speed_blocks if b[0]})
            for dday in days:
                combo.addItem(dday.strftime("%d.%m.%Y"), dday)
            chart = SpeedChart()

            def show(idx):
                dday = combo.itemData(idx)
                pts = []
                for t0, speeds in vu.speed_blocks:
                    if t0 and t0.astimezone(tz).date() == dday:
                        pts += [(t0 + timedelta(seconds=i), s) for i, s in enumerate(speeds)]
                pts.sort()
                chart.set_points(pts, tz)
            combo.currentIndexChanged.connect(show)
            bl.addWidget(combo)
            bl.addWidget(chart, 1)
            show(len(days) - 1)
            combo.setCurrentIndex(len(days) - 1)
            self.tabs.addTab(box, _("Geschwindigkeit (24 h)"))

        tree = QTreeWidget()
        tree.setHeaderLabels([_("Datenelement"), _("Wert")])
        tree.setAlternatingRowColors(True)
        for label, val in ((_("Übersicht"), o), (_("Tätigkeiten"), vu.activities), (_("Ereignisse und Störungen"), ev),
                           (_("Technische Daten"), t)):
            it = QTreeWidgetItem([label, ""])
            tree.addTopLevelItem(it)
            fill_tree(it, val, tz)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        try:
            from .mapview import MapPanel, points_from_vu
        except ImportError as e:
            log.warning("Karte nicht verfügbar: %s", e)
            MapPanel, pts = None, []
        else:
            pts = points_from_vu(vu)
        self.map_panel = None
        if pts:
            self.map_panel = MapPanel(pts, tz)
            self.map_tab = self.tabs.addTab(self.map_panel, _('Karte ({0})').format(len(pts)))
        self.tabs.addTab(tree, _("Alle Daten"))
        self.day_info = {}
        for day in vu.activities:
            for s_ in day.get("segments", []):
                if s_.slot != 0:
                    continue
                dday = s_.start.astimezone(tz).date()
                dr, wk, cat = self.day_info.get(dday, (0, 0, None))
                if s_.activity == 3:
                    dr += s_.minutes
                elif s_.activity == 2:
                    wk += s_.minutes
                self.day_info[dday] = (dr, wk, cat)

    def goto_day(self, day, prefer_map: bool = False):
        if self.map_panel is not None:
            i = self.map_panel.day.findData(day)
            if i >= 0:
                self.map_panel.day.setCurrentIndex(i)
                self.tabs.setCurrentIndex(self.map_tab)

    def report_html(self) -> str:
        parts = [html_report(analyse(d, self.win.settings), self.win.tz_name, _('– Fahrzeug {0}').format(self.vu.vehicle))
                 for d in self.drivers]
        return "<div style='page-break-after:always'></div>".join(parts)


# ---------------------------------------------------------------------------
class DownloadWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, reader, mark):
        super().__init__()
        self.reader = reader
        self.mark = mark

    def run(self):
        from ..card.reader import CardSession, write_log, log_path
        s = CardSession(self.reader)
        try:
            res = s.download(mark_download=self.mark, progress=lambda i, n, l: self.progress.emit(i, n, l))
            self.finished.emit(res)
        except Exception as e:
            s.log.append(f"FEHLER: {e}")
            from ..card.reader import CardError
            log.error("Karte auslesen fehlgeschlagen (%s): %s", self.reader, e,
                      exc_info=not isinstance(e, CardError))
            self.failed.emit(_('{0}<br><small>Protokoll: {1}</small>').format(e, log_path()))
        finally:
            write_log(s.log)
            s.disconnect()


class ReadCardDialog(QDialog):
    def __init__(self, parent, cfg, auto_reader: str | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Fahrerkarte auslesen"))
        self.setMinimumWidth(480)
        self.cfg = cfg
        self.result_data = None
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.readers = QComboBox()
        btn = QPushButton(_("Aktualisieren"))
        btn.clicked.connect(self.load_readers)
        row = QHBoxLayout()
        row.addWidget(self.readers, 1)
        row.addWidget(btn)
        form.addRow(_("Kartenleser"), row)
        self.mark = QCheckBox(_("Download-Vermerk auf die Karte schreiben (empfohlen)"))
        self.mark.setChecked(cfg.get("mark_download", True))
        self.mark.setToolTip(_("Schreibt Datum und Uhrzeit dieses Downloads in die Datei Card_Download der Karte. "
                             "Kontrolleure sehen so, dass die Karte fristgerecht ausgelesen wurde."))
        form.addRow("", self.mark)
        lay.addLayout(form)
        self.status = QLabel(_("Fahrerkarte einstecken und „Auslesen“ drücken."))
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        self.buttons = QDialogButtonBox()
        self.go = self.buttons.addButton(_("Auslesen"), QDialogButtonBox.AcceptRole)
        self.buttons.addButton(_("Schließen"), QDialogButtonBox.RejectRole)
        self.go.clicked.connect(self.start)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.load_readers()
        if auto_reader:
            # card was just inserted: start right away, no click needed
            if self.readers.findText(auto_reader) >= 0:
                self.readers.setCurrentText(auto_reader)
            self.status.setText(_("Fahrerkarte erkannt – wird automatisch ausgelesen …"))
            QTimer.singleShot(200, self.start)

    def load_readers(self):
        from ..card.reader import list_readers, CardError
        self.readers.clear()
        try:
            rs = list_readers()
        except CardError as e:
            if sys.platform == "win32":
                self.status.setText(_("<span style='color:#c0392b'>{0}</span><br>Bitte den Treiber des Kartenlesers "
                                      "installieren und den Windows-Dienst „Smartcard“ prüfen.").format(e))
            else:
                self.status.setText(_("<span style='color:#c0392b'>{0}</span><br>Installieren: <code>sudo apt install pcscd pcsc-tools</code>").format(e))
            rs = []
        for r in rs:
            self.readers.addItem(r)
        pref = self.cfg.get("reader")
        if pref and pref in rs:
            self.readers.setCurrentText(pref)
        if not rs:
            self.go.setEnabled(False)
        else:
            self.go.setEnabled(True)

    def start(self):
        from ..card.reader import reader_states, CardError
        try:
            present = reader_states().get(self.readers.currentText())
        except CardError:
            present = None
        if present is False:
            self.status.setText(_("<span style='color:#c0392b'><b>Keine Karte gesteckt.</b> Bitte die Fahrerkarte "
                                "(Chip nach oben/vorne) einstecken und erneut „Auslesen“ drücken.</span>"))
            return
        self.go.setEnabled(False)
        self.status.setText(_("Karte wird ausgelesen … Karte bitte nicht ziehen."))
        self._thread = QThread(self)
        self.worker = DownloadWorker(self.readers.currentText() or None, self.mark.isChecked())
        self.worker.moveToThread(self._thread)
        self._thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_done)
        self.worker.failed.connect(self.on_fail)
        self.worker.finished.connect(self._thread.quit)
        self.worker.failed.connect(self._thread.quit)
        self._thread.start()

    def on_progress(self, i, n, label):
        self.bar.setMaximum(n)
        self.bar.setValue(i)
        self.status.setText(_('Lese {0} …').format(label))

    def on_done(self, res):
        self.result_data = res
        self._thread.quit()
        self._thread.wait(5000)
        self.accept()

    def on_fail(self, msg):
        self.status.setText(_("<span style='color:#c0392b'><b>Fehler:</b> {0}</span>").format(msg))
        self.go.setEnabled(True)

    def reject(self):
        # closing while the card is read would destroy the running thread (Qt aborts)
        th = getattr(self, "_thread", None)
        if isinstance(th, QThread) and th.isRunning():
            self.status.setText(_("Karte wird noch ausgelesen – bitte warten, bis der Vorgang fertig ist."))
            return
        super().reject()

    def closeEvent(self, e):
        th = getattr(self, "_thread", None)
        if isinstance(th, QThread) and th.isRunning():
            e.ignore()
            self.reject()
            return
        super().closeEvent(e)


class CheckCardDialog(QDialog):
    """Kartenleser testen: zeigt Leser, ATR und die Grunddaten der gesteckten Karte."""

    def __init__(self, parent, reader: str | None, tz):
        super().__init__(parent)
        self.setWindowTitle(_("Kartenleser testen"))
        self.setMinimumWidth(520)
        self.reader, self.tz = reader, tz
        lay = QVBoxLayout(self)
        self.out = QLabel()
        self.out.setWordWrap(True)
        self.out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.out)
        bb = QDialogButtonBox()
        again = bb.addButton(_("Erneut prüfen"), QDialogButtonBox.ActionRole)
        bb.addButton(_("Schließen"), QDialogButtonBox.RejectRole)
        again.clicked.connect(self.check)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.check()

    def check(self):
        from ..card.reader import quick_check, CardError
        self.out.setText(_("Prüfe …"))
        QApplication.processEvents()
        rows = [(_("Kartenleser"), self.reader or _("(erster gefundener)"))]
        try:
            info = quick_check(self.reader)
            rows.append(("ATR", info.get("atr", "")))
            if info.get("error"):
                rows.append((_("Ergebnis"), _("<span style='color:#c0392b'>{0}</span>").format(info['error'])))
            else:
                gen = {1: "1. Generation", 2: "2. Generation (Smart-Tacho)"}.get(info["generation"], "?")
                rows += [(_("Ergebnis"), _("<span style='color:#0b7a75'><b>Karte erkannt und lesbar</b></span>")),
                         (_("Kartenart"), f"{info.get('card_type', '?')}, {gen}"),
                         (_("Inhaber"), f"{info.get('surname', '')}, {info.get('first_names', '')}"),
                         (_("Kartennummer"), f"{info.get('card_number', '')} ({info.get('issuing_state', '')})"),
                         (_("Gültig bis"), fmt_value(info.get("expiry"), self.tz)),
                         (_("Letzter Download"), fmt_value(info.get("last_download"), self.tz))]
        except CardError as e:
            rows.append((_("Ergebnis"), _("<span style='color:#c0392b'>{0}</span>").format(e)))
        except Exception as e:
            rows.append((_("Ergebnis"), _("<span style='color:#c0392b'>Fehler: {0}</span>").format(e)))
        self.out.setText(_("<table cellpadding='3'>") + "".join(
            f"<tr><td><b>{k}</b></td><td>{v}</td></tr>" for k, v in rows) + _("</table>"
            "<p style='color:gray'>Es wird nur gelesen, nichts auf die Karte geschrieben.</p>"))


class DayCalendar(QCalendarWidget):
    """Kalender in der Seitenleiste: gefahrene Tage markiert, Klick springt zum Tag."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.view = None
        self.setGridVisible(False)
        self.setFirstDayOfWeek(Qt.Monday)
        self.setVerticalHeaderFormat(QCalendarWidget.ISOWeekNumbers)
        self.setLocale(QLocale(QT_LOCALES.get(i18n.LANG, "en_GB")))
        self.clicked.connect(self.on_click)
        self.currentPageChanged.connect(self.on_page)
        self.marked: list = []
        self._quiet = False

    def set_view(self, view):
        if view is self.view and view is not None:
            return
        for d in self.marked:
            self.setDateTextFormat(d, QTextCharFormat())
        self.marked = []
        self.view = view
        info = getattr(view, "day_info", {}) if view is not None else {}
        cols = {"MSI": "#7b0000", "VSI": "#c0392b", "SI": "#e67e22", "MI": "#d4ac0d", "ArbZG": "#5d6d7e"}
        for day, (dr, wk, cat) in info.items():
            if not dr and not wk:
                continue
            f = QTextCharFormat()
            f.setFontWeight(QFont.Bold)
            f.setBackground(QColor(cols.get(cat, "#0b7a75") if dr else "#2e86ab"))
            f.setForeground(QColor("white"))
            tip = _('Lenken {0} h, Arbeit {1} h').format(fmt_minutes(dr), fmt_minutes(wk))
            if cat:
                tip += _(' · schwerster Verstoß: {0}').format(cat)
            f.setToolTip(tip)
            qd = QDate(day.year, day.month, day.day)
            self.setDateTextFormat(qd, f)
            self.marked.append(qd)
        if info:
            days = sorted(d for d, v in info.items() if v[0] or v[1])
            if days:
                last = days[-1]
                self._quiet = True
                self.setSelectedDate(QDate(last.year, last.month, last.day))
                self._quiet = False

    def on_page(self, year: int, month: int):
        if not self._quiet and self.view is not None and hasattr(self.view, "set_side_period"):
            self.view.set_side_period(year, month)

    def on_click(self, qd: QDate):
        if self.view is not None:
            self.view.goto_day(qd.toPython(), prefer_map=True)


class UpdateWorker(QObject):
    done = Signal(object, object)     # release or None, error text or None

    def __init__(self, install=None):
        super().__init__()
        self.install = install

    def run(self):
        from .. import updater
        try:
            if self.install is None:
                self.done.emit(updater.latest_release(), None)
            else:
                self.done.emit(updater.install(self.install), None)
        except Exception as e:   # network, disk – shown to the user
            log.warning("Update: %s", e)
            self.done.emit(None, str(e))


class CloudWorker(QObject):
    done = Signal(object, object)     # result (SyncResult or text) or None, error text or None

    def __init__(self, dav, test: bool = False):
        super().__init__()
        self.dav = dav
        self.test = test

    def run(self):
        from .. import cloud
        try:
            self.done.emit(self.dav.test() if self.test else self.dav.sync(archive.base_dir()), None)
        except cloud.CloudError as e:
            self.done.emit(None, str(e))
        except Exception as e:    # unexpected answer from the server, disk full …
            log.warning("Cloud: %s", e, exc_info=True)
            self.done.emit(None, str(e))


class CloudDialog(QDialog):
    """WebDAV access: Nextcloud, ownCloud or any other WebDAV server."""

    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.setWindowTitle(_("Cloud einrichten"))
        c = dict(cfg.get("cloud") or {})
        f = QFormLayout(self)
        info = QLabel(_("Das Archiv (alle .DDD-Dateien) wird mit einem Ordner in deiner Cloud abgeglichen: neue "
                        "Dateien werden hochgeladen, Dateien von anderen Rechnern heruntergeladen. Gelöscht wird "
                        "nichts.<br><br>Nextcloud und ownCloud: Adresse wie im Browser eingeben. Lege dort unter "
                        "<i>Einstellungen › Sicherheit</i> ein App-Passwort an und trage es hier ein. Andere "
                        "WebDAV-Server: die vollständige WebDAV-Adresse eingeben."))
        info.setWordWrap(True)
        f.addRow(info)
        self.enabled = QCheckBox(_("Archiv mit der Cloud abgleichen"))
        self.enabled.setChecked(bool(c.get("enabled")))
        f.addRow(self.enabled)
        self.server = QLineEdit(c.get("server", ""))
        self.server.setPlaceholderText("https://cloud.example.de")
        f.addRow(_("Adresse"), self.server)
        self.user = QLineEdit(c.get("user", ""))
        f.addRow(_("Benutzername"), self.user)
        self.password = QLineEdit(c.get("password", ""))
        self.password.setEchoMode(QLineEdit.Password)
        f.addRow(_("App-Passwort"), self.password)
        self.folder = QLineEdit(c.get("folder", "TuxoTacho"))
        f.addRow(_("Ordner in der Cloud"), self.folder)
        self.auto = QCheckBox(_("Beim Start und nach jedem Auslesen automatisch abgleichen"))
        self.auto.setChecked(c.get("auto", True))
        f.addRow(self.auto)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.test_btn = QPushButton(_("Verbindung testen"))
        self.test_btn.clicked.connect(self.run_test)
        f.addRow(self.test_btn, self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self._thread = None
        self.resize(560, self.sizeHint().height())

    def values(self) -> dict:
        return {"enabled": self.enabled.isChecked(), "server": self.server.text().strip(),
                "user": self.user.text().strip(), "password": self.password.text(),
                "folder": self.folder.text().strip() or "TuxoTacho", "auto": self.auto.isChecked()}

    def run_test(self):
        from .. import cloud
        if self._thread is not None and self._thread.isRunning():
            return
        v = self.values()
        try:
            dav = cloud.Dav(v["server"], v["user"], v["password"], v["folder"])
        except cloud.CloudError as e:
            self.status.setText(f"<span style='color:#c0392b'>{e}</span>")
            return
        self.status.setText(_("Verbinde …"))
        self.test_btn.setEnabled(False)
        self._thread = QThread(self)
        self._worker = CloudWorker(dav, test=True)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self.test_done)
        self._worker.done.connect(self._thread.quit)
        self._thread.start()

    def test_done(self, text, err):
        self.test_btn.setEnabled(True)
        if err:
            self.status.setText(f"<span style='color:#c0392b'>{err}</span>")
        else:
            self.status.setText(f"<span style='color:#27ae60'>✔ {text}</span>")

    def done(self, r):
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait(TIMEOUT_MS)
        super().done(r)


class QuickCheckWorker(QObject):
    done = Signal(object)

    def __init__(self, reader):
        super().__init__()
        self.reader = reader

    def run(self):
        from ..card.reader import quick_check
        try:
            self.done.emit(quick_check(self.reader))
        except Exception as e:
            self.done.emit({"error": str(e)})


class CardBanner(QFrame):
    """Leiste oben im Fenster, die eine gerade gesteckte Karte anzeigt."""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.setObjectName("banner")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 8, 12, 8)
        self.text = QLabel()
        self.text.setWordWrap(True)
        h.addWidget(self.text, 1)
        self.read_btn = QPushButton(_("Jetzt auslesen"))
        self.read_btn.clicked.connect(win.read_card)
        self.show_btn = QPushButton(_("Letzten Download öffnen"))
        self.show_btn.clicked.connect(self.open_last)
        close = QPushButton(_("Ausblenden"))
        close.clicked.connect(self.hide)
        for b in (self.read_btn, self.show_btn, close):
            h.addWidget(b)
        self.last_file = None
        self.hide()

    def set_info(self, info: dict, tz):
        self.last_file = None
        if info.get("error"):
            self.setStyleSheet("QFrame#banner{background:#fdecea;border-bottom:2px solid #c0392b}")
            self.text.setText(_('<b>Karte gesteckt, aber nicht lesbar:</b> {0}').format(info['error']))
            self.read_btn.hide()
            self.show_btn.hide()
            self.show()
            return
        name = f"{info.get('surname', '')}, {info.get('first_names', '')}".strip(", ")
        ld = info.get("last_download")
        if ld:
            days = (datetime.now(timezone.utc) - ld).days
            due = _('letzter Download vor {0} Tagen ({1})').format(days, fmt_value(ld, tz)[:10])
            overdue = days > 28
        else:
            due, overdue = _("noch nie ausgelesen"), True
        col = "#c0392b" if overdue else "#0b7a75"
        self.setStyleSheet(f"QFrame#banner{{background:palette(base);border-bottom:3px solid {col}}}")
        kind = info.get("card_type", "Karte")
        gen = {1: "1. Gen.", 2: "Smart-Tacho"}.get(info.get("generation"), "")
        self.text.setText(_("<b>{0} erkannt:</b> {1} · {2} ({3}, {4}) · <span style='color:{5}'><b>{6}</b>{7}</span>").format(kind, name, info.get('card_number', ''), info.get('issuing_state', ''), gen, col, due, ' – Auslesen fällig!' if overdue else ''))
        self.read_btn.setVisible(info.get("card_type") == _("Fahrerkarte"))
        for e in archive.scan():
            if e.kind == "Fahrer" and e.key.replace("_", "") == "".join(
                    c for c in info.get("card_number", "") if c.isalnum()):
                self.last_file = str(e.files[0])
        self.show_btn.setVisible(self.last_file is not None)
        self.show()

    def open_last(self):
        if self.last_file:
            self.win.open_path(self.last_file)


class RulesDialog(QDialog):
    """Regelwerke wählen: Güterverkehr (Standard) oder grenzüberschreitender Personenverkehr."""

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setWindowTitle(_("Regelwerke wählen"))
        v = QVBoxLayout(self)
        v.addWidget(QLabel(_("<b>Europäische Union – VO (EG) Nr. 561/2006</b>")))
        self.goods = QRadioButton(_("Güterverkehr (Standard)"))
        self.intl = QCheckBox(_("grenzüberschreitender Güterverkehr: zwei reduzierte Wochenruhezeiten "
                              "hintereinander erlaubt (Art. 8 Abs. 6)"))
        self.pax = QRadioButton(_("grenzüberschreitender Personen-Gelegenheitsverkehr: Wochenruhe erst nach "
                                "12×24 Stunden (Art. 8 Abs. 6a)"))
        self.goods.setChecked(cfg.get("transport", "goods") != "passenger_int")
        self.pax.setChecked(cfg.get("transport", "goods") == "passenger_int")
        self.intl.setChecked(cfg.get("international", False))
        self.goods.toggled.connect(self.intl.setEnabled)
        self.intl.setEnabled(self.goods.isChecked())
        v.addWidget(self.goods)
        ind = QHBoxLayout()
        ind.addSpacing(24)
        ind.addWidget(self.intl)
        v.addLayout(ind)
        v.addWidget(self.pax)
        self.establishment = establishment_combo(cfg)
        est = QHBoxLayout()
        est.addSpacing(24)
        est.addWidget(QLabel(_("Sitz des Unternehmens")))
        est.addWidget(self.establishment, 1)
        v.addLayout(est)
        v.addSpacing(8)
        v.addWidget(QLabel("<b>Deutschland</b>"))
        self.arbzg = QCheckBox(_("Arbeitszeitgesetz (ArbZG §§ 3, 4, 21a) – für angestellte Fahrer"))
        self.arbzg.setChecked(cfg.get("check_arbzg", True))
        v.addWidget(self.arbzg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self) -> dict:
        return {"transport": "passenger_int" if self.pax.isChecked() else "goods",
                "international": self.intl.isChecked(), "check_arbzg": self.arbzg.isChecked(),
                "establishment": self.establishment.currentData()}


def establishment_combo(cfg: dict) -> QComboBox:
    """State of the employer's establishment, needed for the derogation for two reduced weekly rests abroad."""
    from .. import codes
    box = QComboBox()
    box.addItem(_("wie Ausgabeland der Fahrerkarte"), "")
    for abbr, name in codes.NATIONS:
        if abbr:
            box.addItem(f"{name} ({abbr})", abbr)
    box.setCurrentIndex(max(0, box.findData(cfg.get("establishment", ""))))
    box.setToolTip(_("Zwei reduzierte Wochenruhezeiten hintereinander sind im grenzüberschreitenden Güterverkehr nur "
                     "erlaubt, wenn beide außerhalb des Sitzlandes des Unternehmens und des Wohnsitzlandes beginnen."))
    return box


class PayDialog(QDialog):
    """Gross pay of the driver for the minimum wage check."""

    def __init__(self, parent, pay: dict):
        super().__init__(parent)
        from ..analysis.wage import PAY_TYPES
        self.setWindowTitle(_("Lohn für die Mindestlohn-Prüfung"))
        f = QFormLayout(self)
        self.kind = QComboBox()
        for k, label in PAY_TYPES.items():
            self.kind.addItem(label, k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(pay.get("type", ""))))
        f.addRow(_("Art"), self.kind)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 100000)
        self.amount.setDecimals(2)
        self.amount.setSuffix(" €")
        self.amount.setValue(float(pay.get("amount") or 0))
        f.addRow(_("Betrag brutto"), self.amount)
        note = QLabel(_("Geprüft wird je Monat: Lenken + Arbeit + Bereitschaft zählen als bezahlte Arbeitszeit. "
                        "Ein Stundenlohn ab dem Mindestlohn wird nicht weiter nachgerechnet."))
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        f.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self) -> dict:
        return {"type": self.kind.currentData(), "amount": round(self.amount.value(), 2)}


class SettingsDialog(QDialog):
    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.setWindowTitle(_("Einstellungen"))
        self.cfg = dict(cfg)
        f = QFormLayout(self)
        self.tz = QComboBox()
        for z in ("Europe/Berlin", "Europe/Vienna", "Europe/Zurich", "Europe/Warsaw", "Europe/London", "UTC"):
            self.tz.addItem(z)
        self.tz.setCurrentText(cfg.get("tz", "Europe/Berlin"))
        f.addRow(_("Zeitzone der Anzeige"), self.tz)
        self.unknown = QCheckBox(_("Zeiten ohne Daten (Karte nicht gesteckt) als Ruhezeit werten"))
        self.unknown.setChecked(cfg.get("unknown_as_rest", True))
        f.addRow(self.unknown)
        self.avail = QCheckBox(_("Bereitschaft als Lenkzeitunterbrechung werten (nicht VO 561/2006-konform)"))
        self.avail.setChecked(cfg.get("availability_as_break", False))
        f.addRow(self.avail)
        self.arbzg = QCheckBox(_("Arbeitszeitgesetz (ArbZG) prüfen – für angestellte Fahrer"))
        self.arbzg.setChecked(cfg.get("check_arbzg", True))
        f.addRow(self.arbzg)
        self.intl = QCheckBox(_("Grenzüberschreitender Güterverkehr: zwei reduzierte Wochenruhezeiten hintereinander "
                              "erlaubt (Art. 8 Abs. 6)"))
        self.intl.setChecked(cfg.get("international", False))
        f.addRow(self.intl)
        self.departure = QSpinBox()
        self.departure.setRange(0, 60)
        self.departure.setSuffix(" min")
        self.departure.setSpecialValueText(_("aus"))
        self.departure.setValue(int(cfg.get("departure_check", 10)))
        self.departure.setToolTip(_("Hinweis, wenn vor der ersten Fahrt einer Schicht oder nach einem Fahrzeugwechsel "
                                    "weniger andere Arbeit gebucht ist. Eine feste Dauer schreibt das Gesetz nicht vor. Empfohlen sind 10 bis 15 Minuten."))
        f.addRow(_("Abfahrtskontrolle: mindestens andere Arbeit vor der ersten Fahrt"), self.departure)
        self.loading = QCheckBox(_("Hinweis auf Pausen, die beim Be- und Entladen gebucht wurden"))
        self.loading.setChecked(cfg.get("loading_hint", True))
        f.addRow("", self.loading)
        self.use_archive = QCheckBox(_("Ältere Tage aus früheren Downloads im Archiv dazunehmen"))
        self.use_archive.setToolTip(_("Die Karte speichert nur etwa ein Jahr. Ältere Tage stehen in früheren Downloads "
                                      "und werden beim Öffnen einer Karte automatisch ergänzt."))
        self.use_archive.setChecked(cfg.get("use_archive", True))
        f.addRow("", self.use_archive)
        from ..analysis.posting import PLN_PER_EUR
        self.pln = QDoubleSpinBox()
        self.pln.setRange(1.0, 10.0)
        self.pln.setDecimals(4)
        self.pln.setSingleStep(0.01)
        self.pln.setValue(float(cfg.get("pln_eur", PLN_PER_EUR)))
        self.pln.setToolTip(_("Für den polnischen Mindestlohn bei Entsendungen nach Polen."))
        f.addRow(_("Wechselkurs Złoty je Euro"), self.pln)
        self.auto = QCheckBox(_("Fahrerkarte beim Stecken sofort auslesen (sonst nur erkennen und anzeigen)"))
        self.auto.setChecked(cfg.get("auto_read", True))
        f.addRow(self.auto)
        self.ts_before = QSpinBox()
        self.ts_before.setRange(0, 180)
        self.ts_before.setSuffix(" min")
        self.ts_before.setValue(int(cfg.get("timesheet_before", 15)))
        self.ts_after = QSpinBox()
        self.ts_after.setRange(0, 180)
        self.ts_after.setSuffix(" min")
        self.ts_after.setValue(int(cfg.get("timesheet_after", 45)))
        f.addRow(_("Stundenzettel: Beginn vor dem Stecken der Karte"), self.ts_before)
        f.addRow(_("Stundenzettel: Ende nach dem Ziehen der Karte"), self.ts_after)
        self.updates = QCheckBox(_("Beim Start nach einer neuen Version suchen (GitHub)"))
        self.updates.setChecked(cfg.get("update_check", True))
        f.addRow(self.updates)
        self.archive = QLineEdit(str(archive.base_dir()))
        f.addRow(_("Archivordner"), self.archive)
        self.lang = QComboBox()
        for code, label in i18n.LANGUAGES.items():
            self.lang.addItem(label, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg.get("language", "auto"))))
        f.addRow("Sprache / Language", self.lang)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self) -> dict:
        c = self.cfg
        c.update(tz=self.tz.currentText(), unknown_as_rest=self.unknown.isChecked(),
                 availability_as_break=self.avail.isChecked(), check_arbzg=self.arbzg.isChecked(),
                 international=self.intl.isChecked(), archive=self.archive.text(),
                 auto_read=self.auto.isChecked(), language=self.lang.currentData(),
                 update_check=self.updates.isChecked(), timesheet_before=self.ts_before.value(),
                 timesheet_after=self.ts_after.value(), departure_check=self.departure.value(),
                 loading_hint=self.loading.isChecked(), use_archive=self.use_archive.isChecked(),
                 pln_eur=round(self.pln.value(), 4))
        return c


# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    current: "MainWindow | None" = None     # the window in use (it is rebuilt when the language changes)

    def __init__(self, rebuilt: bool = False):
        super().__init__()
        MainWindow.current = self
        self.cfg = archive.load_config()
        self.first_start = not self.cfg and not archive.config_path().exists()
        if not self.cfg.get("auto_read_096"):
            # 0.9.6: reading on insertion is the default now, also for existing settings
            self.cfg["auto_read"] = True
            self.cfg["auto_read_096"] = True
            archive.save_config(self.cfg)
        if self.cfg.get("archive"):
            import os
            os.environ["TUXOTACHO_ARCHIVE"] = self.cfg["archive"]
        self.setWindowTitle(_('TuxoTacho {0} (Beta) – Fahrerkarten und Fahrtenschreiber').format(__version__))
        self.resize(1320, 840)

        tb = QToolBar(_("Aktionen"))
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        st = self.style()
        a = QAction(st.standardIcon(QStyle.SP_DriveHDIcon), _("Fahrerkarte auslesen"), self)
        a.setShortcut("Ctrl+K")
        a.triggered.connect(self.read_card)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_DialogOpenButton), _("Datei öffnen"), self)
        a.setShortcut("Ctrl+O")
        a.triggered.connect(self.open_dialog)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_DirIcon), _("Archiv"), self)
        a.setToolTip(_("Archiv der ausgelesenen Karten und Fahrtenschreiber anzeigen"))
        a.triggered.connect(self.show_archive)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_FileDialogDetailedView), _("Bericht als PDF"), self)
        a.setShortcut("Ctrl+P")
        a.triggered.connect(self.export_pdf)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_FileIcon), _("Bericht als HTML"), self)
        a.triggered.connect(self.export_html)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_DialogApplyButton), _("Kartenleser testen"), self)
        a.triggered.connect(self.check_reader)
        tb.addAction(a)
        tb.addSeparator()
        a = QAction(st.standardIcon(QStyle.SP_FileDialogContentsView), _("Einstellungen"), self)
        a.triggered.connect(self.edit_settings)
        tb.addAction(a)
        a = QAction(st.standardIcon(QStyle.SP_MessageBoxInformation), _("Info"), self)
        a.triggered.connect(self.about)
        tb.addAction(a)

        self._build_menus()
        self.reader_label = QLabel()
        self.reader_label.setMinimumWidth(300)
        self.statusBar().addPermanentWidget(self.reader_label)
        self._reader_state = None
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QApplication.windowIcon() if QApplication.instance() else QIcon(), self)
            self.tray.setToolTip("TuxoTacho")
            self.tray.activated.connect(lambda *_a: self.raise_window())
            self.tray.show()
        self.reader_timer = QTimer(self)
        self.reader_timer.timeout.connect(self.poll_reader)
        self.reader_timer.start(1500)

        # the archive opens in its own window (toolbar "Archiv"), not in the sidebar
        self.archive_win = QDialog(self)
        self.archive_win.setWindowTitle(_("Archiv"))
        self.archive_win.resize(480, 520)
        self.archive_tree = QTreeWidget()
        self.archive_tree.setHeaderLabels([_("Archiv"), _("Fällig")])
        self.archive_tree.itemDoubleClicked.connect(self.open_archive_item)
        al = QVBoxLayout(self.archive_win)
        al.addWidget(self.archive_tree)
        hint = QLabel(_("Doppelklick öffnet die Datei."))
        hint.setStyleSheet("color:gray")
        al.addWidget(hint)
        self.docs = QTabWidget()
        self.docs.setTabsClosable(True)
        self.docs.tabCloseRequested.connect(self.docs.removeTab)
        self.docs.currentChanged.connect(lambda *_a: self.update_side_info())
        self.welcome = QTextBrowser()
        self.welcome.setOpenExternalLinks(True)
        text = _(WELCOME)
        if sys.platform == "win32":   # the pcscd hint is for Linux only
            import re
            text = re.sub(r"<p style='color:gray'>.*?</p>", "", text, flags=re.S)
        self.welcome.setHtml(text)
        self.docs.addTab(self.welcome, _("Start"))
        split = QSplitter()
        self.side_info = QScrollArea()
        self.side_info.setWidgetResizable(True)
        self.side_info.setFrameShape(QFrame.NoFrame)
        side = QSplitter(Qt.Vertical)
        self.calendar = DayCalendar(self)
        side.addWidget(self.side_info)
        side.addWidget(self.calendar)
        side.setSizes([480, 260])
        split.addWidget(side)
        split.addWidget(self.docs)
        split.setStretchFactor(1, 1)
        split.setSizes([300, 1000])
        self.banner = CardBanner(self)
        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.banner)
        cl.addWidget(split, 1)
        self.setCentralWidget(central)
        self.setAcceptDrops(True)
        self.statusBar().showMessage(_('Archiv: {0}').format(archive.base_dir()))
        self.refresh_archive()
        self.update_side_info()
        if rebuilt:                          # language switch: no start-up checks again
            self.show_rules_status()
            return
        QTimer.singleShot(1500, self.check_archive_expiry)
        QTimer.singleShot(3000, lambda: self.check_updates(quiet=True))
        QTimer.singleShot(2000, self.cloud_auto_sync)
        QTimer.singleShot(700, self.open_single_driver)
        if self.first_start:
            QTimer.singleShot(400, self.run_wizard)
        updated = self.cfg.pop("updated_to", None)
        seen = self.cfg.get("seen_version")
        if updated or seen != __version__:
            self.cfg["seen_version"] = __version__
            archive.save_config(self.cfg)
            if updated or seen:          # not on the very first start
                self.statusBar().showMessage(_("Aktualisiert auf TuxoTacho {0}.").format(__version__), 15000)
                QTimer.singleShot(1200, self.show_whats_new)
        self.show_rules_status()
        QTimer.singleShot(0, self.poll_reader)

    def open_single_driver(self):
        """Only one driver in the archive (a driver who checks his own card): show his data at once."""
        if self.first_start or not self.cfg.get("use_archive", True) or not self.cfg.get("open_single_driver", True):
            return
        if any(isinstance(self.docs.widget(i), (DriverView, VuView)) for i in range(self.docs.count())):
            return
        try:
            groups = archive.drivers_in_archive()
        except Exception:
            log.exception("Archiv nicht lesbar")
            return
        if len(groups) == 1 and groups[0]:
            self.open_path(str(archive.newest_file(groups[0])))

    def show_whats_new(self):
        """After an update: where to find the list of changes."""
        gh = f"https://github.com/holzdieb/tuxotacho/releases/tag/v{__version__}"
        notes = changelog_section(__version__)
        box = QMessageBox(self)
        box.setWindowTitle(_("TuxoTacho wurde aktualisiert"))
        box.setTextFormat(Qt.RichText)
        box.setText(_("<h3>TuxoTacho {0}</h3><p>Was neu ist, steht in den Versionshinweisen:</p>"
                      "<p><a href='{1}'>Release {0} auf GitHub</a></p>").format(__version__, gh))
        box.setTextInteractionFlags(Qt.TextBrowserInteraction)
        if notes:
            box.setDetailedText(notes)
        box.setStandardButtons(QMessageBox.Ok)
        box.setModal(False)
        box.show()

    def update_side_info(self):
        if not hasattr(self, "side_info"):
            return
        w = self.docs.currentWidget()
        self.calendar.set_view(w if isinstance(w, (DriverView, VuView)) else None)
        if isinstance(w, (DriverView, VuView)) and getattr(w, "info_pairs", None):
            title, sub = w.info_title
            self.side_info.setWidget(info_panel(title, sub, w.info_pairs, getattr(w, "side_link", None)))
        else:
            hint = QLabel(_("Hier erscheinen die Karten- bzw. Fahrzeugdaten der geöffneten Auswertung."))
            hint.setWordWrap(True)
            hint.setStyleSheet("color: palette(placeholder-text); padding: 8px;")
            self.side_info.setWidget(hint)

    # menus / card reader
    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu(_("&Datei"))
        m.addAction(_("Datei öffnen …"), self.open_dialog, "Ctrl+O")
        m.addAction(_("Bericht als PDF …"), self.export_pdf, "Ctrl+P")
        m.addAction(_("Bericht als HTML …"), self.export_html)
        m.addAction(_("Stundenzettel für LibreOffice Calc …"), self.export_timesheet)
        m.addSeparator()
        m.addAction(_("Archivordner öffnen"), self.open_archive_folder)
        m.addSeparator()
        m.addAction(_("Beenden"), self.close, "Ctrl+Q")
        m = mb.addMenu(_("&Ansicht"))
        m.addAction(_("Archiv …"), self.show_archive)
        m.addAction(_("Verstöße im gesamten Zeitraum …"), self.show_all_violations, "Ctrl+J")
        self.reader_menu = mb.addMenu(_("&Kartenleser"))
        self.reader_menu.aboutToShow.connect(self._fill_reader_menu)
        m = mb.addMenu(_("&Extras"))
        m.addAction(_("Regelwerke wählen …"), self.edit_rules)
        m.addAction(_("Cloud einrichten …"), self.edit_cloud)
        self.act_cloud_sync = m.addAction(_("Jetzt mit der Cloud abgleichen"), lambda: self.cloud_sync(quiet=False))
        m.addAction(_("Einstellungen …"), self.edit_settings)
        m = mb.addMenu(_("&Hilfe"))
        m.addAction(_("Einrichtungsassistent …"), self.run_wizard)
        m.addAction(_("Fehlerprotokoll öffnen"), self.open_error_log)
        m.addAction(_("Kartenleser-Protokoll öffnen"), self.open_reader_log)
        m.addAction(_("Protokollordner öffnen"), self.open_log_folder)
        m.addSeparator()
        m.addAction(_("Nach Updates suchen …"), self.check_updates)
        m.addAction(_("Über TuxoTacho"), self.about)

    def show_all_violations(self):
        w = self.docs.currentWidget()
        if isinstance(w, DriverView):
            w.show_all_violations()
        else:
            QMessageBox.information(self, "TuxoTacho", _("Bitte zuerst eine Auswertung öffnen."))

    def _fill_reader_menu(self):
        from ..card.reader import reader_states, CardError
        m = self.reader_menu
        m.clear()
        m.addAction(_("Fahrerkarte auslesen …"), self.read_card).setShortcut("Ctrl+K")
        m.addAction(_("Kartenleser testen / Karte prüfen …"), self.check_reader).setShortcut("Ctrl+T")
        m.addSeparator()
        try:
            states = reader_states()
            msg = None if states else _("Kein Kartenleser gefunden")
        except CardError as e:
            states, msg = {}, str(e)
        if msg:
            m.addAction(msg).setEnabled(False)
        pref = self.cfg.get("reader")
        sub = m.addMenu("Standard-Kartenleser") if states else None
        for name, present in states.items():
            a = sub.addAction(f"{name}  {'(Karte gesteckt)' if present else ''}")
            a.setCheckable(True)
            a.setChecked(name == pref or (pref not in states and name == next(iter(states))))
            a.triggered.connect(lambda checked=False, n=name: self.set_reader(n))
        m.addSeparator()
        m.addAction(_("Liste aktualisieren"), self.poll_reader)
        m.addAction(_("Hilfe zur Einrichtung"), self.reader_help)

    def set_reader(self, name: str):
        self.cfg["reader"] = name
        archive.save_config(self.cfg)
        self.poll_reader()

    def current_reader(self) -> str | None:
        from ..card.reader import reader_states, CardError
        try:
            states = reader_states()
        except CardError:
            return None
        pref = self.cfg.get("reader")
        if pref in states:
            return pref
        return next(iter(states), None)

    def poll_reader(self):
        from ..card.reader import reader_states, CardError
        try:
            states = reader_states()
            pref = self.cfg.get("reader")
            name = pref if pref in states else next(iter(states), None)
            if name is None:
                txt, col, state = _("Kein Kartenleser"), "#c0392b", ("none",)
            elif states[name]:
                txt, col, state = _('● {0}: Karte gesteckt').format(name), "#0b7a75", (name, True)
            else:
                txt, col, state = _('○ {0}: keine Karte').format(name), "#7f8c8d", (name, False)
        except CardError:
            txt = _("Kein Kartenleser") if sys.platform == "win32" else _("PC/SC-Dienst nicht erreichbar")
            col, state = "#c0392b", ("pcsc",)
        except Exception as e:
            txt, col, state = _('Kartenleser: {0}').format(e), "#c0392b", ("err",)
        self.reader_label.setText(_("<span style='color:{0}'>{1}</span>").format(col, txt))
        prev = self._reader_state
        self._reader_state = state
        inserted = len(state) == 2 and state[1] and (prev is None or len(prev) != 2 or not prev[1]
                                                     or prev[0] != state[0])
        removed = not (len(state) == 2 and state[1]) and prev is not None and len(prev) == 2 and prev[1]
        if removed:
            self.banner.hide()
        if inserted and not getattr(self, "_reading", False):
            self.on_card_inserted(state[0])

    def on_card_inserted(self, reader: str):
        if self.cfg.get("auto_read", True):
            self.raise_window()
            QTimer.singleShot(300, lambda: self.read_card(reader))
            return
        self.statusBar().showMessage(_("Karte gesteckt, wird erkannt …"), 4000)
        old = getattr(self, "_qc_thread", None)
        if old is not None and old.isRunning():
            old.wait(5000)
        self._qc_thread = QThread(self)
        self._qc_worker = QuickCheckWorker(reader)
        self._qc_worker.moveToThread(self._qc_thread)
        self._qc_thread.started.connect(self._qc_worker.run)
        self._qc_worker.done.connect(self.on_card_identified)
        self._qc_worker.done.connect(self._qc_thread.quit)
        self._qc_thread.start()

    def on_card_identified(self, info: dict):
        self.banner.set_info(info, self.tz)
        if not info.get("error"):
            QTimer.singleShot(500, lambda: self.check_expiry(
                info.get("card_number", ""), f"{info.get('surname', '')}, {info.get('first_names', '')}",
                info.get("expiry")))
        self.raise_window()
        if self.tray is not None and not info.get("error"):
            self.tray.showMessage("TuxoTacho", _('Karte erkannt: {0}, {1}').format(info.get('surname', ''), info.get('first_names', '')), QSystemTrayIcon.Information, 5000)

    # driver card expiry
    def check_archive_expiry(self):
        try:
            entries = [e for e in archive.scan() if e.kind == "Fahrer" and e.expiry]
            for e in entries:
                # a newer card of the same driver has been read: no reminder for the old one
                if any(o.label == e.label and o.expiry > e.expiry for o in entries):
                    continue
                self.check_expiry(e.key, e.label, e.expiry)
        except Exception as ex:
            log.exception("Ablaufprüfung nicht möglich")
            self.statusBar().showMessage(_('Ablaufprüfung nicht möglich: {0}').format(ex), 8000)

    def check_expiry(self, card_number: str, name: str, expiry):
        """Monthly reminder starting ~6 months before the driver card expires."""
        if not isinstance(expiry, datetime):
            return
        try:
            succ = archive.successor_card(card_number, name, expiry)
        except Exception:
            succ = None
        if succ is not None:
            # the newer card has been read already: only once say that the old one must not be used
            acked = self.cfg.setdefault("expired_ack", [])
            if expiry < datetime.now(timezone.utc) and card_number not in acked:
                acked.append(card_number)
                archive.save_config(self.cfg)
                QMessageBox.information(self, _("Abgelaufene Fahrerkarte"), _(
                    "Die Fahrerkarte {0} ist seit {1} abgelaufen. Von {2} ist bereits die neuere Karte {3} "
                    "(gültig bis {4}) im Archiv.\n\nAchte darauf, die alte Karte nicht mehr zu verwenden. "
                    "Die Daten der alten Karte bleiben im Archiv und können weiter ausgewertet werden.").format(
                        card_number, fdt(expiry, self.tz, "%d.%m.%Y"), name, succ.key, fdt(succ.expiry, self.tz, "%d.%m.%Y")))
            return
        if not archive.expiry_reminder_due(self.cfg, card_number, expiry):
            return
        now = datetime.now(timezone.utc)
        days = (expiry - now).days
        when = fdt(expiry, self.tz, "%d.%m.%Y")
        if days < 0:
            text = _('Die Fahrerkarte von {0} ({1}) ist seit {2} abgelaufen!').format(name, card_number, when)
        else:
            text = (_('Die Fahrerkarte von {0} ({1}) läuft am {2} ab – noch {3} Tage.\n\nDie neue Karte muss spätestens 15 Werktage vor Ablauf bei der zuständigen Behörde beantragt werden (Art. 28 Abs. 1 VO (EU) 165/2014). Fahren ohne gültige Karte ist nicht erlaubt.').format(name, card_number, when, days))
        text += _("\n\nDiese Erinnerung erscheint jeden Monat erneut, bis die neue Karte ausgelesen wurde.")
        archive.mark_expiry_reminded(self.cfg, card_number, now)
        if self.tray is not None:
            self.tray.showMessage(_("Fahrerkarte läuft ab"), text.split("\n")[0], QSystemTrayIcon.Warning, 10000)
        QMessageBox.warning(self, _("Fahrerkarte läuft ab"), text)

    def raise_window(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def check_reader(self):
        CheckCardDialog(self, self.current_reader(), self.tz).exec()
        self.poll_reader()

    def reader_help(self):
        if sys.platform == "win32":
            QMessageBox.information(self, _("Kartenleser einrichten"), _(
                "TuxoTacho spricht jeden Kartenleser über die Windows-Smartcard-Schnittstelle an "
                "(z. B. Identiv/SCM uTrust 2700 R, Reiner SCT, Omnikey).\n\n"
                "1. Leser anschließen; Windows installiert den Treiber meist selbst, sonst den Treiber des "
                "Herstellers installieren.\n"
                "2. Der Windows-Dienst „Smartcard“ (SCardSvr) muss laufen.\n"
                "3. Kartenleser › Kartenleser testen: Karte stecken, die ATR muss erscheinen."))
            return
        QMessageBox.information(self, _("Kartenleser einrichten"), (
            _("TuxoTacho spricht jeden CCID-Kartenleser über PC/SC an (z. B. Identiv/SCM uTrust 2700 R, "
            "Reiner SCT, Omnikey).\n\n"
            "1. Pakete installieren:\n   sudo apt install pcscd libccid pcsc-tools python3-pyscard\n"
            "2. Dienst starten:\n   sudo systemctl enable --now pcscd.socket\n"
            "3. Testen: pcsc_scan  (Karte stecken, die ATR muss erscheinen)\n\n"
            "Wichtig: Der Leser darf nicht gleichzeitig an eine virtuelle Maschine (KVM/virt-manager, "
            "GloboFleet unter Windows) durchgereicht sein, sonst sieht Linux ihn nicht.")))

    def _open_local(self, p: Path):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        if not p.exists():
            QMessageBox.information(self, _("Protokoll"), _('Noch kein Protokoll vorhanden:\n{0}').format(p))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def open_error_log(self):
        self._open_local(log_file())

    def open_reader_log(self):
        from ..card.reader import log_path
        self._open_local(log_path())

    def open_log_folder(self):
        self._open_local(log_file().parent)

    def open_archive_folder(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(archive.base_dir())))

    # properties
    @property
    def tz_name(self) -> str:
        return self.cfg.get("tz", "Europe/Berlin")

    @property
    def tz(self):
        return tzinfo(self.tz_name)

    @property
    def settings(self) -> Settings:
        return make_settings(self.cfg)

    # archive
    def refresh_archive(self):
        self.archive_tree.clear()
        try:
            entries = archive.scan()
        except Exception as e:
            log.exception("Archiv nicht lesbar")
            self.statusBar().showMessage(_('Archiv nicht lesbar: {0}').format(e))
            return
        roots = {}
        for kind, label in (("Fahrer", _("Fahrer (Karte alle 28 Tage)")), ("Fahrzeug", _("Fahrzeuge (alle 90 Tage)"))):
            r = QTreeWidgetItem([label, ""])
            f = r.font(0)
            f.setBold(True)
            r.setFont(0, f)
            self.archive_tree.addTopLevelItem(r)
            roots[kind] = r
        for e in entries:
            due = fdt(e.due, self.tz, "%d.%m.%Y") if e.due else "-"
            it = QTreeWidgetItem([e.label, due])
            it.setToolTip(0, _('{0} Downloads, letzter: {1}').format(len(e.files), fdt(e.latest, self.tz)))
            it.setData(0, Qt.UserRole, str(e.files[0]))
            if e.overdue:
                it.setForeground(1, QColor("#c0392b"))
            roots[e.kind].addChild(it)
            for fpath in e.files:
                ch = QTreeWidgetItem([fpath.name, ""])
                ch.setData(0, Qt.UserRole, str(fpath))
                it.addChild(ch)
        for r in roots.values():
            r.setExpanded(True)
        self.archive_tree.resizeColumnToContents(0)

    def show_archive(self):
        self.refresh_archive()
        self.archive_win.show()
        self.archive_win.raise_()
        self.archive_win.activateWindow()

    def open_archive_item(self, item, col):
        p = item.data(0, Qt.UserRole)
        if p:
            self.archive_win.hide()
            self.open_path(p)

    # opening
    def open_dialog(self):
        paths, _f = QFileDialog.getOpenFileNames(self, _("Datei öffnen"), str(Path.home()),
                                                _("Tachograph-Dateien (*.ddd *.DDD *.esm *.ESM *.tgd *.TGD *.c1b *.C1B "
                                                "*.v1b *.V1B *.dtg *.DTG);;Alle Dateien (*)"))
        for p in paths:
            self.open_path(p, ask_archive=True)

    def open_path(self, path: str, ask_archive: bool = False):
        try:
            raw = Path(path).read_bytes()
            parsed = load_bytes(raw)
            from ..parsers import download_time_from_name
            parsed.download_time = download_time_from_name(str(path))
        except (OSError, ParseError) as e:
            log.warning("Datei nicht lesbar: %s – %s", path, e)
            QMessageBox.warning(self, _("Datei nicht lesbar"), f"{path}\n\n{e}")
            return
        if ask_archive and not str(path).startswith(str(archive.base_dir())):
            if QMessageBox.question(self, _("Archivieren?"), _("Datei zusätzlich ins Archiv kopieren?")) == QMessageBox.Yes:
                archive.store(raw, parsed, parsed.download_time)
                self.refresh_archive()
                self.cloud_auto_sync()
        self.open_parsed(parsed, Path(path).name, str(path))

    def open_parsed(self, parsed, label="", path=""):
        try:
            if isinstance(parsed, CardFile):
                d = parsed.to_driver()
                if self.cfg.get("use_archive", True):
                    try:
                        d = archive.full_history(d)
                    except Exception:
                        log.exception("Archivdaten nicht übernommen")
                view = DriverView(d, self, parsed)
                title = d.display_name
                c = parsed.identification.get("card", {})
                QTimer.singleShot(300, lambda: self.check_expiry(c.get("card_number", ""), title,
                                                                 c.get("expiry_date")))
            else:
                view = VuView(parsed, self)
                title = f"FS {parsed.vehicle}"
        except Exception:
            log.exception("Fehler bei der Auswertung von %s", label)
            QMessageBox.critical(self, "Fehler bei der Auswertung", traceback.format_exc())
            return
        view.source_path = path
        idx = self.docs.addTab(view, title)
        self.docs.setTabToolTip(idx, label)
        self.docs.setCurrentIndex(idx)

    def open_driver(self, d: DriverData):
        view = DriverView(d, self)
        idx = self.docs.addTab(view, d.display_name)
        self.docs.setCurrentIndex(idx)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            self.open_path(u.toLocalFile(), ask_archive=True)

    # card
    def read_card(self, auto_reader: str | None = None):
        if getattr(self, "_reading", False):
            return
        self._reading = True
        try:
            self._read_card(auto_reader)
        finally:
            self._reading = False

    def _read_card(self, auto_reader: str | None = None):
        t = getattr(self, "_qc_thread", None)
        if t is not None and t.isRunning():
            t.wait(5000)
        dlg = ReadCardDialog(self, self.cfg, auto_reader)
        if dlg.exec() != QDialog.Accepted or dlg.result_data is None:
            return
        res = dlg.result_data
        self.cfg["mark_download"] = dlg.mark.isChecked()
        archive.save_config(self.cfg)
        try:
            parsed = load_bytes(res.data)
        except ParseError as e:
            log.error("Gelesene Kartendaten nicht auswertbar: %s", e)
            QMessageBox.critical(self, "Fehler", f"Die gelesenen Daten sind nicht auswertbar: {e}")
            return
        parsed.download_time = res.timestamp
        path = archive.store(res.data, parsed, res.timestamp)
        log.info("Karte ausgelesen und gespeichert: %s%s", path,
                 (" – Hinweise: " + "; ".join(res.warnings)) if res.warnings else "")
        self.refresh_archive()
        self.cloud_auto_sync()
        self.banner.hide()
        self.statusBar().showMessage(_('Im Archiv gespeichert: {0}').format(path), 15000)
        msg = [_('Karte ausgelesen und gespeichert:\n{0}').format(path)]
        if res.download_marked:
            for k, v in res.download_marked.items():
                msg.append(_('Download-Vermerk {0}: {1}').format(k, 'auf Karte geschrieben' if v is True else 'FEHLER – ' + str(v)))
        else:
            msg.append(_("Download-Vermerk wurde nicht geschrieben."))
        if res.warnings:
            msg.append(_("Hinweise: ") + "; ".join(res.warnings[:5]))
        mark_failed = any(v is not True for v in (res.download_marked or {}).values())
        if auto_reader and not mark_failed and not res.warnings:
            # automatic read: no extra click, just a short notice
            if self.tray is not None:
                self.tray.showMessage(_("Fahrerkarte ausgelesen"), msg[0], QSystemTrayIcon.Information, 6000)
        else:
            QMessageBox.information(self, _("Fahrerkarte ausgelesen"), "\n\n".join(msg))
        self.open_parsed(parsed, str(path), str(path))

    # reports
    def current_view(self):
        w = self.docs.currentWidget()
        return w if isinstance(w, (DriverView, VuView)) else None

    def export_html(self):
        v = self.current_view()
        if not v:
            QMessageBox.information(self, _("Bericht"), _("Bitte zuerst eine Auswertung öffnen."))
            return
        p, _f = QFileDialog.getSaveFileName(self, _("Bericht speichern"), str(Path.home() / _("Auswertung.html")),
                                           _("HTML (*.html)"))
        if p:
            Path(p).write_text(v.report_html(), encoding="utf-8")

    def export_timesheet(self):
        from .. import timesheet
        v = self.current_view()
        if not isinstance(v, DriverView):
            QMessageBox.information(self, _("Stundenzettel"), _("Bitte zuerst eine Fahrerkarte öffnen."))
            return
        years = sorted({d.date.year for d in v.driver.days if d.segments})
        if not years:
            QMessageBox.information(self, _("Stundenzettel"), _("Die Karte enthält keine Tätigkeiten."))
            return
        sp = getattr(v, "side_period", None)
        year = sp[0] if sp else years[-1]
        if year not in years:
            year = years[-1]
        if len(years) > 1:
            items = [str(y) for y in reversed(years)]
            choice, ok = QInputDialog.getItem(self, _("Stundenzettel"), _("Jahr:"), items,
                                              items.index(str(year)), False)
            if not ok:
                return
            year = int(choice)
        name = archive._clean(v.driver.surname or v.driver.card_number)
        p, _f = QFileDialog.getSaveFileName(self, _("Stundenzettel speichern"),
                                           str(Path.home() / f"Stundenzettel_{year}_{name}.ods"),
                                           _("LibreOffice Calc (*.ods)"))
        if not p:
            return
        if not p.lower().endswith(".ods"):
            p += ".ods"
        n = timesheet.write_ods(p, v.driver, year, self.tz, int(self.cfg.get("timesheet_before", 15)),
                                int(self.cfg.get("timesheet_after", 45)))
        self.statusBar().showMessage(_("Stundenzettel gespeichert: {0} ({1} Schichten)").format(p, n), 10000)
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def export_pdf(self):
        v = self.current_view()
        if not v:
            QMessageBox.information(self, _("Bericht"), _("Bitte zuerst eine Auswertung öffnen."))
            return
        p, _f = QFileDialog.getSaveFileName(self, _("Bericht als PDF"), str(Path.home() / _("Auswertung.pdf")), _("PDF (*.pdf)"))
        if not p:
            return
        write_pdf(v.report_html(), p)
        self.statusBar().showMessage(_('PDF gespeichert: {0}').format(p), 8000)

    def edit_rules(self):
        dlg = RulesDialog(self, self.cfg)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.update(dlg.values())
            archive.save_config(self.cfg)
            self.apply_settings()

    def apply_settings(self):
        for i in range(self.docs.count()):
            w = self.docs.widget(i)
            if isinstance(w, (DriverView, VuView)):
                w.refresh()
        self.update_side_info()
        self.show_rules_status()

    def show_rules_status(self):
        t = {"goods": _("Güterverkehr"), "passenger_int": _("Personenverkehr (12-Tage-Regel)")}
        txt = _("Regelwerk: VO 561/2006 – ") + t.get(self.cfg.get("transport", "goods"), "Güterverkehr")
        if self.cfg.get("check_arbzg", True):
            txt += _(" + ArbZG")
        if not hasattr(self, "rules_label"):
            self.rules_label = QLabel()
            self.statusBar().addPermanentWidget(self.rules_label)
        self.rules_label.setText(txt)

    def edit_settings(self):
        dlg = SettingsDialog(self, self.cfg)
        if dlg.exec() == QDialog.Accepted:
            old_lang = self.cfg.get("language", "auto")
            self.cfg = dlg.values()
            archive.save_config(self.cfg)
            if self.cfg.get("language", "auto") != old_lang:
                self.switch_language()
                return
            import os
            os.environ["TUXOTACHO_ARCHIVE"] = self.cfg.get("archive", "")
            self.refresh_archive()
            for i in range(self.docs.count()):
                w = self.docs.widget(i)
                if isinstance(w, (DriverView, VuView)):
                    w.refresh()
            self.update_side_info()

    def switch_language(self):
        """Show the window in the newly chosen language: the texts are set when the widgets are
        built, so the window is built again and the open files are opened again."""
        if getattr(self, "_reading", False):
            QTimer.singleShot(1000, self.switch_language)
            return
        set_qt_language(i18n.set_language(self.cfg.get("language", "auto")))
        archive.clear_cache()           # parsed files hold texts in the old language
        tabs = []
        for i in range(self.docs.count()):
            v = self.docs.widget(i)
            if isinstance(v, (DriverView, VuView)):
                tabs.append((getattr(v, "source_path", None), v))
        current = self.docs.widget(self.docs.currentIndex())
        current = next((i for i, (_p, v) in enumerate(tabs) if v is current), None)
        new = MainWindow(rebuilt=True)
        new._reader_state = self._reader_state       # no automatic read of a card that is already in
        new._instance_server = getattr(self, "_instance_server", None)
        new.setGeometry(self.geometry())
        if self.isMaximized():
            new.showMaximized()
        else:
            new.show()
        for path, v in tabs:
            if path and Path(path).is_file():
                new.open_path(path)
            elif isinstance(v, DriverView) and v.card is not None:
                new.open_parsed(v.card, "")
            elif isinstance(v, DriverView):
                new.open_driver(v.driver)
            elif isinstance(v, VuView):
                new.open_parsed(v.vu, "")
        views = [new.docs.widget(i) for i in range(new.docs.count())
                 if isinstance(new.docs.widget(i), (DriverView, VuView))]
        if current is not None and current < len(views):
            new.docs.setCurrentWidget(views[current])
        self.reader_timer.stop()
        if self.tray is not None:
            self.tray.hide()
        self.close()
        self.deleteLater()

    def run_wizard(self):
        from .wizard import SetupWizard
        self.reader_timer.stop()    # no automatic reading while the reader is tested
        try:
            wiz = SetupWizard(self, self.cfg)
            if wiz.exec():
                restart = wiz.apply(self.cfg)
                archive.save_config(self.cfg)
                self.apply_settings()
                if (self.cfg.get("cloud") or {}).get("enabled"):
                    self.cloud_sync(quiet=True)
                if restart:
                    QTimer.singleShot(0, self.switch_language)
        finally:
            # take over the current reader state without reading a card that was inserted for the test
            busy, self._reading = getattr(self, "_reading", False), True
            self.poll_reader()
            self._reading = busy
            self.reader_timer.start(1500)

    def edit_cloud(self):
        dlg = CloudDialog(self, self.cfg)
        if dlg.exec() != QDialog.Accepted:
            return
        self.cfg["cloud"] = dlg.values()
        archive.save_config(self.cfg)
        if self.cfg["cloud"]["enabled"]:
            self.cloud_sync(quiet=False)

    def cloud_auto_sync(self):
        if (self.cfg.get("cloud") or {}).get("auto", True):
            self.cloud_sync(quiet=True)

    def cloud_sync(self, quiet: bool = True):
        from .. import cloud
        try:
            dav = cloud.from_config(self.cfg)
        except cloud.CloudError as e:
            dav = None
            if not quiet:
                QMessageBox.warning(self, _("Cloud"), str(e))
                return
        if dav is None:
            if not quiet:
                QMessageBox.information(self, _("Cloud"), _("Die Cloud ist noch nicht eingerichtet (Extras › Cloud einrichten …)."))
            return
        busy = getattr(self, "_cloud", None)
        if busy is not None and busy[0].isRunning():
            if not quiet:
                self.statusBar().showMessage(_("Cloud-Abgleich läuft bereits …"), 5000)
            return
        th = QThread(self)
        worker = CloudWorker(dav)
        worker.moveToThread(th)
        th.started.connect(worker.run)
        worker.done.connect(self._cloud_done)
        worker.done.connect(th.quit)
        self._cloud = (th, worker, quiet)
        self.statusBar().showMessage(_("Abgleich mit der Cloud …"))
        th.start()

    def _cloud_done(self, res, err):
        quiet = self._cloud[2]
        if err:
            log.warning("Cloud-Abgleich: %s", err)
            self.statusBar().showMessage(_('Cloud-Abgleich fehlgeschlagen: {0}').format(err), 15000)
            if not quiet:
                QMessageBox.warning(self, _("Cloud"), err)
            return
        self.statusBar().showMessage(res.summary(), 15000)
        if res.downloaded:
            self.refresh_archive()
        if not quiet:
            QMessageBox.information(self, _("Cloud"), res.summary())

    def _run_update_worker(self, worker, slot):
        # The result has to arrive through a method of this window: PySide runs a lambda
        # connected to a worker signal in the worker thread, and windows opened there crash.
        busy = getattr(self, "_upd", None)
        if busy is not None and busy[0].isRunning():
            self.statusBar().showMessage(_("Update läuft bereits …"), 5000)
            return
        th = QThread(self)
        worker.moveToThread(th)
        th.started.connect(worker.run)
        worker.done.connect(self._update_worker_done)
        worker.done.connect(th.quit)
        self._upd = (th, worker, slot)
        th.start()

    def _update_worker_done(self, result, err):
        slot = self._upd[2]
        slot(result, err)

    def check_updates(self, quiet: bool = False):
        if quiet and not self.cfg.get("update_check", True):
            return
        self._run_update_worker(UpdateWorker(), lambda rel, err: self._update_found(rel, err, quiet))

    def _update_found(self, rel, err, quiet):
        from .. import updater
        if err:
            if not quiet:
                QMessageBox.warning(self, _("Nach Updates suchen"), err)
            return
        if not updater.newer(rel):
            if not quiet:
                QMessageBox.information(self, _("Nach Updates suchen"),
                                        _("TuxoTacho {0} ist die neueste Version.").format(__version__))
            return
        if quiet and self.cfg.get("update_skip") == rel.version:
            return
        box = QMessageBox(self)
        box.setWindowTitle(_("Neue Version"))
        box.setTextFormat(Qt.RichText)
        pkg = _("Das Paket wird heruntergeladen und installiert (dazu fragt das System nach dem Passwort), "
                "danach startet TuxoTacho neu.")
        how = {"source": _("Die neuen Programmdateien werden in den Programmordner entpackt, danach startet TuxoTacho neu."),
               "appimage": _("Das neue AppImage ersetzt das alte, danach startet TuxoTacho neu."),
               "deb": pkg, "rpm": pkg,
               "windows": _("Das Windows-Setup wird heruntergeladen und installiert, danach startet TuxoTacho neu.")}.get(
            updater.install_mode(), _("Das .deb-Paket wird heruntergeladen und mit der Paketverwaltung geöffnet."))
        box.setText(_("<b>TuxoTacho {0} ist verfügbar</b> (installiert: {1}).<br><br>{2}<br><br>"
                      "<a href='{3}'>Was ist neu?</a>").format(rel.version, __version__, how, rel.page))
        inst = box.addButton(_("Jetzt aktualisieren"), QMessageBox.AcceptRole)
        skip = box.addButton(_("Diese Version überspringen"), QMessageBox.RejectRole)
        later = box.addButton(_("Später"), QMessageBox.RejectRole)
        box.setEscapeButton(later)
        box.exec()
        if box.clickedButton() is skip:
            self.cfg["update_skip"] = rel.version
            archive.save_config(self.cfg)
        elif box.clickedButton() is inst:
            self.statusBar().showMessage(_("Lade TuxoTacho {0} …").format(rel.version))
            self._run_update_worker(UpdateWorker(rel), lambda res, err: self._update_done(rel, res, err))

    def _update_done(self, rel, result, err):
        from PySide6.QtCore import QProcess
        from .. import updater
        self.statusBar().clearMessage()
        if err:
            QMessageBox.warning(self, _("Aktualisierung"), _("Das Update ist fehlgeschlagen:\n{0}").format(err))
            return
        mode = updater.install_mode()
        if mode != "system":
            self.restart_after_update(rel.version, result if mode == "windows" else None)
        else:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(result)))
            QMessageBox.information(self, _("Aktualisierung"),
                                    _("Das Paket wurde heruntergeladen:\n{0}\n\nBitte in der Paketverwaltung installieren "
                                      "und TuxoTacho danach neu starten.").format(result))

    def restart_after_update(self, version: str, setup=None):
        """Start the new version as soon as this process has ended, then quit."""
        from PySide6.QtCore import QProcess
        self.cfg["updated_to"] = version
        archive.save_config(self.cfg)
        self.statusBar().showMessage(_("TuxoTacho {0} ist installiert, Neustart …").format(version))
        if sys.platform == "win32":
            if setup:
                # the setup waits for this program to end, installs silently and starts the new version
                QProcess.startDetached(str(setup), ["/S", "/UPDATE"])
            else:
                QProcess.startDetached(sys.executable, ["-m", "tuxotacho"])
            QApplication.instance().quit()
            return
        if os.environ.get("APPIMAGE"):
            cmd = [os.environ["APPIMAGE"]]
        elif os.access(sys.argv[0], os.X_OK) and not sys.argv[0].endswith(".py"):
            cmd = [sys.argv[0]]
        else:
            cmd = [sys.executable, "-m", "tuxotacho.cli"]
        # wait for this process (single instance!) before starting the new one
        script = 'while kill -0 "$0" 2>/dev/null; do sleep 0.3; done; exec "$@"'
        QProcess.startDetached("sh", ["-c", script, str(os.getpid())] + cmd)
        QApplication.instance().quit()

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle("TuxoTacho")
        box.setIconPixmap(self.windowIcon().pixmap(64, 64))
        box.setTextFormat(Qt.RichText)
        box.setText(_('<h3>TuxoTacho {0} (Beta)</h3><p>Fahrerkarten und Fahrtenschreiber (VDO, Stoneridge und alle anderen EU-Geräte) auslesen und nach VO (EG) 561/2006 und ArbZG auswerten.</p><p><b>© 2026 Christian Rumpf</b></p><p>Freie Software unter der GNU General Public License, Version 3 oder neuer. Ohne jede Gewährleistung. Die Auswertung ist eine Hilfe und ersetzt keine rechtliche Prüfung.</p><p>Kartendaten der Karte-Ansicht: © OpenStreetMap-Mitwirkende (ODbL).</p>').format(__version__)
                    + "<p><a href='https://www.christiansblog.eu'>www.christiansblog.eu</a></p>")
        for lab in box.findChildren(QLabel):
            lab.setOpenExternalLinks(True)
            lab.setTextInteractionFlags(Qt.TextBrowserInteraction)
        box.exec()


def write_pdf(html: str, path: str):
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtCore import QMarginsF
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    printer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(10, 10, 10, 10),
                                      QPageLayout.Millimeter))
    doc = QTextDocument()
    doc.setHtml(html)
    doc.print_(printer)


WELCOME = N_("""
<h2 style='color:#0b7a75'>Willkommen bei TuxoTacho</h2>
<p>Fahrerkarten und Massenspeicher von Fahrtenschreibern auslesen, archivieren und auswerten.</p>
<ul>
<li><b>Fahrerkarte auslesen</b> (Strg+K): Kartenleser anschließen, Karte stecken. Die Daten werden mit Signaturen
als .DDD gespeichert und – wenn gewünscht – der Download-Vermerk auf die Karte geschrieben.</li>
<li><b>Datei öffnen</b> (Strg+O) oder Datei ins Fenster ziehen: .DDD/.ESM/.TGD/.C1B/.V1B von Fahrerkarte oder
Fahrtenschreiber (VDO DTCO, Stoneridge SE5000, Actia, Intellic … alle Generationen inkl. Smart-Tacho 2).</li>
<li><b>Auswertung</b> nach VO (EG) 561/2006 (Lenkzeiten, Pausen, Ruhezeiten, 6×24-h-Regel, Ausgleich),
Einstufung nach Anhang III RL 2006/22/EG, sowie Arbeitszeitgesetz (§§ 3, 4, 21a).</li>
<li><b>Archiv</b> (Symbolleiste) mit Fälligkeit: Fahrerkarten alle 28 Tage, Fahrzeuge alle 90 Tage.</li>
</ul>
<p style='color:gray'>Für den Kartenleser wird der PC/SC-Dienst benötigt: <code>sudo apt install pcscd</code></p>
""")


QT_LOCALES = {"de": "de_DE", "en": "en_GB", "nl": "nl_NL", "fr": "fr_FR", "pl": "pl_PL"}
_qt_translator = None


def set_qt_language(lang: str):
    """Qt's own texts (Yes/No, file dialogs) and month names in the user's language."""
    global _qt_translator
    from PySide6.QtCore import QLibraryInfo, QTranslator
    QLocale.setDefault(QLocale(QT_LOCALES.get(lang, "en_GB")))
    app = QApplication.instance()
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    tr = QTranslator(app)
    if lang != "en" and tr.load(f"qtbase_{lang}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
        _qt_translator = tr


def apply_theme(app: QApplication):
    app.setStyle(_("Fusion"))
    pal = app.palette()
    dark = pal.color(QPalette.Window).lightness() < 128
    if not dark:
        pal.setColor(QPalette.Window, QColor("#f4f6f7"))
        pal.setColor(QPalette.Base, QColor("#ffffff"))
        pal.setColor(QPalette.AlternateBase, QColor("#eef3f3"))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    app.setPalette(pal)
    app.setStyleSheet(f"""
        QToolBar {{ background: {ACCENT}; spacing: 6px; padding: 4px; border: none; }}
        QToolBar QToolButton {{ color: white; padding: 5px 9px; border-radius: 5px; }}
        QToolBar QToolButton:hover {{ background: rgba(255,255,255,0.18); }}
        QFrame#card {{ border: 1px solid palette(mid); border-radius: 8px; padding: 6px; }}
        QTabBar::tab:selected {{ color: {ACCENT}; font-weight: 600; }}
        QHeaderView::section {{ padding: 4px; font-weight: 600; }}
    """)


def run(argv=None) -> int:
    migrated = archive.migrate_from_tacholinux()
    setup_errorlog()
    from PySide6.QtCore import qInstallMessageHandler
    from ..errorlog import qt_message
    qInstallMessageHandler(qt_message)
    if sys.platform == "win32":
        try:   # own taskbar entry and icon instead of pythonw's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TuxoTacho")
        except (AttributeError, OSError):
            pass
    app = QApplication(argv or sys.argv)
    app.setApplicationName("TuxoTacho")
    app.setDesktopFileName("tuxotacho")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "resources" / "tuxotacho.svg")))
    apply_theme(app)
    set_qt_language(i18n.LANG)
    files = [str(Path(a).resolve()) for a in (argv or sys.argv)[1:] if Path(a).is_file()]
    # single instance: hand files to a running TuxoTacho and quit
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    import getpass
    key = f"tuxotacho-{getpass.getuser()}"
    sock = QLocalSocket()
    sock.connectToServer(key)
    if sock.waitForConnected(300):
        sock.write(("\n".join(files) or "\x00").encode())
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        print(_("TuxoTacho läuft bereits – vorhandenes Fenster wird verwendet."))
        return 0
    QLocalServer.removeServer(key)
    server = QLocalServer()
    server.listen(key)
    w = MainWindow()
    w.show()
    base_hook = sys.excepthook

    def gui_hook(etype, value, tb):
        base_hook(etype, value, tb)          # writes fehler.log
        import threading
        if issubclass(etype, KeyboardInterrupt) or threading.current_thread() is not threading.main_thread():
            return
        QMessageBox.critical(MainWindow.current, "Unerwarteter Fehler",
                             f"{etype.__name__}: {value}\n\nDetails stehen im Fehlerprotokoll:\n{log_file()}")
    sys.excepthook = gui_hook
    if migrated:
        w.statusBar().showMessage(_("Aus TachoLinux übernommen: ") + "; ".join(migrated), 20000)

    def incoming():
        c = server.nextPendingConnection()
        if c is None:
            return

        def read():
            data = bytes(c.readAll()).decode(errors="ignore")
            win = MainWindow.current
            win.raise_window()
            for f in data.split("\n"):
                if f and f != "\x00" and Path(f).is_file():
                    win.open_path(f)
        c.readyRead.connect(read)
    server.newConnection.connect(incoming)
    w._instance_server = server
    for a in files:
        w.open_path(a)
    return app.exec()
