"""Classification géométrique des gestes statiques (une et deux mains).

Les états des doigts sont estimés en 2D (image) puis confirmés en 3D quand MediaPipe fournit les
coordonnées « monde » (en mètres) : un doigt pointé vers la caméra paraît court en 2D mais reste
droit en 3D, et un doigt plié vu de côté peut paraître long en 2D mais est coudé en 3D.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..tracking.hand_tracker import (
    INDEX_MCP, INDEX_PIP, INDEX_TIP, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP, PINKY_MCP, PINKY_PIP,
    PINKY_TIP, RING_MCP, RING_PIP, RING_TIP, THUMB_IP, THUMB_MCP, THUMB_TIP, WRIST, Hand,
)

FINGERS = [  # (mcp, pip, dip, tip)
    (INDEX_MCP, INDEX_PIP, 7, INDEX_TIP),
    (MIDDLE_MCP, MIDDLE_PIP, 11, MIDDLE_TIP),
    (RING_MCP, RING_PIP, 15, RING_TIP),
    (PINKY_MCP, PINKY_PIP, 19, PINKY_TIP),
]


@dataclass
class HandFeatures:
    pts: np.ndarray  # (21,2) coordonnées corrigées du rapport d'aspect
    palm: float
    fingers: list[bool]  # index, majeur, annulaire, auriculaire tendus
    thumb: bool
    pinch_ratio: float
    thumb_dir: float  # >0 pouce vers le haut, <0 vers le bas (en unités de paume)
    center: np.ndarray  # centre de la paume (coordonnées normalisées image)


def hand_points(hand: Hand, aspect: float) -> np.ndarray:
    p = hand.landmarks[:, :2].astype(np.float32).copy()
    p[:, 0] *= aspect
    return p


def _bend_deg(w: np.ndarray, a: int, b: int, c: int, d: int) -> float:
    """Somme des angles de flexion aux articulations b et c (0° = doigt parfaitement droit)."""
    v1, v2, v3 = w[b] - w[a], w[c] - w[b], w[d] - w[c]

    def ang(u, v):
        cu = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9))
        return float(np.degrees(np.arccos(np.clip(cu, -1, 1))))

    return ang(v1, v2) + ang(v2, v3)


def extract(hand: Hand, aspect: float) -> HandFeatures:
    p = hand_points(hand, aspect)
    wrist = p[WRIST]
    palm = float(np.linalg.norm(p[MIDDLE_MCP] - wrist)) + 1e-6
    world = getattr(hand, "world", None)
    fingers = []
    for mcp, pip, dip, tip in FINGERS:
        d_tip = np.linalg.norm(p[tip] - wrist)
        d_pip = np.linalg.norm(p[pip] - wrist)
        straight = np.linalg.norm(p[tip] - p[mcp]) / palm
        ext = bool(d_tip > d_pip * 1.12 and straight > 0.55)
        if world is not None:
            bend = _bend_deg(world, mcp, pip, dip, tip)
            if ext and bend > 110:  # paraît long en 2D mais nettement plié en 3D
                ext = False
            elif not ext and bend < 30:  # droit en 3D (pointé vers la caméra)
                w = world
                ext = bool(np.linalg.norm(w[tip] - w[WRIST]) > np.linalg.norm(w[pip] - w[WRIST]) * 1.15)
        fingers.append(ext)
    # pouce tendu : bout éloigné de la base de l'index et de l'auriculaire
    d_t_index = np.linalg.norm(p[THUMB_TIP] - p[INDEX_MCP]) / palm
    d_t_pinky = np.linalg.norm(p[THUMB_TIP] - p[PINKY_MCP])
    d_ip_pinky = np.linalg.norm(p[THUMB_IP] - p[PINKY_MCP])
    thumb = bool(d_t_index > 0.55 and d_t_pinky > d_ip_pinky * 1.02)
    if world is not None and thumb and _bend_deg(world, 1, THUMB_MCP, THUMB_IP, THUMB_TIP) > 95:
        thumb = False  # pouce replié sous la paume
    pinch_ratio = float(np.linalg.norm(p[THUMB_TIP] - p[INDEX_TIP]) / palm)
    thumb_dir = float((p[THUMB_MCP, 1] - p[THUMB_TIP, 1]) / palm)
    return HandFeatures(p, palm, fingers, thumb, pinch_ratio, thumb_dir, hand.palm_center)


def classify_hand(f: HandFeatures, pinch_threshold: float) -> str | None:
    """Renvoie l'identifiant du geste statique d'une main, ou None (forme non utilisée)."""
    idx, mid, ring, pinky = f.fingers
    n = sum(f.fingers)
    index_reach = np.linalg.norm(f.pts[INDEX_TIP] - f.pts[WRIST]) / f.palm

    # pincement / OK (l'index ne doit pas être replié dans la paume, sinon c'est un poing)
    if f.pinch_ratio < pinch_threshold and index_reach > 1.0:
        if mid and ring and pinky:
            return "OK"
        return "PINCH"

    if n == 0:
        if f.thumb and f.thumb_dir > 0.45:
            return "THUMBS_UP"
        if f.thumb and f.thumb_dir < -0.45:
            return "THUMBS_DOWN"
        return "FIST"
    if n == 4:
        return "OPEN_PALM" if f.thumb else "FOUR"
    if idx and not mid and not ring and not pinky:
        if f.thumb and f.pinch_ratio > 0.85:
            return "SPREAD"
        return None  # index seul : pas de geste associé
    if idx and mid and not ring and not pinky:
        return "V"
    if idx and mid and ring and not pinky:
        return "THREE"
    if idx and pinky and not mid and not ring:
        return "ROCK"
    return None


def classify_two_hands(a: HandFeatures, b: HandFeatures, ga: str | None, gb: str | None,
                       spread_threshold: float) -> str | None:
    """Gestes à deux mains. Les coordonnées sont corrigées du rapport d'aspect."""
    palm = (a.palm + b.palm) / 2
    d_index = np.linalg.norm(a.pts[INDEX_TIP] - b.pts[INDEX_TIP]) / palm
    d_thumb = np.linalg.norm(a.pts[THUMB_TIP] - b.pts[THUMB_TIP]) / palm
    if d_index < 0.9 and d_thumb < 0.9:
        index_y = (a.pts[INDEX_TIP, 1] + b.pts[INDEX_TIP, 1]) / 2
        thumb_y = (a.pts[THUMB_TIP, 1] + b.pts[THUMB_TIP, 1]) / 2
        if index_y < thumb_y - 0.25 * palm:  # index en haut (lobes), pouces en bas (pointe)
            return "TWO_HEART"
    pair = {ga, gb}
    if pair == {"THUMBS_UP"}:
        return "TWO_THUMBS_UP"
    if pair == {"THUMBS_DOWN"}:
        return "TWO_THUMBS_DOWN"
    if pair == {"V"}:
        return "TWO_V"
    if pair == {"ROCK"}:
        return "TWO_ROCK"
    if pair == {"OPEN_PALM"}:
        dist = abs(a.center[0] - b.center[0])  # normalisé sur la largeur de l'image
        if dist > spread_threshold:
            return "TWO_OPEN_SPREAD"
    return None


# ------------------------------------------------------------ gestes appris


def normalize_for_learning(hand: Hand, aspect: float) -> np.ndarray:
    """Vecteur invariant en position/échelle ; main gauche ramenée en main droite."""
    p = hand_points(hand, aspect)
    p = p - p[WRIST]
    p = p / (np.linalg.norm(p[MIDDLE_MCP]) + 1e-6)
    if hand.handedness == "Left":
        p[:, 0] = -p[:, 0]
    return p.reshape(-1).astype(np.float32)


class CustomGestureMatcher:
    """Reconnaissance des gestes personnalisés par plus proche voisin."""

    def __init__(self, customs: list[dict]):
        self.entries: list[tuple[str, np.ndarray, float]] = []
        for c in customs:
            samples = np.array(c.get("samples") or [], dtype=np.float32)
            if samples.ndim == 2 and len(samples):
                self.entries.append((c["id"], samples, float(c.get("threshold", 0.35))))

    def match(self, vec: np.ndarray) -> tuple[str | None, float]:
        best, best_d = None, 1e9
        for cid, samples, thr in self.entries:
            d = float(np.min(np.sqrt(np.mean((samples - vec) ** 2, axis=1))))
            if d < thr and d < best_d:
                best, best_d = cid, d
        return best, best_d
