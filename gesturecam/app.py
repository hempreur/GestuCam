"""Point d'entrée de l'application GCamtools."""
from __future__ import annotations

import argparse
import logging
import os
import sys
import traceback

from . import __app_name__, __version__
from .core.config import ProfileManager, Settings
from .core.logging_setup import setup_logging

log = logging.getLogger("gesturecam")


def _excepthook(exc_type, exc, tb):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    log.critical("Erreur non gérée :\n%s", text)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        if QApplication.instance():
            QMessageBox.critical(None, "GCamtools — erreur",
                                 f"Une erreur inattendue s'est produite :\n\n{exc}\n\nDétails dans le journal.")
    except Exception:
        pass


def selftest() -> int:
    """Diagnostic sans interface : dépendances, modèle, pipeline, animations, encodage vidéo."""
    import tempfile
    import time

    import numpy as np

    report, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            r = fn()
            report.append(f"[OK]     {name}" + (f" : {r}" if r else ""))
        except Exception as e:
            ok = False
            report.append(f"[ÉCHEC]  {name} : {e}")

    def _mp():
        from mediapipe.tasks.python import vision  # noqa: F401
        import mediapipe

        return mediapipe.__version__

    def _model():
        from .tracking.hand_tracker import HandTracker, find_model

        p = find_model()
        if p is None:
            raise RuntimeError("modèle absent (il sera proposé au téléchargement au démarrage)")
        t = HandTracker()
        t.load()
        hands = t.process(np.zeros((360, 640, 3), np.uint8), 0.0, True)
        t.close()
        return f"{p.name} chargé, {len(hands)} main sur image vide"

    def _seg():
        from .tracking.segmenter import SegmenterThread

        t = SegmenterThread()
        t.start()
        img = np.zeros((720, 1280, 3), np.uint8)
        import cv2

        cv2.circle(img, (640, 420), 220, (180, 160, 150), -1)
        for i in range(30):
            t.submit(img, i / 30, True)
            time.sleep(0.05)
            if t.mask() is not None:
                break
        m = t.mask()
        t.stop()
        if m is None:
            raise RuntimeError(t.error or "aucun masque produit")
        return f"masque {m.shape[1]}x{m.shape[0]} produit"

    def _vcam():
        from .output.virtual_camera import VirtualCamera

        try:
            cam = VirtualCamera()._open(640, 360, 30, "auto")
            cam.send(np.zeros((360, 640, 3), np.uint8))
            name = getattr(cam, "device", "")
            cam.close()
            return f"pilote détecté : {name}"
        except Exception as e:
            raise RuntimeError(f"aucun pilote de caméra virtuelle ({e})")

    def _pipeline():
        from .render.pipeline import Pipeline

        with tempfile.TemporaryDirectory() as d:
            s = Settings(__import__("pathlib").Path(d) / "s.json")
            s.set("capture.photo_dir", d)
            s.set("capture.video_dir", d)
            frames = []
            p = Pipeline(s, on_frame=lambda f, st: frames.append(st.fps))
            p.source_override = "test"
            p.start()
            time.sleep(1.0)
            for a in ("hearts", "fireworks", "confetti", "balloons"):
                p.trigger_animation(a, (0.5, 0.5), {"force": True})
            p.toggle_record()
            time.sleep(1.5)
            p.take_photo()
            p.toggle_record()
            time.sleep(1.0)
            p.stop()
            files = sorted(x.suffix for x in __import__("pathlib").Path(d).iterdir() if x.suffix != ".json")
            if not frames or ".jpg" not in files or ".mp4" not in files:
                raise RuntimeError(f"images={len(frames)} fichiers={files}")
            return f"{len(frames)} images rendues, photo + vidéo OK"

    check("MediaPipe", _mp)
    check("Modèle de main", _model)
    check("Détourage (flou d'arrière-plan)", _seg)
    check("Pipeline vidéo, animations, photo, enregistrement", _pipeline)
    check("Caméra virtuelle", _vcam)
    text = "GCamtools — autodiagnostic\n" + "\n".join(report)
    log.info(text)
    print(text)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="GCamtools")
    ap.add_argument("--minimized", action="store_true", help="démarrer réduit dans la zone de notification")
    ap.add_argument("--demo", action="store_true", help="utiliser une source vidéo de démonstration (sans webcam)")
    ap.add_argument("--video", help="utiliser un fichier vidéo comme source")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--selftest", action="store_true", help="autodiagnostic sans interface")
    args = ap.parse_args(argv)

    setup_logging(args.debug)
    log.info("%s %s démarre", __app_name__, __version__)
    if args.selftest:
        return selftest()
    sys.excepthook = _excepthook

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)

    from .render.pipeline import Pipeline
    from .ui import theme
    from .ui.app_context import AppContext
    from .ui.bridge import PipelineBridge
    from .ui.main_window import MainWindow

    app.setStyleSheet(theme.QSS)
    settings = Settings()
    bridge = PipelineBridge()
    pipeline = Pipeline(settings, on_frame=bridge.on_frame, on_event=bridge.on_event)
    if args.demo:
        pipeline.source_override = "test"
    elif args.video:
        pipeline.source_override = args.video
    ctx = AppContext(settings, pipeline, bridge, ProfileManager(settings))
    win = MainWindow(ctx)
    pipeline.start()
    if args.minimized or settings.get("ui.start_minimized"):
        if win._tray is None:
            win.showMinimized()
    else:
        win.show()
    code = app.exec()
    pipeline.stop()
    settings.save()
    return code


if __name__ == "__main__":
    sys.exit(main())
