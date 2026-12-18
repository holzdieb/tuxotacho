# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tab "Restzeiten": measured, allowed and remaining times at a chosen moment."""
from __future__ import annotations

from ..i18n import _

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QDateTime, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
                               QDateTimeEdit, QScrollArea, QFrame, QSizePolicy)

from ..analysis.remaining import remaining_times, default_moment
from ..model import fmt_minutes


def fmt_h(m: int) -> str:
    sign = "-" if m < 0 else ""
    m = abs(m)
    return f"{sign}{m // 60}h {m % 60:02d}m"


class UsageBar(QWidget):
    """Horizontal bar with a marker: how much of the allowed time is used."""

    def __init__(self, measured: int, allowed: int):
        super().__init__()
        self.measured, self.allowed = measured, allowed
        self.setMinimumHeight(16)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 3, self.width() - 2, self.height() - 6)
        frac = min(1.0, self.measured / self.allowed) if self.allowed else 0
        over = self.measured > self.allowed
        p.setPen(QPen(QColor(128, 128, 128, 160), 1))
        p.setBrush(self.palette().base())
        p.drawRoundedRect(r, 5, 5)
        col = QColor("#c0392b") if over else QColor("#e67e22") if frac >= 0.85 else QColor("#0b7a75")
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        if frac > 0:
            p.drawRoundedRect(QRectF(r.x(), r.y(), max(8.0, r.width() * frac), r.height()), 5, 5)
        x = r.x() + r.width() * frac
        p.setBrush(self.palette().text())
        p.drawPolygon(QPolygonF([QPointF(x - 5, 0), QPointF(x + 5, 0), QPointF(x, 6)]))


class RemainingPanel(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.an = view.analysis
        self.tz = view.win.tz
        lay = QVBoxLayout(self)
        nav = QHBoxLayout()
        self.edit = QDateTimeEdit()
        self.edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.edit.setCalendarPopup(True)
        steps = (("◀◀", -24 * 60, _("1 Tag zurück")), ("◀", -60, _("1 Stunde zurück")),
                 ("▶", 60, _("1 Stunde vor")), ("▶▶", 24 * 60, _("1 Tag vor")))
        nav.addWidget(QLabel(_("<b>Zeitpunkt der Prognose:</b>")))
        for text, mins, tip in steps[:2]:
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, m=mins: self.shift(m))
            nav.addWidget(b)
        nav.addWidget(self.edit)
        for text, mins, tip in steps[2:]:
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, m=mins: self.shift(m))
            nav.addWidget(b)
        end_b = QPushButton(_("Letzte Tätigkeit"))
        end_b.setToolTip(_("Ende der letzten aufgezeichneten Tätigkeit"))
        end_b.clicked.connect(self.to_end)
        nav.addWidget(end_b)
        nav.addStretch(1)
        lay.addLayout(nav)
        self.body = QScrollArea()
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QFrame.NoFrame)
        lay.addWidget(self.body, 1)
        note = QLabel(_("Prognose aus den Kartendaten bis zum gewählten Zeitpunkt. Wochen beginnen Montag 00:00 UTC "
                      "wie im Fahrtenschreiber; der 4-Monats-Schnitt zählt nur Wochen, die in den Daten liegen."))
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(note)
        self.edit.dateTimeChanged.connect(lambda *_a: self.update_rows())
        self.to_end()

    def moment(self) -> datetime:
        return self.edit.dateTime().toPython().replace(tzinfo=self.tz)

    def set_moment(self, t: datetime):
        loc = t.astimezone(self.tz)
        self.edit.setDateTime(QDateTime(loc.year, loc.month, loc.day, loc.hour, loc.minute, 0))

    def to_end(self):
        t = default_moment(self.an)
        if t is not None:
            self.set_moment(t)

    def shift(self, minutes: int):
        self.set_moment(self.moment() + timedelta(minutes=minutes))

    def update_rows(self):
        rows = remaining_times(self.an, self.moment(), self.view.win.settings, self.tz)
        w = QWidget()
        g = QGridLayout(w)
        g.setVerticalSpacing(2)
        for c, h in enumerate((_("Prognose"), _("gemessen"), _("erlaubt"), _("verbleibend"))):
            lab = QLabel(f"<b>{h}</b>")
            g.addWidget(lab, 0, c, Qt.AlignLeft if c == 0 else Qt.AlignRight)
        r = 1
        for x in rows:
            name = QLabel(_("{0} <span style='color:gray'>[{1}]</span>").format(x.label, x.legal))
            g.addWidget(name, r, 0)
            for c, val in enumerate((x.measured, x.allowed, x.left), start=1):
                lab = QLabel(fmt_h(val))
                if c == 3 and val < 0:
                    lab.setStyleSheet("color:#c0392b; font-weight:bold;")
                g.addWidget(lab, r, c, Qt.AlignRight)
            g.addWidget(UsageBar(x.measured, x.allowed), r + 1, 0, 1, 4)
            line = QFrame()
            line.setFrameShape(QFrame.HLine)
            line.setStyleSheet("color: rgba(128,128,128,60);")
            g.addWidget(line, r + 2, 0, 1, 4)
            r += 3
        g.setColumnStretch(0, 1)
        g.setRowStretch(r, 1)
        if not rows:
            g.addWidget(QLabel(_("Keine Daten bis zu diesem Zeitpunkt.")), 1, 0)
        self.body.setWidget(w)


class RemainingSummary(QFrame):
    """Compact remaining times for the overview tab (at the end of the last activity)."""

    def __init__(self, view):
        super().__init__()
        self.setObjectName("card")
        g = QGridLayout(self)
        g.setVerticalSpacing(1)
        at = default_moment(view.analysis)
        title = QLabel(_("<b>Restzeiten</b> zum {0}").format(at.astimezone(view.win.tz).strftime("%d.%m.%Y %H:%M"))
                       if at else _("<b>Restzeiten</b>"))
        title.setStyleSheet("margin-top:10px;")
        g.addWidget(title, 0, 0, 1, 2)
        for c, h in enumerate((_("gemessen"), _("erlaubt"), _("verbleibend")), start=2):
            g.addWidget(QLabel(f"<b>{h}</b>"), 0, c, Qt.AlignRight)
        rows = remaining_times(view.analysis, at, view.win.settings, view.win.tz) if at else []
        for r, x in enumerate(rows, start=1):
            g.addWidget(QLabel(x.label), r, 0)
            bar = UsageBar(x.measured, x.allowed)
            bar.setMinimumWidth(160)
            g.addWidget(bar, r, 1)
            for c, val in enumerate((x.measured, x.allowed, x.left), start=2):
                lab = QLabel(fmt_h(val))
                if c == 4:
                    lab.setStyleSheet("color:#c0392b; font-weight:bold;" if val < 0 else "font-weight:bold;")
                g.addWidget(lab, r, c, Qt.AlignRight)
        g.setColumnStretch(1, 1)
