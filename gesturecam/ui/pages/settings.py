"""PARAMÈTRES : caméra, résolution, fréquence, détection, performances, caméra virtuelle, préférences."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from ... import __version__
from ...camera.devices import list_cameras
from ...core import autostart
from ...core.paths import data_dir
from ...output.virtual_camera import BACKENDS
from ...tracking.hand_tracker import find_model
from ..app_context import AppContext
from ..icons import icon
from ..widgets import LabeledSlider, card, label

CAM_RES = [(640, 480), (960, 540), (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)]
OUT_RES = [(640, 360), (960, 540), (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)]
FPS = [15, 24, 30, 60]
PERF = [("quality", "Qualité maximale (PC puissant)"), ("balanced", "Équilibré (recommandé)"),
        ("eco", "Économie (PC modeste)")]


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.addWidget(label("Paramètres", "H1"))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setSpacing(16)
        grid.setContentsMargins(0, 8, 8, 8)
        sc.setWidget(body)
        outer.addWidget(sc, 1)

        # ---------------------------------------------------------------- caméra
        c, l = card()
        l.addWidget(label("Caméra", "H2"))
        f = QFormLayout()
        self.cam = QComboBox()
        f.addRow("Périphérique", self.cam)
        self.cres = QComboBox()
        for w, h in CAM_RES:
            self.cres.addItem(f"{w} × {h}" + {2160: "  (4K)", 1440: "  (2K)", 1080: "  (Full HD)"}.get(h, ""), f"{w}x{h}")
        f.addRow("Résolution de capture", self.cres)
        self.cfps = QComboBox()
        for x in FPS:
            self.cfps.addItem(f"{x} i/s", x)
        f.addRow("Fréquence d'images", self.cfps)
        self.api = QComboBox()
        self.api.addItem("DirectShow (recommandé, réglages matériels)", "dshow")
        self.api.addItem("Media Foundation (traitement d'image Windows)", "msmf")
        f.addRow("Pilote vidéo", self.api)
        self.fourcc = QComboBox()
        self.fourcc.addItem("MJPG (fluide, recommandé)", "MJPG")
        self.fourcc.addItem("YUY2 (non compressé, plus lent)", "YUY2")
        self.fourcc.addItem("Automatique", "auto")
        f.addRow("Format du flux", self.fourcc)
        l.addLayout(f)
        l.addWidget(label("Qualité : capturez à la résolution maximale de la webcam (jusqu'à 4K 60 i/s) ; en 4K le décodage "
                          "est réparti sur plusieurs cœurs. Zoom, Teams et Meet n'utilisent pas plus que le 1080p : une "
                          "capture 4K avec une sortie 1080p donne l'image la plus fine dans les visios.", "Small", wrap=True))
        self.mirror = QCheckBox("Image miroir (comme un reflet)")
        l.addWidget(self.mirror)
        r = QHBoxLayout()
        ap = QPushButton("Appliquer et redémarrer la caméra")
        ap.setObjectName("Primary")
        ap.clicked.connect(self._apply_camera)
        r.addWidget(ap)
        drv = QPushButton("Pilote…")
        drv.clicked.connect(ctx.pipeline.open_driver_settings)
        r.addWidget(drv)
        l.addLayout(r)
        grid.addWidget(c, 0, 0)

        # ---------------------------------------------------------------- sortie & caméra virtuelle
        c, l = card()
        l.addWidget(label("Sortie & caméra virtuelle", "H2"))
        f = QFormLayout()
        self.ores = QComboBox()
        for w, h in OUT_RES:
            self.ores.addItem(f"{w} × {h}" + {2160: "  (4K)", 1440: "  (2K)", 1080: "  (Full HD)"}.get(h, ""), f"{w}x{h}")
        f.addRow("Résolution de sortie", self.ores)
        self.ofps = QComboBox()
        for x in (24, 30, 60):
            self.ofps.addItem(f"{x} i/s", x)
        f.addRow("Images/s de sortie", self.ofps)
        self.backend = QComboBox()
        for k, v in BACKENDS.items():
            self.backend.addItem(v, k)
        f.addRow("Pilote", self.backend)
        self.vmax = QComboBox()
        self.vmax.addItem("1080p max (recommandé pour les visios)", 1080)
        self.vmax.addItem("720p max (connexion lente)", 720)
        self.vmax.addItem("Identique à la sortie (jusqu'à 4K)", 0)
        self.vmax.currentIndexChanged.connect(lambda _: ctx.set("virtual_camera.max_height", self.vmax.currentData()))
        f.addRow("Taille envoyée", self.vmax)
        l.addLayout(f)
        self.vc_start = QCheckBox("Activer la caméra virtuelle au démarrage")
        l.addWidget(self.vc_start)
        self.vc_hud = QCheckBox("Inclure l'indicateur de geste dans la sortie")
        l.addWidget(self.vc_hud)
        self.vc_status = label("Caméra virtuelle inactive", "Small", wrap=True)
        l.addWidget(self.vc_status)
        self.native_lbl = label("", "Small", wrap=True)
        l.addWidget(self.native_lbl)
        nr = QHBoxLayout()
        self.native_btn = QPushButton(icon("camera", size=16), " Installer la webcam GestureCam")
        self.native_btn.setToolTip("Ajoute à Windows une webcam nommée « GestureCam », visible dans tous les logiciels "
                                   "(droits administrateur demandés une seule fois)")
        self.native_btn.clicked.connect(self._install_native)
        nr.addWidget(self.native_btn)
        self.native_rm = QPushButton("Désinstaller")
        self.native_rm.clicked.connect(self._uninstall_native)
        nr.addWidget(self.native_rm)
        l.addLayout(nr)
        r = QHBoxLayout()
        ap = QPushButton("Appliquer la sortie")
        ap.clicked.connect(self._apply_output)
        r.addWidget(ap)
        self.vc_btn = QPushButton(icon("broadcast", size=16), " Démarrer")
        self.vc_btn.setObjectName("Primary")
        self.vc_btn.clicked.connect(lambda: ctx.pipeline.set_virtual_camera(not ctx.pipeline.vcam.running))
        r.addWidget(self.vc_btn)
        l.addLayout(r)
        l.addWidget(label("Dans Zoom, Teams, Discord, Meet, OBS ou votre navigateur, choisissez la webcam « GestureCam ». "
                          "Démarrez d'abord la caméra virtuelle ici, puis sélectionnez-la dans le logiciel.", "Small", wrap=True))
        grid.addWidget(c, 0, 1)

        # ---------------------------------------------------------------- détection
        c, l = card()
        l.addWidget(label("Détection des mains", "H2"))
        f = QFormLayout()
        self.maxh = QComboBox()
        self.maxh.addItem("Une main", 1)
        self.maxh.addItem("Deux mains", 2)
        f.addRow("Mains suivies", self.maxh)
        l.addLayout(f)
        self.det = LabeledSlider("Confiance de détection", 0.3, 0.9, s.get("tracking.detection_confidence", 0.6), 0.05, "{:.2f}")
        self.det.valueChanged.connect(lambda v: ctx.set("tracking.detection_confidence", v))
        l.addWidget(self.det)
        self.trk = LabeledSlider("Confiance de suivi", 0.3, 0.9, s.get("tracking.tracking_confidence", 0.5), 0.05, "{:.2f}")
        self.trk.valueChanged.connect(lambda v: ctx.set("tracking.tracking_confidence", v))
        l.addWidget(self.trk)
        self.sens = LabeledSlider("Sensibilité des gestes", 0.4, 2.0, s.get("gestures.sensitivity", 1.0), 0.05, "{:.2f}")
        self.sens.valueChanged.connect(lambda v: ctx.set("gestures.sensitivity", v))
        l.addWidget(self.sens)
        self.model = label("", "Small", wrap=True)
        l.addWidget(self.model)
        dlm = QPushButton(icon("import", size=16), " Télécharger / réparer le modèle")
        dlm.clicked.connect(lambda: self.window().download_model())
        l.addWidget(dlm)
        grid.addWidget(c, 1, 0)

        # ---------------------------------------------------------------- performances
        c, l = card()
        l.addWidget(label("Performances", "H2"))
        self.perf = QComboBox()
        for k, v in PERF:
            self.perf.addItem(v, k)
        self.perf.currentIndexChanged.connect(lambda _: ctx.set("performance.mode", self.perf.currentData()))
        l.addWidget(self.perf)
        l.addWidget(label("Économie : analyse des mains en 480 px, animations allégées, pas de flou lumineux. "
                          "Pour un PC modeste, choisissez aussi une capture 960×540 à 30 i/s.", "Small", wrap=True))
        self.maxp = LabeledSlider("Particules maximum à l'écran", 300, 4000, s.get("animations.max_particles", 1500), 100)
        self.maxp.valueChanged.connect(lambda v: ctx.set("animations.max_particles", int(v)))
        l.addWidget(self.maxp)
        l.addWidget(label("Zoom & cadrage", "H2"))
        self.zmax = LabeledSlider("Zoom maximum", 1.5, 8, s.get("viewport.max_zoom", 4), 0.5, "×{:.1f}")
        self.zmax.valueChanged.connect(lambda v: ctx.set("viewport.max_zoom", v))
        self.zspd = LabeledSlider("Vitesse du zoom", 0.2, 3, s.get("viewport.zoom_speed", 1), 0.1, "×{:.1f}")
        self.zspd.valueChanged.connect(lambda v: ctx.set("viewport.zoom_speed", v))
        self.pspd = LabeledSlider("Vitesse du déplacement", 0.2, 3, s.get("viewport.pan_speed", 1), 0.1, "×{:.1f}")
        self.pspd.valueChanged.connect(lambda v: ctx.set("viewport.pan_speed", v))
        self.vsm = LabeledSlider("Fluidité du cadrage", 0.05, 1, s.get("viewport.smoothing", 0.25), 0.05, "{:.2f}")
        self.vsm.valueChanged.connect(lambda v: ctx.set("viewport.smoothing", v))
        for w in (self.zmax, self.zspd, self.pspd, self.vsm):
            l.addWidget(w)
        grid.addWidget(c, 1, 1)

        # ---------------------------------------------------------------- préférences
        c, l = card()
        l.addWidget(label("Préférences", "H2"))
        self.auto = QCheckBox("Lancer GestureCam au démarrage de Windows")
        self.auto.setEnabled(autostart.supported())
        self.auto.toggled.connect(self._autostart)
        l.addWidget(self.auto)
        self.minimized = QCheckBox("Démarrer réduit dans la zone de notification")
        self.minimized.toggled.connect(lambda v: ctx.set("ui.start_minimized", v))
        l.addWidget(self.minimized)
        self.confirm = QCheckBox("Réduire dans la zone de notification au lieu de quitter")
        self.confirm.toggled.connect(lambda v: ctx.set("ui.confirm_quit", v))
        l.addWidget(self.confirm)
        rs = QPushButton(icon("reset", size=16), " Réinitialiser tous les paramètres")
        rs.setObjectName("Danger")
        rs.clicked.connect(self._reset_all)
        l.addWidget(rs)
        grid.addWidget(c, 2, 0)

        c, l = card()
        l.addWidget(label("Confidentialité", "H2"))
        l.addWidget(label(
            "Tout le traitement (vidéo, mains, gestes, animations) est effectué localement sur cet ordinateur. "
            "Aucune image ni vidéo n'est envoyée sur Internet et l'application ne contient aucune télémétrie. "
            "Le seul accès réseau possible est le téléchargement initial du modèle de main officiel MediaPipe.",
            "Muted", wrap=True))
        l.addWidget(label(f"GestureCam {__version__} · Données : {data_dir()}", "Small", wrap=True))
        grid.addWidget(c, 2, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        for cb, key in ((self.mirror, "camera.mirror"), (self.vc_start, "virtual_camera.start_on_launch"),
                        (self.vc_hud, "virtual_camera.include_hud")):
            cb.toggled.connect(lambda v, k=key: ctx.set(k, v))
        self.maxh.currentIndexChanged.connect(lambda _: ctx.set("tracking.max_hands", self.maxh.currentData()))
        self.backend.currentIndexChanged.connect(lambda _: ctx.set("virtual_camera.backend", self.backend.currentData()))
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        s = self.ctx.settings
        self.cam.clear()
        try:
            cams = list_cameras()
        except Exception:
            cams = []
        for d in cams:
            if not d.is_virtual:
                self.cam.addItem(d.name, d.index)
        if not self.cam.count():
            self.cam.addItem("Caméra 0", 0)
        self.cam.setCurrentIndex(max(0, self.cam.findData(s.get("camera.index", 0))))

        def sel(cb, val):
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, cb.findData(val)))
            cb.blockSignals(False)

        sel(self.cres, f'{s.get("camera.width")}x{s.get("camera.height")}')
        sel(self.cfps, s.get("camera.fps"))
        sel(self.ores, f'{s.get("output.width")}x{s.get("output.height")}')
        sel(self.ofps, s.get("output.fps"))
        sel(self.vmax, s.get("virtual_camera.max_height", 1080))
        sel(self.api, s.get("camera.api", "dshow"))
        sel(self.fourcc, s.get("camera.fourcc", "MJPG"))
        self._refresh_native()
        sel(self.backend, s.get("virtual_camera.backend", "auto"))
        sel(self.maxh, s.get("tracking.max_hands", 2))
        sel(self.perf, s.get("performance.mode", "balanced"))
        for cb, key in ((self.mirror, "camera.mirror"), (self.vc_start, "virtual_camera.start_on_launch"),
                        (self.vc_hud, "virtual_camera.include_hud"), (self.minimized, "ui.start_minimized"),
                        (self.confirm, "ui.confirm_quit")):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get(key)))
            cb.blockSignals(False)
        self.auto.blockSignals(True)
        self.auto.setChecked(autostart.is_enabled())
        self.auto.blockSignals(False)
        for w, key, d in ((self.det, "tracking.detection_confidence", 0.6), (self.trk, "tracking.tracking_confidence", 0.5),
                          (self.sens, "gestures.sensitivity", 1.0), (self.maxp, "animations.max_particles", 1500),
                          (self.zmax, "viewport.max_zoom", 4), (self.zspd, "viewport.zoom_speed", 1),
                          (self.pspd, "viewport.pan_speed", 1), (self.vsm, "viewport.smoothing", 0.25)):
            w.set_value(s.get(key, d))
        m = find_model()
        self.model.setText(f"Modèle : {m}" if m else "⚠ Modèle de main absent : cliquez ci-dessous pour le télécharger.")

    def _apply_camera(self) -> None:
        w, h = map(int, self.cres.currentData().split("x"))
        self.ctx.set("camera.index", int(self.cam.currentData()))
        self.ctx.set("camera.width", w)
        self.ctx.set("camera.height", h)
        self.ctx.set("camera.fps", int(self.cfps.currentData()))
        self.ctx.set("camera.api", self.api.currentData())
        self.ctx.set("camera.fourcc", self.fourcc.currentData())
        self.ctx.pipeline.restart_camera()

    def _apply_output(self) -> None:
        w, h = map(int, self.ores.currentData().split("x"))
        self.ctx.set("output.width", w)
        self.ctx.set("output.height", h)
        self.ctx.set("output.fps", int(self.ofps.currentData()))
        if self.ctx.pipeline.vcam.running:  # la caméra virtuelle doit être recréée à la nouvelle taille
            self.ctx.pipeline.set_virtual_camera(True)

    # ------------------------------------------------------------ webcam native
    def _refresh_native(self) -> None:
        from ...output import native_vcam as nv

        if not autostart.supported():
            self.native_lbl.setText("Webcam GestureCam native : disponible uniquement sous Windows.")
            self.native_btn.setEnabled(False)
            self.native_rm.setEnabled(False)
            return
        if nv.is_registered():
            self.native_lbl.setText("✔ Webcam « GestureCam » installée : elle apparaît dans tous vos logiciels.")
            self.native_btn.setText(" Réinstaller la webcam GestureCam")
            self.native_rm.setEnabled(True)
        else:
            self.native_lbl.setText("Webcam « GestureCam » non installée. Installez-la pour que tous les logiciels "
                                    "la reconnaissent sous ce nom.")
            self.native_btn.setText(" Installer la webcam GestureCam")
            self.native_rm.setEnabled(False)

    def _install_native(self) -> None:
        from PySide6.QtWidgets import QApplication

        from ...output import native_vcam as nv

        if nv.dll_path("x64") is None:
            r = QMessageBox.question(self, "GestureCam", "Le pilote de la webcam GestureCam n'est pas présent dans cette "
                                     "installation. Le télécharger depuis la page GitHub de GestureCam ?")
            if r != QMessageBox.Yes:
                return
            try:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                nv.download_driver()
            except Exception as e:
                QMessageBox.warning(self, "GestureCam", f"Téléchargement impossible : {e}")
                return
            finally:
                QApplication.restoreOverrideCursor()
        was_running = self.ctx.pipeline.vcam.running
        self.ctx.pipeline.set_virtual_camera(False)
        ok = False
        try:
            ok = nv.install()
        except Exception as e:
            QMessageBox.warning(self, "GestureCam", f"Installation impossible : {e}")
        if ok:
            self.ctx.set("virtual_camera.backend", "auto")
            QMessageBox.information(self, "GestureCam", "La webcam « GestureCam » est installée.\n\n"
                                    "Démarrez la caméra virtuelle, puis choisissez « GestureCam » dans Zoom, Teams, "
                                    "Discord, Meet… (redémarrez ces logiciels s'ils étaient ouverts).")
            self.ctx.pipeline.set_virtual_camera(True)
        else:
            if was_running:
                self.ctx.pipeline.set_virtual_camera(True)
            if not nv.is_registered():
                QMessageBox.warning(self, "GestureCam", "L'installation a été annulée ou a échoué "
                                    "(l'autorisation administrateur est nécessaire).")
        self.refresh()

    def _uninstall_native(self) -> None:
        from ...output import native_vcam as nv

        if QMessageBox.question(self, "GestureCam", "Retirer la webcam « GestureCam » de Windows ?") != QMessageBox.Yes:
            return
        self.ctx.pipeline.set_virtual_camera(False)
        nv.uninstall()
        self.refresh()

    def _autostart(self, on: bool) -> None:
        if not autostart.set_enabled(on):
            QMessageBox.warning(self, "GestureCam", "Impossible de modifier le démarrage automatique.")
        self.ctx.set("ui.autostart", on)

    def _reset_all(self) -> None:
        if QMessageBox.question(self, "GestureCam", "Réinitialiser tous les paramètres (gestes, animations, filtres…) ?") \
                != QMessageBox.Yes:
            return
        self.ctx.settings.reset()
        self.ctx.settings.save()
        self.window().refresh_all()
        self.ctx.pipeline.restart_camera()

    def on_frame(self, img, st) -> None:
        pass

    def on_event(self, kind: str, data) -> None:
        if kind == "vcam":
            ok, msg = data
            self.vc_status.setText(("✔ " if ok else "") + msg)
            self.vc_btn.setText(" Arrêter" if ok else " Démarrer")
