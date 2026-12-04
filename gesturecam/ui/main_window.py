"""Fenêtre principale : barre latérale, barre d'état, écrans, zone de notification."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QProgressDialog, QPushButton,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from .. import __version__
from ..core.paths import assets_dir
from ..tracking.hand_tracker import download_model, find_model
from . import theme
from .app_context import AppContext
from .icons import icon, icon_pixmap
from .pages.animations import AnimationsPage
from .pages.captures import CapturesPage
from .pages.filters import FiltersPage
from .pages.gestures import GesturesPage
from .pages.home import HomePage
from .pages.image import ImagePage
from .pages.settings import SettingsPage
from .widgets import label

log = logging.getLogger(__name__)

NAV = [("home", "Accueil"), ("hand", "Gestes"), ("sparkles", "Animations"), ("camera", "Image"),
       ("filters", "Filtres"), ("gallery", "Captures"), ("settings", "Paramètres")]


class MainWindow(QMainWindow):
    model_progress = Signal(float)
    model_done = Signal(str)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("GestureCam")
        ico = assets_dir() / "icon.png"
        self.setWindowIcon(QIcon(str(ico)) if ico.exists() else QIcon(icon_pixmap("hand", theme.ACCENT, 64)))
        self.resize(1440, 880)
        self.setMinimumSize(1100, 680)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ---------------------------------------------------- barre latérale
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(214)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.setSpacing(6)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon_pixmap("hand", theme.ACCENT2, 30))
        brand.addWidget(logo)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        t = QLabel("GESTURE<span style='color:#00d4ff'>CAM</span>")
        t.setObjectName("Logo")
        bt.addWidget(t)
        bt.addWidget(label("STUDIO GESTUEL", "LogoSub"))
        brand.addLayout(bt)
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(22)
        self.nav = QButtonGroup(self)
        self.nav_buttons: list[QPushButton] = []
        for i, (ic, name) in enumerate(NAV):
            b = QPushButton(icon(ic, theme.MUTED, 18), "  " + name)
            b.setIconSize(QSize(18, 18))
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, i=i: self.go(i))
            self.nav.addButton(b, i)
            self.nav_buttons.append(b)
            sl.addWidget(b)
        sl.addStretch()
        self.side_gesture = label("", "Small", wrap=True)
        sl.addWidget(self.side_gesture)
        sl.addWidget(label(f"v{__version__} · 100 % local", "Small"))
        lay.addWidget(side)

        # ---------------------------------------------------- contenu
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        top = QWidget()
        top.setFixedHeight(48)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(22, 10, 22, 0)
        tl.setSpacing(8)
        self.chip_cam = label("Caméra…", "Chip")
        self.chip_track = label("Mains…", "Chip")
        self.chip_vcam = label("Caméra virtuelle : off", "Chip")
        self.chip_rec = label("REC", "ChipRec")
        self.chip_rec.hide()
        self.chip_profile = label("", "Chip")
        for w in (self.chip_cam, self.chip_track, self.chip_vcam, self.chip_rec):
            tl.addWidget(w)
        tl.addStretch()
        self.toast_lbl = label("", "ChipOn")
        self.toast_lbl.hide()
        tl.addWidget(self.toast_lbl)
        tl.addWidget(self.chip_profile)
        main.addWidget(top)

        self.stack = QStackedWidget()
        self.pages = [HomePage(ctx), GesturesPage(ctx), AnimationsPage(ctx), ImagePage(ctx), FiltersPage(ctx),
                      CapturesPage(ctx), SettingsPage(ctx)]
        for p in self.pages:
            self.stack.addWidget(p)
        main.addWidget(self.stack, 1)
        lay.addLayout(main, 1)

        # ---------------------------------------------------- signaux
        ctx.bridge.frame.connect(self._on_frame)
        ctx.bridge.event.connect(self._on_event)
        self.model_progress.connect(self._model_progress)
        self.model_done.connect(self._model_done)
        self._pending_changes: set[str] = set()
        self._change_timer = QTimer(self)
        self._change_timer.setSingleShot(True)
        self._change_timer.setInterval(150)
        self._change_timer.timeout.connect(self._flush_changes)
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast_lbl.hide)
        self._progress: QProgressDialog | None = None
        self._setup_tray()
        self.go(int(ctx.settings.get("ui.last_page", 0)) if 0 <= int(ctx.settings.get("ui.last_page", 0)) < len(NAV) else 0)
        self._update_profile_chip()
        QTimer.singleShot(400, self._check_model)

    # ------------------------------------------------------------ navigation
    def go(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.nav_buttons[i].setChecked(True)
        for j, (ic, _n) in enumerate(NAV):
            self.nav_buttons[j].setIcon(icon(ic, "#ffffff" if j == i else theme.MUTED, 18))
        self.ctx.settings.set("ui.last_page", i)

    def refresh_all(self) -> None:
        for p in self.pages:
            if hasattr(p, "refresh"):
                p.refresh()
        self._update_profile_chip()

    def toast(self, text: str, ms: int = 2500) -> None:
        self.toast_lbl.setText(text)
        self.toast_lbl.show()
        self._toast_timer.start(ms)

    def _update_profile_chip(self) -> None:
        self.chip_profile.setText("Profil : " + self.ctx.settings.get("active_profile", "Par défaut"))

    # ------------------------------------------------------------ flux & événements
    def _on_frame(self, img, st) -> None:
        try:
            page = self.stack.currentWidget()
            page.on_frame(img, st)
            if st.gesture:
                self.side_gesture.setText(f"✋ {st.gesture_label}")
            else:
                self.side_gesture.setText("")
            self.chip_rec.setVisible(st.recording)
            if st.recording:
                t = int(st.rec_time)
                self.chip_rec.setText(f"● REC {t // 60:02d}:{t % 60:02d}")
            if self._tray:
                self._tray.setToolTip(f"GestureCam — {st.fps:.0f} i/s" + (" — REC" if st.recording else ""))
        finally:
            self.ctx.bridge.frame_consumed()

    def _on_event(self, kind: str, data) -> None:
        if kind == "settings_changed":
            self._pending_changes.add(str(data))
            if not self._change_timer.isActive():
                self._change_timer.start()
            return
        if kind == "camera":
            obj = "ChipOn" if data.state == "running" else ("ChipWarn" if data.state == "error" else "Chip")
            text = {"running": "Caméra : active", "opening": "Caméra : ouverture…", "error": "Caméra : erreur",
                    "stopped": "Caméra : arrêtée"}.get(data.state, data.state)
            self._chip(self.chip_cam, text, obj)
        elif kind == "tracker_error":
            self._chip(self.chip_track, "Suivi des mains : indisponible", "ChipWarn")
        elif kind == "vcam":
            ok, msg = data
            self._chip(self.chip_vcam, "Caméra virtuelle : on" if ok else "Caméra virtuelle : off", "ChipOn" if ok else "Chip")
            if not ok and "Aucune webcam virtuelle" in msg:
                QMessageBox.warning(self, "Caméra virtuelle", msg)
        elif kind == "photo":
            self.toast("Photo enregistrée")
            self._notify("Photo enregistrée", str(data))
        elif kind == "record":
            on, path, err = data
            if err:
                QMessageBox.warning(self, "Enregistrement", f"Problème d'enregistrement : {err}")
            elif not on and path:
                self.toast("Vidéo enregistrée")
                self._notify("Vidéo enregistrée", str(path))
        elif kind == "learning_done":
            self.toast("Geste appris !" if data else "Apprentissage échoué")
        elif kind == "calibration_done":
            self.toast("Calibration réussie" if data else "Calibration incomplète")
        elif kind == "error":
            self.toast(str(data), 4000)
        for p in self.pages:
            try:
                p.on_event(kind, data)
            except Exception:
                log.exception("on_event %s", type(p).__name__)
        if self.ctx.pipeline.tracker.ready and self.chip_track.text() != "Suivi des mains : actif":
            self._chip(self.chip_track, "Suivi des mains : actif", "ChipOn")

    def _flush_changes(self) -> None:
        kinds, self._pending_changes = self._pending_changes, set()
        self.ctx.settings.touch()
        self.ctx._save_timer.start()
        for k in kinds:
            for p in self.pages:
                try:
                    p.on_event("settings_changed", k)
                except Exception:
                    log.exception("refresh %s", type(p).__name__)

    @staticmethod
    def _chip(lbl: QLabel, text: str, obj: str) -> None:
        lbl.setText(text)
        if lbl.objectName() != obj:
            lbl.setObjectName(obj)
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    # ------------------------------------------------------------ modèle MediaPipe
    def _check_model(self) -> None:
        if find_model() is None:
            r = QMessageBox.question(
                self, "Modèle de reconnaissance des mains",
                "Le modèle officiel MediaPipe de reconnaissance des mains (≈ 7,5 Mo) n'est pas encore installé.\n\n"
                "Le télécharger maintenant ? C'est le seul accès Internet de GestureCam ; "
                "aucune image n'est envoyée.")
            if r == QMessageBox.Yes:
                self.download_model()
        else:
            self._chip(self.chip_track, "Suivi des mains : chargement…", "Chip")

    def download_model(self) -> None:
        self._progress = QProgressDialog("Téléchargement du modèle de main…", None, 0, 100, self)
        self._progress.setWindowTitle("GestureCam")
        self._progress.setWindowModality(Qt.WindowModal)
        self._progress.show()

        def work():
            try:
                download_model(lambda f: self.model_progress.emit(f))
                self.model_done.emit("")
            except Exception as e:
                self.model_done.emit(str(e))

        threading.Thread(target=work, daemon=True).start()

    def _model_progress(self, f: float) -> None:
        if self._progress:
            self._progress.setValue(int(f * 100))

    def _model_done(self, err: str) -> None:
        if self._progress:
            self._progress.close()
            self._progress = None
        if err:
            QMessageBox.warning(self, "GestureCam",
                                f"Téléchargement impossible : {err}\n\nVous pouvez placer manuellement le fichier "
                                "hand_landmarker.task dans le dossier « models » des données de l'application.")
        else:
            self.ctx.pipeline.tracker.reload()
            self.toast("Modèle installé")
            self.pages[-1].refresh()

    # ------------------------------------------------------------ zone de notification
    def _setup_tray(self) -> None:
        self._tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu()
        for text, fn in (("Afficher GestureCam", self.show_normal), ("Prendre une photo", self.ctx.pipeline.take_photo),
                         ("Démarrer/arrêter l'enregistrement", self.ctx.pipeline.toggle_record),
                         ("Caméra virtuelle on/off", lambda: self.ctx.pipeline.set_virtual_camera(not self.ctx.pipeline.vcam.running))):
            a = QAction(text, menu)
            a.triggered.connect(fn)
            menu.addAction(a)
        menu.addSeparator()
        q = QAction("Quitter", menu)
        q.triggered.connect(self.quit)
        menu.addAction(q)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.Trigger else None)
        tray.show()
        self._tray = tray
        self._tray_menu = menu

    def _notify(self, title: str, msg: str) -> None:
        if self._tray and not self.isVisible():
            self._tray.showMessage(title, msg, QSystemTrayIcon.Information, 2500)

    def show_normal(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self) -> None:
        self._quitting = True
        self.close()

    def closeEvent(self, e) -> None:
        if self.ctx.settings.get("ui.confirm_quit") and self._tray and not getattr(self, "_quitting", False):
            e.ignore()
            self.hide()
            self._tray.showMessage("GestureCam", "GestureCam continue en arrière-plan (caméra virtuelle active).",
                                   QSystemTrayIcon.Information, 2500)
            return
        self.ctx.settings.save()
        self.ctx.pipeline.stop()
        if self._tray:
            self._tray.hide()
        e.accept()
        QApplication.instance().quit()
