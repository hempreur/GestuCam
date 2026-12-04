"""Sortie caméra virtuelle Windows (via pyvirtualcam : OBS Virtual Camera ou Unity Capture).

Le flux envoyé est l'image finale : zoom, cadrage, filtres ET animations.
"""
from __future__ import annotations

import logging
import queue
import threading
from typing import Callable

import cv2
import numpy as np

log = logging.getLogger(__name__)

BACKENDS = {
    "auto": "Automatique (GestureCam si installée)",
    "gesturecam": "Webcam GestureCam (native)",
    "obs": "OBS Virtual Camera",
    "unitycapture": "Unity Capture",
}


class VirtualCamera:
    def __init__(self, on_status: Callable[[bool, str], None] | None = None):
        self._on_status = on_status
        self._q: "queue.Queue[np.ndarray | None]" = queue.Queue(maxsize=2)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.running = False
        self.device = ""
        self.error = ""
        self.frames_sent = 0
        self.size = (1280, 720)

    def start(self, width: int, height: int, fps: int, backend: str = "auto") -> None:
        self.stop()
        while True:  # vide la file (le marqueur d'arrêt de l'ancien thread ne doit pas arrêter le nouveau)
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        self._stop.clear()
        self.size = (width, height)
        self.frames_sent = 0
        self._thread = threading.Thread(target=self._run, args=(width, height, fps, backend),
                                        name="VirtualCamThread", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
        if self._thread:
            self._thread.join(timeout=3.0)
        self._thread = None
        self.running = False

    def send(self, frame: np.ndarray) -> None:
        """Non bloquant : si la sortie est en retard, l'image la plus ancienne est abandonnée."""
        if not self.running:
            return
        try:
            self._q.put_nowait(frame)
        except queue.Full:
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(frame)
            except queue.Full:
                pass

    def _status(self, ok: bool, msg: str) -> None:
        if self._on_status:
            try:
                self._on_status(ok, msg)
            except Exception:
                log.exception("statut caméra virtuelle")

    def _open(self, width: int, height: int, fps: int, backend: str):
        from . import native_vcam

        if backend == "gesturecam" or (backend == "auto" and native_vcam.is_registered()):
            return native_vcam.NativeCamera(width, height, fps)
        import pyvirtualcam

        return pyvirtualcam.Camera(width, height, fps, fmt=pyvirtualcam.PixelFormat.BGR,
                                   backend=None if backend == "auto" else backend)

    def _run(self, width: int, height: int, fps: int, backend: str) -> None:
        width -= width % 4
        height -= height % 4
        try:
            cam = self._open(width, height, fps, backend)
        except Exception as e:
            self.error = (
                "Aucune webcam virtuelle disponible. Installez la webcam GestureCam (Paramètres → "
                f"Caméra virtuelle → Installer) ou OBS Studio. Détail : {e}"
            )
            log.error(self.error)
            self._status(False, self.error)
            return
        self.device = getattr(cam, "device", "") or BACKENDS.get(backend, backend)
        self.running, self.error = True, ""
        self._status(True, f"Caméra virtuelle active : {self.device}")
        log.info("Caméra virtuelle démarrée (%s) %dx%d@%d", self.device, width, height, fps)
        try:
            while not self._stop.is_set():
                try:
                    frame = self._q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if frame is None:
                    break
                if frame.shape[1] != width or frame.shape[0] != height:
                    frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
                cam.send(np.ascontiguousarray(frame))
                self.frames_sent += 1
        except Exception as e:
            self.error = f"Erreur caméra virtuelle : {e}"
            log.exception("caméra virtuelle")
            self._status(False, self.error)
        finally:
            self.running = False
            try:
                cam.close()
            except Exception:
                pass
            if not self.error:
                self._status(False, "Caméra virtuelle arrêtée")
