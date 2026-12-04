"""Filtre One Euro vectorisé : supprime le tremblement sans ajouter de latence perceptible."""
from __future__ import annotations

import math

import numpy as np


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuroFilter:
    def __init__(self, min_cutoff: float = 1.2, beta: float = 0.02, d_cutoff: float = 1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x: np.ndarray | None = None
        self._dx: np.ndarray | None = None
        self._t: float | None = None

    def reset(self) -> None:
        self._x = self._dx = self._t = None

    def __call__(self, x: np.ndarray, t: float) -> np.ndarray:
        if self._x is not None and self._x.shape != x.shape:
            self.reset()
        if self._x is None or self._t is None:
            self._x, self._dx, self._t = x.copy(), np.zeros_like(x), t
            return x
        dt = max(1e-3, t - self._t)
        dx = (x - self._x) / dt
        a_d = _alpha(self.d_cutoff, dt)
        self._dx = a_d * dx + (1 - a_d) * self._dx
        speed = float(np.mean(np.abs(self._dx)))
        cutoff = self.min_cutoff + self.beta * speed * 100.0
        a = _alpha(cutoff, dt)
        self._x = a * x + (1 - a) * self._x
        self._t = t
        return self._x.copy()


def smoothing_to_params(level: float) -> tuple[float, float]:
    """0 = aucun lissage, 1 = lissage maximal."""
    level = min(1.0, max(0.0, level))
    min_cutoff = 8.0 * (1 - level) + 0.6 * level
    beta = 0.05 * (1 - level) + 0.005 * level
    return min_cutoff, beta
