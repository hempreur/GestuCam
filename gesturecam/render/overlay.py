"""Retour visuel discret : squelette des mains, geste reconnu, progression du maintien, REC…"""
from __future__ import annotations


import cv2
import numpy as np

from ..tracking.hand_tracker import HAND_CONNECTIONS

ACCENT = (255, 140, 60)  # BGR : bleu électrique
ACCENT2 = (200, 80, 255)  # magenta


def _rounded_rect(img: np.ndarray, x: int, y: int, w: int, h: int, r: int, color, alpha: float) -> None:
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    over = roi.copy()
    rr = min(r, h // 2, w // 2)
    lx, ly = x - x0, y - y0
    cv2.rectangle(over, (lx + rr, ly), (lx + w - rr, ly + h), color, -1)
    cv2.rectangle(over, (lx, ly + rr), (lx + w, ly + h - rr), color, -1)
    for cx, cy in ((lx + rr, ly + rr), (lx + w - rr, ly + rr), (lx + rr, ly + h - rr), (lx + w - rr, ly + h - rr)):
        cv2.circle(over, (cx, cy), rr, color, -1, cv2.LINE_AA)
    cv2.addWeighted(over, alpha, roi, 1 - alpha, 0, dst=roi)


def draw_landmarks(img: np.ndarray, hands_px: list[np.ndarray], labels: list[str | None]) -> None:
    s = img.shape[0] / 720
    for pts, lab in zip(hands_px, labels):
        p = pts.astype(np.int32)
        col = ACCENT if lab else (200, 200, 200)
        for a, b in HAND_CONNECTIONS:
            cv2.line(img, tuple(p[a]), tuple(p[b]), col, max(1, int(2 * s)), cv2.LINE_AA)
        for i, q in enumerate(p):
            r = max(2, int((4 if i in (4, 8, 12, 16, 20) else 3) * s))
            cv2.circle(img, tuple(q), r, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(img, tuple(q), r, col, 1, cv2.LINE_AA)


def draw_hud(img: np.ndarray, info: dict) -> None:
    """info : label, progress, zoom, recording, rec_time, adjust (nom, valeur), message, vcam."""
    H, W = img.shape[:2]
    s = H / 720
    font = cv2.FONT_HERSHEY_DUPLEX
    # --- pastille du geste en bas au centre
    label = info.get("label")
    if label:
        fs = 0.75 * s
        (tw, th), _ = cv2.getTextSize(label, font, fs, 1)
        pw, ph = int(tw + 70 * s), int(46 * s)
        x, y = (W - pw) // 2, H - ph - int(24 * s)
        _rounded_rect(img, x, y, pw, ph, ph // 2, (25, 18, 22), 0.62)
        cx, cy, r = x + int(24 * s), y + ph // 2, int(13 * s)
        cv2.circle(img, (cx, cy), r, (80, 70, 80), max(1, int(2 * s)), cv2.LINE_AA)
        prog = float(info.get("progress", 0))
        if prog > 0:
            cv2.ellipse(img, (cx, cy), (r, r), -90, 0, 360 * prog, ACCENT if prog < 1 else (120, 230, 90),
                        max(2, int(3 * s)), cv2.LINE_AA)
        cv2.putText(img, label, (x + int(48 * s), y + ph // 2 + th // 2), font, fs, (245, 245, 245), 1, cv2.LINE_AA)
    # --- zoom en haut à droite
    zoom = info.get("zoom", 1.0)
    if zoom > 1.02:
        t = f"x{zoom:.1f}"
        _rounded_rect(img, W - int(100 * s), int(18 * s), int(80 * s), int(34 * s), int(17 * s), (25, 18, 22), 0.55)
        cv2.putText(img, t, (W - int(86 * s), int(42 * s)), font, 0.65 * s, (255, 255, 255), 1, cv2.LINE_AA)
    # --- enregistrement en haut à gauche
    if info.get("recording"):
        blink = int(info.get("rec_time", 0) * 2) % 2 == 0
        _rounded_rect(img, int(18 * s), int(18 * s), int(128 * s), int(34 * s), int(17 * s), (25, 18, 22), 0.55)
        if blink:
            cv2.circle(img, (int(38 * s), int(35 * s)), int(7 * s), (60, 60, 255), -1, cv2.LINE_AA)
        rt = int(info.get("rec_time", 0))
        cv2.putText(img, f"REC {rt // 60:02d}:{rt % 60:02d}", (int(52 * s), int(42 * s)), font, 0.55 * s, (255, 255, 255), 1, cv2.LINE_AA)
    # --- mode réglage
    adj = info.get("adjust")
    if adj:
        name, val, rng = adj
        x, y, w, h = int(W - 300 * s), int(H / 2 - 40 * s), int(270 * s), int(80 * s)
        _rounded_rect(img, x, y, w, h, int(14 * s), (25, 18, 22), 0.65)
        cv2.putText(img, f"REGLAGE : {name}", (x + int(16 * s), y + int(28 * s)), font, 0.55 * s, (255, 255, 255), 1, cv2.LINE_AA)
        lo, hi = rng
        u = 0.0 if hi == lo else (val - lo) / (hi - lo)
        bx, by, bw = x + int(16 * s), y + int(50 * s), w - int(32 * s)
        cv2.line(img, (bx, by), (bx + bw, by), (90, 80, 90), max(2, int(4 * s)), cv2.LINE_AA)
        cv2.line(img, (bx, by), (bx + int(bw * u), by), ACCENT2, max(2, int(4 * s)), cv2.LINE_AA)
        cv2.circle(img, (bx + int(bw * u), by), int(7 * s), (255, 255, 255), -1, cv2.LINE_AA)
        cv2.putText(img, "Pincez et montez/descendez - 3 doigts : suivant", (x + int(16 * s), y + int(72 * s)), cv2.FONT_HERSHEY_SIMPLEX, 0.36 * s, (190, 190, 200), 1, cv2.LINE_AA)
    # --- message temporaire (photo prise, filtre…)
    msg = info.get("message")
    if msg:
        fs = 0.8 * s
        (tw, th), _ = cv2.getTextSize(msg, font, fs, 1)
        x, y = (W - tw) // 2 - int(20 * s), int(24 * s)
        _rounded_rect(img, x, y, tw + int(40 * s), int(44 * s), int(22 * s), (25, 18, 22), 0.6)
        cv2.putText(img, msg, (x + int(20 * s), y + int(30 * s)), font, fs, (255, 255, 255), 1, cv2.LINE_AA)
    # --- compte à rebours / instructions plein écran (apprentissage, calibration)
    big = info.get("big")
    if big:
        text, sub, prog = big
        fs = 1.1 * s
        (tw, th), _ = cv2.getTextSize(text, font, fs, 2)
        _rounded_rect(img, (W - tw) // 2 - int(30 * s), int(H * 0.12), tw + int(60 * s), int(90 * s), int(20 * s), (25, 18, 22), 0.7)
        cv2.putText(img, text, ((W - tw) // 2, int(H * 0.12 + 44 * s)), font, fs, (255, 255, 255), 2, cv2.LINE_AA)
        if sub:
            (sw, _), _ = cv2.getTextSize(sub, font, 0.6 * s, 1)
            cv2.putText(img, sub, ((W - sw) // 2, int(H * 0.12 + 76 * s)), font, 0.6 * s, (200, 220, 255), 1, cv2.LINE_AA)
        if prog is not None:
            cv2.ellipse(img, (W // 2, int(H * 0.12 + 130 * s)), (int(22 * s), int(22 * s)), -90, 0, 360 * prog, ACCENT, max(2, int(4 * s)), cv2.LINE_AA)
    # flash photo
    fl = info.get("photo_flash", 0.0)
    if fl > 0:
        cv2.addWeighted(img, 1 - fl, np.full_like(img, 255), fl, 0, dst=img)
