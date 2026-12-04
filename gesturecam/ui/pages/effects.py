"""EFFETS & FILTRES : animations, filtres et réglages d'image réunis dans un même écran à onglets."""
from __future__ import annotations

from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..app_context import AppContext
from ..icons import icon
from .animations import AnimationsPage
from .filters import FiltersPage
from .image import ImagePage

TABS = [("sparkles", "Animations"), ("filters", "Filtres"), ("camera", "Image && couleurs")]


class EffectsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 0, 10, 0)
        root.setSpacing(2)
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 0, 0, 0)
        self.group = QButtonGroup(self)
        self.stack = QStackedWidget()
        self.pages = [AnimationsPage(ctx), FiltersPage(ctx), ImagePage(ctx)]
        for i, ((ic, name), page) in enumerate(zip(TABS, self.pages)):
            b = QPushButton(icon(ic, size=18), "  " + name)
            b.setObjectName("Tag")
            b.setCheckable(True)
            b.setMinimumHeight(40)
            b.setStyleSheet("font-size: 15px; padding: 6px 18px; border-radius: 18px;")
            b.clicked.connect(lambda _=False, i=i: self.show_tab(i))
            self.group.addButton(b, i)
            bar.addWidget(b)
            self.stack.addWidget(page)
        bar.addStretch()
        root.addLayout(bar)
        root.addWidget(self.stack, 1)
        self.show_tab(0)

    def show_tab(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.group.button(i).setChecked(True)

    def refresh(self) -> None:
        for p in self.pages:
            p.refresh()

    def on_frame(self, img, st) -> None:
        self.stack.currentWidget().on_frame(img, st)

    def on_event(self, kind: str, data) -> None:
        for p in self.pages:
            p.on_event(kind, data)
