"""Générateur de mains synthétiques (21 articulations MediaPipe) pour les tests."""
from __future__ import annotations

import numpy as np

from gesturecam.tracking.hand_tracker import Hand, HandsResult

ASPECT = 16 / 9

MCP = {"index": (-0.30, -0.95), "middle": (0.0, -1.0), "ring": (0.25, -0.93), "pinky": (0.48, -0.82)}
THUMB = {
    "side": [(-0.25, -0.25), (-0.5, -0.45), (-0.7, -0.6), (-0.9, -0.75)],
    "folded": [(-0.2, -0.25), (-0.3, -0.45), (-0.25, -0.6), (-0.18, -0.72)],
    "up": [(-0.25, -0.25), (-0.45, -0.6), (-0.6, -1.05), (-0.7, -1.45)],
    "down": [(-0.25, -0.2), (-0.45, -0.3), (-0.6, 0.1), (-0.7, 0.4)],
}


def make_hand(fingers=(False, False, False, False), thumb="folded", pinch=False, center=(0.5, 0.6),
              scale=0.12, handedness="Right", overrides: dict | None = None) -> Hand:
    """fingers : index, majeur, annulaire, auriculaire tendus. Coordonnées en unités de paume."""
    pts = np.zeros((21, 2), np.float32)
    pts[0] = (0, 0)
    for i, p in enumerate(THUMB[thumb]):
        pts[1 + i] = p
    for k, (name, ext) in enumerate(zip(("index", "middle", "ring", "pinky"), fingers)):
        mx, my = MCP[name]
        base = 5 + 4 * k
        pts[base] = (mx, my)
        if ext:
            pts[base + 1] = (mx * 1.05, my - 0.45)
            pts[base + 2] = (mx * 1.1, my - 0.75)
            pts[base + 3] = (mx * 1.15, my - 1.0)
        else:
            pts[base + 1] = (mx, my - 0.35)
            pts[base + 2] = (mx, my - 0.1)
            pts[base + 3] = (mx, my + 0.15)
    if pinch:
        pts[6] = (-0.38, -1.3)
        pts[7] = (-0.45, -1.48)
        pts[8] = (-0.5, -1.5)
        pts[2] = (-0.45, -0.6)
        pts[3] = (-0.55, -1.1)
        pts[4] = (-0.52, -1.46)
    for i, p in (overrides or {}).items():
        pts[i] = p
    if handedness == "Left":
        pts[:, 0] = -pts[:, 0]
    lm = np.zeros((21, 3), np.float32)
    lm[:, 0] = center[0] + pts[:, 0] * scale / ASPECT
    lm[:, 1] = center[1] + pts[:, 1] * scale
    return Hand(lm, handedness)


def result(*hands: Hand, seq: int = 1) -> HandsResult:
    return HandsResult(list(hands), 0.0, seq, seq, ASPECT)


def open_palm(**k):
    return make_hand((True, True, True, True), "side", **k)


def fist(**k):
    return make_hand((False, False, False, False), "folded", **k)


def v_sign(**k):
    return make_hand((True, True, False, False), "folded", **k)


def thumbs_up(**k):
    return make_hand((False, False, False, False), "up", **k)


def pinch(**k):
    return make_hand((False, False, False, False), "folded", pinch=True, **k)
