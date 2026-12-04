"""Composants visuels néon de GCamtools (peints à la main : aucun effet graphique coûteux)."""
from __future__ import annotations

import math
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..tracking.hand_tracker import HAND_CONNECTIONS

CYAN = QColor(25, 200, 255)
VIOLET = QColor(150, 90, 255)
BLUE = QColor(47, 123, 255)


def _rounded(rect: QRectF, r: float) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(rect, r, r)
    return p


def paint_neon_frame(p: QPainter, rect: QRectF, radius: float = 18, glow: bool = True,
                     c1: QColor = CYAN, c2: QColor = VIOLET, fill: bool = True, strength: float = 1.0) -> None:
    """Panneau translucide, bordure dégradée cyan → violet et halo extérieur."""
    p.setRenderHint(QPainter.Antialiasing)
    if glow:
        for w, a in ((14, 10), (9, 18), (5, 34)):
            g = QLinearGradient(rect.topLeft(), rect.bottomRight())
            g.setColorAt(0, QColor(c1.red(), c1.green(), c1.blue(), int(a * strength)))
            g.setColorAt(1, QColor(c2.red(), c2.green(), c2.blue(), int(a * strength)))
            p.setPen(QPen(QBrush(g), w))
            p.setBrush(Qt.NoBrush)
            p.drawPath(_rounded(rect, radius))
    if fill:
        bg = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        bg.setColorAt(0, QColor(26, 27, 34, 238))
        bg.setColorAt(0.35, QColor(12, 12, 16, 242))
        bg.setColorAt(1, QColor(6, 6, 8, 246))
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawPath(_rounded(rect, radius))
        # reflet « verre » le long du bord haut
        hl = QLinearGradient(rect.left(), 0, rect.right(), 0)
        hl.setColorAt(0, QColor(255, 255, 255, 0))
        hl.setColorAt(0.5, QColor(255, 255, 255, 38))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(hl), 1))
        p.drawLine(QPointF(rect.left() + radius, rect.top() + 1.5), QPointF(rect.right() - radius, rect.top() + 1.5))
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, QColor(c1.red(), c1.green(), c1.blue(), int(230 * min(1.0, strength))))
    g.setColorAt(1, QColor(c2.red(), c2.green(), c2.blue(), int(230 * min(1.0, strength))))
    p.setPen(QPen(QBrush(g), 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPath(_rounded(rect, radius))


class NeonPanel(QFrame):
    """Conteneur avec cadre néon. Les enfants se placent dans layout()."""

    def __init__(self, parent=None, radius: int = 20, glow: bool = True, margins=(20, 16, 20, 18), strong: bool = False):
        super().__init__(parent)
        self.radius = radius
        self.glow = glow
        self.strong = strong
        self.setAttribute(Qt.WA_StyledBackground, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(*margins)
        lay.setSpacing(10)

    def paintEvent(self, _):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        paint_neon_frame(p, r, self.radius, self.glow, strength=1.3 if self.strong else 1.0)


WINDOW_RADIUS = 22
HEADER_LINE_Y = 143  # bas de l'en-tête (hauteur 142)


class Background(QWidget):
    """Fond de la fenêtre : noir, avec le contour néon arrondi."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache: QPixmap | None = None
        self.rounded = True

    def set_rounded(self, on: bool) -> None:
        if on != self.rounded:
            self.rounded = on
            self._cache = None
            self.update()

    def resizeEvent(self, e):
        self._cache = None
        super().resizeEvent(e)

    def _render(self) -> QPixmap:
        w, h = max(1, self.width()), max(1, self.height())
        pm = QPixmap(w, h)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(0, 0, w, h, QColor(0, 0, 0))  # base noire
        # halos néon très discrets : cyan derrière le logo, violet en bas à droite
        for cx, cy, rad_, col in ((135, 70, 340, QColor(25, 170, 255, 60)), (w * 0.62, -40, 420, QColor(90, 70, 255, 26)),
                                  (w + 40, h + 40, 620, QColor(150, 70, 255, 52)), (-60, h + 60, 420, QColor(25, 150, 255, 26))):
            rg = QRadialGradient(QPointF(cx, cy), rad_)
            rg.setColorAt(0, col)
            rg.setColorAt(1, QColor(col.red(), col.green(), col.blue(), 0))
            p.fillRect(0, 0, w, h, rg)
        # trame de points fine (texture « carbone »)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 13))
        step = 22
        for y in range(step // 2, h, step):
            for x in range(step // 2, w, step):
                p.drawEllipse(QPointF(x, y), 0.9, 0.9)
        # filet néon sous l'en-tête, qui s'estompe aux extrémités
        hy = HEADER_LINE_Y + 0.5
        for width, a in ((7, 22), (3, 60), (1.2, 210)):
            lg = QLinearGradient(0, 0, w, 0)
            lg.setColorAt(0.0, QColor(25, 200, 255, 0))
            lg.setColorAt(0.12, QColor(25, 200, 255, a))
            lg.setColorAt(0.55, QColor(80, 120, 255, a))
            lg.setColorAt(0.88, QColor(160, 90, 255, a))
            lg.setColorAt(1.0, QColor(160, 90, 255, 0))
            p.setPen(QPen(QBrush(lg), width))
            p.drawLine(QPointF(20, hy), QPointF(w - 20, hy))
        # contour néon de la fenêtre (coins arrondis ; droit quand la fenêtre est agrandie)
        r = QRectF(1.5, 1.5, w - 3, h - 3)
        rad = WINDOW_RADIUS if self.rounded else 0
        for width, a in ((10, 26), (5, 60)):
            g2 = QLinearGradient(0, 0, w, h)
            g2.setColorAt(0, QColor(25, 200, 255, a))
            g2.setColorAt(1, QColor(150, 90, 255, a))
            p.setPen(QPen(QBrush(g2), width))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(width / 2, width / 2, -width / 2, -width / 2), max(0, rad - width / 2), max(0, rad - width / 2))
        g3 = QLinearGradient(0, 0, w, h)
        g3.setColorAt(0, QColor(60, 210, 255))
        g3.setColorAt(0.5, QColor(70, 120, 255))
        g3.setColorAt(1, QColor(170, 100, 255))
        p.setPen(QPen(QBrush(g3), 2.2))
        p.drawRoundedRect(r, rad, rad)
        p.end()
        return pm

    def paintEvent(self, _):
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        QPainter(self).drawPixmap(0, 0, self._cache)


class ToggleSwitch(QAbstractButton):
    """Interrupteur arrondi animé (bleu néon quand activé)."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(54, 28)
        self._pos = 1.0 if checked else 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._step)
        self.toggled.connect(lambda _v: self._timer.start())

    def _step(self) -> None:
        target = 1.0 if self.isChecked() else 0.0
        self._pos += (target - self._pos) * 0.35
        if abs(self._pos - target) < 0.02:
            self._pos = target
            self._timer.stop()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(54, 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        on = self._pos
        if on > 0.01:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(37, 99, 255, int(255 * on)))
            g.setColorAt(1, QColor(26, 209, 255, int(255 * on)))
            p.setBrush(g)
        else:
            p.setBrush(QColor(36,36,36))
        p.setPen(QPen(QColor(120, 200, 255, 160) if on > 0.5 else QColor(50, 70, 120), 1))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.left() + 3 + on * (r.width() - d - 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255) if self.isEnabled() else QColor(120, 130, 150))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class RoundIcon(QWidget):
    """Pastille ronde lumineuse contenant une icône (liste des gestes)."""

    def __init__(self, pixmap: QPixmap, size: int = 50, parent=None):
        super().__init__(parent)
        self.pm = pixmap
        self.active = False
        self.setFixedSize(size, size)

    def set_active(self, on: bool) -> None:
        if on != self.active:
            self.active = on
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        rg = QRadialGradient(r.center(), r.width() / 2)
        rg.setColorAt(0, QColor(40, 90, 220, 230 if self.active else 150))
        rg.setColorAt(1, QColor(23,23,23, 230))
        p.setBrush(rg)
        p.setPen(QPen(QColor(120, 220, 255) if self.active else QColor(70, 140, 255, 200), 2 if self.active else 1.4))
        p.drawEllipse(r)
        if self.active:
            p.setPen(QPen(QColor(25, 200, 255, 70), 6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(-1, -1, 1, 1))
        s = self.pm.deviceIndependentSize()
        p.drawPixmap(QPointF(r.center().x() - s.width() / 2, r.center().y() - s.height() / 2), self.pm)


# Pose de référence (main ouverte) pour l'hologramme au repos, en coordonnées 0..1
_IDLE = np.array([
    [0.50, 0.92], [0.36, 0.84], [0.26, 0.72], [0.19, 0.61], [0.13, 0.52],
    [0.38, 0.55], [0.35, 0.38], [0.34, 0.27], [0.33, 0.17],
    [0.49, 0.53], [0.49, 0.34], [0.49, 0.22], [0.49, 0.11],
    [0.60, 0.55], [0.62, 0.38], [0.63, 0.27], [0.64, 0.18],
    [0.70, 0.60], [0.75, 0.48], [0.78, 0.40], [0.81, 0.32],
], np.float32)


class HandHologram(QWidget):
    """Main en fil de fer néon : la main réellement détectée, ou une main au repos qui « respire »."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(190, 210)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self._pts: np.ndarray | None = None
        self._t0 = time.perf_counter()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.setInterval(50)
        self.label = ""

    def showEvent(self, e):
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def set_hand(self, landmarks: np.ndarray | None) -> None:
        if landmarks is None:
            self._pts = None
            return
        pts = landmarks[:, :2].astype(np.float32).copy()
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        size = float(max(hi - lo)) + 1e-6
        pts = (pts - (lo + hi) / 2) / size * 0.85 + 0.5
        self._pts = pts

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        t = time.perf_counter() - self._t0
        # coins de visée
        c = QColor(60, 170, 255, 220)
        p.setPen(QPen(c, 3, Qt.SolidLine, Qt.RoundCap))
        L = 22
        for x, y, dx, dy in ((4, 4, 1, 1), (w - 4, 4, -1, 1), (4, h - 4, 1, -1), (w - 4, h - 4, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * L, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy * L))
        # sol lumineux
        rg = QRadialGradient(QPointF(w / 2, h * 0.5), w * 0.5)
        rg.setColorAt(0, QColor(30, 120, 255, 70))
        rg.setColorAt(1, QColor(30, 120, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(rg)
        p.drawEllipse(QPointF(w / 2, h * 0.5), w * 0.5, h * 0.45)
        live = self._pts is not None
        pts = self._pts if live else _IDLE + np.array([0, 0.01 * math.sin(t * 2)], np.float32)
        side = min(w, h) * 1.0
        ox, oy = (w - side) / 2, (h - side) / 2 - h * 0.02
        P = [QPointF(ox + x * side, oy + y * side) for x, y in pts]
        pulse = 0.75 + 0.25 * math.sin(t * 3)
        col = QColor(70, 220, 255) if live else QColor(60, 160, 255)
        for width, a in ((12, 35), (6, 90), (2.4, 255)):
            pen = QPen(QColor(col.red(), col.green(), col.blue(), int(a * (1 if live else pulse))), width)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            for i, j in HAND_CONNECTIONS:
                p.drawLine(P[i], P[j])
        p.setPen(Qt.NoPen)
        for i, q in enumerate(P):
            r = 4.2 if i in (4, 8, 12, 16, 20) else 3.0
            p.setBrush(QColor(200, 245, 255))
            p.drawEllipse(q, r, r)
        # balayage de scan
        y = oy + side * ((t * 0.35) % 1.0)
        g = QLinearGradient(0, y - 18, 0, y + 2)
        g.setColorAt(0, QColor(25, 200, 255, 0))
        g.setColorAt(1, QColor(25, 200, 255, 70))
        p.fillRect(QRectF(8, y - 18, w - 16, 20), g)
        if self.label:
            f = QFont(self.font())
            f.setPointSizeF(f.pointSizeF() * 0.95)
            p.setFont(f)
            p.setPen(QColor(190, 230, 255))
            p.drawText(QRectF(0, h - 26, w, 22), Qt.AlignCenter, self.label)


class Badge(QLabel):
    """Pastille d'information posée sur l'aperçu (REC, résolution…)."""

    def __init__(self, text: str = "", kind: str = "dark", parent=None):
        super().__init__(text, parent)
        self.kind = kind
        self.dot = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(40)
        self.setContentsMargins(14, 0, 14, 0)

    def set_dot(self, color: QColor | None) -> None:
        self.dot = color
        self.setContentsMargins(34 if color else 14, 0, 14, 0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(10,10,10, 200))
        p.setPen(QPen(QColor(90, 150, 255, 150), 1))
        p.drawRoundedRect(r, 10, 10)
        if self.dot is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.dot.red(), self.dot.green(), self.dot.blue(), 60))
            p.drawEllipse(QPointF(19, r.center().y()), 10, 10)
            p.setBrush(self.dot)
            p.drawEllipse(QPointF(19, r.center().y()), 6.5, 6.5)
        p.end()
        super().paintEvent(e)


class FilterCard(QWidget):
    """Vignette de filtre (aperçu réel de la caméra avec ce filtre)."""

    clicked = Signal(str)
    favorite_toggled = Signal(str)

    def __init__(self, fid: str, name: str, parent=None):
        super().__init__(parent)
        self.fid, self.name = fid, name
        self.pm: QPixmap | None = None
        self.selected = False
        self.favorite = False
        self.setFixedSize(124, 128)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"{name} — clic droit : favori")

    def set_pixmap(self, pm: QPixmap) -> None:
        self.pm = pm
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.favorite_toggled.emit(self.fid)
        else:
            self.clicked.emit(self.fid)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(4, 4, self.width() - 8, self.height() - 8)
        paint_neon_frame(p, r, 14, glow=self.selected, c1=QColor(90, 200, 255) if self.selected else QColor(50, 90, 180),
                         c2=QColor(150, 110, 255) if self.selected else QColor(60, 80, 170), fill=True,
                         strength=1.4 if self.selected else 0.7)
        img = QRectF(r.left() + 6, r.top() + 6, r.width() - 12, r.height() - 38)
        path = _rounded(img, 9)
        p.setClipPath(path)
        if self.fid == "none" or self.pm is None:
            p.fillRect(img, QColor(35,35,35))
        if self.pm is not None and self.fid != "none":
            p.drawPixmap(img.toRect(), self.pm)
        p.setClipping(False)
        if self.fid == "none":
            c = img.center()
            p.setPen(QPen(QColor(200, 230, 255), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 17, 17)
            p.drawLine(QPointF(c.x() - 12, c.y() + 12), QPointF(c.x() + 12, c.y() - 12))
        if self.favorite:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 200, 40))
            cx, cy, R = img.right() - 12, img.top() + 12, 7
            pts = [QPointF(cx + (R if k % 2 == 0 else R * 0.45) * math.sin(k * math.pi / 5),
                           cy - (R if k % 2 == 0 else R * 0.45) * math.cos(k * math.pi / 5)) for k in range(10)]
            p.drawPolygon(pts)
        p.setPen(QColor(255, 255, 255) if self.selected else QColor(205, 218, 245))
        p.drawText(QRectF(r.left(), r.bottom() - 30, r.width(), 26), Qt.AlignCenter, self.name)
