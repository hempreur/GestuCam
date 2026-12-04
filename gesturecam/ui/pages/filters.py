"""FILTRES : filtres vidéo, effets visuels, réglages d'image et matériels, effets actifs."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ...filters.filters import FILTER_NAMES, FILTERS
from ..app_context import AppContext
from ..icons import icon
from ..widgets import LabeledSlider, VideoView, card, label

ADJ = [  # clé, libellé, min, max, pas, format, défaut
    ("brightness", "Luminosité", -100, 100, 1, "{:.0f}", 0.0),
    ("contrast", "Contraste", -100, 100, 1, "{:.0f}", 0.0),
    ("saturation", "Saturation", -100, 100, 1, "{:.0f}", 0.0),
    ("exposure", "Exposition (logicielle)", -100, 100, 1, "{:.0f}", 0.0),
    ("gamma", "Gamma", 0.4, 2.5, 0.05, "{:.2f}", 1.0),
    ("sharpness", "Netteté", 0, 100, 1, "{:.0f}", 0.0),
]
FX = [("vignette", "Vignette", 0.0), ("grain", "Grain argentique", 0.0), ("bloom", "Lueur (bloom)", 0.0)]


class FiltersPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        left = QVBoxLayout()
        left.addWidget(label("Filtres & image", "H1"))
        self.view = VideoView()
        left.addWidget(self.view, 3)
        c, l = card()
        head = QHBoxLayout()
        head.addWidget(label("Filtres vidéo", "H2"))
        head.addStretch()
        head.addWidget(label("Balayez la main à gauche/droite pour changer de filtre", "Small"))
        l.addLayout(head)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.fgroup = QButtonGroup(self)
        self.fbuttons: dict[str, QPushButton] = {}
        for i, (fid, name) in enumerate(FILTERS):
            b = QPushButton(name.replace("&", "&&"))
            b.setObjectName("Tag")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, f=fid: self._set_filter(f))
            self.fgroup.addButton(b)
            self.fbuttons[fid] = b
            grid.addWidget(b, i // 6, i % 6)
        l.addLayout(grid)
        sr = QHBoxLayout()
        self.strength = LabeledSlider("Intensité du filtre", 0, 1, s.get("image.filter_strength", 1.0), 0.05, "{:.0%}")
        self.strength.valueChanged.connect(lambda v: ctx.set("image.filter_strength", v))
        sr.addWidget(self.strength, 1)
        sr.addSpacing(16)
        sr.addWidget(label("Filtre favori (pouce levé)", "Muted"))
        self.fav = QComboBox()
        for fid, name in FILTERS[1:]:
            self.fav.addItem(name, fid)
        self.fav.currentIndexChanged.connect(lambda _: ctx.set("image.favorite_filter", self.fav.currentData()))
        sr.addWidget(self.fav)
        l.addLayout(sr)
        left.addWidget(c)
        root.addLayout(left, 1)

        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)

        c, l = card()
        l.addWidget(label("Réglages d'image", "H2"))
        self.adj: dict[str, LabeledSlider] = {}
        for key, name, lo, hi, st, fmt, _d in ADJ:
            sld = LabeledSlider(name, lo, hi, s.get(f"image.{key}", _d), st, fmt)
            sld.valueChanged.connect(lambda v, k=key: ctx.set(f"image.{k}", v))
            self.adj[key] = sld
            l.addWidget(sld)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Effets visuels", "H2"))
        self.fx: dict[str, LabeledSlider] = {}
        for key, name, _d in FX:
            sld = LabeledSlider(name, 0, 100, s.get(f"image.{key}", _d))
            sld.valueChanged.connect(lambda v, k=key: ctx.set(f"image.{k}", v))
            self.fx[key] = sld
            l.addWidget(sld)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Réglages matériels", "H2"))
        self.hw_info = label("", "Small", wrap=True)
        l.addWidget(self.hw_info)
        self.af = QCheckBox("Mise au point automatique")
        self.af.toggled.connect(lambda v: self._hw("autofocus", v))
        l.addWidget(self.af)
        self.focus = LabeledSlider("Mise au point", 0, 1, s.get("hardware.focus", 0.5), 0.01, "{:.2f}")
        self.focus.valueChanged.connect(lambda v: self._hw("focus", v))
        l.addWidget(self.focus)
        self.ae = QCheckBox("Exposition automatique")
        self.ae.toggled.connect(lambda v: self._hw("auto_exposure", v))
        l.addWidget(self.ae)
        self.exp = LabeledSlider("Exposition matérielle", 0, 1, s.get("hardware.exposure", 0.5), 0.01, "{:.2f}")
        self.exp.valueChanged.connect(lambda v: self._hw("exposure", v))
        l.addWidget(self.exp)
        drv = QPushButton(icon("settings", size=16), " Paramètres avancés du pilote")
        drv.setToolTip("Ouvre la fenêtre de réglages DirectShow de la webcam (Windows)")
        drv.clicked.connect(ctx.pipeline.open_driver_settings)
        l.addWidget(drv)
        sl.addWidget(c)

        c, l = card()
        hr = QHBoxLayout()
        hr.addWidget(label("Effets actifs", "H2"))
        hr.addStretch()
        clr = QPushButton("Tout réinitialiser")
        clr.clicked.connect(self._reset_all)
        hr.addWidget(clr)
        l.addLayout(hr)
        self.active = QListWidget()
        self.active.setMinimumHeight(140)
        self.active.itemDoubleClicked.connect(self._remove_active)
        l.addWidget(self.active)
        l.addWidget(label("Double-clic pour retirer un effet.", "Small"))
        sl.addWidget(c)
        sl.addStretch()

        sc = QScrollArea()
        sc.setWidget(side)
        sc.setWidgetResizable(True)
        sc.setFixedWidth(356)
        root.addWidget(sc)
        self.refresh()

    def _set_filter(self, fid: str) -> None:
        self.ctx.set("image.filter", fid)
        self._refresh_active()

    def _hw(self, key: str, value) -> None:
        self.ctx.set(f"hardware.{key}", value)
        p = self.ctx.pipeline
        if key in ("autofocus", "auto_exposure"):
            p.camera.set_property(key, bool(value))
            if not value:
                p.camera.set_property("focus" if key == "autofocus" else "exposure",
                                      float(self.ctx.settings.get("hardware.focus" if key == "autofocus" else "hardware.exposure", 0.5)))
        else:
            if key == "focus" and self.ctx.settings.get("hardware.autofocus", True):
                self.af.setChecked(False)
            if key == "exposure" and self.ctx.settings.get("hardware.auto_exposure", True):
                self.ae.setChecked(False)
            p.camera.set_property(key, float(value))
        self._refresh_active()

    def refresh(self) -> None:
        s = self.ctx.settings
        cur = s.get("image.filter", "none")
        for fid, b in self.fbuttons.items():
            b.setChecked(fid == cur)
        self.strength.set_value(s.get("image.filter_strength", 1.0))
        self.fav.blockSignals(True)
        self.fav.setCurrentIndex(max(0, self.fav.findData(s.get("image.favorite_filter", "cinema"))))
        self.fav.blockSignals(False)
        for key, *_r, d in ADJ:
            self.adj[key].set_value(s.get(f"image.{key}", d))
        for key, _n, d in FX:
            self.fx[key].set_value(s.get(f"image.{key}", d))
        for cb, key in ((self.af, "autofocus"), (self.ae, "auto_exposure")):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get(f"hardware.{key}", True)))
            cb.blockSignals(False)
        self.focus.set_value(s.get("hardware.focus", 0.5))
        self.exp.set_value(s.get("hardware.exposure", 0.5))
        self.update_caps()
        self._refresh_active()

    def update_caps(self) -> None:
        caps = self.ctx.pipeline.camera.status.caps
        self.af.setEnabled(caps.autofocus)
        self.focus.setEnabled(caps.focus)
        self.ae.setEnabled(caps.auto_exposure)
        self.exp.setEnabled(caps.exposure)
        missing = [n for n, ok in (("mise au point", caps.focus), ("exposition", caps.exposure)) if not ok]
        self.hw_info.setText(
            "Cette caméra ne permet pas de régler : " + ", ".join(missing) + ". L'exposition logicielle reste disponible."
            if missing else "La caméra accepte les réglages de mise au point et d'exposition.")

    def _refresh_active(self) -> None:
        s = self.ctx.settings
        self.active.clear()
        f = s.get("image.filter", "none")
        if f != "none":
            self._add_active(f"Filtre : {FILTER_NAMES.get(f, f)} ({float(s.get('image.filter_strength', 1)):.0%})", "image.filter", "none")
        for key, name, *_r, d in ADJ:
            v = s.get(f"image.{key}", d)
            if abs(float(v) - d) > 1e-3:
                txt = f"{name} : {float(v):.2f}" if key == "gamma" else f"{name} : {float(v):+.0f}"
                self._add_active(txt, f"image.{key}", d)
        for key, name, d in FX:
            v = s.get(f"image.{key}", d)
            if v > 0.5:
                self._add_active(f"{name} : {v:.0f}", f"image.{key}", d)
        if not s.get("hardware.autofocus", True):
            self._add_active(f"Mise au point manuelle : {s.get('hardware.focus', 0.5):.2f}", "hardware.autofocus", True)
        if not s.get("hardware.auto_exposure", True):
            self._add_active(f"Exposition manuelle : {s.get('hardware.exposure', 0.5):.2f}", "hardware.auto_exposure", True)
        if not self.active.count():
            it = QListWidgetItem("Aucun effet actif")
            it.setData(256, None)
            self.active.addItem(it)

    def _add_active(self, text: str, key: str, default) -> None:
        it = QListWidgetItem("● " + text)
        it.setData(256, (key, default))
        self.active.addItem(it)

    def _remove_active(self, it: QListWidgetItem) -> None:
        d = it.data(256)
        if not d:
            return
        key, default = d
        self.ctx.set(key, default)
        if key in ("hardware.autofocus", "hardware.auto_exposure"):
            self.ctx.pipeline.camera.set_property(key.split(".")[1], True)
        self.refresh()

    def _reset_all(self) -> None:
        self.ctx.set("image.filter", "none")
        for key, *_r, d in ADJ:
            self.ctx.set(f"image.{key}", d)
        for key, _n, d in FX:
            self.ctx.set(f"image.{key}", d)
        self.refresh()

    def on_frame(self, img, st) -> None:
        self.view.set_image(img)
        if st.adjust:
            self._refresh_from_gesture()

    def _refresh_from_gesture(self) -> None:
        s = self.ctx.settings
        for key, *_r, d in ADJ:
            if not self.adj[key].slider.isSliderDown():
                self.adj[key].set_value(s.get(f"image.{key}", d))

    def on_event(self, kind: str, data) -> None:
        if kind == "settings_changed" and data in ("image", "adjust"):
            self.refresh()
        elif kind == "camera" and data.state == "running":
            self.update_caps()
