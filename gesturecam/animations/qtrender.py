"""Rendu de textes et d'émojis en sprites (via Qt si une application Qt existe, sinon OpenCV).

QPainter sur QImage est utilisable hors du thread principal ; les sprites sont mis en cache.
"""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from .sprites import hex_to_bgr


def _qt_available() -> bool:
    try:
        from PySide6.QtGui import QGuiApplication

        return QGuiApplication.instance() is not None
    except Exception:
        return False


def _qimage_to_sprite(img) -> tuple[np.ndarray, np.ndarray]:
    from PySide6.QtGui import QImage

    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w].copy()
    alpha = arr[..., 3].astype(np.float32) / 255.0
    rgb = np.ascontiguousarray(arr[..., :3][..., ::-1])  # RGBA (non prémultiplié) -> BGR
    return rgb, alpha


@lru_cache(maxsize=32)
def text_sprite(text: str, height: int, colors: tuple[str, ...] = ("#ff5fa2", "#ffd36e")) -> tuple[np.ndarray, np.ndarray]:
    """Texte épais, dégradé, contour clair et ombre douce."""
    height = max(16, int(height))
    if _qt_available():
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen

        font = QFont()
        font.setFamilies(["Segoe UI Black", "Arial Black", "Montserrat", "Segoe UI", "Arial"])
        font.setPixelSize(height)
        font.setWeight(QFont.Black)
        font.setLetterSpacing(QFont.PercentageSpacing, 104)
        fm = QFontMetricsF(font)
        pad = height * 0.35
        w = int(fm.horizontalAdvance(text) + pad * 2)
        h = int(fm.height() + pad * 2)
        img = QImage(w, h, QImage.Format_RGBA8888_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addText(QPointF(pad, pad + fm.ascent()), font, text)
        # ombre portée
        p.save()
        p.translate(height * 0.04, height * 0.06)
        p.fillPath(path, QColor(40, 0, 30, 140))
        p.restore()
        g = QLinearGradient(0, pad, 0, h - pad)
        g.setColorAt(0.0, QColor(colors[0]))
        g.setColorAt(1.0, QColor(colors[-1]))
        p.setPen(QPen(QColor(255, 255, 255, 235), max(2.0, height * 0.045), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.fillPath(path, g)
        # reflet brillant sur le haut des lettres
        gl = QLinearGradient(0, pad, 0, pad + fm.ascent() * 0.55)
        gl.setColorAt(0, QColor(255, 255, 255, 150))
        gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, w, pad + fm.ascent() * 0.55), gl)
        p.end()
        return _qimage_to_sprite(img)
    # repli OpenCV
    font = cv2.FONT_HERSHEY_TRIPLEX
    scale = height / 30.0
    th = max(2, int(height / 10))
    (tw, tht), base = cv2.getTextSize(text, font, scale, th)
    pad = int(height * 0.3)
    w, h = tw + 2 * pad, tht + base + 2 * pad
    mask = np.zeros((h, w), np.uint8)
    cv2.putText(mask, text, (pad, pad + tht), font, scale, 255, th + 4, cv2.LINE_AA)
    inner = np.zeros((h, w), np.uint8)
    cv2.putText(inner, text, (pad, pad + tht), font, scale, 255, th, cv2.LINE_AA)
    c0, c1 = np.array(hex_to_bgr(colors[0]), np.float32), np.array(hex_to_bgr(colors[-1]), np.float32)
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    grad = c0 * (1 - t) + c1 * t
    rgb = np.where(inner[..., None] > 0, grad, 255.0).astype(np.uint8)
    rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
    return rgb, mask.astype(np.float32) / 255.0


@lru_cache(maxsize=16)
def bubble_sprite(emoji: str, size: int, color: str = "#2f8cff") -> tuple[np.ndarray, np.ndarray]:
    """Bulle ronde façon réaction de visio, avec un émoji au centre."""
    size = max(32, int(size))
    if _qt_available():
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QRadialGradient

        img = QImage(size, int(size * 1.12), QImage.Format_RGBA8888_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        r = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
        path = QPainterPath()
        path.addEllipse(r)
        tail = QPainterPath()
        tail.moveTo(size * 0.62, size * 0.86)
        tail.quadTo(size * 0.72, size * 1.06, size * 0.9, size * 1.08)
        tail.quadTo(size * 0.78, size * 0.98, size * 0.8, size * 0.78)
        path = path.united(tail)
        base = QColor(color)
        g = QRadialGradient(size * 0.35, size * 0.3, size * 0.8)
        g.setColorAt(0, base.lighter(135))
        g.setColorAt(1, base.darker(115))
        p.fillPath(path, g)
        font = QFont()
        font.setFamilies(["Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", "Segoe UI Symbol"])
        font.setPixelSize(int(size * 0.5))
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, emoji)
        p.end()
        return _qimage_to_sprite(img)
    # repli : bulle avec un pouce stylisé
    h = int(size * 1.12)
    rgb = np.zeros((h, size, 3), np.uint8)
    a = np.zeros((h, size), np.uint8)
    c = (size // 2, size // 2)
    cv2.circle(a, c, int(size * 0.46), 255, -1, cv2.LINE_AA)
    rgb[:] = hex_to_bgr(color)
    if emoji == "👌":  # repli : cercle + trois traits
        cv2.circle(rgb, (int(size * 0.42), int(size * 0.58)), int(size * 0.12), (90, 200, 255), max(2, size // 25), cv2.LINE_AA)
        for k in range(3):
            x = int(size * (0.52 + 0.08 * k))
            cv2.line(rgb, (x, int(size * 0.5)), (x + int(size * 0.04), int(size * 0.25)), (90, 200, 255), max(2, size // 25), cv2.LINE_AA)
        return rgb, a.astype(np.float32) / 255.0
    down = emoji == "👎"
    s = size / 100
    pts = np.array([[38, 48], [52, 22], [60, 24], [58, 44], [74, 44], [74, 74], [38, 74]], np.float32) * s
    if down:
        pts[:, 1] = size - pts[:, 1]
    cv2.fillPoly(rgb, [pts.astype(np.int32)], (90, 200, 255), cv2.LINE_AA)
    rect = np.array([[24, 46], [36, 46], [36, 76], [24, 76]], np.float32) * s
    if down:
        rect[:, 1] = size - rect[:, 1]
    cv2.fillPoly(rgb, [rect.astype(np.int32)], (90, 200, 255), cv2.LINE_AA)
    return rgb, a.astype(np.float32) / 255.0
