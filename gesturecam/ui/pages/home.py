"""ACCUEIL : aperçu, caméra, suivi, contrôles rapides, geste détecté, zoom et réglages en direct."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from ...animations.library import BUILTIN_BY_ID
from ...camera.devices import list_cameras
from ...filters.filters import FILTERS
from ..app_context import AppContext
from ..icons import icon
from ..widgets import LabeledSlider, ProgressRing, VideoView, card, label

QUICK_ANIMS = ["hearts", "fireworks", "confetti", "balloons", "light_wave", "particle_burst", "lightning", "festive"]


class HomePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        # ------------------------------------------------ colonne aperçu
        left = QVBoxLayout()
        left.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(label("Studio", "H1"))
        head.addStretch()
        self.res_chip = label("—", "Chip")
        head.addWidget(self.res_chip)
        left.addLayout(head)
        self.view = VideoView()
        left.addWidget(self.view, 1)

        bar_card, bar = card()
        row = QHBoxLayout()
        row.setSpacing(12)
        self.btn_photo = self._round("photo", "Prendre une photo (geste : signe V)")
        self.btn_photo.clicked.connect(ctx.pipeline.take_photo)
        self.btn_rec = self._round("record", "Démarrer / arrêter l'enregistrement (geste : shaka maintenu)", checkable=True)
        self.btn_rec.clicked.connect(lambda: ctx.pipeline.toggle_record())
        row.addWidget(self.btn_photo)
        row.addWidget(self.btn_rec)
        row.addSpacing(12)
        zo = QPushButton(icon("zoom_out"), "")
        zo.setToolTip("Dézoomer")
        zo.clicked.connect(lambda: ctx.pipeline.set_zoom(max(1.0, ctx.pipeline.viewport.target_zoom / 1.25)))
        row.addWidget(zo)
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setRange(100, 400)
        self.zoom.setToolTip("Zoom numérique")
        self.zoom.setMinimumWidth(140)
        self.zoom.sliderMoved.connect(lambda v: ctx.pipeline.set_zoom(v / 100))
        row.addWidget(self.zoom, 1)
        zi = QPushButton(icon("zoom_in"), "")
        zi.setToolTip("Zoomer")
        zi.clicked.connect(lambda: ctx.pipeline.set_zoom(ctx.pipeline.viewport.target_zoom * 1.25))
        row.addWidget(zi)
        self.zoom_lbl = label("×1.0", "Muted")
        self.zoom_lbl.setMinimumWidth(42)
        row.addWidget(self.zoom_lbl)
        rst = QPushButton(icon("reset"), " Recentrer")
        rst.setToolTip("Réinitialiser zoom et cadrage (geste : main ouverte maintenue)")
        rst.clicked.connect(ctx.pipeline.reset_zoom)
        row.addWidget(rst)
        row.addSpacing(12)
        self.btn_mirror = QPushButton(icon("mirror"), " Miroir")
        self.btn_mirror.setCheckable(True)
        self.btn_mirror.setChecked(bool(s.get("camera.mirror", True)))
        self.btn_mirror.toggled.connect(lambda v: ctx.set("camera.mirror", v))
        row.addWidget(self.btn_mirror)
        self.btn_vcam = QPushButton(icon("broadcast"), " Caméra virtuelle")
        self.btn_vcam.setObjectName("Primary")
        self.btn_vcam.setCheckable(True)
        self.btn_vcam.setToolTip("Envoie l'image finale (zoom, filtres, animations) aux autres logiciels")
        self.btn_vcam.clicked.connect(lambda on: ctx.pipeline.set_virtual_camera(on))
        row.addWidget(self.btn_vcam)
        bar.addLayout(row)
        left.addWidget(bar_card)
        root.addLayout(left, 1)

        # ------------------------------------------------ colonne de droite
        side = QWidget()
        side.setFixedWidth(330)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)

        c, l = card(hi=True)
        l.addWidget(label("Geste détecté", "Small"))
        g = QHBoxLayout()
        self.ring = ProgressRing(52)
        g.addWidget(self.ring)
        gv = QVBoxLayout()
        self.gesture_lbl = label("Aucune main", "H2")
        self.hands_lbl = label("—", "Small")
        gv.addWidget(self.gesture_lbl)
        gv.addWidget(self.hands_lbl)
        g.addLayout(gv, 1)
        l.addLayout(g)
        self.track = QCheckBox("Suivi des mains")
        self.track.setChecked(bool(s.get("tracking.enabled", True)))
        self.track.toggled.connect(lambda v: ctx.set("tracking.enabled", v))
        l.addWidget(self.track)
        self.track_status = label("", "Small", wrap=True)
        l.addWidget(self.track_status)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Caméra", "H2"))
        cr = QHBoxLayout()
        self.cam_combo = QComboBox()
        self.cam_combo.activated.connect(self._camera_chosen)
        cr.addWidget(self.cam_combo, 1)
        ref = QPushButton(icon("reset"), "")
        ref.setToolTip("Actualiser la liste des caméras")
        ref.clicked.connect(self.refresh_cameras)
        cr.addWidget(ref)
        l.addLayout(cr)
        self.cam_status = label("", "Small", wrap=True)
        l.addWidget(self.cam_status)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Réglages en direct", "H2"))
        self.filter_combo = QComboBox()
        for fid, name in FILTERS:
            self.filter_combo.addItem(name, fid)
        self.filter_combo.currentIndexChanged.connect(lambda _: ctx.set("image.filter", self.filter_combo.currentData()))
        l.addWidget(self.filter_combo)
        self.auto_light = QCheckBox("Lumière et couleurs automatiques")
        self.auto_light.setToolTip("Corrige automatiquement une image sombre et les couleurs (écran Image pour affiner)")
        self.auto_light.toggled.connect(self._auto_toggled)
        l.addWidget(self.auto_light)
        self.sliders = {}
        for key, name in (("brightness", "Luminosité"), ("contrast", "Contraste"), ("saturation", "Saturation")):
            sld = LabeledSlider(name, -100, 100, s.get(f"image.{key}", 0))
            sld.valueChanged.connect(lambda v, k=key: ctx.set(f"image.{k}", v))
            self.sliders[key] = sld
            l.addWidget(sld)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Animations express", "H2"))
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, aid in enumerate(QUICK_ANIMS):
            b = QPushButton(BUILTIN_BY_ID[aid].name)
            b.clicked.connect(lambda _=False, a=aid: ctx.pipeline.trigger_animation(a, (0.5, 0.55), {"force": True}))
            grid.addWidget(b, i // 2, i % 2)
        l.addLayout(grid)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Performances", "H2"))
        self.perf = label("—", "Small", wrap=True)
        l.addWidget(self.perf)
        sl.addWidget(c)
        sl.addStretch()

        sc = QScrollArea()
        sc.setWidget(side)
        sc.setWidgetResizable(True)
        sc.setFixedWidth(346)
        root.addWidget(sc)

        self.refresh_cameras()
        self.refresh()

    def _round(self, ic: str, tip: str, checkable: bool = False) -> QPushButton:
        b = QPushButton(icon(ic, size=24), "")
        b.setObjectName("Round")
        b.setToolTip(tip)
        b.setCheckable(checkable)
        return b

    # ------------------------------------------------------------------
    def refresh_cameras(self) -> None:
        self.cam_combo.blockSignals(True)
        self.cam_combo.clear()
        cur = int(self.ctx.settings.get("camera.index", 0))
        try:
            cams = list_cameras()
        except Exception:
            cams = []
        for d in cams:
            if d.is_virtual:
                continue  # évite de se filmer soi-même
            self.cam_combo.addItem(d.name, d.index)
        if self.cam_combo.count() == 0:
            self.cam_combo.addItem("Caméra 0", 0)
        i = self.cam_combo.findData(cur)
        self.cam_combo.setCurrentIndex(max(0, i))
        self.cam_combo.blockSignals(False)

    def _camera_chosen(self, _i: int) -> None:
        self.ctx.set("camera.index", int(self.cam_combo.currentData()))
        self.ctx.pipeline.restart_camera()

    def _auto_toggled(self, on: bool) -> None:
        self.ctx.set("enhance.auto_light", on)
        self.ctx.set("enhance.auto_wb", on)

    def refresh(self) -> None:
        s = self.ctx.settings
        self.auto_light.blockSignals(True)
        self.auto_light.setChecked(bool(s.get("enhance.auto_light", True)))
        self.auto_light.blockSignals(False)
        self.filter_combo.blockSignals(True)
        self.filter_combo.setCurrentIndex(max(0, self.filter_combo.findData(s.get("image.filter", "none"))))
        self.filter_combo.blockSignals(False)
        for k, sld in self.sliders.items():
            sld.set_value(s.get(f"image.{k}", 0))
        self.track.blockSignals(True)
        self.track.setChecked(bool(s.get("tracking.enabled", True)))
        self.track.blockSignals(False)
        self.btn_mirror.blockSignals(True)
        self.btn_mirror.setChecked(bool(s.get("camera.mirror", True)))
        self.btn_mirror.blockSignals(False)

    def on_frame(self, img, st) -> None:
        self.view.set_image(img)
        self.res_chip.setText(f"{img.width()}×{img.height()} · {st.fps:.0f} i/s")
        if not self.zoom.isSliderDown():
            self.zoom.blockSignals(True)
            self.zoom.setValue(int(st.zoom * 100))
            self.zoom.blockSignals(False)
        self.zoom_lbl.setText(f"×{st.zoom:.1f}")
        if st.gesture:
            self.gesture_lbl.setText(st.gesture_label)
        else:
            self.gesture_lbl.setText("Main détectée" if st.hands else "Aucune main")
        self.ring.set_value(st.progress if st.gesture else 0, st.progress >= 1)
        self.hands_lbl.setText(f"{st.hands} main(s) · analyse {st.infer_ms:.0f} ms")
        self.btn_rec.blockSignals(True)
        self.btn_rec.setChecked(st.recording)
        self.btn_rec.setIcon(icon("stop" if st.recording else "record", "#ff4d5e" if st.recording else "#e9ecf5", 24))
        self.btn_rec.blockSignals(False)
        self.btn_vcam.blockSignals(True)
        self.btn_vcam.setChecked(st.vcam)
        self.btn_vcam.blockSignals(False)
        self.perf.setText(
            f"Sortie : {st.fps:.0f} i/s · Caméra : {st.camera_fps:.0f} i/s\n"
            f"Traitement : {st.frame_ms:.1f} ms · Latence : {st.latency_ms:.0f} ms\n"
            f"Animations : {st.anim_ms:.1f} ms · {st.particles} particules"
            + ("\nDécodage parallèle actif" if st.decode_parallel else "")
            + ("\nMode allégé (haute définition)" if st.fast else "")
        )

    def on_event(self, kind: str, data) -> None:
        if kind == "camera":
            self.cam_status.setText(data.message)
            if data.state != "running":
                self.view.set_placeholder(data.message)
        elif kind == "tracker_error":
            self.track_status.setText("⚠ " + str(data))
        elif kind == "tracker_ok":
            self.track_status.setText("")
        elif kind == "settings_changed":
            self.refresh()
