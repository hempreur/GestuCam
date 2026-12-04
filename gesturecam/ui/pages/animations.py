"""ANIMATIONS : bibliothèque, catégories, prévisualisation, réglages, association aux gestes, import, profils."""
from __future__ import annotations

import time
from pathlib import Path

import cv2
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QListView, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...animations.library import (
    CATEGORIES, SPRITE_MODES, AnimationEngine, all_animations, effect_params, import_custom_animation,
    preview_background,
)
from ...gestures.catalog import GESTURES, gesture_label
from .. import theme
from ..app_context import AppContext
from ..icons import icon
from ..widgets import ColorRow, LabeledSlider, VideoView, bgr_to_qimage, card, label

PW, PH = 640, 360


def render_thumbnail(anim, w: int = 280, h: int = 158) -> QPixmap:
    eng = AnimationEngine()
    eng.configure({"effects": {}, "custom": [anim.custom] if anim.custom else []}, "balanced")
    eng.catalog[anim.id] = anim
    eng.trigger(anim.id, (0.5, 0.6), {"force": True})
    bg = preview_background(w, h, 0)
    out = bg
    for _ in range(int(min(anim.duration, 4) * 30 * 0.4)):
        out = eng.render(bg.copy(), 1 / 30)
    return QPixmap.fromImage(bgr_to_qimage(out))


class AnimationsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._thumbs: dict[str, QPixmap] = {}
        self._cur: str | None = None
        self._category = "TOUS"
        self.engine = AnimationEngine()
        self._last_t = time.perf_counter()
        self._bg_cache = preview_background(PW, PH, 0)

        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("Animations", "H1"))
        head.addStretch()
        self.global_on = QCheckBox("Animations actives")
        self.global_on.setChecked(bool(ctx.settings.get("animations.enabled", True)))
        self.global_on.toggled.connect(lambda v: ctx.set("animations.enabled", v))
        head.addWidget(self.global_on)
        imp = QPushButton(icon("import"), " Importer une image")
        imp.setToolTip("Créez une animation à partir d'un PNG (transparence conservée)")
        imp.clicked.connect(self._import)
        head.addWidget(imp)
        left.addLayout(head)

        # profils
        prow = QHBoxLayout()
        prow.addWidget(label("Profil d'effets", "Muted"))
        self.profile = QComboBox()
        self.profile.setMinimumWidth(180)
        self.profile.activated.connect(self._load_profile)
        prow.addWidget(self.profile)
        for text, ic, fn in (("Enregistrer", "save", self._save_profile), ("Nouveau", "plus", self._new_profile),
                             ("Exporter", "folder", self._export_profile), ("Importer", "import", self._import_profile)):
            b = QPushButton(icon(ic, size=16), " " + text)
            b.clicked.connect(fn)
            prow.addWidget(b)
        dl = QPushButton(icon("trash", size=16), "")
        dl.setToolTip("Supprimer le profil")
        dl.clicked.connect(self._delete_profile)
        prow.addWidget(dl)
        prow.addStretch()
        left.addLayout(prow)

        # catégories
        crow = QHBoxLayout()
        self.cat_group = QButtonGroup(self)
        for i, cat in enumerate(["TOUS"] + CATEGORIES):
            b = QPushButton(cat.title() if cat != "TOUS" else "Tous")
            b.setObjectName("Tag")
            b.setCheckable(True)
            b.setChecked(i == 0)
            col = theme.CATEGORY_COLORS.get(cat, theme.ACCENT)
            b.setStyleSheet(f"QPushButton#Tag:checked {{ border:1px solid {col}; background: {col}33; }}")
            b.clicked.connect(lambda _=False, c=cat: self._set_category(c))
            self.cat_group.addButton(b)
            crow.addWidget(b)
        crow.addStretch()
        left.addLayout(crow)

        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(232, 130))
        self.grid.setGridSize(QSize(252, 176))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setSpacing(6)
        self.grid.setWordWrap(True)
        self.grid.currentItemChanged.connect(self._selected)
        left.addWidget(self.grid, 1)
        root.addLayout(left, 1)

        # ------------------------------------------------ panneau de détail
        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)
        c, l = card(hi=True)
        self.preview = VideoView(radius=12, placeholder="Sélectionnez une animation")
        self.preview.setMinimumHeight(210)
        l.addWidget(self.preview)
        self.name = label("—", "H2")
        self.cat = label("", "Small")
        self.desc = label("", "Muted", wrap=True)
        l.addWidget(self.name)
        l.addWidget(self.cat)
        l.addWidget(self.desc)
        br = QHBoxLayout()
        pv = QPushButton(icon("play", size=14), " Prévisualiser")
        pv.clicked.connect(self._replay)
        br.addWidget(pv)
        live = QPushButton(icon("camera", size=16), " Jouer sur la caméra")
        live.setObjectName("Primary")
        live.clicked.connect(lambda: self._cur and ctx.pipeline.trigger_animation(self._cur, (0.5, 0.55), {"force": True}))
        br.addWidget(live)
        l.addLayout(br)
        self.cam_bg = QCheckBox("Prévisualiser sur l'image de la caméra")
        self.cam_bg.setChecked(True)
        l.addWidget(self.cam_bg)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Réglages de l'effet", "H2"))
        self.enabled = QCheckBox("Effet activé")
        self.enabled.toggled.connect(lambda v: self._set_param("enabled", v))
        l.addWidget(self.enabled)
        self.s_dur = LabeledSlider("Durée", 0.5, 10, 3, 0.1, "{:.1f} s")
        self.s_size = LabeledSlider("Taille", 0.3, 2.5, 1, 0.05, "×{:.2f}")
        self.s_int = LabeledSlider("Intensité", 0.2, 3.0, 1, 0.05, "×{:.2f}")
        self.s_speed = LabeledSlider("Vitesse", 0.3, 2.5, 1, 0.05, "×{:.2f}")
        for sld, key in ((self.s_dur, "duration"), (self.s_size, "size"), (self.s_int, "intensity"), (self.s_speed, "speed")):
            sld.valueChanged.connect(lambda v, k=key: self._set_param(k, v))
            l.addWidget(sld)
        l.addWidget(label("Couleurs", "Muted"))
        self.colors = ColorRow()
        self.colors.changed.connect(lambda cols: self._set_param("colors", cols))
        l.addWidget(self.colors)
        rr = QHBoxLayout()
        rs = QPushButton(icon("reset", size=16), " Réinitialiser")
        rs.clicked.connect(self._reset_effect)
        rr.addWidget(rs)
        self.del_custom = QPushButton(icon("trash", size=16), " Supprimer")
        self.del_custom.setObjectName("Danger")
        self.del_custom.clicked.connect(self._delete_custom)
        rr.addWidget(self.del_custom)
        l.addLayout(rr)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Associer à un geste", "H2"))
        self.gesture = QComboBox()
        self.gesture.addItem("— Aucun —", None)
        self.gesture.activated.connect(self._assign_gesture)
        l.addWidget(self.gesture)
        self.assigned = label("", "Small", wrap=True)
        l.addWidget(self.assigned)
        sl.addWidget(c)
        sl.addStretch()

        sc = QScrollArea()
        sc.setWidget(side)
        sc.setWidgetResizable(True)
        sc.setFixedWidth(366)
        root.addWidget(sc)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.setInterval(33)
        self.refresh()

    # ---------------------------------------------------------------- données
    def _anims(self):
        return all_animations(self.ctx.settings.get("animations.custom", []))

    def refresh(self) -> None:
        s = self.ctx.settings
        self.global_on.blockSignals(True)
        self.global_on.setChecked(bool(s.get("animations.enabled", True)))
        self.global_on.blockSignals(False)
        self.profile.blockSignals(True)
        self.profile.clear()
        for n in self.ctx.profiles.list():
            self.profile.addItem(n)
        self.profile.setCurrentText(s.get("active_profile", "Par défaut"))
        self.profile.blockSignals(False)
        self.gesture.blockSignals(True)
        self.gesture.clear()
        self.gesture.addItem("— Aucun —", None)
        for g in GESTURES:
            self.gesture.addItem(g.label, g.id)
        for c in s.get("gestures.custom", []):
            self.gesture.addItem("★ " + c["name"], "custom:" + c["id"])
        self.gesture.blockSignals(False)
        self._fill_grid()

    def _fill_grid(self) -> None:
        cur = self._cur
        self.grid.blockSignals(True)
        self.grid.clear()
        sel = None
        effects = self.ctx.settings.get("animations.effects", {})
        for a in self._anims():
            if self._category != "TOUS" and a.category != self._category:
                continue
            if a.id not in self._thumbs:
                try:
                    self._thumbs[a.id] = render_thumbnail(a)
                except Exception:
                    self._thumbs[a.id] = QPixmap(232, 130)
            on = effects.get(a.id, {}).get("enabled", True)
            it = QListWidgetItem(QIcon(self._thumbs[a.id]), f"{a.name}\n{a.category.title()}{'' if on else ' · désactivé'}")
            it.setData(Qt.UserRole, a.id)
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.grid.addItem(it)
            if a.id == cur:
                sel = it
        self.grid.blockSignals(False)
        if sel is None and self.grid.count():
            sel = self.grid.item(0)
        if sel:
            self.grid.setCurrentItem(sel)
            self._selected(sel, None)

    def _set_category(self, cat: str) -> None:
        self._category = cat
        self._fill_grid()

    def _anim(self, aid: str | None):
        for a in self._anims():
            if a.id == aid:
                return a
        return None

    def _selected(self, item, _prev) -> None:
        if item is None:
            return
        aid = item.data(Qt.UserRole)
        a = self._anim(aid)
        if a is None:
            return
        self._cur = aid
        p = effect_params(a, self.ctx.settings.get("animations.effects", {}))
        self.name.setText(a.name)
        col = theme.CATEGORY_COLORS.get(a.category, theme.ACCENT)
        self.cat.setText(f"<span style='color:{col}; font-weight:700'>● {a.category}</span>")
        self.desc.setText(a.description)
        self.enabled.blockSignals(True)
        self.enabled.setChecked(bool(p["enabled"]))
        self.enabled.blockSignals(False)
        self.s_dur.set_value(p["duration"])
        self.s_size.set_value(p["size"])
        self.s_int.set_value(p["intensity"])
        self.s_speed.set_value(p["speed"])
        self.colors.set_colors(p["colors"] or [])
        self.colors.setEnabled(not a.custom)
        self.del_custom.setVisible(bool(a.custom))
        bindings = self.ctx.settings.get("gestures.bindings", {})
        linked = [g for g, b in bindings.items() if b and b.get("animation") == aid]
        customs = self.ctx.settings.get("gestures.custom", [])
        self.assigned.setText("Déclenchée par : " + ", ".join(gesture_label(g, customs) for g in linked) if linked
                              else "Aucun geste ne déclenche cette animation.")
        self.gesture.blockSignals(True)
        self.gesture.setCurrentIndex(max(0, self.gesture.findData(linked[0])) if linked else 0)
        self.gesture.blockSignals(False)
        self._replay()

    def _set_param(self, key: str, value) -> None:
        if not self._cur:
            return
        effects = dict(self.ctx.settings.get("animations.effects", {}))
        e = dict(effects.get(self._cur, {}))
        e[key] = value
        effects[self._cur] = e
        self.ctx.set("animations.effects", effects)
        if key == "enabled":
            it = self.grid.currentItem()
            if it:
                a = self._anim(self._cur)
                it.setText(f"{a.name}\n{a.category.title()}{'' if value else ' · désactivé'}")
        elif key != "enabled":
            self._replay_soon()

    def _replay_soon(self) -> None:
        if not hasattr(self, "_debounce"):
            self._debounce = QTimer(self)
            self._debounce.setSingleShot(True)
            self._debounce.setInterval(250)
            self._debounce.timeout.connect(self._replay)
        self._debounce.start()

    def _reset_effect(self) -> None:
        if not self._cur:
            return
        effects = dict(self.ctx.settings.get("animations.effects", {}))
        effects.pop(self._cur, None)
        self.ctx.set("animations.effects", effects)
        self._thumbs.pop(self._cur, None)
        self._fill_grid()

    def _assign_gesture(self, _i: int) -> None:
        if not self._cur:
            return
        gid = self.gesture.currentData()
        bindings = dict(self.ctx.settings.get("gestures.bindings", {}))
        for g, b in list(bindings.items()):  # retire l'animation des autres gestes
            if b and b.get("animation") == self._cur and g != gid:
                bindings[g] = {**b, "animation": None}
        if gid:
            b = dict(bindings.get(gid) or {"action": "none", "hold": 0.5, "cooldown": 2.0, "enabled": True, "param": None})
            b["animation"] = self._cur
            b["enabled"] = True
            bindings[gid] = b
        self.ctx.set("gestures.bindings", bindings)
        it = self.grid.currentItem()
        if it:
            self._selected(it, None)

    # ---------------------------------------------------------------- import
    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importer une image", str(Path.home()),
                                              "Images (*.png *.webp *.jpg *.jpeg *.bmp)")
        if not path:
            return
        name, ok = QInputDialog.getText(self, "Nouvelle animation", "Nom :", text=Path(path).stem)
        if not ok:
            return
        modes = list(SPRITE_MODES.items())
        mode_label, ok = QInputDialog.getItem(self, "Nouvelle animation", "Mouvement :", [m[1] for m in modes], 0, False)
        if not ok:
            return
        mode = next(k for k, v in modes if v == mode_label)
        try:
            entry = import_custom_animation(path, name.strip(), mode)
        except Exception as e:
            QMessageBox.warning(self, "GestureCam", str(e))
            return
        customs = list(self.ctx.settings.get("animations.custom", []))
        customs.append(entry)
        self.ctx.set("animations.custom", customs)
        self._cur = "custom_" + entry["id"]
        self._category = "TOUS"
        self.cat_group.buttons()[0].setChecked(True)
        self._fill_grid()

    def _delete_custom(self) -> None:
        a = self._anim(self._cur)
        if not a or not a.custom:
            return
        customs = [c for c in self.ctx.settings.get("animations.custom", []) if c["id"] != a.custom["id"]]
        self.ctx.set("animations.custom", customs)
        try:
            Path(a.custom["image"]).unlink()
        except OSError:
            pass
        self._cur = None
        self._fill_grid()

    # ---------------------------------------------------------------- profils
    def _load_profile(self, _i: int) -> None:
        name = self.profile.currentText()
        if self.ctx.profiles.load(name):
            self._thumbs.clear()
            self.ctx.changed()
            self.window().refresh_all()

    def _save_profile(self) -> None:
        self.ctx.profiles.save(self.profile.currentText() or "Par défaut")
        self.window().toast("Profil enregistré")

    def _new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "Nouveau profil", "Nom du profil :")
        if ok and name.strip():
            self.ctx.profiles.save(name.strip())
            self.refresh()

    def _delete_profile(self) -> None:
        name = self.profile.currentText()
        if name == "Par défaut":
            return
        if QMessageBox.question(self, "GestureCam", f"Supprimer le profil « {name} » ?") == QMessageBox.Yes:
            self.ctx.profiles.delete(name)
            self.ctx.set("active_profile", "Par défaut")
            self.refresh()

    def _export_profile(self) -> None:
        name = self.profile.currentText()
        path, _ = QFileDialog.getSaveFileName(self, "Exporter le profil", str(Path.home() / f"{name}.gesturecam.json"),
                                              "Profil GestureCam (*.json)")
        if path:
            self.ctx.profiles.export(name, Path(path))

    def _import_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importer un profil", str(Path.home()), "Profil GestureCam (*.json)")
        if path:
            try:
                name = self.ctx.profiles.import_file(Path(path))
                self.ctx.profiles.load(name)
                self.ctx.changed()
                self.window().refresh_all()
            except Exception as e:
                QMessageBox.warning(self, "GestureCam", f"Profil invalide : {e}")

    # ---------------------------------------------------------------- aperçu animé
    def _replay(self) -> None:
        if not self._cur:
            return
        self.engine.configure(self.ctx.settings.section("animations"), "balanced")
        self.engine.clear()
        self.engine.trigger(self._cur, (0.5, 0.6), {"force": True})
        self._t_start = time.perf_counter()

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, now - self._last_t)
        self._last_t = now
        bg = None
        if self.cam_bg.isChecked():
            src = self.ctx.pipeline.last_output
            if src is not None:
                bg = cv2.resize(src, (PW, PH), interpolation=cv2.INTER_AREA)
        if bg is None:
            bg = self._bg_cache.copy()
        out = self.engine.render(bg, dt)
        self.preview.set_image(bgr_to_qimage(out))
        a = self._anim(self._cur)
        if a and not self.engine.effects and now - getattr(self, "_t_start", 0) > 0.5:
            self._replay()  # boucle

    def showEvent(self, e):
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def on_frame(self, img, st) -> None:
        pass

    def on_event(self, kind: str, data) -> None:
        if kind == "settings_changed" and data == "animations":
            self.refresh()
        elif kind == "learning_done":
            self.refresh()
