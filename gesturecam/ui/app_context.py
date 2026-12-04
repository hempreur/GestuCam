"""Objets partagés par les écrans de l'interface."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QTimer

from ..core.config import ProfileManager, Settings
from ..render.pipeline import Pipeline
from .bridge import PipelineBridge


@dataclass
class AppContext:
    settings: Settings
    pipeline: Pipeline
    bridge: PipelineBridge
    profiles: ProfileManager

    def __post_init__(self) -> None:
        self._save_timer = QTimer()
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self.settings.save)

    def changed(self) -> None:
        """À appeler après une modification : sauvegarde différée (évite d'écrire à chaque pixel de curseur)."""
        self.settings.touch()
        self._save_timer.start()

    def set(self, key: str, value) -> None:
        self.settings.set(key, value)
        self._save_timer.start()
