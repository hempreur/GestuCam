"""Composants d'interface réutilisables."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QColorDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from . import theme


def bgr_to_qimage(img: np.ndarray) -> QImage:
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class VideoView(QWidget):
    """Affiche le flux vidéo en conservant le rapport d'aspect, coins arrondis et halo."""

    def __init__(self, parent=None, radius: int = 18, placeholder: str = "Démarrage de la caméra…"):
        super().__init__(parent)
        self._img: QImage | None = None
        self.radius = radius
        self.placeholder = placeholder
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(220, 124)
        # opaque : chaque nouvelle image ne redessine que ce widget, pas les panneaux néon derrière
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.bg = QColor(10, 18, 44)

    def set_image(self, img: QImage) -> None:
        img.setDevicePixelRatio(self.devicePixelRatioF())  # pixels réels de l'écran (affichage 125 %, 150 %…)
        self._img = img
        self.update()

    def set_placeholder(self, text: str) -> None:
        self.placeholder = text
        if self._img is None:
            self.update()

    def clear(self) -> None:
        self._img = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), self.bg)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._img is not None and not self._img.isNull():
            dpr = self._img.devicePixelRatio()
            iw, ih = self._img.width() / dpr, self._img.height() / dpr
            s = min(r.width() / iw, r.height() / ih)
            w, h = iw * s, ih * s
            target = QRectF(r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h)
        else:
            w, h = r.width(), r.width() * 9 / 16
            if h > r.height():
                h, w = r.height(), r.height() * 16 / 9
            target = QRectF(r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(target, self.radius, self.radius)
        p.setClipPath(path)
        if self._img is not None:
            dpr = self._img.devicePixelRatio()
            if abs(self._img.width() / dpr - target.width()) < 2 and abs(self._img.height() / dpr - target.height()) < 2:
                p.drawImage(target.topLeft(), self._img)  # déjà à la bonne taille : copie directe
            else:
                p.drawImage(target, self._img)
        else:
            g = QLinearGradient(target.topLeft(), target.bottomRight())
            g.setColorAt(0, QColor("#141026"))
            g.setColorAt(1, QColor("#0b1a24"))
            p.fillRect(target, g)
            p.setPen(QColor(theme.MUTED))
            p.drawText(target, Qt.AlignCenter, self.placeholder)
        p.setClipping(False)
        pen = QPen(QColor(124, 92, 255, 110), 1.5)
        p.setPen(pen)
        p.drawPath(path)


def card(hi: bool = False) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("CardHi" if hi else "Card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(16, 14, 16, 16)
    lay.setSpacing(10)
    return f, lay


def label(text: str, obj: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


class LabeledSlider(QWidget):
    """Curseur avec libellé et valeur ; valeurs flottantes via un facteur d'échelle."""

    valueChanged = Signal(float)

    def __init__(self, text: str, lo: float, hi: float, value: float, step: float = 1.0,
                 fmt: str = "{:.0f}", parent=None):
        super().__init__(parent)
        self.step, self.fmt = step, fmt
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        top = QHBoxLayout()
        self.name = QLabel(text)
        self.val = QLabel()
        self.val.setObjectName("Muted")
        top.addWidget(self.name)
        top.addStretch()
        top.addWidget(self.val)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(round(lo / step)), int(round(hi / step)))
        self.slider.valueChanged.connect(self._changed)
        lay.addWidget(self.slider)
        self.set_value(value)

    def _changed(self, v: int) -> None:
        f = v * self.step
        self.val.setText(self.fmt.format(f))
        self.valueChanged.emit(f)

    def set_value(self, v: float, silent: bool = True) -> None:
        self.slider.blockSignals(silent)
        self.slider.setValue(int(round(float(v) / self.step)))
        self.slider.blockSignals(False)
        self.val.setText(self.fmt.format(self.slider.value() * self.step))

    def value(self) -> float:
        return self.slider.value() * self.step


class ColorRow(QWidget):
    """Palette éditable : clic = modifier, clic droit = retirer, + = ajouter."""

    changed = Signal(list)

    def __init__(self, colors: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.colors: list[str] = []
        self.set_colors(colors or [])

    def set_colors(self, colors: list[str]) -> None:
        self.colors = list(colors)
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, c in enumerate(self.colors):
            b = QPushButton()
            b.setFixedSize(26, 26)
            b.setToolTip("Clic : modifier — clic droit : retirer")
            b.setStyleSheet(f"background:{c}; border-radius:13px; border:2px solid #2a3146; padding:0;")
            b.clicked.connect(lambda _=False, i=i: self._edit(i))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _p, i=i: self._remove(i))
            self.lay.addWidget(b)
        add = QPushButton("+")
        add.setFixedSize(26, 26)
        add.setStyleSheet("border-radius:13px; padding:0; font-weight:800;")
        add.clicked.connect(self._add)
        self.lay.addWidget(add)
        self.lay.addStretch()

    def _edit(self, i: int) -> None:
        c = QColorDialog.getColor(QColor(self.colors[i]), self, "Couleur")
        if c.isValid():
            self.colors[i] = c.name()
            self.set_colors(self.colors)
            self.changed.emit(self.colors)

    def _remove(self, i: int) -> None:
        if len(self.colors) > 1:
            self.colors.pop(i)
            self.set_colors(self.colors)
            self.changed.emit(self.colors)

    def _add(self) -> None:
        c = QColorDialog.getColor(QColor(theme.ACCENT), self, "Nouvelle couleur")
        if c.isValid():
            self.colors.append(c.name())
            self.set_colors(self.colors)
            self.changed.emit(self.colors)


class ProgressRing(QWidget):
    def __init__(self, size: int = 46, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.value = 0.0
        self.done = False

    def set_value(self, v: float, done: bool = False) -> None:
        self.value, self.done = v, done
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(4, 4, self.width() - 8, self.height() - 8)
        p.setPen(QPen(QColor("#262d40"), 4))
        p.drawEllipse(r)
        if self.value > 0:
            g = QLinearGradient(QPointF(0, 0), QPointF(self.width(), self.height()))
            g.setColorAt(0, QColor(theme.GREEN if self.done else theme.ACCENT))
            g.setColorAt(1, QColor(theme.GREEN if self.done else theme.ACCENT2))
            pen = QPen(g, 4)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(r, 90 * 16, int(-360 * 16 * min(1.0, self.value)))
