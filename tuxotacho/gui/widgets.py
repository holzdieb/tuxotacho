# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom widgets: activity timeline and speed chart."""
from __future__ import annotations

from ..i18n import _

import math
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QPolygonF, QBrush
from PySide6.QtWidgets import QWidget, QToolTip, QSizePolicy

from ..model import REST, AVAILABLE, WORK, DRIVE, UNKNOWN, ACTIVITY_LABELS, fmt_minutes, day_label
from ..report import COLORS, CAT_COLORS

HEIGHTS = {DRIVE: 1.0, WORK: 0.75, AVAILABLE: 0.5, REST: 0.25, UNKNOWN: 0.12}


class TimelineWidget(QWidget):
    """One row per local day, 0-24 h, bars coloured by activity."""

    ROW_H = 34
    LEFT = 118
    RIGHT = 120

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments = []
        self.violations = []
        self.tz = timezone.utc
        self.days: list[datetime] = []
        self.highlight = None
        self.only = None           # show a single local day only
        self.all_days: list[datetime] = []
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_data(self, segments, violations, tz):
        self.segments = segments
        self.violations = [v for v in violations if v.category != "INFO"]
        self.tz = tz
        self.days = []
        if segments:
            d = segments[0].start.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
            end = segments[-1].end.astimezone(tz)
            while d < end:
                self.days.append(d)
                d = (d + timedelta(days=1, hours=3)).replace(hour=0)
        self.all_days = list(self.days)
        if self.only is not None:
            self.days = [d for d in self.all_days if d.date() == self.only]
        self.setMinimumHeight(30 + len(self.days) * self.ROW_H)
        self.updateGeometry()
        self.update()

    def show_only(self, day):
        """Restrict to one local date (datetime.date) or None for all days."""
        self.only = day
        self.set_data(self.segments, self.violations, self.tz)

    def sizeHint(self):
        return QSize(900, 30 + len(self.days) * self.ROW_H)

    def _x(self, minutes: float) -> float:
        w = self.width() - self.LEFT - self.RIGHT
        return self.LEFT + w * minutes / 1440.0

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        p.fillRect(self.rect(), pal.base())
        fg = pal.text().color()
        small = QFont(self.font())
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        p.setFont(small)
        # hour grid
        for h in range(0, 25, 2):
            x = self._x(h * 60)
            p.setPen(QPen(QColor(128, 128, 128, 60), 1))
            p.drawLine(QPointF(x, 18), QPointF(x, self.height()))
            p.setPen(fg)
            p.drawText(QRectF(x - 15, 0, 30, 16), Qt.AlignCenter, f"{h}")
        for i, day in enumerate(self.days):
            y = 20 + i * self.ROW_H
            if i % 2:
                p.fillRect(QRectF(0, y, self.width(), self.ROW_H), QColor(128, 128, 128, 18))
            if self.highlight is not None and day == self.highlight:
                p.fillRect(QRectF(0, y, self.width(), self.ROW_H), QColor(11, 122, 117, 60))
            p.setPen(fg)
            weekend = day.weekday() >= 5
            f = QFont(small)
            f.setBold(weekend)
            p.setFont(f)
            p.drawText(QRectF(6, y, self.LEFT - 10, self.ROW_H), Qt.AlignVCenter | Qt.AlignLeft,
                       day_label(day))
            p.setFont(small)
            day_end = day + timedelta(days=1)
            tot = {k: 0 for k in COLORS}
            base = y + self.ROW_H - 5
            full = self.ROW_H - 10
            for s in self.segments:
                if s.end <= day or s.start >= day_end:
                    continue
                a = max(s.start, day)
                b = min(s.end, day_end)
                m0 = (a - day).total_seconds() / 60
                m1 = (b - day).total_seconds() / 60
                tot[s.activity] += int(m1 - m0)
                hgt = full * HEIGHTS[s.activity]
                rect = QRectF(self._x(m0), base - hgt, max(1.0, self._x(m1) - self._x(m0)), hgt)
                col = QColor(COLORS[s.activity])
                if s.manual:
                    p.setBrush(QBrush(col, Qt.Dense4Pattern))
                else:
                    p.setBrush(col)
                p.setPen(Qt.NoPen)
                p.drawRect(rect)
            for v in self.violations:
                if day <= v.start < day_end:
                    m = (v.start - day).total_seconds() / 60
                    x = self._x(m)
                    tri = QPolygonF([QPointF(x - 5, y + 2), QPointF(x + 5, y + 2), QPointF(x, y + 10)])
                    p.setBrush(QColor(CAT_COLORS.get(v.category, "#c00")))
                    p.setPen(Qt.NoPen)
                    p.drawPolygon(tri)
            p.setPen(fg)
            p.drawText(QRectF(self.width() - self.RIGHT + 8, y, self.RIGHT - 8, self.ROW_H),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       f"L {fmt_minutes(tot[DRIVE])}  A {fmt_minutes(tot[WORK])}")
        p.end()

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        i = int((pos.y() - 20) // self.ROW_H)
        if not (0 <= i < len(self.days)) or not (self.LEFT <= pos.x() <= self.width() - self.RIGHT):
            QToolTip.hideText()
            return
        w = self.width() - self.LEFT - self.RIGHT
        minute = (pos.x() - self.LEFT) / w * 1440
        t = self.days[i] + timedelta(minutes=minute)
        lines = []
        for s in self.segments:
            if s.start <= t < s.end:
                lines.append(f"<b>{ACTIVITY_LABELS[s.activity]}</b> {s.start.astimezone(self.tz):%d.%m. %H:%M} – "
                             f"{s.end.astimezone(self.tz):%d.%m. %H:%M} ({fmt_minutes(s.minutes)} h)"
                             + (_(" · nachgetragen") if s.manual else "")
                             + (_(" · Mehrfahrerbetrieb") if s.crew else ""))
        for v in self.violations:
            if abs((v.start - t).total_seconds()) < 20 * 60:
                lines.append(_("<span style='color:{0}'>▼ {1}: {2}</span>").format(CAT_COLORS.get(v.category), v.category, v.title))
        if lines:
            QToolTip.showText(ev.globalPosition().toPoint(), "<br>".join(lines), self)
        else:
            QToolTip.hideText()


class SpeedChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.points: list[tuple[datetime, int]] = []
        self.tz = timezone.utc
        self.setMinimumHeight(260)

    def set_points(self, points, tz):
        self.points = points
        self.tz = tz
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), self.palette().base())
        fg = self.palette().text().color()
        L, R, T, B = 44, 12, 12, 28
        w, h = self.width() - L - R, self.height() - T - B
        vmax = 120
        p.setPen(QPen(QColor(128, 128, 128, 80)))
        for v in range(0, vmax + 1, 20):
            y = T + h - h * v / vmax
            p.drawLine(QPointF(L, y), QPointF(L + w, y))
            p.setPen(fg)
            p.drawText(QRectF(0, y - 8, L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, str(v))
            p.setPen(QPen(QColor(128, 128, 128, 80)))
        if not self.points:
            p.setPen(fg)
            p.drawText(self.rect(), Qt.AlignCenter, _("Keine Geschwindigkeitsdaten für diesen Tag"))
            return
        t0 = self.points[0][0]
        t1 = self.points[-1][0]
        span = max(60.0, (t1 - t0).total_seconds())
        p.setPen(fg)
        for k in range(7):
            t = t0 + timedelta(seconds=span * k / 6)
            x = L + w * k / 6
            p.drawText(QRectF(x - 30, T + h + 4, 60, 18), Qt.AlignCenter, t.astimezone(self.tz).strftime("%H:%M"))
        y90 = T + h - h * 90 / vmax
        p.setPen(QPen(QColor("#c0392b"), 1, Qt.DashLine))
        p.drawLine(QPointF(L, y90), QPointF(L + w, y90))
        pen = QPen(QColor("#0b7a75"), 1.2)
        p.setPen(pen)
        prev = None
        for t, v in self.points:
            x = L + w * (t - t0).total_seconds() / span
            y = T + h - h * min(v, vmax) / vmax
            pt = QPointF(x, y)
            if prev is not None and (t - prev[0]).total_seconds() <= 2:
                p.drawLine(prev[1], pt)
            prev = (t, pt)


class OverviewStrip(QWidget):
    """Compact activity graph over several weeks (like a tachograph disc unrolled). Click selects a day."""

    LEVEL = {0: 0.08, 1: 0.35, 2: 0.65, 3: 1.0, 4: None}

    def __init__(self, on_day=None, parent=None):
        super().__init__(parent)
        self.segments = []
        self.tz = timezone.utc
        self.on_day = on_day
        self.weeks = 8
        self.end = None
        self.selected = None
        self.setMinimumHeight(70)
        self.setMaximumHeight(90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def set_data(self, segments, tz, end=None):
        self.segments = segments
        self.tz = tz
        self.end = end or (segments[-1].end if segments else None)
        self.update()

    def range(self):
        end = self.end.astimezone(self.tz).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return end - timedelta(weeks=self.weeks), end

    def show_until(self, day):
        """Move the visible window so that the given local date is inside."""
        a, b = self.range()
        d = datetime(day.year, day.month, day.day, tzinfo=self.tz)
        if not (a <= d < b):
            self.end = d + timedelta(days=self.weeks * 7 // 2)
        self.selected = day
        self.update()

    def _x(self, t, a, b):
        return 4 + (self.width() - 8) * (t - a).total_seconds() / (b - a).total_seconds()

    def paintEvent(self, ev):
        if not self.segments or self.end is None:
            return
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), pal.base())
        a, b = self.range()
        top, bottom = 16, self.height() - 4
        fg = pal.text().color()
        small = QFont(self.font())
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        p.setFont(small)
        d = a
        while d < b:
            x = self._x(d, a, b)
            if d.weekday() == 0:
                p.setPen(QPen(QColor(128, 128, 128, 140), 1))
                p.drawLine(QPointF(x, top - 2), QPointF(x, bottom))
                p.setPen(fg)
                p.drawText(QRectF(x + 2, 0, 60, 14), Qt.AlignLeft, d.strftime("%d.%m."))
            else:
                p.setPen(QPen(QColor(128, 128, 128, 40), 1))
                p.drawLine(QPointF(x, top), QPointF(x, bottom))
            if self.selected is not None and d.date() == self.selected:
                p.fillRect(QRectF(x, top, self._x(d + timedelta(days=1), a, b) - x, bottom - top),
                           QColor(11, 122, 117, 50))
            d = (d + timedelta(days=1, hours=3)).replace(hour=0)
        h = bottom - top
        for s in self.segments:
            if s.end <= a or s.start >= b:
                continue
            lvl = self.LEVEL.get(s.activity)
            x1, x2 = self._x(max(s.start, a), a, b), self._x(min(s.end, b), a, b)
            if lvl is None:
                p.fillRect(QRectF(x1, top, max(1.0, x2 - x1), h), QColor(128, 128, 128, 50))
                continue
            y = bottom - 2 - lvl * (h - 4)
            p.fillRect(QRectF(x1, y, max(1.0, x2 - x1), bottom - y), QColor(COLORS[s.activity]))

    def mousePressEvent(self, ev):
        if not self.segments or self.end is None:
            return
        a, b = self.range()
        frac = (ev.position().x() - 4) / max(1, self.width() - 8)
        t = a + (b - a) * min(max(frac, 0), 0.9999)
        day = t.astimezone(self.tz).date()
        self.selected = day
        self.update()
        if self.on_day:
            self.on_day(day)

    def wheelEvent(self, ev):
        if self.end is None:
            return
        self.end += timedelta(days=-7 if ev.angleDelta().y() > 0 else 7)
        self.update()


class SpanChart(QWidget):
    """Activities of exactly one period (e.g. the span of a violation) as a bar with time axis."""

    def __init__(self, segments, start, end, tz, parent=None):
        super().__init__(parent)
        self.tz = tz
        pad = max(timedelta(minutes=15), (end - start) * 0.03)
        self.a, self.b = start - pad, end + pad
        self.start, self.end = start, end
        self.segments = [s for s in segments if s.end > self.a and s.start < self.b]
        self.setMinimumHeight(86)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def _x(self, t):
        return 8 + (self.width() - 16) * (t - self.a).total_seconds() / (self.b - self.a).total_seconds()

    def paintEvent(self, ev):
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), pal.base())
        fg = pal.text().color()
        small = QFont(self.font())
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        p.setFont(small)
        top, bottom = 18, self.height() - 22
        # violation span
        p.fillRect(QRectF(self._x(self.start), top - 4, self._x(self.end) - self._x(self.start), bottom - top + 8),
                   QColor(192, 57, 43, 45))
        h = bottom - top
        for s in self.segments:
            x1, x2 = self._x(max(s.start, self.a)), self._x(min(s.end, self.b))
            hh = HEIGHTS.get(s.activity, 0.12) * h
            p.fillRect(QRectF(x1, bottom - hh, max(1.0, x2 - x1), hh), QColor(COLORS[s.activity]))
        # time axis: choose a step that gives ~8 labels
        span_h = (self.b - self.a).total_seconds() / 3600
        step = next((x for x in (0.25, 0.5, 1, 2, 3, 6, 12, 24, 48, 72, 168, 336, 720) if span_h / x <= 10),
                    24 * max(1, math.ceil(span_h / 240)))
        t = self.a.astimezone(self.tz).replace(minute=0, second=0, microsecond=0)
        if step >= 24:
            t = t.replace(hour=0)
        while t < self.b:
            if t >= self.a:
                x = self._x(t)
                p.setPen(QPen(QColor(128, 128, 128, 70), 1))
                p.drawLine(QPointF(x, top - 4), QPointF(x, bottom))
                p.setPen(fg)
                fmt = "%H:%M" if step < 24 else "%d.%m."
                if step < 24 and t.hour == 0 and t.minute == 0:
                    fmt = "%d.%m."
                p.drawText(QRectF(x - 30, bottom + 3, 60, 16), Qt.AlignCenter, t.strftime(fmt))
            t += timedelta(hours=step)
        p.setPen(QColor("#c0392b"))
        p.drawText(QRectF(self._x(self.start), 0, 300, 14), Qt.AlignLeft,
                   _("▼ beanstandeter Zeitraum"))
