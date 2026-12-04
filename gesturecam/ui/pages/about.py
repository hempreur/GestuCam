"""À PROPOS : logo, version, confidentialité, crédits."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ... import __version__
from ...core.paths import assets_dir, data_dir
from ..app_context import AppContext
from ..neon import NeonPanel
from ..widgets import label


class AboutPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 0, 14, 10)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setSpacing(8)
        sc.setWidget(body)
        outer.addWidget(sc)

        top = NeonPanel(margins=(30, 24, 30, 24), strong=True)
        logo = QLabel()
        pm = QPixmap(str(assets_dir() / "logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToWidth(560, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        top.layout().addWidget(logo)
        t = label("Caméra intelligente • Effets avancés • Contrôle par gestes", "H2")
        t.setAlignment(Qt.AlignCenter)
        top.layout().addWidget(t)
        v = label(f"Version {__version__}", "Muted")
        v.setAlignment(Qt.AlignCenter)
        top.layout().addWidget(v)
        lay.addWidget(top)

        row = QHBoxLayout()
        for title, text in (
            ("Confidentialité",
             "Tout le traitement (vidéo, mains, détourage, effets) est fait sur cet ordinateur. Aucune image ni vidéo "
             "n'est envoyée sur Internet et GCamtools ne contient aucune télémétrie. Seul accès réseau : le "
             "téléchargement initial des modèles officiels MediaPipe."),
            ("Webcam GCamtools",
             "GCamtools ajoute à Windows une webcam nommée « GCamtools » : choisissez-la dans Zoom, Teams, Discord, "
             "Google Meet, OBS ou votre navigateur. Elle diffuse l'image finale, effets et filtres compris."),
            ("Crédits",
             "Reconnaissance des mains et détourage : Google MediaPipe (Apache 2.0). Interface : Qt / PySide6 (LGPL). "
             "Vidéo : OpenCV (Apache 2.0), FFmpeg (LGPL). Webcam virtuelle : Softcam (MIT)."),
        ):
            p = NeonPanel(margins=(22, 18, 22, 18))
            p.layout().addWidget(label(title, "H2"))
            p.layout().addWidget(label(text, "Muted", wrap=True))
            p.layout().addStretch()
            row.addWidget(p)
        lay.addLayout(row)
        lay.addWidget(label(f"Données et journaux : {data_dir()}", "Small"))
        lay.addStretch()

    def refresh(self) -> None:
        pass

    def on_frame(self, img, st) -> None:
        pass

    def on_event(self, kind: str, data) -> None:
        pass
