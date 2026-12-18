# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Simple OpenStreetMap map widget (no WebEngine needed) for GNSS positions."""
from __future__ import annotations

from ..i18n import _

import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QPointF, QRectF, QUrl, QByteArray, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QFont, QBrush, QPainterPath, QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QPushButton, QToolTip,
                               QCheckBox)

from .. import __version__

TILE = 256
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

KINDS = {
    "gnss": ("#0b7a75", _("GNSS-Position (alle 3 h Lenkzeit)")),
    "begin": ("#2e86ab", _("Beginn Arbeitstag")),
    "end": ("#8e44ad", _("Ende Arbeitstag")),
    "border": ("#e67e22", _("Grenzübertritt")),
    "load": ("#c0392b", "Be-/Entladen"),
}


@dataclass
class MapPoint:
    time: datetime
    lat: float
    lon: float
    kind: str
    text: str


def lonlat_to_px(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = TILE * (2 ** z)
    x = (lon + 180.0) / 360.0 * n
    lat = max(-85.0511, min(85.0511, lat))
    r = math.radians(lat)
    y = (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n
    return x, y


def valid(lat, lon) -> bool:
    return lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0)


def points_from_card(cf) -> list[MapPoint]:
    from .. import codes  # noqa
    pts: list[MapPoint] = []
    d2 = cf.data.get(2, {}) or {}
    for g in d2.get("GNSS_Places") or []:
        if valid(g.get("lat"), g.get("lon")):
            pts.append(MapPoint(g["time"], g["lat"], g["lon"], "gnss",
                                _('GNSS-Position · km {0}').format(g.get('odometer', ''))))
    for p in d2.get("Places") or []:
        gn = p.get("gnss") or {}
        if valid(gn.get("lat"), gn.get("lon")):
            kind = "begin" if p["entry_type"] in (0, 2, 4, 6) else "end"
            pts.append(MapPoint(p["time"], gn["lat"], gn["lon"], kind,
                                _('{0} · {1} · km {2}').format(p['entry'], p['country'], p['odometer'])))
    for b in d2.get("Border_Crossings") or []:
        if valid(b.get("lat"), b.get("lon")) and b.get("time"):
            pts.append(MapPoint(b["time"], b["lat"], b["lon"], "border",
                                _('Grenzübertritt {0} → {1} · km {2}').format(b['country_left'], b['country_entered'], b.get('odometer', ''))))
    for l in d2.get("Load_Unload_Operations") or []:
        pl = l.get("place") or {}
        if valid(pl.get("lat"), pl.get("lon")):
            pts.append(MapPoint(l["time"], pl["lat"], pl["lon"], "load", _('{0} · km {1}').format(l['operation'], l.get('odometer', ''))))
    pts.sort(key=lambda p: p.time)
    return pts


def points_from_vu(vu) -> list[MapPoint]:
    pts: list[MapPoint] = []
    for day in vu.activities:
        for g in day.get("gnss", []):
            if valid(g.get("lat"), g.get("lon")) and g.get("time"):
                pts.append(MapPoint(g["time"], g["lat"], g["lon"], "gnss", _('GNSS-Position · km {0}').format(g.get('odometer', ''))))
        for p in day.get("places", []):
            gn = p.get("gnss") or {}
            if valid(gn.get("lat"), gn.get("lon")) and p.get("time"):
                kind = "begin" if p["entry_type"] in (0, 2, 4, 6) else "end"
                pts.append(MapPoint(p["time"], gn["lat"], gn["lon"], kind, f"{p['entry']} · {p['country']}"))
        for b in day.get("border_crossings", []):
            if valid(b.get("lat"), b.get("lon")) and b.get("time"):
                pts.append(MapPoint(b["time"], b["lat"], b["lon"], "border",
                                    _('Grenzübertritt {0} → {1}').format(b['country_left'], b['country_entered'])))
        for l in day.get("load_unload", []):
            pl = l.get("place") or {}
            if valid(pl.get("lat"), pl.get("lon")):
                pts.append(MapPoint(l["time"], pl["lat"], pl["lon"], "load", l["operation"]))
    pts.sort(key=lambda p: p.time)
    return pts


def cache_dir() -> Path:
    p = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "tuxotacho" / "tiles"
    p.mkdir(parents=True, exist_ok=True)
    return p


class SlippyMap(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        self.z = 6
        self.cx, self.cy = lonlat_to_px(10.0, 51.0, self.z)   # Germany
        self.points: list[MapPoint] = []
        self.tz = None
        self.tiles: dict[tuple, QPixmap] = {}
        self.pending: set[tuple] = set()
        self.nam = QNetworkAccessManager(self)
        self.nam.finished.connect(self._tile_done)
        self._drag = None
        self.offline = False

    # data
    def set_points(self, pts: list[MapPoint], tz):
        self.points = pts
        self.tz = tz
        self.fit()

    def fit(self):
        if not self.points:
            self.update()
            return
        lats = [p.lat for p in self.points]
        lons = [p.lon for p in self.points]
        w, h = max(100, self.width() - 60), max(100, self.height() - 60)
        for z in range(16, 2, -1):
            x0, y0 = lonlat_to_px(min(lons), max(lats), z)
            x1, y1 = lonlat_to_px(max(lons), min(lats), z)
            if x1 - x0 <= w and y1 - y0 <= h:
                break
        self.z = min(z, 13)
        x0, y0 = lonlat_to_px(min(lons), max(lats), self.z)
        x1, y1 = lonlat_to_px(max(lons), min(lats), self.z)
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.update()

    # tiles
    def _tile(self, z, x, y):
        key = (z, x, y)
        if key in self.tiles:
            return self.tiles[key]
        f = cache_dir() / f"{z}_{x}_{y}.png"
        if f.exists():
            pm = QPixmap(str(f))
            if not pm.isNull():
                self.tiles[key] = pm
                return pm
        if key not in self.pending and not self.offline:
            self.pending.add(key)
            req = QNetworkRequest(QUrl(TILE_URL.format(z=z, x=x, y=y)))
            req.setRawHeader(b"User-Agent", f"TuxoTacho/{__version__} (desktop app)".encode())
            req.setAttribute(QNetworkRequest.User, key)
            self.nam.get(req)
        return None

    def _tile_done(self, reply: QNetworkReply):
        key = reply.request().attribute(QNetworkRequest.User)
        self.pending.discard(key)
        if reply.error() == QNetworkReply.NoError:
            data = reply.readAll()
            pm = QPixmap()
            if pm.loadFromData(data):
                self.tiles[key] = pm
                try:
                    (cache_dir() / f"{key[0]}_{key[1]}_{key[2]}.png").write_bytes(bytes(data))
                except OSError:
                    pass
                self.update()
        elif reply.error() in (QNetworkReply.HostNotFoundError, QNetworkReply.ConnectionRefusedError):
            self.offline = True
            self.update()
        reply.deleteLater()

    def _to_screen(self, lon, lat) -> QPointF:
        x, y = lonlat_to_px(lon, lat, self.z)
        return QPointF(x - self.cx + self.width() / 2, y - self.cy + self.height() / 2)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#dfe6e9"))
        left = self.cx - self.width() / 2
        top = self.cy - self.height() / 2
        n = 2 ** self.z
        tx0, ty0 = int(left // TILE), int(top // TILE)
        tx1, ty1 = int((left + self.width()) // TILE), int((top + self.height()) // TILE)
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                if not (0 <= ty < n):
                    continue
                pm = self._tile(self.z, tx % n, ty)
                if pm:
                    p.drawPixmap(QPointF(tx * TILE - left, ty * TILE - top), pm)
        # route line
        gn = [pt for pt in self.points]
        if len(gn) > 1:
            path = QPainterPath(self._to_screen(gn[0].lon, gn[0].lat))
            for pt in gn[1:]:
                path.lineTo(self._to_screen(pt.lon, pt.lat))
            p.setPen(QPen(QColor(11, 122, 117, 150), 2.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        f.setBold(True)
        p.setFont(f)
        for i, pt in enumerate(self.points):
            s = self._to_screen(pt.lon, pt.lat)
            col = QColor(KINDS[pt.kind][0])
            r = 7 if pt.kind == "gnss" else 6
            p.setPen(QPen(QColor("white"), 2))
            p.setBrush(col)
            if pt.kind == "border":
                p.drawRect(QRectF(s.x() - r, s.y() - r, 2 * r, 2 * r))
            else:
                p.drawEllipse(s, r, r)
        p.setPen(QColor("#333"))
        f.setBold(False)
        p.setFont(f)
        p.fillRect(QRectF(self.width() - 190, self.height() - 16, 190, 16), QColor(255, 255, 255, 200))
        p.drawText(QRectF(self.width() - 188, self.height() - 16, 186, 16), Qt.AlignRight | Qt.AlignVCenter,
                   _("© OpenStreetMap-Mitwirkende"))
        if self.offline:
            p.fillRect(QRectF(8, 8, 330, 22), QColor(255, 255, 255, 220))
            p.drawText(QRectF(12, 8, 320, 22), Qt.AlignVCenter, _("Keine Internetverbindung: Karte ohne Hintergrund"))
        if not self.points:
            p.fillRect(QRectF(0, self.height() / 2 - 20, self.width(), 40), QColor(255, 255, 255, 220))
            p.drawText(self.rect(), Qt.AlignCenter, _("Keine GNSS-Positionen in diesem Zeitraum "
                                                    "(erst ab Smart-Tacho / Karte der 2. Generation)"))
        p.end()

    # interaction
    def wheelEvent(self, ev):
        steps = 1 if ev.angleDelta().y() > 0 else -1
        nz = max(3, min(18, self.z + steps))
        if nz == self.z:
            return
        pos = ev.position()
        mx = self.cx + pos.x() - self.width() / 2
        my = self.cy + pos.y() - self.height() / 2
        f = 2 ** (nz - self.z)
        self.cx = mx * f - (pos.x() - self.width() / 2)
        self.cy = my * f - (pos.y() - self.height() / 2)
        self.z = nz
        self.update()

    def mousePressEvent(self, ev):
        self._drag = (ev.position(), self.cx, self.cy)

    def mouseReleaseEvent(self, ev):
        self._drag = None

    def mouseDoubleClickEvent(self, ev):
        pt = self._hit(ev.position())
        if pt:
            QDesktopServices.openUrl(QUrl(f"https://www.openstreetmap.org/?mlat={pt.lat}&mlon={pt.lon}#map=15/{pt.lat}/{pt.lon}"))

    def _hit(self, pos):
        best, bd = None, 12.0
        for pt in self.points:
            s = self._to_screen(pt.lon, pt.lat)
            d = math.hypot(s.x() - pos.x(), s.y() - pos.y())
            if d < bd:
                best, bd = pt, d
        return best

    def mouseMoveEvent(self, ev):
        if self._drag:
            start, cx, cy = self._drag
            self.cx = cx - (ev.position().x() - start.x())
            self.cy = cy - (ev.position().y() - start.y())
            self.update()
            return
        pt = self._hit(ev.position())
        if pt:
            t = pt.time.astimezone(self.tz) if self.tz else pt.time
            QToolTip.showText(ev.globalPosition().toPoint(),
                              _('<b>{0:%d.%m.%Y %H:%M}</b><br>{1}<br>{2:.5f}, {3:.5f}<br><i>Doppelklick: in OpenStreetMap öffnen</i>').format(t, pt.text, pt.lat, pt.lon), self)
        else:
            QToolTip.hideText()


class MapPanel(QWidget):
    """Day selector + map + legend."""

    def __init__(self, points: list[MapPoint], tz):
        super().__init__()
        self.all_points = points
        self.tz = tz
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel(_("Tag:")))
        self.day = QComboBox()
        self.day.addItem(_("Alle Tage"), None)
        days = sorted({p.time.astimezone(tz).date() for p in points}, reverse=True)
        wd = [_("Mo"), _("Di"), _("Mi"), _("Do"), _("Fr"), _("Sa"), _("So")]
        for d in days:
            n = sum(1 for p in points if p.time.astimezone(tz).date() == d)
            self.day.addItem(_('{0} {1:%d.%m.%Y}  ({2} Punkte)').format(wd[d.weekday()], d, n), d)
        top.addWidget(self.day)
        prev = QPushButton(_("◀ Vorheriger Tag"))
        nxt = QPushButton(_("Nächster Tag ▶"))
        prev.clicked.connect(lambda: self._step(1))
        nxt.clicked.connect(lambda: self._step(-1))
        top.addWidget(prev)
        top.addWidget(nxt)
        fit = QPushButton(_("Alles zeigen"))
        top.addWidget(fit)
        top.addStretch(1)
        self.count = QLabel()
        top.addWidget(self.count)
        v.addLayout(top)
        legend = QLabel("   ".join(f"<span style='color:{c}'>●</span> {t}" for c, t in KINDS.values()) +
                        _("   ·   Mausrad: zoomen, ziehen: verschieben"))
        v.addWidget(legend)
        self.map = SlippyMap()
        v.addWidget(self.map, 1)
        fit.clicked.connect(self.map.fit)
        self.day.currentIndexChanged.connect(self.apply)
        if days:
            self.day.setCurrentIndex(1)
        self.apply()

    def _step(self, delta):
        i = self.day.currentIndex() + delta
        if 1 <= i < self.day.count():
            self.day.setCurrentIndex(i)

    def apply(self):
        d = self.day.currentData()
        pts = [p for p in self.all_points if d is None or p.time.astimezone(self.tz).date() == d]
        self.count.setText(_('{0} Positionen').format(len(pts)))
        self.map.set_points(pts, self.tz)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.map.fit()
