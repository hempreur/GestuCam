"""IMAGE : qualité, lumière, couleurs et réglages matériels de la webcam, avec comparaison avant/après."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...filters.enhance import PRESETS
from ..app_context import AppContext
from ..icons import icon
from ..widgets import LabeledSlider, VideoView, card, label

AUTO = [  # (clé, libellé, min, max, pas, format)
    ("denoise", "Réduction du bruit", 0, 100, 1, "{:.0f}"),
    ("sharpen", "Netteté", 0, 100, 1, "{:.0f}"),
    ("clarity", "Clarté (relief)", 0, 100, 1, "{:.0f}"),
    ("skin", "Lissage de la peau", 0, 100, 1, "{:.0f}"),
]
LIGHT = [  # (section, clé, libellé, min, max, pas, format, défaut)
    ("image", "exposure", "Exposition", -100, 100, 1, "{:+.0f}", 0.0),
    ("image", "brightness", "Luminosité", -100, 100, 1, "{:+.0f}", 0.0),
    ("image", "contrast", "Contraste", -100, 100, 1, "{:+.0f}", 0.0),
    ("enhance", "shadows", "Ombres (déboucher)", 0, 100, 1, "{:.0f}", 20.0),
    ("enhance", "highlights", "Hautes lumières", 0, 100, 1, "{:.0f}", 15.0),
    ("image", "gamma", "Gamma", 0.4, 2.5, 0.05, "{:.2f}", 1.0),
]
COLOR = [
    ("color", "temperature", "Température froid ↔ chaud", -100, 100, 1, "{:+.0f}", 0.0),
    ("color", "tint", "Teinte (vert ↔ magenta)", -100, 100, 1, "{:+.0f}", 0.0),
    ("image", "saturation", "Saturation", -100, 100, 1, "{:+.0f}", 0.0),
    ("color", "vibrance", "Vibrance", -100, 100, 1, "{:+.0f}", 10.0),
    ("color", "red", "Rouge", -100, 100, 1, "{:+.0f}", 0.0),
    ("color", "green", "Vert", -100, 100, 1, "{:+.0f}", 0.0),
    ("color", "blue", "Bleu", -100, 100, 1, "{:+.0f}", 0.0),
    ("color", "hue", "Décalage de teinte", -180, 180, 1, "{:+.0f}°", 0.0),
]


class ImagePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("Image & couleurs", "H1"))
        head.addStretch()
        self.cmp = QPushButton(icon("eye", size=16), " Comparer avant / après")
        self.cmp.setCheckable(True)
        self.cmp.toggled.connect(self._compare)
        head.addWidget(self.cmp)
        left.addLayout(head)
        self.view = VideoView()
        left.addWidget(self.view, 1)

        c, l = card()
        hr = QHBoxLayout()
        hr.addWidget(label("Ambiances", "H2"))
        hr.addStretch()
        hr.addWidget(label("Un point de départ : affinez ensuite avec les curseurs", "Small"))
        l.addLayout(hr)
        pr = QHBoxLayout()
        self.pgroup = QButtonGroup(self)
        self.pbtn: dict[str, QPushButton] = {}
        for pid, (name, _e, _c) in PRESETS.items():
            b = QPushButton(name)
            b.setObjectName("Tag")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, p=pid: self._preset(p))
            self.pgroup.addButton(b)
            self.pbtn[pid] = b
            pr.addWidget(b)
        pr.addStretch()
        l.addLayout(pr)
        left.addWidget(c)
        root.addLayout(left, 1)

        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)
        self.sliders: dict[str, LabeledSlider] = {}

        c, l = card(hi=True)
        l.addWidget(label("Amélioration automatique", "H2"))
        self.auto_light = QCheckBox("Lumière automatique")
        self.auto_light.setToolTip("Corrige en continu une image trop sombre (ou trop claire)")
        self.auto_light.toggled.connect(lambda v: self._set("enhance.auto_light", v))
        l.addWidget(self.auto_light)
        self._slider(l, "enhance.auto_light_strength", "Force de la correction", 0, 1, 0.05, "{:.0%}")
        self.auto_wb = QCheckBox("Blancs automatiques")
        self.auto_wb.toggled.connect(lambda v: self._set("enhance.auto_wb", v))
        l.addWidget(self.auto_wb)
        for key, name, lo, hi, st, fmt in AUTO:
            self._slider(l, f"enhance.{key}", name, lo, hi, st, fmt)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Lumière", "H2"))
        for sec, key, name, lo, hi, st, fmt, _d in LIGHT:
            self._slider(l, f"{sec}.{key}", name, lo, hi, st, fmt)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Couleur", "H2"))
        for sec, key, name, lo, hi, st, fmt, _d in COLOR:
            self._slider(l, f"{sec}.{key}", name, lo, hi, st, fmt)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Réglages de la webcam (matériel)", "H2"))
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
        self.exp = LabeledSlider("Exposition (webcam)", 0, 1, s.get("hardware.exposure", 0.5), 0.01, "{:.2f}")
        self.exp.valueChanged.connect(lambda v: self._hw("exposure", v))
        l.addWidget(self.exp)
        self.awb = QCheckBox("Blancs automatiques (webcam)")
        self.awb.toggled.connect(lambda v: self._hw("auto_wb", v))
        l.addWidget(self.awb)
        self.wbt = LabeledSlider("Température (webcam)", 2800, 6500, s.get("hardware.wb_temperature", 4600), 50, "{:.0f} K")
        self.wbt.valueChanged.connect(lambda v: self._hw("wb_temperature", v))
        l.addWidget(self.wbt)
        br = QHBoxLayout()
        ra = QPushButton(icon("reset", size=16), " Tout en automatique")
        ra.setToolTip("Remet exposition, mise au point et blancs de la webcam en automatique")
        ra.clicked.connect(self._reset_hw)
        br.addWidget(ra)
        drv = QPushButton(icon("settings", size=16), " Pilote…")
        drv.setToolTip("Réglages avancés du fabricant (gain, contre-jour, anti-scintillement…)")
        drv.clicked.connect(ctx.pipeline.open_driver_settings)
        br.addWidget(drv)
        l.addLayout(br)
        sl.addWidget(c)

        rs = QPushButton(icon("reset", size=16), " Réinitialiser l'image")
        rs.clicked.connect(lambda: self._preset("natural", reset_light=True))
        sl.addWidget(rs)
        sl.addStretch()

        sc = QScrollArea()
        sc.setWidget(side)
        sc.setWidgetResizable(True)
        sc.setFixedWidth(370)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(sc)
        self.refresh()

    # ------------------------------------------------------------------
    def _slider(self, lay, key: str, name: str, lo, hi, st, fmt) -> None:
        sld = LabeledSlider(name, lo, hi, self.ctx.settings.get(key, 0), st, fmt)
        sld.valueChanged.connect(lambda v, k=key: self._set(k, v))
        self.sliders[key] = sld
        lay.addWidget(sld)

    def _set(self, key: str, value) -> None:
        self.ctx.set(key, value)
        if key.startswith(("enhance.", "color.")):
            self.ctx.set("enhance_preset", "custom")
            for b in self.pbtn.values():
                b.setChecked(False)

    def _preset(self, pid: str, reset_light: bool = False) -> None:
        _n, enh, col = PRESETS[pid]
        self.ctx.set("enhance", dict(enh))
        self.ctx.set("color", dict(col))
        self.ctx.set("enhance_preset", pid)
        if reset_light or pid == "raw":
            for sec, key, *_r, d in LIGHT + COLOR:
                if sec == "image":
                    self.ctx.set(f"image.{key}", d)
        self.refresh()

    def _compare(self, on: bool) -> None:
        self.ctx.pipeline.compare = on

    def _hw(self, key: str, value) -> None:
        self.ctx.set(f"hardware.{key}", value)
        cam = self.ctx.pipeline.camera
        if key in ("autofocus", "auto_exposure", "auto_wb"):
            cam.set_property(key, bool(value))
            if not value:
                other = {"autofocus": "focus", "auto_exposure": "exposure", "auto_wb": "wb_temperature"}[key]
                cam.set_property(other, float(self.ctx.settings.get(f"hardware.{other}", 0.5)))
        else:
            auto_key = {"focus": "autofocus", "exposure": "auto_exposure", "wb_temperature": "auto_wb"}[key]
            if self.ctx.settings.get(f"hardware.{auto_key}", True):
                self.ctx.settings.set(f"hardware.{auto_key}", False)
                self._sync_hw_checks()
            cam.set_property(key, float(value))

    def _reset_hw(self) -> None:
        self.ctx.pipeline.reset_camera_auto()
        self.ctx.changed()
        self.refresh()

    def _sync_hw_checks(self) -> None:
        s = self.ctx.settings
        for cb, key in ((self.af, "autofocus"), (self.ae, "auto_exposure"), (self.awb, "auto_wb")):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get(f"hardware.{key}", True)))
            cb.blockSignals(False)

    def refresh(self) -> None:
        s = self.ctx.settings
        for key, sld in self.sliders.items():
            if not sld.slider.isSliderDown():
                sld.set_value(s.get(key, 0))
        for cb, key in ((self.auto_light, "enhance.auto_light"), (self.auto_wb, "enhance.auto_wb")):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get(key, True)))
            cb.blockSignals(False)
        cur = s.get("enhance_preset", "natural")
        for pid, b in self.pbtn.items():
            b.setChecked(pid == cur)
        self._sync_hw_checks()
        self.focus.set_value(s.get("hardware.focus", 0.5))
        self.exp.set_value(s.get("hardware.exposure", 0.5))
        self.wbt.set_value(s.get("hardware.wb_temperature", 4600))
        self.update_caps()

    def update_caps(self) -> None:
        st = self.ctx.pipeline.camera.status
        caps = st.caps
        self.af.setEnabled(caps.autofocus)
        self.focus.setEnabled(caps.focus)
        self.ae.setEnabled(caps.auto_exposure)
        self.exp.setEnabled(caps.exposure)
        self.awb.setEnabled(caps.auto_wb)
        self.wbt.setEnabled(caps.white_balance)
        parts = []
        if caps.actual_width:
            parts.append(f"Flux : {caps.actual_width}×{caps.actual_height}"
                         + (f" {caps.fourcc}" if caps.fourcc else "") + (f" via {caps.backend}" if caps.backend else ""))
        missing = [n for n, ok in (("mise au point", caps.focus), ("exposition", caps.exposure),
                                   ("balance des blancs", caps.white_balance)) if not ok]
        if missing:
            parts.append("Non réglable sur cette webcam : " + ", ".join(missing) + ".")
        self.hw_info.setText("\n".join(parts))

    def on_frame(self, img, st) -> None:
        self.view.set_image(img)

    def on_event(self, kind: str, data) -> None:
        if kind == "camera" and data.state == "running":
            self.update_caps()
        elif kind == "settings_changed" and data in ("image", "adjust"):
            self.refresh()

    def hideEvent(self, e):
        # la comparaison ne concerne que cet écran
        if self.cmp.isChecked():
            self.cmp.setChecked(False)
        super().hideEvent(e)
