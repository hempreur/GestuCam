"""GESTES : éditeur geste -> action / animation, détection en direct, sensibilité, calibration, apprentissage."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QTableWidget, QVBoxLayout, QWidget,
)

from ...animations.library import all_animations
from ...filters.filters import FILTERS
from ...gestures.catalog import ACTIONS, GESTURES, default_bindings
from ..app_context import AppContext
from ..icons import icon
from ..widgets import LabeledSlider, VideoView, card, label

COLS = ["Geste", "Action", "Animation", "Maintien", "Délai", "Actif", "Test"]


class GesturesPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._rows: dict[str, int] = {}
        self._current: str | None = None
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        left = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(label("Gestes", "H1"))
        head.addStretch()
        rst = QPushButton(icon("reset"), " Valeurs par défaut")
        rst.clicked.connect(self._reset_defaults)
        head.addWidget(rst)
        left.addLayout(head)
        left.addWidget(label("Associez à chaque geste une action et/ou une animation. Le geste reconnu en direct est "
                             "surligné. Les actions continues (zoom, déplacement) s'appliquent tant que le geste est tenu.",
                             "Muted", wrap=True))
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        for i in (3, 4, 5, 6):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        left.addWidget(self.table, 1)
        root.addLayout(left, 1)

        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)
        c, l = card(hi=True)
        self.view = VideoView(radius=12)
        self.view.setMinimumHeight(190)
        l.addWidget(self.view)
        self.live = label("—", "H2")
        l.addWidget(self.live)
        self.live_hands = label("", "Small", wrap=True)
        l.addWidget(self.live_hands)
        sl.addWidget(c)

        s = ctx.settings
        c, l = card()
        l.addWidget(label("Détection", "H2"))
        self.sens = LabeledSlider("Sensibilité", 0.4, 2.0, s.get("gestures.sensitivity", 1.0), 0.05, "{:.2f}")
        self.sens.setToolTip("Plus élevé : gestes reconnus plus vite. Plus bas : moins de déclenchements accidentels.")
        self.sens.valueChanged.connect(lambda v: ctx.set("gestures.sensitivity", v))
        l.addWidget(self.sens)
        self.smooth = LabeledSlider("Stabilisation des mouvements", 0, 1, s.get("tracking.smoothing", 0.5), 0.05, "{:.2f}")
        self.smooth.valueChanged.connect(lambda v: ctx.set("tracking.smoothing", v))
        l.addWidget(self.smooth)
        hr = QHBoxLayout()
        hr.addWidget(label("Main dominante"))
        self.hand = QComboBox()
        self.hand.addItem("Droitier", "right")
        self.hand.addItem("Gaucher", "left")
        self.hand.setCurrentIndex(0 if s.get("tracking.handedness", "right") == "right" else 1)
        self.hand.currentIndexChanged.connect(lambda _: ctx.set("tracking.handedness", self.hand.currentData()))
        hr.addWidget(self.hand, 1)
        l.addLayout(hr)
        self.show_lm = QCheckBox("Afficher le squelette des mains")
        self.show_lm.setChecked(bool(s.get("gestures.show_landmarks", True)))
        self.show_lm.toggled.connect(lambda v: ctx.set("gestures.show_landmarks", v))
        l.addWidget(self.show_lm)
        self.show_hud = QCheckBox("Indicateur de geste à l'écran")
        self.show_hud.setChecked(bool(s.get("gestures.show_hud", True)))
        self.show_hud.toggled.connect(lambda v: ctx.set("gestures.show_hud", v))
        l.addWidget(self.show_hud)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Calibration", "H2"))
        l.addWidget(label("Mesure votre main pour fiabiliser le pincement (9 secondes, suivez les consignes à l'écran).",
                          "Small", wrap=True))
        self.calib_lbl = label(self._calib_text(), "Small")
        l.addWidget(self.calib_lbl)
        b = QPushButton(icon("target"), " Lancer la calibration")
        b.clicked.connect(ctx.pipeline.start_calibration)
        l.addWidget(b)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Mode apprentissage", "H2"))
        l.addWidget(label("Enregistrez votre propre geste (une main) : tenez-le immobile 3 secondes après le décompte.",
                          "Small", wrap=True))
        lr = QHBoxLayout()
        self.learn_name = QLineEdit()
        self.learn_name.setPlaceholderText("Nom du geste")
        lr.addWidget(self.learn_name, 1)
        lb = QPushButton(icon("brain"), " Apprendre")
        lb.setObjectName("Primary")
        lb.clicked.connect(self._learn)
        lr.addWidget(lb)
        l.addLayout(lr)
        self.custom_list = QListWidget()
        self.custom_list.setMaximumHeight(120)
        l.addWidget(self.custom_list)
        cr = QHBoxLayout()
        ren = QPushButton("Renommer")
        ren.clicked.connect(self._rename_custom)
        dl = QPushButton(icon("trash"), " Supprimer")
        dl.setObjectName("Danger")
        dl.clicked.connect(self._delete_custom)
        cr.addWidget(ren)
        cr.addWidget(dl)
        l.addLayout(cr)
        sl.addWidget(c)
        sl.addStretch()

        sc = QScrollArea()
        sc.setWidget(side)
        sc.setWidgetResizable(True)
        sc.setFixedWidth(330)
        root.addWidget(sc)
        self.refresh()

    def _calib_text(self) -> str:
        s = self.ctx.settings
        return f"Seuils actuels : pincement {s.get('gestures.pinch_on', 0.3):.2f} / relâche {s.get('gestures.pinch_off', 0.42):.2f}"

    # ------------------------------------------------------------- table
    def refresh(self) -> None:
        s = self.ctx.settings
        bindings = s.get("gestures.bindings", {})
        customs = s.get("gestures.custom", [])
        anims = all_animations(s.get("animations.custom", []))
        rows: list[tuple[str, str, str]] = [(g.id, g.label, g.description) for g in GESTURES]
        rows += [("custom:" + c["id"], "★ " + c["name"], "Geste personnalisé appris") for c in customs]
        self.table.setRowCount(len(rows))
        self._rows.clear()
        for r, (gid, name, desc) in enumerate(rows):
            self._rows[gid] = r
            b = bindings.get(gid) or {"action": "none", "animation": None, "hold": 0.5, "cooldown": 1.5, "enabled": True}
            it = self._item(name)
            it.setToolTip(desc)
            self.table.setItem(r, 0, it)
            ac = QComboBox()
            for a in ACTIONS:
                ac.addItem(a.label + (" ⟳" if a.continuous else ""), a.id)
            ac.setCurrentIndex(max(0, ac.findData(b.get("action", "none"))))
            ac.currentIndexChanged.connect(lambda _i, g=gid, w=ac: self._set(g, "action", w.currentData()))
            self.table.setCellWidget(r, 1, self._wrap(ac, gid, b))
            an = QComboBox()
            an.addItem("— Aucune —", None)
            for a in anims:
                an.addItem(f"{a.name}  ·  {a.category.title()}", a.id)
            an.setCurrentIndex(max(0, an.findData(b.get("animation"))))
            an.currentIndexChanged.connect(lambda _i, g=gid, w=an: self._set(g, "animation", w.currentData()))
            self.table.setCellWidget(r, 2, an)
            for col, key, lo, hi in ((3, "hold", 0.0, 5.0), (4, "cooldown", 0.0, 10.0)):
                sp = QDoubleSpinBox()
                sp.setRange(lo, hi)
                sp.setSingleStep(0.1)
                sp.setDecimals(1)
                sp.setFixedWidth(64)
                sp.setValue(float(b.get(key, 0.5)))
                sp.valueChanged.connect(lambda v, g=gid, k=key: self._set(g, k, v))
                self.table.setCellWidget(r, col, sp)
            en = QCheckBox()
            en.setChecked(bool(b.get("enabled", True)))
            en.toggled.connect(lambda v, g=gid: self._set(g, "enabled", v))
            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(8, 0, 8, 0)
            hl.addWidget(en)
            self.table.setCellWidget(r, 5, w)
            tb = QPushButton(icon("play", size=14), "")
            tb.setToolTip("Tester : exécute l'action et l'animation associées sur la vidéo")
            tb.clicked.connect(lambda _=False, g=gid: self.ctx.pipeline.test_binding(g))
            self.table.setCellWidget(r, 6, tb)
            self.table.setRowHeight(r, 44)
        self.custom_list.clear()
        for c in customs:
            it = QListWidgetItem(c["name"])
            it.setData(Qt.UserRole, c["id"])
            self.custom_list.addItem(it)
        self.calib_lbl.setText(self._calib_text())
        self.sens.set_value(s.get("gestures.sensitivity", 1.0))
        self.smooth.set_value(s.get("tracking.smoothing", 0.5))
        for cb, key in ((self.show_lm, "gestures.show_landmarks"), (self.show_hud, "gestures.show_hud")):
            cb.blockSignals(True)
            cb.setChecked(bool(s.get(key, True)))
            cb.blockSignals(False)
        self._highlight(self._current, force=True)

    def _wrap(self, combo: QComboBox, gid: str, b: dict) -> QWidget:
        """Colonne action + paramètre (filtre favori) pour l'action « filtre favori »."""
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        hl.addWidget(combo, 1)
        pc = QComboBox()
        pc.setFixedWidth(96)
        pc.setToolTip("Filtre favori")
        for fid, name in FILTERS[1:]:
            pc.addItem(name, fid)
        pc.setCurrentIndex(max(0, pc.findData(b.get("param") or self.ctx.settings.get("image.favorite_filter", "cinema"))))
        pc.setVisible(combo.currentData() == "toggle_favorite_filter")
        pc.currentIndexChanged.connect(lambda _i: self._set(gid, "param", pc.currentData()))
        combo.currentIndexChanged.connect(lambda _i: pc.setVisible(combo.currentData() == "toggle_favorite_filter"))
        hl.addWidget(pc)
        return w

    @staticmethod
    def _item(text: str):
        from PySide6.QtWidgets import QTableWidgetItem

        it = QTableWidgetItem(text)
        it.setFlags(Qt.ItemIsEnabled)
        return it

    def _set(self, gid: str, key: str, value) -> None:
        bindings = self.ctx.settings.get("gestures.bindings", {})
        b = dict(bindings.get(gid) or {"action": "none", "animation": None, "hold": 0.5, "cooldown": 1.5,
                                       "enabled": True, "param": None})
        b[key] = value
        if key == "param" and b.get("action") == "toggle_favorite_filter":
            self.ctx.settings.set("image.favorite_filter", value)
        bindings = dict(bindings)
        bindings[gid] = b
        self.ctx.set("gestures.bindings", bindings)

    def _reset_defaults(self) -> None:
        if QMessageBox.question(self, "GestureCam", "Rétablir toutes les associations par défaut ?") != QMessageBox.Yes:
            return
        bindings = default_bindings()
        for c in self.ctx.settings.get("gestures.custom", []):
            bindings["custom:" + c["id"]] = self.ctx.settings.get("gestures.bindings", {}).get("custom:" + c["id"]) or {
                "action": "none", "animation": "sparkles", "hold": 0.5, "cooldown": 2.0, "enabled": True, "param": None}
        self.ctx.set("gestures.bindings", bindings)
        self.refresh()

    def _highlight(self, gid: str | None, force: bool = False) -> None:
        if gid == self._current and not force:
            return
        for g, r in self._rows.items():
            it = self.table.item(r, 0)
            if it:
                on = g == gid
                it.setBackground(QColor(124, 92, 255, 90) if on else QColor(0, 0, 0, 0))
                it.setForeground(QColor("#ffffff") if on else QColor("#e9ecf5"))
        self._current = gid
        if gid in self._rows and not force:
            self.table.scrollToItem(self.table.item(self._rows[gid], 0), QAbstractItemView.EnsureVisible)

    # ------------------------------------------------------- apprentissage
    def _learn(self) -> None:
        name = self.learn_name.text().strip()
        if not name:
            QMessageBox.information(self, "GestureCam", "Donnez un nom au geste avant de l'enregistrer.")
            return
        if not self.ctx.pipeline.tracker.ready:
            QMessageBox.warning(self, "GestureCam", "Le suivi des mains n'est pas prêt (modèle absent ?).")
            return
        self.ctx.pipeline.start_learning(name)
        self.learn_name.clear()

    def _selected_custom(self) -> str | None:
        it = self.custom_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _rename_custom(self) -> None:
        cid = self._selected_custom()
        if not cid:
            return
        customs = [dict(c) for c in self.ctx.settings.get("gestures.custom", [])]
        for c in customs:
            if c["id"] == cid:
                name, ok = QInputDialog.getText(self, "Renommer", "Nouveau nom :", text=c["name"])
                if ok and name.strip():
                    c["name"] = name.strip()
        self.ctx.set("gestures.custom", customs)
        self.refresh()

    def _delete_custom(self) -> None:
        cid = self._selected_custom()
        if not cid:
            return
        customs = [c for c in self.ctx.settings.get("gestures.custom", []) if c["id"] != cid]
        bindings = dict(self.ctx.settings.get("gestures.bindings", {}))
        bindings.pop("custom:" + cid, None)
        self.ctx.settings.set("gestures.custom", customs)
        self.ctx.set("gestures.bindings", bindings)
        self.refresh()

    # ------------------------------------------------------------- flux
    def on_frame(self, img, st) -> None:
        self.view.set_image(img)
        self.live.setText(st.gesture_label or ("Main visible" if st.hands else "Aucune main"))
        labels = [l or "?" for l in st.hand_labels]
        self.live_hands.setText(f"Mains : {st.hands}  ·  formes : {', '.join(labels) if labels else '—'}  ·  "
                                f"maintien {int(st.progress * 100)} %")
        self._highlight(st.gesture)

    def on_event(self, kind: str, data) -> None:
        if kind in ("learning_done", "calibration_done"):
            self.refresh()
        elif kind == "settings_changed" and data == "gestures":
            self.refresh()
