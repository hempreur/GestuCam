"""CAPTURES : photos, vidéos, dossiers, formats, résolution, historique et prévisualisation."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QListView, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...output.media_library import list_media, open_path, thumbnail
from ...output.recorder import PHOTO_FORMATS, VIDEO_FORMATS
from ..app_context import AppContext
from ..icons import icon, icon_pixmap
from ..widgets import VideoView, bgr_to_qimage, card, label


class CapturesPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._kind = "all"
        self._thumbs: dict[tuple[str, float], QPixmap] = {}
        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(18)

        left = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(label("Captures", "H1"))
        head.addStretch()
        self.group = QButtonGroup(self)
        for i, (k, t) in enumerate((("all", "Tout"), ("photo", "Photos"), ("video", "Vidéos"))):
            b = QPushButton(t)
            b.setObjectName("Tag")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, k=k: self._set_kind(k))
            self.group.addButton(b)
            head.addWidget(b)
        rf = QPushButton(icon("reset", size=16), "")
        rf.setToolTip("Actualiser")
        rf.clicked.connect(self.refresh)
        head.addWidget(rf)
        left.addLayout(head)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(240, 135))
        self.grid.setGridSize(QSize(258, 178))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setSelectionMode(QListWidget.ExtendedSelection)
        self.grid.currentItemChanged.connect(self._selected)
        self.grid.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        left.addWidget(self.grid, 1)
        self.empty = label("Aucune capture pour l'instant. Faites un signe V pour prendre une photo !", "Muted")
        left.addWidget(self.empty)
        root.addLayout(left, 1)

        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 6, 0)
        sl.setSpacing(12)
        c, l = card(hi=True)
        self.preview = VideoView(radius=12, placeholder="Sélectionnez une capture")
        self.preview.setMinimumHeight(200)
        l.addWidget(self.preview)
        self.info = label("", "Small", wrap=True)
        l.addWidget(self.info)
        br = QHBoxLayout()
        op = QPushButton(icon("play", size=14), " Ouvrir")
        op.clicked.connect(self._open)
        br.addWidget(op)
        fo = QPushButton(icon("folder", size=16), " Dossier")
        fo.clicked.connect(self._open_folder)
        br.addWidget(fo)
        dl = QPushButton(icon("trash", size=16), "")
        dl.setObjectName("Danger")
        dl.setToolTip("Supprimer la sélection")
        dl.clicked.connect(self._delete)
        br.addWidget(dl)
        l.addLayout(br)
        sl.addWidget(c)

        c, l = card()
        l.addWidget(label("Enregistrement", "H2"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        self.pdir = QPushButton()
        self.pdir.clicked.connect(lambda: self._choose_dir("capture.photo_dir", self.pdir))
        self.vdir = QPushButton()
        self.vdir.clicked.connect(lambda: self._choose_dir("capture.video_dir", self.vdir))
        form.addRow("Photos", self.pdir)
        form.addRow("Vidéos", self.vdir)
        self.pfmt = QComboBox()
        for k, v in PHOTO_FORMATS.items():
            self.pfmt.addItem(v, k)
        self.pfmt.currentIndexChanged.connect(lambda _: ctx.set("capture.photo_format", self.pfmt.currentData()))
        form.addRow("Format photo", self.pfmt)
        self.vfmt = QComboBox()
        for k, v in VIDEO_FORMATS.items():
            self.vfmt.addItem(v, k)
        self.vfmt.currentIndexChanged.connect(lambda _: ctx.set("capture.video_format", self.vfmt.currentData()))
        form.addRow("Format vidéo", self.vfmt)
        self.vres = QComboBox()
        for sc in (1.0, 0.75, 0.5):
            self.vres.addItem(f"{int(sc * 100)} % de la sortie", sc)
        self.vres.currentIndexChanged.connect(lambda _: ctx.set("capture.video_scale", self.vres.currentData()))
        form.addRow("Résolution vidéo", self.vres)
        self.vfps = QComboBox()
        for f in (24, 30, 60):
            self.vfps.addItem(f"{f} i/s", f)
        self.vfps.currentIndexChanged.connect(lambda _: ctx.set("capture.video_fps", self.vfps.currentData()))
        form.addRow("Images/s vidéo", self.vfps)
        self.count = QComboBox()
        for n in (0, 3, 5, 10):
            self.count.addItem("Immédiat" if n == 0 else f"{n} secondes", n)
        self.count.currentIndexChanged.connect(lambda _: ctx.set("capture.photo_countdown", self.count.currentData()))
        form.addRow("Retardateur photo", self.count)
        l.addLayout(form)
        self.out_res = label("", "Small", wrap=True)
        l.addWidget(self.out_res)
        sl.addWidget(c)
        sl.addStretch()
        sc_ = QScrollArea()
        sc_.setWidget(side)
        sc_.setWidgetResizable(True)
        sc_.setFixedWidth(366)
        root.addWidget(sc_)
        self._loaded = False
        self.refresh_settings()

    # ------------------------------------------------------------------
    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def refresh_settings(self) -> None:
        s = self.ctx.settings
        self.pdir.setText(self._short(s.get("capture.photo_dir")))
        self.pdir.setToolTip(s.get("capture.photo_dir"))
        self.vdir.setText(self._short(s.get("capture.video_dir")))
        self.vdir.setToolTip(s.get("capture.video_dir"))
        for cb, key in ((self.pfmt, "capture.photo_format"), (self.vfmt, "capture.video_format"),
                        (self.vres, "capture.video_scale"), (self.vfps, "capture.video_fps"),
                        (self.count, "capture.photo_countdown")):
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, cb.findData(s.get(key))))
            cb.blockSignals(False)
        self.out_res.setText(f"Résolution de sortie : {s.get('output.width')}×{s.get('output.height')} "
                             "(modifiable dans Paramètres). Les captures incluent filtres et animations.")

    @staticmethod
    def _short(p: str) -> str:
        p = str(p)
        return p if len(p) < 34 else "…" + p[-32:]

    def _choose_dir(self, key: str, btn: QPushButton) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choisir le dossier", self.ctx.settings.get(key))
        if d:
            self.ctx.set(key, d)
            self.refresh_settings()
            self.refresh()

    def _set_kind(self, k: str) -> None:
        self._kind = k
        self.refresh()

    def refresh(self) -> None:
        s = self.ctx.settings
        items = list_media(s.get("capture.photo_dir"), s.get("capture.video_dir"))
        cur = self.grid.currentItem().data(Qt.UserRole) if self.grid.currentItem() else None
        self.grid.blockSignals(True)
        self.grid.clear()
        for m in items:
            if self._kind != "all" and m.kind != self._kind:
                continue
            key = (str(m.path), m.mtime)
            if key not in self._thumbs:
                img = thumbnail(m)
                pm = QPixmap.fromImage(bgr_to_qimage(img)) if img is not None else icon_pixmap("gallery", "#8a93a8", 64)
                if m.kind == "video":
                    from PySide6.QtGui import QPainter

                    p = QPainter(pm)
                    p.drawPixmap(pm.width() // 2 - 24, pm.height() // 2 - 24, icon_pixmap("play", "#ffffff", 24))
                    p.end()
                self._thumbs[key] = pm
            when = datetime.fromtimestamp(m.mtime).strftime("%d/%m %H:%M:%S")
            it = QListWidgetItem(QIcon(self._thumbs[key]), f"{'🎬' if m.kind == 'video' else '📷'} {when}")
            it.setData(Qt.UserRole, str(m.path))
            it.setData(Qt.UserRole + 1, (m.kind, m.size, m.mtime))
            self.grid.addItem(it)
            if str(m.path) == cur:
                self.grid.setCurrentItem(it)
        self.grid.blockSignals(False)
        self.empty.setVisible(self.grid.count() == 0)
        if self.grid.currentItem() is None and self.grid.count():
            self.grid.setCurrentRow(0)
        self._selected(self.grid.currentItem(), None)

    def _selected(self, it, _prev) -> None:
        if it is None:
            self.preview.clear()
            self.info.setText("")
            return
        path = it.data(Qt.UserRole)
        kind, size, mtime = it.data(Qt.UserRole + 1)
        key = (path, mtime)
        if kind == "photo":
            pm = QPixmap(path)
            if not pm.isNull():
                self.preview.set_image(pm.toImage())
        elif key in self._thumbs:
            self.preview.set_image(self._thumbs[key].toImage())
        self.info.setText(f"{Path(path).name}\n{size / 1e6:.1f} Mo · {datetime.fromtimestamp(mtime):%d/%m/%Y %H:%M}")

    def _open(self) -> None:
        it = self.grid.currentItem()
        if it:
            open_path(it.data(Qt.UserRole))

    def _open_folder(self) -> None:
        it = self.grid.currentItem()
        folder = Path(it.data(Qt.UserRole)).parent if it else Path(self.ctx.settings.get("capture.photo_dir"))
        folder.mkdir(parents=True, exist_ok=True)
        open_path(folder)

    def _delete(self) -> None:
        sel = self.grid.selectedItems()
        if not sel:
            return
        if QMessageBox.question(self, "GestureCam", f"Supprimer définitivement {len(sel)} fichier(s) ?") != QMessageBox.Yes:
            return
        for it in sel:
            try:
                Path(it.data(Qt.UserRole)).unlink()
            except OSError as e:
                QMessageBox.warning(self, "GestureCam", f"Suppression impossible : {e}")
        self.refresh()

    def on_frame(self, img, st) -> None:
        pass

    def on_event(self, kind: str, data) -> None:
        if kind in ("photo", "record") and self.isVisible():
            self._last = time.time()
            self.refresh()
