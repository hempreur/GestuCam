"""ACCUEIL : aperçu, contrôle par gestes, filtres vidéo et réglages rapides."""
from __future__ import annotations

import cv2
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from ...filters.filters import FILTERS, ImageProcessor
from ..app_context import AppContext
from ..icons import icon, icon_pixmap
from ..neon import Badge, FilterCard, HandHologram, NeonPanel, RoundIcon, ToggleSwitch
from ..widgets import VideoView, bgr_to_qimage, label

# geste -> (icône, titre, sous-titre)
GESTURE_ROWS = [
    ("PINCH", "plus", "Zoom +", "Pincez le pouce et l'index"),
    ("SPREAD", "minus", "Zoom −", "Écartez le pouce et l'index"),
    ("FIST", "cam_off", "Caméra masquée", "Fermez le poing · ouvrez la main pour revenir"),
    ("THREE", "three", "Filtre suivant", "Montrez trois doigts"),
]

QUALITY = [  # libellé, (largeur, hauteur, i/s)
    ("720p 30FPS · léger", (1280, 720, 30)),
    ("1080p 30FPS · visio (recommandé)", (1920, 1080, 30)),
    ("1080p 60FPS · lourd", (1920, 1080, 60)),
    ("1440p 60FPS · très lourd", (2560, 1440, 60)),
    ("4K 30FPS · enregistrement", (3840, 2160, 30)),
    ("4K 60FPS · très lourd", (3840, 2160, 60)),
]
RENDER = [("Auto", "balanced"), ("Qualité", "quality"), ("Économie", "eco")]


def reference_scene(w: int = 240, h: int = 136):
    """Image de référence fixe (coucher de soleil, montagnes, palmiers) pour les vignettes de filtres."""
    import numpy as np

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = yy / h
    sky = np.dstack([90 + 120 * v, 60 + 90 * v, 120 + 130 * (1 - v) ** 0.5])  # BGR : violet -> orangé
    img = sky.clip(0, 255).astype(np.uint8)
    cv2.circle(img, (int(w * 0.62), int(h * 0.52)), int(h * 0.2), (90, 200, 255), -1, cv2.LINE_AA)
    cv2.circle(img, (int(w * 0.62), int(h * 0.52)), int(h * 0.26), (110, 190, 255), 2, cv2.LINE_AA)
    mount = np.array([[0, h * 0.7], [w * 0.18, h * 0.48], [w * 0.33, h * 0.62], [w * 0.5, h * 0.44], [w * 0.7, h * 0.64],
                      [w * 0.86, h * 0.5], [w, h * 0.66], [w, h], [0, h]], np.int32)
    cv2.fillPoly(img, [mount], (90, 40, 70), cv2.LINE_AA)
    water = img[int(h * 0.74):, :].astype(np.float32)
    water[:] = water * 0.4 + np.array([120, 70, 60], np.float32) * 0.6
    img[int(h * 0.74):, :] = water.astype(np.uint8)
    for k in range(5):
        y = int(h * (0.79 + k * 0.04))
        cv2.line(img, (int(w * 0.52), y), (int(w * 0.72), y), (120, 200, 255), 1, cv2.LINE_AA)
    for bx, sc in ((0.12, 1.0), (0.9, 0.85)):  # palmiers
        x0, y0 = int(w * bx), h
        top = (x0 + int(8 * sc), int(h * (0.35 + (1 - sc) * 0.3)))
        cv2.line(img, (x0, y0), top, (40, 20, 30), max(2, int(4 * sc)), cv2.LINE_AA)
        for a in (-2.6, -2.0, -1.2, -0.6, 0.2, 0.7):
            import math
            end = (int(top[0] + math.cos(a) * 34 * sc), int(top[1] + math.sin(a) * 22 * sc + 10 * sc))
            cv2.line(img, top, end, (40, 20, 30), max(2, int(3 * sc)), cv2.LINE_AA)
    return img


class RoundButton(QPushButton):
    """Bouton rond translucide posé sur l'aperçu ; variante « record » rouge."""

    def __init__(self, ic: str, size: int = 56, record: bool = False, tip: str = "", parent=None):
        super().__init__(parent)
        self.ic, self.record = ic, record
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setObjectName("Ghost")
        self.active = False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        if self.record:
            p.setPen(QColor(255, 255, 255, 230))
            p.setBrush(QColor(12,12,12, 200))
            p.drawEllipse(r)
            inner = r.adjusted(7, 7, -7, -7)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 40, 70) if not self.isDown() else QColor(220, 20, 50))
            if self.active:  # en cours d'enregistrement : carré
                q = inner.adjusted(inner.width() * 0.22, inner.height() * 0.22, -inner.width() * 0.22, -inner.height() * 0.22)
                p.drawRoundedRect(q, 6, 6)
            else:
                p.drawEllipse(inner)
            return
        p.setPen(QColor(150, 190, 255, 190) if not self.active else QColor(90, 230, 160))
        p.setBrush(QColor(12,12,12, 190) if not self.underMouse() else QColor(30, 60, 140, 220))
        p.drawEllipse(r)
        pm = icon_pixmap(self.ic, "#9dffcf" if self.active else "#ffffff", int(self.width() * 0.42))
        s = pm.deviceIndependentSize()
        p.drawPixmap(QPointF(r.center().x() - s.width() / 2, r.center().y() - s.height() / 2), pm)


class PreviewArea(QWidget):
    """Aperçu vidéo + pastilles et commandes superposées."""

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.view = VideoView(self, radius=16)
        self.rec = Badge("LIVE", parent=self)
        self.rec.set_dot(QColor(46, 229, 157))
        self.res = Badge("—", parent=self)
        self.btn_photo = RoundButton("photo", 56, tip="Prendre une photo", parent=self)
        self.btn_rec = RoundButton("record", 76, record=True, tip="Démarrer / arrêter l'enregistrement", parent=self)
        self.btn_vcam = RoundButton("broadcast", 56, tip="Webcam GCamtools : activer / couper (Zoom, Teams, Discord…)", parent=self)
        self.btn_full = RoundButton("fullscreen", 46, tip="Plein écran (Échap pour quitter)", parent=self)
        self.btn_photo.clicked.connect(ctx.pipeline.take_photo)
        self.btn_rec.clicked.connect(ctx.pipeline.toggle_record)
        self.btn_vcam.clicked.connect(lambda: ctx.pipeline.set_virtual_camera(not ctx.pipeline.vcam.running))

    def resizeEvent(self, e):
        w, h = self.width(), self.height()
        self.view.setGeometry(0, 0, w, h)
        self.rec.adjustSize()
        self.rec.move(18, 16)
        self.res.adjustSize()
        self.res.move(w - self.res.width() - 18, 16)
        y = h - 96
        cx = w // 2
        self.btn_rec.move(cx - 38, y)
        self.btn_photo.move(cx - 38 - 20 - 56, y + 10)
        self.btn_vcam.move(cx + 38 + 20, y + 10)
        self.btn_full.move(w - 46 - 18, h - 46 - 18)
        super().resizeEvent(e)


class HomePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.proc = ImageProcessor()
        s = ctx.settings
        root = QGridLayout(self)
        root.setContentsMargins(4, 0, 14, 10)
        root.setHorizontalSpacing(6)
        root.setVerticalSpacing(4)

        # ------------------------------------------------------------ aperçu
        pv = NeonPanel(margins=(14, 14, 14, 14), strong=True)
        self.preview = PreviewArea(ctx)
        pv.layout().addWidget(self.preview)
        self.preview.btn_full.clicked.connect(lambda: self.window().show_fullscreen_preview())
        root.addWidget(pv, 0, 0)

        # ------------------------------------------------------------ contrôle par gestes
        gp = NeonPanel(margins=(24, 20, 24, 20))
        gp.setFixedWidth(470)
        gl = gp.layout()
        hr = QHBoxLayout()
        hic = QLabel()
        hic.setPixmap(icon_pixmap("hand", "#ffffff", 30))
        hr.addWidget(hic)
        hr.addWidget(label("Contrôle par Gestes", "H2"))
        hr.addStretch()
        self.g_state = label("Activé", "H3")
        hr.addWidget(self.g_state)
        self.g_toggle = ToggleSwitch(bool(s.get("tracking.enabled", True)))
        self.g_toggle.toggled.connect(self._toggle_tracking)
        hr.addWidget(self.g_toggle)
        gl.addLayout(hr)
        gl.addWidget(label("Utilisez vos mains pour contrôler votre caméra !", "Tagline"))
        body = QHBoxLayout()
        body.setSpacing(16)
        self.holo = HandHologram()
        body.addWidget(self.holo, 5)
        rows = QVBoxLayout()
        rows.setSpacing(12)
        self.g_icons: dict[str, RoundIcon] = {}
        for gid, ic, title, sub in GESTURE_ROWS:
            r = QHBoxLayout()
            ri = RoundIcon(icon_pixmap(ic, "#ffffff", 22), 50)
            self.g_icons[gid] = ri
            r.addWidget(ri)
            tv = QVBoxLayout()
            tv.setSpacing(0)
            tv.addWidget(label(title, "H3"))
            tv.addWidget(label(sub, "Small", wrap=True))
            r.addLayout(tv, 1)
            rows.addLayout(r)
        rows.addStretch()
        body.addLayout(rows, 6)
        gl.addLayout(body, 1)
        sr = QHBoxLayout()
        sr.addWidget(label("Sensibilité", "H3"))
        self.sens = QSlider(Qt.Horizontal)
        self.sens.setRange(0, 100)
        self.sens.valueChanged.connect(self._sens_changed)
        sr.addWidget(self.sens, 1)
        self.sens_lbl = QLabel("70%")
        self.sens_lbl.setFixedWidth(64)
        self.sens_lbl.setAlignment(Qt.AlignCenter)
        self.sens_lbl.setStyleSheet("background: rgba(14,14,14,0.95); border: 1px solid rgba(70,140,255,0.5); border-radius: 10px; padding: 6px;")
        sr.addWidget(self.sens_lbl)
        gl.addLayout(sr)
        adv = QPushButton(icon("settings", size=20), "   Paramètres avancés")
        adv.setMinimumHeight(52)
        adv.setStyleSheet("font-size: 16px; text-align: center;")
        adv.clicked.connect(lambda: self.window().go(2))
        gl.addWidget(adv)
        root.addWidget(gp, 0, 1)

        # ------------------------------------------------------------ filtres vidéo
        fp = NeonPanel(margins=(22, 16, 22, 14))
        fl = fp.layout()
        fh = QHBoxLayout()
        wic = QLabel()
        wic.setPixmap(icon_pixmap("wand", "#7fd4ff", 28))
        fh.addWidget(wic)
        fh.addWidget(label("Filtres vidéo", "H2"))
        fh.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Rechercher un filtre…")
        self.search.addAction(icon("search", "#9fb4e0", 16), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._filter_cards)
        fh.addWidget(self.search)
        self.fav = QPushButton(icon("star_fill", "#ffc83d", 18), " Favoris")
        self.fav.setCheckable(True)
        self.fav.setStyleSheet("QPushButton { border-radius: 18px; padding: 8px 16px; } "
                               "QPushButton:checked { background: rgba(255,200,60,0.22); border-color: #ffc83d; }")
        self.fav.toggled.connect(self._filter_cards)
        fh.addWidget(self.fav)
        fl.addLayout(fh)
        strip = QWidget()
        self.cards_lay = QHBoxLayout(strip)
        self.cards_lay.setContentsMargins(0, 0, 0, 0)
        self.cards_lay.setSpacing(6)
        self.cards: dict[str, FilterCard] = {}
        for fid, name in FILTERS:
            c = FilterCard(fid, "Aucun filtre" if fid == "none" else name)
            c.clicked.connect(self._choose_filter)
            c.favorite_toggled.connect(self._toggle_favorite)
            self.cards[fid] = c
            self.cards_lay.addWidget(c)
        self.cards_lay.addStretch()
        sc = QScrollArea()
        sc.setWidget(strip)
        sc.setWidgetResizable(True)
        sc.setFixedHeight(146)
        sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        fl.addWidget(sc)
        root.addWidget(fp, 1, 0)

        # ------------------------------------------------------------ réglages rapides
        qp = NeonPanel(margins=(22, 16, 22, 16))
        qp.setFixedWidth(470)
        ql = qp.layout()
        qh = QHBoxLayout()
        sic = QLabel()
        sic.setPixmap(icon_pixmap("filters", "#7fd4ff", 26))
        qh.addWidget(sic)
        qh.addWidget(label("Réglages rapides", "H2"))
        qh.addStretch()
        ql.addLayout(qh)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.addWidget(label("Qualité vidéo"), 0, 0)
        self.quality = QComboBox()
        for name, val in QUALITY:
            self.quality.addItem(name, val)
        self.quality.activated.connect(self._quality_chosen)
        grid.addWidget(self.quality, 0, 1)
        grid.addWidget(label("Mode rendu"), 1, 0)
        self.render_mode = QComboBox()
        for name, val in RENDER:
            self.render_mode.addItem(name, val)
        self.render_mode.activated.connect(lambda _i: ctx.set("performance.mode", self.render_mode.currentData()))
        grid.addWidget(self.render_mode, 1, 1)
        self.t_blur = ToggleSwitch()
        self.t_blur.toggled.connect(lambda v: ctx.set("image.bg_blur", v))
        self.t_beauty = ToggleSwitch()
        self.t_beauty.toggled.connect(self._beauty)
        self.t_auto = ToggleSwitch()
        self.t_auto.toggled.connect(self._auto_light)
        self.quality.setToolTip("Zoom, Teams et Meet utilisent au plus du 1080p 30 i/s : au-delà, "
                                "l'ordinateur travaille plus sans que vos correspondants le voient.")
        self.t_blur.setToolTip("Floute le décor derrière vous (calcul supplémentaire)")
        self.t_beauty.setToolTip("Lisse légèrement la peau (calcul supplémentaire)")
        self.t_auto.setToolTip("Mise au point, exposition et blancs gérés par la webcam elle-même (recommandé)")
        for i, (text, sw) in enumerate((("Arrière-plan flou", self.t_blur), ("Beauté visage", self.t_beauty),
                                        ("Caméra en automatique", self.t_auto)), start=2):
            grid.addWidget(label(text), i, 0)
            grid.addWidget(sw, i, 1, Qt.AlignRight)
        grid.setColumnStretch(1, 1)
        ql.addLayout(grid)
        more = QPushButton(icon("settings", "#ffffff", 18), "  Plus de paramètres  →")
        more.setObjectName("Primary")
        more.setMinimumHeight(46)
        more.clicked.connect(lambda: self.window().go(4))
        ql.addWidget(more)
        root.addWidget(qp, 1, 1)
        root.setRowStretch(0, 1)
        root.setColumnStretch(0, 1)

        self._make_thumbs()  # une seule fois : aucune charge pendant l'utilisation de la caméra
        QShortcut(QKeySequence("F11"), self, activated=lambda: self.window().show_fullscreen_preview())
        self.refresh()

    # ------------------------------------------------------------ actions
    def _toggle_tracking(self, on: bool) -> None:
        self.ctx.set("tracking.enabled", on)
        self.g_state.setText("Activé" if on else "Désactivé")

    def _sens_changed(self, v: int) -> None:
        self.sens_lbl.setText(f"{v}%")
        self.ctx.set("gestures.sensitivity", round(0.5 + v / 100.0, 2))  # 50 % = sensibilité normale

    def _quality_chosen(self, _i: int) -> None:
        w, h, fps = self.quality.currentData()
        s = self.ctx
        s.set("camera.width", w)
        s.set("camera.height", h)
        s.set("camera.fps", fps)
        s.set("output.width", w)
        s.set("output.height", h)
        s.set("output.fps", fps)
        self.ctx.pipeline.restart_camera()
        if self.ctx.pipeline.vcam.running:
            self.ctx.pipeline.set_virtual_camera(True)

    def _beauty(self, on: bool) -> None:
        self.ctx.set("enhance.skin", 35.0 if on else 0.0)
        self.ctx.set("enhance_preset", "custom")

    def _auto_light(self, on: bool) -> None:
        """Mise au point, exposition et balance des blancs confiées à la webcam (matériel, sans calcul)."""
        for k in ("autofocus", "auto_exposure", "auto_wb"):
            self.ctx.set(f"hardware.{k}", on)
        self.ctx.pipeline.apply_hardware()

    def _choose_filter(self, fid: str) -> None:
        self.ctx.set("image.filter", fid)
        self._mark_selected()

    def _toggle_favorite(self, fid: str) -> None:
        if fid == "none":
            return
        favs = list(self.ctx.settings.get("image.favorites", []))
        if fid in favs:
            favs.remove(fid)
        else:
            favs.append(fid)
        self.ctx.set("image.favorites", favs)
        self._mark_selected()
        self._filter_cards()

    def _filter_cards(self, *_a) -> None:
        q = self.search.text().strip().lower()
        favs = set(self.ctx.settings.get("image.favorites", []))
        for fid, c in self.cards.items():
            ok = (not q or q in c.name.lower()) and (not self.fav.isChecked() or fid in favs or fid == "none")
            c.setVisible(ok)

    def _mark_selected(self) -> None:
        cur = self.ctx.settings.get("image.filter", "none")
        favs = set(self.ctx.settings.get("image.favorites", []))
        for fid, c in self.cards.items():
            c.selected = fid == cur
            c.favorite = fid in favs
            c.update()

    def _make_thumbs(self) -> None:
        ref = reference_scene()
        for fid, c in self.cards.items():
            if fid == "none":
                continue
            try:
                c.set_pixmap(QPixmap.fromImage(bgr_to_qimage(self.proc.apply_filter(ref, fid, 1.0))))
            except Exception:
                pass

    def refresh(self) -> None:
        s = self.ctx.settings
        widgets = (self.g_toggle, self.t_blur, self.t_beauty, self.t_auto, self.sens, self.quality, self.render_mode)
        for w in widgets:
            w.blockSignals(True)
        self.g_toggle.setChecked(bool(s.get("tracking.enabled", True)))
        self.g_state.setText("Activé" if self.g_toggle.isChecked() else "Désactivé")
        self.t_blur.setChecked(bool(s.get("image.bg_blur", False)))
        self.t_beauty.setChecked(float(s.get("enhance.skin", 0)) > 0.5)
        self.t_auto.setChecked(all(bool(s.get(f"hardware.{k}", True)) for k in ("autofocus", "auto_exposure", "auto_wb")))
        for t in (self.g_toggle, self.t_blur, self.t_beauty, self.t_auto):
            t._pos = 1.0 if t.isChecked() else 0.0
            t.update()
        v = int(round((float(s.get("gestures.sensitivity", 1.0)) - 0.5) * 100))
        self.sens.setValue(max(0, min(100, v)))
        self.sens_lbl.setText(f"{self.sens.value()}%")
        key = (s.get("camera.width"), s.get("camera.height"), s.get("camera.fps"))
        idx = next((i for i, (_n, val) in enumerate(QUALITY) if tuple(val) == tuple(key)), -1)
        if idx < 0:
            self.quality.addItem(f"{key[1]}p {key[2]}FPS", key)
            idx = self.quality.count() - 1
        self.quality.setCurrentIndex(idx)
        self.render_mode.setCurrentIndex(max(0, self.render_mode.findData(s.get("performance.mode", "balanced"))))
        for w in widgets:
            w.blockSignals(False)
        self._mark_selected()
        self._filter_cards()

    # ------------------------------------------------------------ flux
    def on_frame(self, img, st) -> None:
        pv = self.preview
        pv.view.set_image(img)
        h = int(self.ctx.settings.get("output.height", 1080))
        name = "4K" if h >= 2160 else f"{h}p"
        txt = f"{name} {st.fps:.0f}FPS"
        if pv.res.text() != txt:  # ne redessine que si le texte change
            pv.res.setText(txt)
            pv.res.adjustSize()
            pv.res.move(pv.width() - pv.res.width() - 18, 16)
        if st.recording:
            t = int(st.rec_time)
            badge = (f"REC {t // 60:02d}:{t % 60:02d}", (255, 40, 70) if int(st.rec_time * 2) % 2 == 0 else (120, 20, 40))
        elif st.privacy:
            badge = ("CAMÉRA MASQUÉE", (255, 180, 60))
        else:
            badge = ("LIVE", (46, 229, 157))
        if getattr(self, "_badge", None) != badge:
            self._badge = badge
            pv.rec.setText(badge[0])
            pv.rec.set_dot(QColor(*badge[1]))
            pv.rec.adjustSize()
        if pv.btn_rec.active != st.recording:
            pv.btn_rec.active = st.recording
            pv.btn_rec.update()
        if pv.btn_vcam.active != st.vcam:
            pv.btn_vcam.active = st.vcam
            pv.btn_vcam.update()
        hands = self.ctx.pipeline.last_state.hands
        self.holo.set_hand(hands[0].landmarks if hands else None)
        self.holo.label = st.gesture_label if st.gesture else ("Main détectée" if st.hands else "")
        for gid, ri in self.g_icons.items():
            ri.set_active(st.gesture == gid)

    def on_event(self, kind: str, data) -> None:
        if kind == "settings_changed":
            self.refresh()
        elif kind == "camera" and data.state != "running":
            self.preview.view.set_placeholder(data.message)
