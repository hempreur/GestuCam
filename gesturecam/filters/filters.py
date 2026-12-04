"""Moteur de filtres : réglages d'image (LUT), filtres créatifs et effets de post-traitement."""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

FILTERS: list[tuple[str, str]] = [
    ("none", "Aucun"),
    ("cinema", "Cinéma"),
    ("bw", "Noir & blanc"),
    ("noir", "Film noir"),
    ("sepia", "Sépia"),
    ("vintage", "Vintage"),
    ("warm", "Chaud"),
    ("cold", "Froid"),
    ("cyber", "Cyberpunk"),
    ("dream", "Rêve"),
    ("neon", "Néon"),
    ("popart", "Pop art"),
    ("cartoon", "BD"),
    ("sketch", "Crayon"),
    ("thermal", "Thermique"),
    ("pixel", "Pixel"),
    ("invert", "Négatif"),
]
FILTER_IDS = [f for f, _ in FILTERS]
FILTER_NAMES = dict(FILTERS)


def _curve(points: list[tuple[float, float]]) -> np.ndarray:
    xs, ys = zip(*points)
    return np.clip(np.interp(np.arange(256), xs, ys), 0, 255).astype(np.uint8)


@lru_cache(maxsize=32)
def _grade_lut(name: str) -> np.ndarray | None:
    """LUT 3 canaux (B, G, R) pour les étalonnages couleur."""
    if name == "cinema":  # ombres sarcelle, hautes lumières orangées
        b = _curve([(0, 20), (64, 78), (128, 125), (192, 170), (255, 225)])
        g = _curve([(0, 8), (64, 60), (128, 125), (192, 190), (255, 245)])
        r = _curve([(0, 0), (64, 52), (128, 132), (192, 205), (255, 255)])
    elif name == "warm":
        b, g, r = _curve([(0, 0), (255, 225)]), _curve([(0, 0), (128, 132), (255, 250)]), _curve([(0, 10), (128, 145), (255, 255)])
    elif name == "cold":
        b, g, r = _curve([(0, 15), (128, 148), (255, 255)]), _curve([(0, 0), (128, 130), (255, 250)]), _curve([(0, 0), (255, 220)])
    elif name == "vintage":
        b = _curve([(0, 40), (128, 115), (255, 200)])
        g = _curve([(0, 25), (128, 128), (255, 230)])
        r = _curve([(0, 35), (128, 140), (255, 240)])
    elif name == "cyber":
        b = _curve([(0, 40), (128, 165), (255, 255)])
        g = _curve([(0, 0), (128, 95), (255, 220)])
        r = _curve([(0, 25), (128, 150), (255, 255)])
    elif name == "dream":
        b = _curve([(0, 40), (128, 150), (255, 255)])
        g = _curve([(0, 30), (128, 140), (255, 250)])
        r = _curve([(0, 45), (128, 155), (255, 255)])
    else:
        return None
    return np.dstack([b, g, r]).reshape(256, 1, 3)


@lru_cache(maxsize=64)
def _tone_lut(brightness: int, contrast: int, gamma100: int, exposure: int) -> np.ndarray:
    x = np.arange(256, dtype=np.float32) / 255.0
    x = x * (2.0 ** (exposure / 100.0 * 1.5))
    g = max(0.1, gamma100 / 100.0)
    x = np.power(np.clip(x, 0, 1), 1.0 / g)
    c = 1.0 + contrast / 100.0 * (0.9 if contrast > 0 else 0.8)
    x = (x - 0.5) * c + 0.5 + brightness / 100.0 * 0.4
    return np.clip(x * 255, 0, 255).astype(np.uint8)


class ImageProcessor:
    def __init__(self) -> None:
        self._vignette: tuple[tuple[int, int], np.ndarray] | None = None
        self._rng = np.random.default_rng()

    # ------------------------------------------------------------ réglages
    def adjust(self, img: np.ndarray, cfg: dict, software_exposure: bool = True) -> np.ndarray:
        b = int(round(cfg.get("brightness", 0)))
        c = int(round(cfg.get("contrast", 0)))
        gm = int(round(float(cfg.get("gamma", 1.0)) * 100))
        ex = int(round(cfg.get("exposure", 0))) if software_exposure else 0
        if b or c or gm != 100 or ex:
            img = cv2.LUT(img, _tone_lut(b, c, gm, ex))
        s = float(cfg.get("saturation", 0))
        if abs(s) > 0.5:
            gray = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            k = 1.0 + s / 100.0
            img = cv2.addWeighted(img, k, gray, 1.0 - k, 0)
        sh = float(cfg.get("sharpness", 0))
        if sh > 0.5:
            blur = cv2.GaussianBlur(img, (0, 0), 1.6)
            a = sh / 100.0 * 1.5
            img = cv2.addWeighted(img, 1 + a, blur, -a, 0)
        return img

    # ------------------------------------------------------------- filtres
    def apply_filter(self, img: np.ndarray, name: str, strength: float = 1.0) -> np.ndarray:
        if name == "none" or name not in FILTER_NAMES or strength <= 0.01:
            return img
        out = self._filter(img, name)
        if strength < 0.99:
            out = cv2.addWeighted(img, 1 - strength, out, strength, 0)
        return out

    def _filter(self, img: np.ndarray, name: str) -> np.ndarray:
        lut = _grade_lut(name)
        if lut is not None:
            out = cv2.LUT(img, lut)
            if name == "dream":
                # halo calculé en quart de résolution : rendu identique, ~20x moins coûteux qu'en pleine définition
                h, w = out.shape[:2]
                small = cv2.resize(out, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
                glow = cv2.resize(cv2.GaussianBlur(small, (0, 0), 9 / 4), (w, h), interpolation=cv2.INTER_LINEAR)
                out = cv2.addWeighted(out, 0.65, glow, 0.5, 8)
            if name == "vintage":
                gray = cv2.cvtColor(cv2.cvtColor(out, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
                out = cv2.addWeighted(out, 0.75, gray, 0.25, 0)
            return out
        if name == "bw":
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            g = cv2.createCLAHE(2.0, (8, 8)).apply(g)
            return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        if name == "noir":
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            g = cv2.LUT(g, _curve([(0, 0), (60, 20), (128, 120), (200, 230), (255, 255)]))
            return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        if name == "sepia":
            k = np.array([[0.131, 0.534, 0.272], [0.168, 0.686, 0.349], [0.189, 0.769, 0.393]], np.float32)
            return cv2.transform(img, k)
        if name == "invert":
            return cv2.bitwise_not(img)
        if name == "thermal":
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            return cv2.applyColorMap(g, cv2.COLORMAP_INFERNO)
        if name == "pixel":
            h, w = img.shape[:2]
            small = cv2.resize(img, (max(1, w // 14), max(1, h // 14)), interpolation=cv2.INTER_AREA)
            return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        if name == "popart":
            h, w = img.shape[:2]
            small = cv2.resize(img, (w // 2, h // 2))
            q = (small // 64) * 64 + 32
            hsv = cv2.cvtColor(q, cv2.COLOR_BGR2HSV)
            hsv[..., 1] = cv2.add(hsv[..., 1], 70)
            return cv2.resize(cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR), (w, h), interpolation=cv2.INTER_NEAREST)
        if name in ("cartoon", "sketch", "neon"):
            h, w = img.shape[:2]
            small = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            if name == "sketch":
                inv = cv2.GaussianBlur(255 - gray, (0, 0), 8)
                sk = cv2.divide(gray, 255 - inv, scale=256)
                return cv2.cvtColor(cv2.resize(sk, (w, h)), cv2.COLOR_GRAY2BGR)
            edges = cv2.Canny(cv2.medianBlur(gray, 5), 50, 120)
            edges = cv2.dilate(edges, np.ones((2, 2), np.uint8))
            if name == "neon":
                col = cv2.applyColorMap(cv2.GaussianBlur(gray, (0, 0), 3), cv2.COLORMAP_COOL)
                e = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
                neon = cv2.bitwise_and(col, e)
                neon = cv2.add(neon, cv2.GaussianBlur(neon, (0, 0), 4))
                dark = (small * 0.25).astype(np.uint8)
                return cv2.resize(cv2.add(dark, neon), (w, h))
            color = cv2.bilateralFilter(small, 7, 60, 60)
            color = (color // 40) * 40 + 20
            color[edges > 0] = 15
            return cv2.resize(color, (w, h), interpolation=cv2.INTER_LINEAR)
        return img

    # ------------------------------------------------------- post-traitement
    def post(self, img: np.ndarray, cfg: dict) -> np.ndarray:
        bloom = float(cfg.get("bloom", 0))
        if bloom > 0.5:
            h, w = img.shape[:2]
            small = cv2.resize(img, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
            _, bright = cv2.threshold(small, 190, 255, cv2.THRESH_TOZERO)
            bright = cv2.GaussianBlur(bright, (0, 0), 6)
            img = cv2.addWeighted(img, 1.0, cv2.resize(bright, (w, h)), bloom / 100.0 * 1.2, 0)
        vig = float(cfg.get("vignette", 0))
        if vig > 0.5:
            img = (img * self._vignette_mask(img.shape[:2], vig)[..., None]).astype(np.uint8)
        grain = float(cfg.get("grain", 0))
        if grain > 0.5:
            h, w = img.shape[:2]
            noise = self._rng.normal(0, grain / 100.0 * 22, (h // 2, w // 2)).astype(np.float32)
            noise = cv2.resize(noise, (w, h), interpolation=cv2.INTER_NEAREST)
            img = np.clip(img.astype(np.float32) + noise[..., None], 0, 255).astype(np.uint8)
        return img

    def _vignette_mask(self, shape: tuple[int, int], amount: float) -> np.ndarray:
        key = (shape, int(amount))
        if self._vignette and self._vignette[0] == key:
            return self._vignette[1]
        h, w = shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 1.414
        m = 1 - (amount / 100.0) * np.clip((d - 0.35) / 0.65, 0, 1) ** 1.8
        self._vignette = (key, m.astype(np.float32))
        return self._vignette[1]
