"""Amélioration d'image en temps réel : lumière automatique, balance des blancs, réduction du bruit,
ombres/hautes lumières, clarté, netteté, lissage de peau et réglages de couleur.

Toutes les corrections tonales et colorimétriques sont fusionnées dans UNE table de conversion
(LUT 3 canaux) appliquée en une seule passe : le coût reste d'environ 1 ms par image.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

PRESETS: dict[str, tuple[str, dict, dict]] = {
    # id : (libellé, enhance, color)
    "raw": ("Image d'origine de la caméra (recommandé)",
            {"auto_light": False, "auto_light_strength": 0.7, "auto_wb": False, "denoise": 0,
             "shadows": 0, "highlights": 0, "clarity": 0, "sharpen": 0, "skin": 0},
            {"temperature": 0, "tint": 0, "hue": 0, "vibrance": 0, "red": 0, "green": 0, "blue": 0}),
    "natural": ("Naturel", {"auto_light": True, "auto_light_strength": 0.7, "auto_wb": True, "denoise": 45,
                            "shadows": 20, "highlights": 15, "clarity": 10, "sharpen": 25, "skin": 0},
                {"temperature": 0, "tint": 0, "hue": 0, "vibrance": 10, "red": 0, "green": 0, "blue": 0}),
    "bright": ("Lumineux", {"auto_light": True, "auto_light_strength": 1.0, "auto_wb": True, "denoise": 50,
                            "shadows": 45, "highlights": 20, "clarity": 10, "sharpen": 25, "skin": 0},
               {"temperature": 5, "tint": 0, "hue": 0, "vibrance": 18, "red": 0, "green": 0, "blue": 0}),
    "warm": ("Chaleureux", {"auto_light": True, "auto_light_strength": 0.8, "auto_wb": True, "denoise": 45,
                            "shadows": 25, "highlights": 15, "clarity": 8, "sharpen": 20, "skin": 15},
             {"temperature": 28, "tint": 4, "hue": 0, "vibrance": 15, "red": 0, "green": 0, "blue": 0}),
    "studio": ("Studio", {"auto_light": True, "auto_light_strength": 0.8, "auto_wb": True, "denoise": 60,
                          "shadows": 25, "highlights": 30, "clarity": 25, "sharpen": 40, "skin": 20},
               {"temperature": 0, "tint": 0, "hue": 0, "vibrance": 12, "red": 0, "green": 0, "blue": 0}),
    "lowlight": ("Basse lumière", {"auto_light": True, "auto_light_strength": 1.0, "auto_wb": True, "denoise": 85,
                                   "shadows": 55, "highlights": 10, "clarity": 5, "sharpen": 15, "skin": 10},
                 {"temperature": 4, "tint": 0, "hue": 0, "vibrance": 10, "red": 0, "green": 0, "blue": 0}),
}


def default_enhance() -> dict:
    return dict(PRESETS["raw"][1])


def default_color() -> dict:
    return dict(PRESETS["raw"][2])


class Enhancer:
    """Garde l'état temporel (débruitage, moyennes de lumière et de blancs)."""

    def __init__(self) -> None:
        self._ident_checked = None
        self._ident = False
        self._prev: np.ndarray | None = None
        self._gain = 1.0
        self._gamma = 1.0
        self._wb = np.ones(3, np.float32)
        self._lut_key = None
        self._lut: np.ndarray | None = None
        self._dn_lut_key = None
        self._dn_lut: np.ndarray | None = None
        self.stats = {"mean": 0.0, "gain": 1.0, "gamma": 1.0}
        self.fast = False  # très haute définition : variantes allégées des traitements coûteux

    def reset(self) -> None:
        self._prev = None

    # ------------------------------------------------------------------ principal
    def process(self, img: np.ndarray, enh: dict, col: dict, image: dict, dt: float,
                software_exposure: bool = True) -> np.ndarray:
        dt = max(1e-3, min(0.2, dt))
        # 1) réduction du bruit temporelle (avant toute amplification de lumière)
        dn = float(enh.get("denoise", 0))
        if dn > 0.5 and not self.fast:
            img = self._denoise(img, dn)
        else:
            self._prev = None
            if dn > 60 and self.fast:
                img = self._chroma_denoise(img, dn)

        # 2) mesures sur une vignette réduite (coût négligeable)
        small = cv2.resize(img, (160, 90), interpolation=cv2.INTER_AREA)
        k = 1.0 - math.exp(-dt / 0.6)  # lissage temporel ~0,6 s : pas de pompage
        if enh.get("auto_light", True):
            self._update_light(small, float(enh.get("auto_light_strength", 0.7)), k)
        else:
            self._gain += (1.0 - self._gain) * k
            self._gamma += (1.0 - self._gamma) * k
        if enh.get("auto_wb", True):
            self._update_wb(small, k)
        else:
            self._wb += (np.ones(3, np.float32) - self._wb) * k

        # 3) une seule LUT pour : blancs auto + température/teinte/RVB + lumière auto
        #    + ombres/hautes lumières + exposition/luminosité/contraste/gamma utilisateur
        lut = self._build_lut(enh, col, image, software_exposure)
        if lut is not self._ident_checked:
            self._ident_checked = lut
            self._ident = bool(np.array_equal(lut.reshape(256, 3), np.repeat(np.arange(256, dtype=np.uint8)[:, None], 3, 1)))
        if not self._ident:  # image d'origine : aucune retouche, aucune copie
            img = cv2.LUT(img, lut)

        # 4) saturation (mélange avec le gris : rapide)
        s = float(image.get("saturation", 0))
        if abs(s) > 0.5:
            gray = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            f = 1.0 + s / 100.0
            img = cv2.addWeighted(img, f, gray, 1.0 - f, 0)

        # 5) vibrance et décalage de teinte (HSV)
        vib, hue = float(col.get("vibrance", 0)), float(col.get("hue", 0))
        if self.fast and abs(vib) <= 15:
            vib = 0.0  # en très haute définition, une vibrance légère ne vaut pas son coût
        if abs(vib) > 0.5 or abs(hue) > 0.5:
            img = self._hsv(img, vib, hue)

        # 6) lissage de la peau (filtre bilatéral à demi-résolution)
        skin = float(enh.get("skin", 0))
        if skin > 0.5:
            img = self._skin(img, skin, 4 if self.fast else 2)

        # 7) clarté (contraste local, grand rayon)
        cl = float(enh.get("clarity", 0))
        if self.fast and cl <= 20:
            cl = 0.0
        if cl > 0.5:
            h, w = img.shape[:2]
            k = 8 if self.fast else 4
            blur = cv2.GaussianBlur(cv2.resize(img, (w // k, h // k), interpolation=cv2.INTER_AREA), (0, 0), 24 / k)
            blur = cv2.resize(blur, (w, h), interpolation=cv2.INTER_LINEAR)
            a = cl / 100.0 * 0.6
            img = cv2.addWeighted(img, 1 + a, blur, -a, 0)

        # 8) netteté (masque flou, petit rayon)
        sh = float(enh.get("sharpen", 0)) + float(image.get("sharpness", 0))
        if self.fast and img.shape[0] >= 1440 and sh <= 30:
            sh = 0.0  # une source 4K est déjà nette : on évite une passe coûteuse
        if sh > 0.5:
            a = min(2.0, sh / 100.0 * 1.2)
            if self.fast:  # un seul passage de convolution 3x3
                kern = np.array([[0, -a / 4, 0], [-a / 4, 1 + a, -a / 4], [0, -a / 4, 0]], np.float32)
                img = cv2.filter2D(img, -1, kern)
            else:
                blur = cv2.GaussianBlur(img, (0, 0), 1.2)
                img = cv2.addWeighted(img, 1 + a, blur, -a, 0)
        return img

    # ------------------------------------------------------------------ étapes
    def _denoise(self, img: np.ndarray, strength: float) -> np.ndarray:
        """Moyenne temporelle adaptative : les zones immobiles sont moyennées, les zones en mouvement
        restent nettes (pas de traînées)."""
        prev = self._prev
        if prev is None or prev.shape != img.shape:
            img = self._chroma_denoise(img, strength)
            self._prev = img.copy()
            return img
        key = int(strength)
        if self._dn_lut_key != key:
            # différence (0..255) -> poids de l'image précédente
            thr = 10 + strength * 0.42  # au-delà de ce seuil : mouvement réel (le bruit reste en dessous)
            d = np.arange(256, dtype=np.float32)
            wmax = 0.45 + strength / 100.0 * 0.4
            w = wmax * np.clip(1.0 - d / thr, 0, 1) ** 1.5
            self._dn_lut = np.clip(w * 255, 0, 255).astype(np.uint8)
            self._dn_lut_key = key
        img = self._chroma_denoise(img, strength)
        diff = cv2.cvtColor(cv2.absdiff(img, prev), cv2.COLOR_BGR2GRAY)
        diff = cv2.GaussianBlur(diff, (5, 5), 0)
        wprev = cv2.LUT(diff, self._dn_lut).astype(np.float32) * (1.0 / 255.0)
        wcur = 1.0 - wprev
        out = cv2.blendLinear(img, prev, wcur, wprev)
        self._prev = out
        return out

    @staticmethod
    def _chroma_denoise(img: np.ndarray, strength: float) -> np.ndarray:
        """Supprime le « bruit coloré » (taches de couleur) sans toucher aux détails de luminance."""
        ycc = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
        h, w = img.shape[:2]
        y, cr, cb = cv2.split(ycc)
        sigma = 1.0 + strength / 100.0 * 2.5
        small = cv2.resize(cv2.merge([cr, cb]), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), sigma)
        cr, cb = cv2.split(cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR))
        return cv2.cvtColor(cv2.merge([y, cr, cb]), cv2.COLOR_YCrCb2BGR)

    def _update_light(self, small: np.ndarray, strength: float, k: float) -> None:
        y = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        lo, hi = np.percentile(y, (2, 98.5))
        mean = float(y.mean())
        self.stats["mean"] = mean
        strength = float(np.clip(strength, 0, 1))
        # gain : amène les hautes lumières vers ~242 (sans brûler)
        gain = float(np.clip(242.0 / max(hi, 40.0), 1.0, 2.6))
        # gamma : amène la luminance moyenne (après gain) vers ~0,47
        m = np.clip(mean * gain / 255.0, 0.02, 0.98)
        gamma = float(np.clip(math.log(0.48) / math.log(m), 0.45, 1.35))
        gain = 1.0 + (gain - 1.0) * strength
        gamma = 1.0 + (gamma - 1.0) * strength
        self._gain += (gain - self._gain) * k
        self._gamma += (gamma - self._gamma) * k
        self.stats["gain"], self.stats["gamma"] = self._gain, self._gamma

    def _update_wb(self, small: np.ndarray, k: float) -> None:
        f = small.reshape(-1, 3).astype(np.float32)
        lum = f.mean(axis=1)
        mask = (lum > 35) & (lum < 225)
        if mask.sum() < 200:
            return
        means = f[mask].mean(axis=0) + 1e-3
        target = means.mean()
        gains = np.clip(target / means, 0.75, 1.35)
        # correction partielle (70 %) : garde l'ambiance de la pièce
        gains = 1.0 + (gains - 1.0) * 0.7
        self._wb += (gains.astype(np.float32) - self._wb) * k

    def _build_lut(self, enh: dict, col: dict, image: dict, software_exposure: bool) -> np.ndarray:
        t = float(col.get("temperature", 0)) / 100.0
        tint = float(col.get("tint", 0)) / 100.0
        rgb = (float(col.get("red", 0)), float(col.get("green", 0)), float(col.get("blue", 0)))
        key = (
            tuple(np.round(self._wb, 3)), round(self._gain, 3), round(self._gamma, 3), round(t, 3), round(tint, 3), rgb,
            float(enh.get("shadows", 0)), float(enh.get("highlights", 0)),
            float(image.get("brightness", 0)), float(image.get("contrast", 0)), float(image.get("gamma", 1.0)),
            float(image.get("exposure", 0)) if software_exposure else 0.0,
        )
        if key == self._lut_key and self._lut is not None:
            return self._lut
        x = np.arange(256, dtype=np.float32) / 255.0
        # gains par canal (ordre B, G, R)
        g = self._wb.copy()
        g[2] *= 1 + 0.22 * t  # rouge
        g[0] *= 1 - 0.22 * t  # bleu
        g[1] *= 1 - 0.15 * tint  # teinte : + = magenta, - = vert
        g[2] *= 1 + rgb[0] / 200.0
        g[1] *= 1 + rgb[1] / 200.0
        g[0] *= 1 + rgb[2] / 200.0
        ex = float(image.get("exposure", 0)) if software_exposure else 0.0
        global_gain = self._gain * (2.0 ** (ex / 100.0 * 1.5))
        sh = float(enh.get("shadows", 0)) / 100.0
        hl = float(enh.get("highlights", 0)) / 100.0
        gm = max(0.1, float(image.get("gamma", 1.0)))
        c = 1.0 + float(image.get("contrast", 0)) / 100.0 * 0.85
        b = float(image.get("brightness", 0)) / 100.0 * 0.4
        chans = []
        for ch in range(3):
            v = np.clip(x * g[ch] * global_gain, 0, 1)
            v = np.power(v, self._gamma)
            # ombres : éclaircit le bas de la courbe ; hautes lumières : récupère le haut
            v = v + sh * 1.4 * v * (1 - v) ** 3
            v = v - hl * 1.4 * v ** 3 * (1 - v)
            v = np.power(np.clip(v, 0, 1), 1.0 / gm)
            v = (v - 0.5) * c + 0.5 + b
            chans.append(np.clip(v * 255.0 + 0.5, 0, 255).astype(np.uint8))
        self._lut = np.dstack(chans).reshape(256, 1, 3)
        self._lut_key = key
        return self._lut

    @staticmethod
    def _hsv(img: np.ndarray, vib: float, hue: float) -> np.ndarray:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        if abs(hue) > 0.5:
            shift = int(round(hue / 2.0))  # OpenCV : teinte sur 0..179
            h = cv2.LUT(h, ((np.arange(256) + shift) % 180).astype(np.uint8))
        if abs(vib) > 0.5:
            x = np.arange(256, dtype=np.float32)
            a = vib / 100.0
            # vibrance : renforce surtout les couleurs ternes, protège les couleurs déjà vives
            y = x + a * (255 - x) * (x / 255.0) * 1.3 if a > 0 else x * (1 + a)
            s = cv2.LUT(s, np.clip(y, 0, 255).astype(np.uint8))
        return cv2.cvtColor(cv2.merge([h, s, v]), cv2.COLOR_HSV2BGR)

    @staticmethod
    def _skin(img: np.ndarray, amount: float, div: int = 2) -> np.ndarray:
        h, w = img.shape[:2]
        small = cv2.resize(img, (w // div, h // div), interpolation=cv2.INTER_AREA)
        smooth = cv2.bilateralFilter(small, 5, 30 + amount * 0.5, 5)
        smooth = cv2.resize(smooth, (w, h), interpolation=cv2.INTER_LINEAR)
        # n'adoucit que les zones à faible détail (peau), conserve les contours (yeux, cheveux)
        edges = cv2.Canny(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 40, 100)
        edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
        mask = cv2.GaussianBlur(255 - edges, (0, 0), 3)
        mask = cv2.resize(mask, (w, h)).astype(np.float32) * (amount / 100.0 * 0.85 / 255.0)
        return cv2.blendLinear(smooth, img, mask, 1.0 - mask)
