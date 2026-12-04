"""Moteur webcam : capture dans un thread dédié, toujours la dernière image disponible."""
from __future__ import annotations

import logging
import math
import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from .devices import default_backend

log = logging.getLogger(__name__)


@dataclass
class CameraCapabilities:
    focus: bool = False
    autofocus: bool = False
    exposure: bool = False
    auto_exposure: bool = False
    white_balance: bool = False
    auto_wb: bool = False
    settings_dialog: bool = False
    backend: str = ""
    fourcc: str = ""
    actual_width: int = 0
    actual_height: int = 0
    actual_fps: float = 0.0


@dataclass
class FrameItem:
    frame: np.ndarray
    seq: int
    timestamp: float


@dataclass
class CameraStatus:
    state: str = "stopped"  # stopped | opening | running | error
    message: str = ""
    fps: float = 0.0
    caps: CameraCapabilities = field(default_factory=CameraCapabilities)


class TestPatternSource:
    """Source synthétique (mode démo / tests) quand aucune webcam n'est disponible."""

    def __init__(self, width: int, height: int, fps: float):
        self.w, self.h, self.fps = width, height, fps
        self.t0 = time.perf_counter()
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        self._xx, self._yy = xx / width, yy / height

    def read(self) -> tuple[bool, np.ndarray]:
        time.sleep(1.0 / self.fps)
        t = time.perf_counter() - self.t0
        b = (0.5 + 0.5 * np.sin(self._xx * 6 + t)) * 120 + 40
        g = (0.5 + 0.5 * np.sin(self._yy * 5 - t * 0.7)) * 90 + 30
        r = (0.5 + 0.5 * np.sin((self._xx + self._yy) * 4 + t * 1.3)) * 140 + 50
        img = np.dstack([b, g, r]).astype(np.uint8)
        cv2.putText(img, "GCAMTOOLS - mode demo", (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(img, (int(self.w / 2 + math.cos(t) * self.w / 4), int(self.h / 2 + math.sin(t) * self.h / 5)), 40, (255, 255, 255), -1, cv2.LINE_AA)
        return True, img

    def release(self) -> None:
        pass


class CameraEngine:
    """Ouvre la webcam dans un thread, expose la dernière image et les réglages matériels."""

    def __init__(self, on_status: Callable[[CameraStatus], None] | None = None):
        self._on_status = on_status
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest: FrameItem | None = None
        self._seq = 0
        self._commands: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self.status = CameraStatus()
        self.source: int | str = 0
        self.width, self.height, self.fps = 1920, 1080, 30
        self.api = "dshow"  # dshow | msmf (Windows)
        self.fourcc = "MJPG"  # MJPG | YUY2 | auto
        self.parallel_decode = False  # décodage MJPG multi-cœurs (4K / 60 i/s)
        self._pool: ThreadPoolExecutor | None = None
        self._inflight = 0
        self._decode_fail = 0

    # ---------------------------------------------------------------- public
    def start(self, source: int | str, width: int, height: int, fps: int, api: str = "dshow",
              fourcc: str = "MJPG") -> None:
        self.stop()
        self.source, self.width, self.height, self.fps = source, width, height, fps
        self.api, self.fourcc = api, fourcc
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="CaptureThread", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            self._latest = None

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def latest(self) -> FrameItem | None:
        with self._lock:
            return self._latest

    def wait_frame(self, after_seq: int, timeout: float = 0.5) -> FrameItem | None:
        """Attend une image plus récente que after_seq."""
        with self._cond:
            end = time.perf_counter() + timeout
            while not self._stop.is_set():
                if self._latest is not None and self._latest.seq > after_seq:
                    return self._latest
                rem = end - time.perf_counter()
                if rem <= 0:
                    return None
                self._cond.wait(rem)
        return None

    def _publish(self, frame: np.ndarray, seq: int, ts: float) -> None:
        with self._cond:
            if self._latest is None or seq > self._latest.seq:
                self._latest = FrameItem(frame, seq, ts)
                self._cond.notify_all()

    def _decode_job(self, buf: np.ndarray, seq: int, ts: float) -> None:
        try:
            img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if img is not None:
                self._publish(img, seq, ts)
            else:
                self._decode_fail += 1
        finally:
            with self._lock:
                self._inflight -= 1

    def _try_raw_mode(self, cap) -> bool:
        """Demande à DirectShow les images JPEG brutes pour les décoder sur plusieurs cœurs."""
        try:
            if not cap.set(cv2.CAP_PROP_CONVERT_RGB, 0):
                return False
            ok, f = cap.read()
            if ok and f is not None and (f.ndim == 1 or (f.ndim == 2 and min(f.shape) == 1)):
                buf = f.reshape(-1)
                if len(buf) > 2 and buf[0] == 0xFF and buf[1] == 0xD8:  # en-tête JPEG
                    return True
            cap.set(cv2.CAP_PROP_CONVERT_RGB, 1)
        except Exception:
            pass
        return False

    def set_property(self, name: str, value: float | bool) -> None:
        """Réglage matériel (focus, autofocus, exposure, auto_exposure, settings_dialog)."""
        self._commands.put((name, value))

    # -------------------------------------------------------------- interne
    def _emit(self, state: str, message: str = "") -> None:
        self.status.state = state
        self.status.message = message
        if self._on_status:
            try:
                self._on_status(self.status)
            except Exception:
                log.exception("callback statut caméra")

    def _open(self):
        if self.source == "test":
            return TestPatternSource(self.width, self.height, self.fps)
        if isinstance(self.source, str):
            cap = cv2.VideoCapture(self.source)
        else:
            cap = cv2.VideoCapture(int(self.source), self._api_id())
            if not cap.isOpened():
                cap = cv2.VideoCapture(int(self.source))
        if not cap.isOpened():
            return None
        if not isinstance(self.source, str):
            # MJPG : nécessaire pour obtenir 1080p/720p à 30 i/s sur la plupart des webcams USB.
            # YUY2 : non compressé (aucun artefact) mais souvent limité à 5-10 i/s en haute définition.
            if self.fourcc in ("MJPG", "YUY2"):
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass
        return cap

    def _api_id(self) -> int:
        import sys

        if sys.platform == "win32":
            return cv2.CAP_MSMF if self.api == "msmf" else cv2.CAP_DSHOW
        return default_backend()

    @property
    def is_dshow(self) -> bool:
        import sys

        return sys.platform == "win32" and self.api != "msmf" and not isinstance(self.source, str)

    def _probe_caps(self, cap) -> CameraCapabilities:
        caps = CameraCapabilities()
        if isinstance(cap, TestPatternSource):
            caps.actual_width, caps.actual_height, caps.actual_fps = cap.w, cap.h, cap.fps
            return caps
        caps.actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        caps.actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        caps.actual_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)

        def supported(prop: int) -> bool:
            # IMPORTANT : lecture seule. Écrire une valeur (même identique) fait passer la webcam
            # en mode manuel sous DirectShow et fige l'exposition / la mise au point.
            try:
                return cap.get(prop) != -1
            except Exception:
                return False

        caps.focus = supported(cv2.CAP_PROP_FOCUS)
        caps.autofocus = supported(cv2.CAP_PROP_AUTOFOCUS)
        caps.exposure = supported(cv2.CAP_PROP_EXPOSURE)
        caps.auto_exposure = caps.exposure
        caps.white_balance = supported(cv2.CAP_PROP_WB_TEMPERATURE) or supported(cv2.CAP_PROP_WHITE_BALANCE_BLUE_U)
        caps.auto_wb = caps.white_balance
        caps.settings_dialog = self.is_dshow
        caps.backend = "DirectShow" if self.is_dshow else ("Media Foundation" if self.api == "msmf" else "")
        try:
            code = int(cap.get(cv2.CAP_PROP_FOURCC))
            caps.fourcc = "".join(chr((code >> (8 * i)) & 0xFF) for i in range(4)).strip("\x00 ")
        except Exception:
            caps.fourcc = ""
        return caps

    def _apply_command(self, cap, name: str, value) -> None:
        if isinstance(cap, TestPatternSource):
            return
        dshow = self.is_dshow
        auto_on, auto_off = (1.0, 0.0) if dshow else (0.75, 0.25)  # conventions DirectShow / V4L2
        try:
            if name == "autofocus":
                cap.set(cv2.CAP_PROP_AUTOFOCUS, 1 if value else 0)
            elif name == "focus":
                # valeur normalisée 0..1 -> plage typique 0..255
                cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
                cap.set(cv2.CAP_PROP_FOCUS, float(value) * 255.0)
            elif name == "auto_exposure":
                cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, auto_on if value else auto_off)
            elif name == "exposure":
                # 0..1 -> échelle log2 DirectShow (-11 sombre .. -2 clair)
                if not dshow:
                    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, auto_off)
                cap.set(cv2.CAP_PROP_EXPOSURE, -11.0 + float(value) * 9.0)
            elif name == "auto_wb":
                cap.set(cv2.CAP_PROP_AUTO_WB, 1 if value else 0)
            elif name == "wb_temperature":
                cap.set(cv2.CAP_PROP_AUTO_WB, 0)
                if not cap.set(cv2.CAP_PROP_WB_TEMPERATURE, float(value)):
                    cap.set(cv2.CAP_PROP_WHITE_BALANCE_BLUE_U, float(value))
            elif name == "reset_auto":
                # remet la webcam entièrement en automatique (exposition, mise au point, blancs)
                cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, auto_on)
                cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
                cap.set(cv2.CAP_PROP_AUTO_WB, 1)
            elif name == "settings_dialog":
                cap.set(cv2.CAP_PROP_SETTINGS, 1)
        except Exception:
            log.exception("réglage caméra %s", name)

    def _run(self) -> None:
        self._emit("opening", f"Ouverture de la caméra {self.source}…")
        cap = None
        fps_t0, fps_n = time.perf_counter(), 0
        failures = 0
        while not self._stop.is_set():
            if cap is None:
                cap = self._open()
                if cap is None:
                    self._emit("error", "Impossible d'ouvrir la caméra (occupée ou débranchée). Nouvel essai…")
                    self._stop.wait(2.0)
                    continue
                self.status.caps = self._probe_caps(cap)
                raw = False
                self._decode_fail = 0
                big = self.width * self.height >= 2560 * 1440 or self.fps >= 50
                if big and self.fourcc in ("MJPG", "auto") and self.is_dshow and self.status.caps.fourcc in ("MJPG", ""):
                    raw = self._try_raw_mode(cap)
                    if raw and self._pool is None:
                        self._pool = ThreadPoolExecutor(max_workers=max(2, min(6, (os.cpu_count() or 4) - 2)),
                                                        thread_name_prefix="MJPEGDecode")
                self.parallel_decode = raw
                c = self.status.caps
                log.info("caméra ouverte : demandé %dx%d@%s %s, obtenu %dx%d@%.0f %s, décodage parallèle=%s",
                         self.width, self.height, self.fps, self.fourcc, c.actual_width, c.actual_height,
                         c.actual_fps, c.fourcc or "?", raw)
                mode = " · décodage parallèle" if raw else ""
                self._emit("running", f"{self.status.caps.actual_width}×{self.status.caps.actual_height}{mode}")
                failures = 0
            while not self._commands.empty():
                try:
                    n, v = self._commands.get_nowait()
                    self._apply_command(cap, n, v)
                except queue.Empty:
                    break
            ok, frame = cap.read()
            if not ok or frame is None:
                failures += 1
                if isinstance(self.source, str) and self.source != "test":
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # boucle sur un fichier vidéo
                    continue
                if failures > 30:
                    self._emit("error", "Flux caméra interrompu, reconnexion…")
                    cap.release()
                    cap = None
                    self._stop.wait(1.0)
                continue
            failures = 0
            if isinstance(self.source, str) and self.source != "test":
                time.sleep(1.0 / max(1, self.fps))
            self._seq += 1
            if raw and (frame.ndim == 1 or (frame.ndim == 2 and min(frame.shape) == 1)):
                workers = self._pool._max_workers if self._pool else 2  # type: ignore[union-attr]
                with self._lock:
                    busy = self._inflight >= workers * 2
                    if not busy:
                        self._inflight += 1
                if not busy:  # sinon l'image est sautée : la latence reste faible
                    self._pool.submit(self._decode_job, frame.reshape(-1).copy(), self._seq, time.perf_counter())  # type: ignore[union-attr]
                if self._decode_fail > 10:  # format brut inattendu : retour au décodage normal
                    log.warning("décodage parallèle désactivé")
                    cap.set(cv2.CAP_PROP_CONVERT_RGB, 1)
                    raw = self.parallel_decode = False
            else:
                self._publish(frame, self._seq, time.perf_counter())
            fps_n += 1
            now = time.perf_counter()
            if now - fps_t0 >= 1.0:
                self.status.fps = fps_n / (now - fps_t0)
                fps_t0, fps_n = now, 0
        if cap is not None:
            cap.release()
        self._emit("stopped", "Caméra arrêtée")
