"""Zoom et cadrage numériques lissés."""
from __future__ import annotations

import math

import cv2
import numpy as np


class Viewport:
    def __init__(self) -> None:
        self.max_zoom = 4.0
        self.smoothing = 0.25
        self.target_zoom = 1.0
        self.target_cx = 0.5
        self.target_cy = 0.5
        self.zoom = 1.0
        self.cx = 0.5
        self.cy = 0.5

    # ---------------------------------------------------------------- commandes
    def zoom_by(self, factor: float) -> None:
        self.target_zoom = float(np.clip(self.target_zoom * factor, 1.0, self.max_zoom))
        self._clamp()

    def set_zoom(self, z: float) -> None:
        self.target_zoom = float(np.clip(z, 1.0, self.max_zoom))
        self._clamp()

    def pan_by(self, dx: float, dy: float) -> None:
        """Déplace le centre du cadrage (en fraction de l'image source)."""
        self.target_cx += dx
        self.target_cy += dy
        self._clamp()

    def reset(self) -> None:
        self.target_zoom, self.target_cx, self.target_cy = 1.0, 0.5, 0.5

    def _clamp(self) -> None:
        half = 0.5 / self.target_zoom
        self.target_cx = float(np.clip(self.target_cx, half, 1 - half))
        self.target_cy = float(np.clip(self.target_cy, half, 1 - half))

    # ------------------------------------------------------------------ rendu
    def update(self, dt: float) -> None:
        # lissage exponentiel indépendant de la fréquence d'images
        k = 1.0 - math.exp(-dt / max(0.01, self.smoothing * 0.25))
        self.zoom += (self.target_zoom - self.zoom) * k
        self.cx += (self.target_cx - self.cx) * k
        self.cy += (self.target_cy - self.cy) * k
        half = 0.5 / self.zoom
        self.cx = float(np.clip(self.cx, half, 1 - half))
        self.cy = float(np.clip(self.cy, half, 1 - half))

    def crop_rect(self, w: int, h: int, out_w: int, out_h: int) -> tuple[float, float, float, float]:
        """Rectangle source (x0, y0, cw, ch) en pixels, au rapport d'aspect de la sortie."""
        out_aspect = out_w / out_h
        src_aspect = w / h
        if src_aspect > out_aspect:
            base_h, base_w = h, h * out_aspect
        else:
            base_w, base_h = w, w / out_aspect
        cw, ch = base_w / self.zoom, base_h / self.zoom
        x0 = float(np.clip(self.cx * w - cw / 2, 0, w - cw))
        y0 = float(np.clip(self.cy * h - ch / 2, 0, h - ch))
        return x0, y0, cw, ch

    def render(self, frame: np.ndarray, out_w: int, out_h: int, mirror: bool = False) -> np.ndarray:
        """Recadre et redimensionne. mirror=True : le cadrage est exprimé dans l'image miroir, mais on
        découpe l'image d'origine puis on ne retourne que le petit morceau (évite de retourner une 4K entière)."""
        if mirror:
            h, w = frame.shape[:2]
            x0, y0, cw, ch = self.crop_rect(w, h, out_w, out_h)
            mx0 = w - x0 - cw
            out = self._render_rect(frame, mx0, y0, cw, ch, out_w, out_h)
            return cv2.flip(out, 1)
        h, w = frame.shape[:2]
        x0, y0, cw, ch = self.crop_rect(w, h, out_w, out_h)
        return self._render_rect(frame, x0, y0, cw, ch, out_w, out_h)

    def _render_rect(self, frame: np.ndarray, x0: float, y0: float, cw: float, ch: float,
                     out_w: int, out_h: int) -> np.ndarray:
        if abs(cw - out_w) < 1 and abs(ch - out_h) < 1 and x0 == int(x0) and y0 == int(y0):
            return frame[int(y0):int(y0) + out_h, int(x0):int(x0) + out_w].copy()
        sx, sy = out_w / cw, out_h / ch
        m = np.array([[sx, 0, -x0 * sx], [0, sy, -y0 * sy]], np.float32)
        interp = cv2.INTER_CUBIC if sx > 1.05 else (cv2.INTER_LINEAR if sx >= 1 else cv2.INTER_AREA)
        if interp == cv2.INTER_AREA:
            sub = frame[int(round(y0)):int(round(y0 + ch)), int(round(x0)):int(round(x0 + cw))]
            return cv2.resize(sub, (out_w, out_h), interpolation=cv2.INTER_AREA)
        return cv2.warpAffine(frame, m, (out_w, out_h), flags=interp, borderMode=cv2.BORDER_REPLICATE)

    def map_point(self, x: float, y: float, w: int, h: int, out_w: int, out_h: int) -> tuple[float, float]:
        """Coordonnées normalisées source -> coordonnées normalisées de la sortie."""
        x0, y0, cw, ch = self.crop_rect(w, h, out_w, out_h)
        return ((x * w - x0) / cw, (y * h - y0) / ch)
