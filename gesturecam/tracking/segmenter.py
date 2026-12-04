"""Détourage de la personne (MediaPipe Selfie Segmenter) pour le flou d'arrière-plan, en thread dédié."""
from __future__ import annotations

import logging
import threading
import time

import cv2
import numpy as np

from .hand_tracker import SEG_MODEL_NAME, find_model

log = logging.getLogger(__name__)


class SegmenterThread:
    """Calcule en continu un masque « personne » (0..1) sur la dernière image fournie."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._stop = threading.Event()
        self._pending: tuple[np.ndarray, float, bool] | None = None
        self._mask: np.ndarray | None = None
        self._thread: threading.Thread | None = None
        self.ready = False
        self.error = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="SegmenterThread", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._event.set()
        if self._thread:
            self._thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            self._mask = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def submit(self, frame: np.ndarray, t: float, mirrored: bool) -> None:
        with self._lock:
            self._pending = (frame, t, mirrored)
        self._event.set()

    def mask(self) -> np.ndarray | None:
        """Masque lissé (float32, ~144x256) dans le repère de l'image miroir si demandé."""
        with self._lock:
            return self._mask

    def _run(self) -> None:
        seg = None
        last_ts = 0
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            path = find_model(SEG_MODEL_NAME)
            if path is None:
                raise RuntimeError("Modèle de détourage absent.")
            opts = vision.ImageSegmenterOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=path.read_bytes()),
                running_mode=vision.RunningMode.VIDEO,
                output_confidence_masks=True,
                output_category_mask=False,
            )
            seg = vision.ImageSegmenter.create_from_options(opts)
            self.ready, self.error = True, ""
        except Exception as e:
            self.ready, self.error = False, str(e)
            log.error("Flou d'arrière-plan indisponible : %s", e)
            return
        smooth: np.ndarray | None = None
        while not self._stop.is_set():
            if not self._event.wait(0.2):
                continue
            self._event.clear()
            with self._lock:
                job, self._pending = self._pending, None
            if job is None:
                continue
            frame, t, mirrored = job
            wait = getattr(self, "_last", 0.0) + 1 / 20 - time.perf_counter()  # 20 masques/s suffisent
            if wait > 0:
                self._stop.wait(wait)
            self._last = time.perf_counter()
            small = cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA)
            if mirrored:
                small = cv2.flip(small, 1)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            ts = max(last_ts + 1, int(t * 1000))
            last_ts = ts
            try:
                res = seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)), ts)
                masks = res.confidence_masks or []
                m = masks[-1].numpy_view().astype(np.float32) if masks else None
                if m is None:
                    continue
                if m.ndim == 3:
                    m = m[..., 0]
                if m.shape != (144, 256):
                    m = cv2.resize(m, (256, 144))
                # lissage temporel : contours stables, sans scintillement
                smooth = m if smooth is None or smooth.shape != m.shape else smooth * 0.45 + m * 0.55
                with self._lock:
                    self._mask = smooth.copy()
            except Exception:
                log.exception("détourage")
                time.sleep(0.2)
        try:
            seg.close()
        except Exception:
            pass


def blur_background(out: np.ndarray, mask_full: np.ndarray, crop: tuple[float, float, float, float],
                    src_wh: tuple[int, int], strength: float) -> np.ndarray:
    """Floute l'arrière-plan de l'image de sortie à partir du masque de l'image source (repère miroir)."""
    oh, ow = out.shape[:2]
    w, h = src_wh
    mh, mw = mask_full.shape
    x0, y0, cw, ch = crop
    sx, sy = mw / w, mh / h
    a0, b0 = max(0, int(x0 * sx)), max(0, int(y0 * sy))
    a1, b1 = min(mw, int(np.ceil((x0 + cw) * sx)) + 1), min(mh, int(np.ceil((y0 + ch) * sy)) + 1)
    sub = mask_full[b0:b1, a0:a1]
    if sub.size == 0:
        return out
    m = cv2.resize(sub, (max(8, ow // 4), max(8, oh // 4)), interpolation=cv2.INTER_LINEAR)
    m = np.clip((m - 0.35) / 0.3, 0, 1)  # transition nette mais douce
    m = cv2.GaussianBlur(m, (0, 0), 2.0)
    m = cv2.resize(m, (ow, oh), interpolation=cv2.INTER_LINEAR)
    k = 8 if strength < 70 else 12
    small = cv2.resize(out, (max(4, ow // k), max(4, oh // k)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 0.6 + strength / 100.0 * 2.4)
    bg = cv2.resize(small, (ow, oh), interpolation=cv2.INTER_LINEAR)
    return cv2.blendLinear(out, bg, m.astype(np.float32), (1.0 - m).astype(np.float32))
