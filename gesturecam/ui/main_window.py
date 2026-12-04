"""Fenêtre principale GCamtools : fenêtre sans bordure, en-tête, barre latérale, écrans, plein écran."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainterPath, QPixmap, QRegion, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QProgressDialog, QPushButton,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from ..camera.devices import list_cameras
from ..core.paths import assets_dir
from ..tracking.hand_tracker import download_model, missing_models
from . import theme
from .app_context import AppContext
from .icons import icon, icon_pixmap
from .neon import NeonPanel
from .pages.about import AboutPage
from .pages.captures import CapturesPage
from .pages.effects import EffectsPage
from .pages.gestures import GesturesPage
from .pages.home import HomePage
from .pages.settings import SettingsPage
from .neon import WINDOW_RADIUS, Background
from .widgets import VideoView, label

log = logging.getLogger(__name__)

NAV = [("home", "Accueil"), ("wand", "Effets && Filtres"), ("hand", "Contrôle Gestes"), ("gallery", "Galerie"),
       ("grid", "Paramètres"), ("info", "À propos")]
EDGE = 6


class EdgeGrip(QWidget):
    """Poignée invisible de redimensionnement (fenêtre sans bordure)."""

    def __init__(self, parent, edges: Qt.Edges, cursor: Qt.CursorShape):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemResize(self.edges)


class Header(QWidget):
    """En-tête : logo, accroche, caméra connectée, boutons de fenêtre ; sert de poignée de déplacement."""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.setFixedHeight(122)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 10, 20, 8)
        lay.setSpacing(12)
        # emblème (objectif) + nom « GCamtools » + accroche, alignés et centrés verticalement
        emb = QLabel()
        pm = QPixmap(str(assets_dir() / "emblem.png"))
        if not pm.isNull():
            emb.setPixmap(pm.scaled(QSize(94, 94), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        emb.setFixedSize(96, 96)
        emb.setAlignment(Qt.AlignCenter)
        lay.addWidget(emb, 0, Qt.AlignVCenter)
        brand = QVBoxLayout()
        brand.setSpacing(2)
        brand.setContentsMargins(0, 0, 0, 0)
        word = QLabel()
        wp = QPixmap(str(assets_dir() / "wordmark.png"))
        if not wp.isNull():
            wp = wp.scaledToHeight(66, Qt.SmoothTransformation)
            word.setPixmap(wp)
            word.setFixedSize(wp.size())
        else:
            word.setText("GCamtools")
            word.setObjectName("H1")
        brand.addWidget(word)
        tag = label("Caméra intelligente • Effets avancés • Contrôle par gestes", "Tagline")
        # le « G » du logo commence après une petite marge lumineuse : on aligne l'accroche dessus
        tag.setContentsMargins(int(wp.width() * 0.05) if not wp.isNull() else 0, 0, 0, 0)
        brand.addWidget(tag)
        bw = QWidget()
        bw.setLayout(brand)
        lay.addWidget(bw, 0, Qt.AlignVCenter)
        lay.addStretch()
        self.toast = QLabel()
        self.toast.setStyleSheet("background: rgba(46,229,157,0.15); border: 1px solid rgba(46,229,157,0.7); "
                                 "border-radius: 14px; padding: 8px 16px; color: #aaffd8;")
        self.toast.hide()
        lay.addWidget(self.toast)
        lay.addSpacing(10)
        # pastille « Caméra connectée »
        self.cam = QPushButton()
        self.cam.setObjectName("CamPill")
        self.cam.setMinimumWidth(300)
        self.cam.setCursor(Qt.PointingHandCursor)
        cl = QHBoxLayout(self.cam)
        cl.setContentsMargins(18, 6, 16, 6)
        self.dot = QLabel()
        self.dot.setFixedSize(22, 22)
        cl.addWidget(self.dot)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        self.cam_title = label("Caméra…", "H3")
        self.cam_name = label("", "Muted")
        tv.addWidget(self.cam_title)
        tv.addWidget(self.cam_name)
        cl.addLayout(tv, 1)
        chev = QLabel()
        chev.setPixmap(icon_pixmap("chevron", "#cfe0ff", 18))
        cl.addWidget(chev)
        self.cam.clicked.connect(self._camera_menu)
        lay.addWidget(self.cam)
        lay.addSpacing(14)
        gear = QPushButton(icon("settings", "#ffffff", 26), "")
        gear.setObjectName("Gear")
        gear.setIconSize(QSize(26, 26))
        gear.setToolTip("Paramètres")
        gear.clicked.connect(lambda: win.go(4))
        lay.addWidget(gear)
        lay.addSpacing(6)
        for name, obj, fn, tip in (("minimize", "Win", win.showMinimized, "Réduire"),
                                   ("maximize", "Win", win.toggle_max, "Agrandir"),
                                   ("close", "WinClose", win.close, "Fermer")):
            b = QPushButton(icon(name, "#ffffff", 20), "")
            b.setObjectName(obj)
            b.setIconSize(QSize(20, 20))
            b.setToolTip(tip)
            b.clicked.connect(fn)
            lay.addWidget(b)
            if name == "maximize":
                self.max_btn = b
        self.set_camera("opening", "")

    def set_camera(self, state: str, name: str) -> None:
        col = {"running": QColor(46, 229, 157), "opening": QColor(255, 190, 60), "error": QColor(255, 59, 92)}.get(state, QColor(120, 130, 160))
        pm = QPixmap(44, 44)
        pm.fill(Qt.transparent)
        from PySide6.QtGui import QPainter

        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col.red(), col.green(), col.blue(), 70))
        p.drawEllipse(0, 0, 44, 44)
        p.setBrush(col)
        p.drawEllipse(9, 9, 26, 26)
        p.end()
        pm.setDevicePixelRatio(2.0)
        self.dot.setPixmap(pm)
        self.cam_title.setText({"running": "Caméra connectée", "opening": "Connexion…", "error": "Caméra indisponible"}.get(state, "Caméra arrêtée"))
        if name:
            self.cam_name.setText(name)

    def _camera_menu(self) -> None:
        menu = QMenu(self)
        try:
            cams = [d for d in list_cameras() if not d.is_virtual]
        except Exception:
            cams = []
        cur = int(self.win.ctx.settings.get("camera.index", 0))
        for d in cams or []:
            a = menu.addAction(("✓  " if d.index == cur else "     ") + d.name)
            a.triggered.connect(lambda _=False, i=d.index, n=d.name: self.win.choose_camera(i, n))
        if not cams:
            menu.addAction("Aucune webcam détectée").setEnabled(False)
        menu.addSeparator()
        menu.addAction("Réglages du pilote de la webcam…").triggered.connect(self.win.ctx.pipeline.open_driver_settings)
        menu.exec(self.cam.mapToGlobal(QPoint(0, self.cam.height() + 4)))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        self.win.toggle_max()


class Sidebar(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.setFixedWidth(300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 4, 6, 14)
        lay.setSpacing(4)
        nav = NeonPanel(margins=(16, 16, 16, 16))
        nl = nav.layout()
        nl.setSpacing(6)
        self.group = QButtonGroup(self)
        self.buttons: list[QPushButton] = []
        for i, (ic, name) in enumerate(NAV):
            b = QPushButton(icon(ic, "#cfe0ff", 24), "   " + name)
            b.setIconSize(QSize(24, 24))
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, i=i: win.go(i))
            self.group.addButton(b, i)
            self.buttons.append(b)
            nl.addWidget(b)
        # carte « webcam GCamtools » (à la place de l'offre Pro de la maquette)
        card = QWidget()
        card.setObjectName("VCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        card.setStyleSheet("QWidget#VCard { background: rgba(16,28,72,0.9); border: 1px solid rgba(110,130,255,0.55); "
                           "border-radius: 16px; }")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 14)
        hr = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icon_pixmap("broadcast", "#ffc83d", 26))
        hr.addWidget(ic)
        t = QLabel("Webcam GCamtools")
        t.setStyleSheet("color: #ffd45a; font-size: 18px;")
        hr.addWidget(t)
        hr.addStretch()
        cl.addLayout(hr)
        self.vcam_btn = QPushButton()
        self.vcam_btn.setObjectName("Primary")
        self.vcam_btn.setMinimumHeight(54)
        self.vcam_btn.setStyleSheet("font-size: 15px; padding: 6px 10px;")
        self.vcam_btn.clicked.connect(lambda: win.ctx.pipeline.set_virtual_camera(not win.ctx.pipeline.vcam.running))
        cl.addWidget(self.vcam_btn)
        nl.addSpacing(10)
        nl.addWidget(card)
        lay.addWidget(nav)
        lay.addStretch()
        # logo + statut (à la place de l'illustration de la maquette)
        brand = NeonPanel(margins=(14, 12, 14, 12))
        logo = QLabel()
        pm = QPixmap(str(assets_dir() / "logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToWidth(244, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        brand.layout().addWidget(logo)
        tag = QLabel("Révolutionnez votre webcam !")
        tag.setAlignment(Qt.AlignCenter)
        tag.setStyleSheet("font-size: 16px; color: white;")
        tag.setWordWrap(True)
        brand.layout().addWidget(tag)
        lay.addWidget(brand)
        self.status = QLabel()
        self.status.setStyleSheet("font-size: 15px; padding-left: 10px;")
        lay.addWidget(self.status)
        self.set_status("ready")
        self.set_vcam(False)

    def set_vcam(self, on: bool) -> None:
        self.vcam_btn.setText("✓  Active dans vos visios\nCliquer pour couper" if on else "Activer dans vos visios  ›")

    def set_status(self, state: str, text: str = "") -> None:
        col, msg = {"ready": ("#2ee59d", "Prêt à l'emploi !"), "warn": ("#ffb347", text), "error": ("#ff3b5c", text)}[state]
        self.status.setText(f"<span style='color:{col}; font-size:20px'>●</span>&nbsp; {msg}")


class FullscreenPreview(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Window)
        self.setWindowTitle("GCamtools — plein écran")
        self.setStyleSheet("background: black;")
        self.view = VideoView(self, radius=0, placeholder="")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)
        QShortcut(QKeySequence("Escape"), self, activated=self.close)
        QShortcut(QKeySequence("F11"), self, activated=self.close)

    def mouseDoubleClickEvent(self, e):
        self.close()


class MainWindow(QMainWindow):
    model_progress = Signal(float)
    model_done = Signal(str)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("GCamtools")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        ico = assets_dir() / "icon.png"
        self.setWindowIcon(QIcon(str(ico)) if ico.exists() else QIcon(icon_pixmap("camera", theme.ACCENT2, 64)))
        self.resize(1680, 960)
        self.setMinimumSize(1280, 780)

        bg = Background()
        self.bg = bg
        self.setCentralWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.header = Header(self)
        root.addWidget(self.header)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.sidebar = Sidebar(self)
        row.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        self.pages = [HomePage(ctx), EffectsPage(ctx), GesturesPage(ctx), CapturesPage(ctx), SettingsPage(ctx),
                      AboutPage(ctx)]
        for p in self.pages:
            self.stack.addWidget(p)
        row.addWidget(self.stack, 1)
        root.addLayout(row, 1)

        # poignées de redimensionnement
        self._grips = [
            EdgeGrip(bg, Qt.LeftEdge, Qt.SizeHorCursor), EdgeGrip(bg, Qt.RightEdge, Qt.SizeHorCursor),
            EdgeGrip(bg, Qt.TopEdge, Qt.SizeVerCursor), EdgeGrip(bg, Qt.BottomEdge, Qt.SizeVerCursor),
            EdgeGrip(bg, Qt.TopEdge | Qt.LeftEdge, Qt.SizeFDiagCursor),
            EdgeGrip(bg, Qt.BottomEdge | Qt.RightEdge, Qt.SizeFDiagCursor),
            EdgeGrip(bg, Qt.TopEdge | Qt.RightEdge, Qt.SizeBDiagCursor),
            EdgeGrip(bg, Qt.BottomEdge | Qt.LeftEdge, Qt.SizeBDiagCursor),
        ]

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
        self._toast_timer.timeout.connect(self.header.toast.hide)
        self._progress: QProgressDialog | None = None
        self._full: FullscreenPreview | None = None
        self._setup_tray()
        last = int(ctx.settings.get("ui.last_page", 0))
        self.go(last if 0 <= last < len(NAV) else 0)
        self._cam_name = ""
        QTimer.singleShot(400, self._check_model)
        self._size_timer = QTimer(self)
        self._size_timer.timeout.connect(self._sync_preview_size)
        self._size_timer.start(500)
        QTimer.singleShot(200, self._load_camera_name)

    # ------------------------------------------------------------ fenêtre
    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.centralWidget().width(), self.centralWidget().height()
        g = self._grips
        g[0].setGeometry(0, EDGE, EDGE, h - 2 * EDGE)
        g[1].setGeometry(w - EDGE, EDGE, EDGE, h - 2 * EDGE)
        g[2].setGeometry(EDGE, 0, w - 2 * EDGE, EDGE)
        g[3].setGeometry(EDGE, h - EDGE, w - 2 * EDGE, EDGE)
        g[4].setGeometry(0, 0, EDGE * 2, EDGE * 2)
        g[5].setGeometry(w - EDGE * 2, h - EDGE * 2, EDGE * 2, EDGE * 2)
        g[6].setGeometry(w - EDGE * 2, 0, EDGE * 2, EDGE * 2)
        g[7].setGeometry(0, h - EDGE * 2, EDGE * 2, EDGE * 2)
        for gr in g:
            gr.raise_()
        self._apply_shape()

    def _apply_shape(self) -> None:
        """Coins arrondis par masque de fenêtre (aucun coût à l'affichage, contrairement à une fenêtre
        transparente) ; sous Windows 11, on demande en plus à DWM d'adoucir les coins."""
        rounded = not (self.isMaximized() or self.isFullScreen())
        self.bg.set_rounded(rounded)
        if not rounded:
            self.clearMask()
            return
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), WINDOW_RADIUS, WINDOW_RADIUS)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        self._dwm_round()

    def _dwm_round(self) -> None:
        import sys

        if sys.platform != "win32" or getattr(self, "_dwm_done", False):
            return
        self._dwm_done = True
        try:
            import ctypes

            pref = ctypes.c_int(2)  # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass

    def changeEvent(self, e):
        super().changeEvent(e)
        if hasattr(self, "header"):
            self.header.max_btn.setIcon(icon("restore" if self.isMaximized() else "maximize", "#ffffff", 20))
            for gr in self._grips:
                gr.setVisible(not self.isMaximized())
            self._apply_shape()

    def toggle_max(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def go(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.sidebar.buttons[i].setChecked(True)
        self.ctx.settings.set("ui.last_page", i)

    def open_effects_tab(self, tab: int) -> None:
        self.go(1)
        self.pages[1].show_tab(tab)

    def refresh_all(self) -> None:
        for p in self.pages:
            if hasattr(p, "refresh"):
                p.refresh()

    def toast(self, text: str, ms: int = 2500) -> None:
        self.header.toast.setText(text)
        self.header.toast.show()
        self._toast_timer.start(ms)

    def choose_camera(self, index: int, name: str) -> None:
        self.ctx.set("camera.index", index)
        self._cam_name = name
        self.header.set_camera("opening", name)
        self.ctx.pipeline.restart_camera()

    def _load_camera_name(self) -> None:
        try:
            cur = int(self.ctx.settings.get("camera.index", 0))
            for d in list_cameras():
                if d.index == cur:
                    self._cam_name = d.name
            self.header.set_camera(self.ctx.pipeline.camera.status.state, self._cam_name or f"Caméra {cur}")
        except Exception:
            pass

    def _sync_preview_size(self) -> None:
        """Indique au pipeline la taille de l'aperçu affiché (il prépare l'image à cette taille)."""
        views = [v for v in self.findChildren(VideoView) if v.isVisible()]
        if self._full is not None and self._full.isVisible():
            views.append(self._full.view)
        if not views:
            return
        v = max(views, key=lambda x: x.width() * x.height())
        dpr = v.devicePixelRatioF()
        self.ctx.pipeline.preview_size = (int(v.width() * dpr), int(v.height() * dpr))

    def show_fullscreen_preview(self) -> None:
        if self._full is None:
            self._full = FullscreenPreview()
        self._full.showFullScreen()

    # ------------------------------------------------------------ flux & événements
    def _on_frame(self, img, st) -> None:
        try:
            self.stack.currentWidget().on_frame(img, st)
            if self._full is not None and self._full.isVisible():
                self._full.view.set_image(img)
            if self._tray:
                self._tray.setToolTip(f"GCamtools — {st.fps:.0f} i/s" + (" — REC" if st.recording else ""))
        finally:
            self.ctx.bridge.frame_consumed()

    def _on_event(self, kind: str, data) -> None:
        if kind == "settings_changed":
            self._pending_changes.add(str(data))
            if not self._change_timer.isActive():
                self._change_timer.start()
            return
        if kind == "camera":
            self.header.set_camera(data.state, self._cam_name or "")
            if data.state == "error":
                self.sidebar.set_status("error", "Caméra indisponible")
            elif data.state == "running":
                self.sidebar.set_status("ready")
        elif kind == "tracker_error":
            self.sidebar.set_status("warn", "Gestes indisponibles")
        elif kind == "vcam":
            ok, msg = data
            self.sidebar.set_vcam(ok)
            if not ok and "Aucune webcam virtuelle" in msg:
                QMessageBox.warning(self, "Webcam GCamtools", msg)
        elif kind == "photo":
            self.toast("📷  Photo enregistrée")
            self._notify("Photo enregistrée", str(data))
        elif kind == "record":
            on, path, err = data
            if err:
                QMessageBox.warning(self, "Enregistrement", f"Problème d'enregistrement : {err}")
            elif not on and path:
                self.toast("🎬  Vidéo enregistrée")
                self._notify("Vidéo enregistrée", str(path))
        elif kind == "privacy":
            self.toast("Caméra masquée — ouvrez la main pour la réactiver" if data else "Caméra réactivée", 2000)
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

    # ------------------------------------------------------------ modèles MediaPipe
    def _check_model(self) -> None:
        if missing_models():
            r = QMessageBox.question(
                self, "GCamtools",
                "Les modèles officiels MediaPipe (reconnaissance des mains ≈ 7,5 Mo, détourage pour le flou "
                "d'arrière-plan ≈ 0,3 Mo) ne sont pas encore installés.\n\nLes télécharger maintenant ? C'est le "
                "seul accès Internet de GCamtools ; aucune image n'est envoyée.")
            if r == QMessageBox.Yes:
                self.download_model()

    def download_model(self) -> None:
        self._progress = QProgressDialog("Téléchargement des modèles…", None, 0, 100, self)
        self._progress.setWindowTitle("GCamtools")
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
            QMessageBox.warning(self, "GCamtools", f"Téléchargement impossible : {err}")
        else:
            self.ctx.pipeline.tracker.reload()
            self.sidebar.set_status("ready")
            self.toast("Modèles installés")
            self.pages[4].refresh()

    # ------------------------------------------------------------ zone de notification
    def _setup_tray(self) -> None:
        self._tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu()
        for text, fn in (("Afficher GCamtools", self.show_normal), ("Prendre une photo", self.ctx.pipeline.take_photo),
                         ("Démarrer / arrêter l'enregistrement", self.ctx.pipeline.toggle_record),
                         ("Webcam GCamtools on/off", lambda: self.ctx.pipeline.set_virtual_camera(not self.ctx.pipeline.vcam.running)),
                         ("Masquer / réactiver la caméra", lambda: self.ctx.pipeline.set_privacy(not self.ctx.pipeline.privacy))):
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
            self._tray.showMessage("GCamtools", "GCamtools continue en arrière-plan (webcam active).",
                                   QSystemTrayIcon.Information, 2500)
            return
        self.ctx.settings.save()
        self.ctx.pipeline.stop()
        if self._full is not None:
            self._full.close()
        if self._tray:
            self._tray.hide()
        e.accept()
        QApplication.instance().quit()

