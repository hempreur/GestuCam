"""Sprites procéduraux (cœurs, ballons, étoiles…) générés en mémoire, avec cache par taille et couleur.

Aucune ressource externe : toutes les formes sont dessinées mathématiquement (originales).
"""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np

BASE = 160  # résolution de génération (sur-échantillonnée puis réduite)


def hex_to_bgr(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)


def _grid(n: int) -> tuple[np.ndarray, np.ndarray]:
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    return (xx + 0.5) / n * 2 - 1, (yy + 0.5) / n * 2 - 1


def _smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _heart_shape(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    x = x * 1.25
    y = -(y * 1.25) + 0.15
    f = (x * x + y * y - 1) ** 3 - x * x * y ** 3
    alpha = _smoothstep(0.02, -0.02, f)
    # éclairage : dégradé radial + reflet spéculaire
    shade = 0.75 + 0.35 * (1 - np.clip(np.sqrt((x + 0.35) ** 2 + (y - 0.45) ** 2), 0, 1.4) / 1.4)
    spec = np.exp(-(((x + 0.45) ** 2) / 0.02 + ((y - 0.55) ** 2) / 0.012)) * 0.9
    return alpha, np.clip(shade, 0, 1.2) + spec


def _balloon_shape(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    yy = y + 0.08
    rx = 0.74 - 0.12 * np.clip(yy, 0, 1)  # forme de goutte
    d = (x / rx) ** 2 + (yy / 0.86) ** 2
    body = _smoothstep(1.03, 0.97, d)
    knot = ((np.abs(x) < (y - 0.78) * 0.5 + 0.02) & (y > 0.78) & (y < 0.95)).astype(np.float32)
    alpha = np.clip(body + knot, 0, 1)
    shade = 0.62 + 0.5 * (1 - np.clip(np.sqrt((x + 0.3) ** 2 + (yy + 0.35) ** 2), 0, 1.3) / 1.3)
    spec = np.exp(-(((x + 0.32) ** 2) / 0.012 + ((yy + 0.42) ** 2) / 0.03)) * 1.0
    rim = _smoothstep(0.75, 1.0, d) * 0.25
    return alpha, np.clip(shade + rim, 0, 1.2) + spec


def _star_shape(n: int, points: int = 5, inner: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    ang = np.arctan2(y, x) + np.pi / 2
    r = np.sqrt(x * x + y * y)
    k = np.pi / points
    a = np.mod(ang, 2 * k) - k
    # rayon de l'étoile en fonction de l'angle (interpolation entre pointe et creux)
    edge = inner + (0.95 - inner) * (1 - np.abs(a) / k) ** 1.6
    alpha = _smoothstep(edge + 0.02, edge - 0.02, r)
    glow = np.exp(-(r ** 2) / 0.5) * 0.35
    shade = 0.85 + 0.4 * (1 - r)
    return np.clip(alpha + glow * (1 - alpha), 0, 1), shade


def _sparkle_shape(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    cross = np.exp(-(x * x) / 0.002 - (y * y) / 0.35) + np.exp(-(y * y) / 0.002 - (x * x) / 0.35)
    core = np.exp(-(x * x + y * y) / 0.02)
    halo = np.exp(-(x * x + y * y) / 0.15) * 0.4
    a = np.clip(cross + core + halo, 0, 1)
    return a, np.ones_like(a) * 1.15


def _bubble_shape(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    r = np.sqrt(x * x + y * y)
    ring = _smoothstep(0.80, 0.95, r) * _smoothstep(1.0, 0.95, r)
    fill = _smoothstep(1.0, 0.95, r) * 0.12
    spec = np.exp(-(((x + 0.38) ** 2) / 0.01 + ((y + 0.4) ** 2) / 0.02))
    a = np.clip(ring * 0.85 + fill + spec, 0, 1)
    shade = 1.0 + spec * 0.5
    return a, shade


def _glow_shape(n: int) -> tuple[np.ndarray, np.ndarray]:
    x, y = _grid(n)
    r2 = x * x + y * y
    a = np.exp(-r2 / 0.12)
    return a, 1.0 + np.exp(-r2 / 0.02) * 0.6


SHAPES = {
    "heart": _heart_shape,
    "balloon": _balloon_shape,
    "star": _star_shape,
    "sparkle": _sparkle_shape,
    "bubble": _bubble_shape,
    "glow": _glow_shape,
}


class SpriteCache:
    """Fournit (rgb uint8, alpha float32) pour (forme, couleur, taille)."""

    def __init__(self, capacity: int = 600):
        self._base: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self._cache: "OrderedDict[tuple, tuple[np.ndarray, np.ndarray]]" = OrderedDict()
        self._images: dict[str, np.ndarray] = {}
        self.capacity = capacity

    def _get_base(self, shape: str) -> tuple[np.ndarray, np.ndarray]:
        if shape not in self._base:
            if shape.startswith("img:"):
                self._base[shape] = self._load_image(shape[4:])
            else:
                self._base[shape] = SHAPES[shape](BASE)
        return self._base[shape]

    def _load_image(self, path: str) -> tuple[np.ndarray, np.ndarray]:
        data = np.fromfile(path, dtype=np.uint8)  # compatible chemins Unicode sous Windows
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError(f"Image illisible : {path}")
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
        if img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
        h, w = img.shape[:2]
        s = BASE * 2 / max(h, w)
        img = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((BASE * 2, BASE * 2, 4), np.uint8)
        y0, x0 = (BASE * 2 - img.shape[0]) // 2, (BASE * 2 - img.shape[1]) // 2
        canvas[y0:y0 + img.shape[0], x0:x0 + img.shape[1]] = img
        self._images[path] = canvas
        return canvas[:, :, 3].astype(np.float32) / 255.0, canvas[:, :, :3].astype(np.float32)

    def get(self, shape: str, color: tuple[int, int, int], size: int) -> tuple[np.ndarray, np.ndarray]:
        size = int(max(4, min(512, round(size / 3) * 3)))
        key = (shape, color, size)
        hit = self._cache.get(key)
        if hit is not None:
            self._cache.move_to_end(key)
            return hit
        alpha, shade = self._get_base(shape)
        if shape.startswith("img:"):
            rgb = shade  # image utilisateur : couleurs d'origine
        else:
            col = np.array(color, np.float32)
            rgb = shade[..., None] * col[None, None, :]
            # les zones très lumineuses tirent vers le blanc (reflets)
            over = np.clip(shade - 1.0, 0, 1)[..., None]
            rgb = rgb * (1 - over) + 255.0 * over
        a = cv2.resize(alpha, (size, size), interpolation=cv2.INTER_AREA)
        c = cv2.resize(np.clip(rgb, 0, 255), (size, size), interpolation=cv2.INTER_AREA)
        out = (np.clip(c, 0, 255).astype(np.uint8), a.astype(np.float32))
        self._cache[key] = out
        if len(self._cache) > self.capacity:
            self._cache.popitem(last=False)
        return out

    @staticmethod
    def valid_image(path: str | Path) -> bool:
        try:
            data = np.fromfile(str(path), dtype=np.uint8)
            return cv2.imdecode(data, cv2.IMREAD_UNCHANGED) is not None
        except Exception:
            return False


def blit(dst: np.ndarray, rgb: np.ndarray, alpha: np.ndarray, cx: float, cy: float, opacity: float = 1.0,
         angle: float = 0.0, sx: float = 1.0) -> None:
    """Colle un sprite centré en (cx, cy) avec transparence. angle en degrés, sx = écrasement horizontal."""
    if opacity <= 0.01:
        return
    if angle or sx != 1.0:
        h, w = alpha.shape
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        m[:, 0] *= sx
        m[0, 2] = w / 2 - (m[0, 0] * w / 2 + m[0, 1] * h / 2)
        m[1, 2] = h / 2 - (m[1, 0] * w / 2 + m[1, 1] * h / 2)
        rgb = cv2.warpAffine(rgb, m, (w, h), flags=cv2.INTER_LINEAR)
        alpha = cv2.warpAffine(alpha, m, (w, h), flags=cv2.INTER_LINEAR)
    h, w = alpha.shape
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    H, W = dst.shape[:2]
    ax0, ay0 = max(0, -x0), max(0, -y0)
    ax1, ay1 = min(w, W - x0), min(h, H - y0)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    roi = dst[y0 + ay0:y0 + ay1, x0 + ax0:x0 + ax1]
    a = alpha[ay0:ay1, ax0:ax1, None] * opacity
    src = rgb[ay0:ay1, ax0:ax1]
    roi[:] = (roi * (1 - a) + src * a).astype(np.uint8)
