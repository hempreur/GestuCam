"""Calibration : adapte les seuils de pincement à la main et à la caméra de l'utilisateur."""
from __future__ import annotations

import time

import numpy as np

from ..tracking.hand_tracker import HandsResult
from .classifier import extract

STEPS = [
    ("open", "Montrez votre main ouverte, doigts écartés", 3.0),
    ("pinch", "Pincez le pouce et l'index", 3.0),
    ("spread", "Écartez au maximum le pouce et l'index (forme L)", 3.0),
]


class Calibrator:
    def __init__(self) -> None:
        self.step = 0
        self.t0 = time.perf_counter()
        self.values: dict[str, list[float]] = {k: [] for k, _, _ in STEPS}
        self.hand_sizes: list[float] = []
        self.finished = False

    @property
    def instruction(self) -> str:
        if self.finished:
            return "Calibration terminée"
        return STEPS[self.step][1]

    def progress(self) -> float:
        if self.finished:
            return 1.0
        return min(1.0, (time.perf_counter() - self.t0) / STEPS[self.step][2])

    def feed(self, result: HandsResult) -> None:
        if self.finished:
            return
        key, _, dur = STEPS[self.step]
        el = time.perf_counter() - self.t0
        if result.hands and el > 0.6:  # laisse le temps de prendre la pose
            f = extract(result.hands[0], result.aspect)
            self.values[key].append(f.pinch_ratio)
            self.hand_sizes.append(f.palm)
        if el >= dur:
            self.step += 1
            self.t0 = time.perf_counter()
            if self.step >= len(STEPS):
                self.finished = True

    def result(self) -> dict | None:
        """Seuils calculés, ou None si les mesures sont insuffisantes."""
        if not all(len(v) >= 5 for v in self.values.values()):
            return None
        pinch = float(np.percentile(self.values["pinch"], 80))
        spread = float(np.percentile(self.values["spread"], 30))
        open_ = float(np.median(self.values["open"]))
        if pinch >= min(spread, open_):
            return None
        pinch_on = float(np.clip(pinch * 1.25, 0.12, 0.6))
        pinch_off = float(np.clip(pinch_on + (min(spread, open_) - pinch_on) * 0.35, pinch_on + 0.05, 0.9))
        return {"pinch_on": round(pinch_on, 3), "pinch_off": round(pinch_off, 3)}
