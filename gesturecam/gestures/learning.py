"""Mode apprentissage : enregistre des échantillons d'un geste personnalisé."""
from __future__ import annotations

import time
import uuid

import numpy as np

from ..tracking.hand_tracker import HandsResult
from .classifier import normalize_for_learning


class GestureRecorder:
    """Collecte des vecteurs normalisés pendant que l'utilisateur tient le geste."""

    def __init__(self, name: str, duration: float = 3.0, countdown: float = 2.0, max_samples: int = 60):
        self.name = name
        self.duration = duration
        self.countdown = countdown
        self.max_samples = max_samples
        self.t0 = time.perf_counter()
        self.samples: list[np.ndarray] = []
        self.done = False

    @property
    def phase(self) -> str:
        el = time.perf_counter() - self.t0
        if el < self.countdown:
            return "countdown"
        if el < self.countdown + self.duration and not self.done:
            return "recording"
        return "done"

    def remaining(self) -> float:
        el = time.perf_counter() - self.t0
        if el < self.countdown:
            return self.countdown - el
        return max(0.0, self.countdown + self.duration - el)

    def feed(self, result: HandsResult) -> None:
        if self.phase != "recording" or not result.hands:
            if self.phase == "done":
                self.done = True
            return
        if len(self.samples) < self.max_samples:
            self.samples.append(normalize_for_learning(result.hands[0], result.aspect))

    def build(self) -> dict | None:
        """Construit l'entrée de configuration (None si trop peu d'échantillons)."""
        if len(self.samples) < 8:
            return None
        arr = np.stack(self.samples)
        # seuil adaptatif : dispersion des échantillons + marge
        centroid = arr.mean(axis=0)
        spread = float(np.sqrt(np.mean((arr - centroid) ** 2, axis=1)).mean())
        threshold = float(np.clip(spread * 3.0 + 0.12, 0.18, 0.45))
        step = max(1, len(arr) // 30)
        return {
            "id": uuid.uuid4().hex[:8],
            "name": self.name,
            "samples": [s.round(4).tolist() for s in arr[::step]],
            "threshold": round(threshold, 3),
        }
