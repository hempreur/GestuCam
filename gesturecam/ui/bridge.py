"""Pont thread-safe entre le pipeline (threads de travail) et l'interface Qt."""
from __future__ import annotations

import threading

import numpy as np
from PySide6.QtCore import QObject, Signal

from ..render.pipeline import Stats
from .widgets import bgr_to_qimage


class PipelineBridge(QObject):
    frame = Signal(object, object)  # QImage, Stats
    event = Signal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self._busy = threading.Event()

    def on_frame(self, img: np.ndarray, stats: Stats) -> None:
        # si l'interface n'a pas encore affiché l'image précédente, on saute celle-ci
        if self._busy.is_set():
            return
        self._busy.set()
        self.frame.emit(bgr_to_qimage(img), stats)

    def frame_consumed(self) -> None:
        self._busy.clear()

    def on_event(self, kind: str, data) -> None:
        self.event.emit(kind, data)
