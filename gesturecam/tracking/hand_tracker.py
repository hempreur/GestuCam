"""Reconnaissance des mains avec MediaPipe Hand Landmarker (API Tasks), en thread dédié."""
from __future__ import annotations

import logging
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..core.paths import assets_dir, models_dir
from .smoothing import OneEuroFilter, smoothing_to_params

log = logging.getLogger(__name__)

MODEL_NAME = "hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/"
    "hand_landmarker.task"
)

# indices des articulations MediaPipe
WRIST, THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 0, 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


@dataclass
class Hand:
    landmarks: np.ndarray  # (21, 3) : x, y normalisés sur l'image source, z relatif
    handedness: str  # "Left" / "Right" (du point de vue de l'utilisateur)
    score: float = 1.0

    @property
    def palm_size(self) -> float:
        lm = self.landmarks
        return float(np.linalg.norm(lm[WRIST, :2] - lm[MIDDLE_MCP, :2]) + 1e-6)

    @property
    def palm_center(self) -> np.ndarray:
        return self.landmarks[[WRIST, INDEX_MCP, MIDDLE_MCP, PINKY_MCP], :2].mean(axis=0)


@dataclass
class HandsResult:
    hands: list[Hand] = field(default_factory=list)
    timestamp: float = 0.0
    frame_seq: int = 0
    seq: int = 0
    aspect: float = 16 / 9  # largeur / hauteur de l'image analysée
    infer_ms: float = 0.0


class ModelError(RuntimeError):
    pass


def find_model() -> Path | None:
    for p in (models_dir() / MODEL_NAME, assets_dir() / "models" / MODEL_NAME):
        if p.exists() and p.stat().st_size > 1_000_000:
            return p
    return None


def download_model(progress: Callable[[float], None] | None = None) -> Path:
    """Télécharge le modèle officiel MediaPipe (environ 7,5 Mo). Seul accès réseau de l'application."""
    dest = models_dir() / MODEL_NAME
    tmp = dest.with_suffix(".part")
    log.info("Téléchargement du modèle de main depuis %s", MODEL_URL)
    with urllib.request.urlopen(MODEL_URL, timeout=30) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)
    tmp.replace(dest)
    return dest


class HandTracker:
    """Enveloppe MediaPipe : détecte jusqu'à deux mains et lisse les articulations."""

    def __init__(self, max_hands: int = 2, detection_conf: float = 0.6, presence_conf: float = 0.5,
                 tracking_conf: float = 0.5, smoothing: float = 0.5):
        self.max_hands = max_hands
        self.detection_conf = detection_conf
        self.presence_conf = presence_conf
        self.tracking_conf = tracking_conf
        self.smoothing = smoothing
        self._landmarker = None
        self._last_ts_ms = 0
        self._filters: dict[str, OneEuroFilter] = {}

    def load(self) -> None:
        path = find_model()
        if path is None:
            raise ModelError("Modèle de reconnaissance des mains absent.")
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except Exception as e:  # pragma: no cover - dépend de l'installation
            raise ModelError(f"MediaPipe n'est pas installé correctement : {e}") from e
        # model_asset_buffer : évite les soucis de chemins avec accents sous Windows
        base = mp_python.BaseOptions(model_asset_buffer=path.read_bytes())
        opts = vision.HandLandmarkerOptions(
            base_options=base,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=self.max_hands,
            min_hand_detection_confidence=self.detection_conf,
            min_hand_presence_confidence=self.presence_conf,
            min_tracking_confidence=self.tracking_conf,
        )
        self._mp = mp
        self._landmarker = vision.HandLandmarker.create_from_options(opts)
        log.info("Hand Landmarker chargé (%s)", path)

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
        self._landmarker = None

    def process(self, frame_bgr: np.ndarray, t: float, mirrored: bool) -> list[Hand]:
        if self._landmarker is None:
            return []
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        ts_ms = max(self._last_ts_ms + 1, int(t * 1000))
        self._last_ts_ms = ts_ms
        res = self._landmarker.detect_for_video(image, ts_ms)
        hands: list[Hand] = []
        seen: set[str] = set()
        mc, beta = smoothing_to_params(self.smoothing)
        for lms, handed in zip(res.hand_landmarks or [], res.handedness or []):
            arr = np.array([[p.x, p.y, p.z] for p in lms], dtype=np.float32)
            label = handed[0].category_name if handed else "Right"
            score = float(handed[0].score) if handed else 1.0
            # MediaPipe suppose une image miroir ; sinon on inverse
            if not mirrored:
                label = "Left" if label == "Right" else "Right"
            if label in seen:  # deux mains avec la même étiquette : on dédoublonne
                label = "Left" if label == "Right" else "Right"
            seen.add(label)
            f = self._filters.get(label)
            if f is None:
                f = self._filters[label] = OneEuroFilter(mc, beta)
            f.min_cutoff, f.beta = mc, beta
            hands.append(Hand(f(arr, t), label, score))
        for k in list(self._filters):
            if k not in seen:
                self._filters[k].reset()
        return hands


class TrackerThread:
    """Analyse en continu la dernière image fournie ; ne bloque jamais le rendu."""

    def __init__(self, on_error: Callable[[str], None] | None = None):
        self._on_error = on_error
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._stop = threading.Event()
        self._pending: tuple[np.ndarray, int, float, bool] | None = None
        self._result = HandsResult()
        self._seq = 0
        self._thread: threading.Thread | None = None
        self._config: dict = {}
        self._reload = True
        self.ready = False
        self.error = ""

    def configure(self, cfg: dict) -> None:
        with self._lock:
            if cfg != self._config:
                self._config = dict(cfg)
                self._reload = True

    def reload(self) -> None:
        """Force le rechargement du modèle (après téléchargement par exemple)."""
        with self._lock:
            self._reload = True
        self._event.set()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="TrackerThread", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._event.set()
        if self._thread:
            self._thread.join(timeout=3.0)
        self._thread = None

    def submit(self, frame: np.ndarray, frame_seq: int, t: float, mirrored: bool) -> None:
        with self._lock:
            self._pending = (frame, frame_seq, t, mirrored)
        self._event.set()

    def result(self) -> HandsResult:
        with self._lock:
            return self._result

    def _run(self) -> None:
        tracker: HandTracker | None = None
        while not self._stop.is_set():
            if not self._event.wait(0.2) and not self._reload:
                continue
            self._event.clear()
            with self._lock:
                job, self._pending = self._pending, None
                reload, cfg = self._reload, dict(self._config)
                self._reload = False
            if reload:
                if tracker:
                    tracker.close()
                tracker = HandTracker(
                    cfg.get("max_hands", 2), cfg.get("detection_confidence", 0.6),
                    cfg.get("presence_confidence", 0.5), cfg.get("tracking_confidence", 0.5),
                    cfg.get("smoothing", 0.5),
                )
                try:
                    tracker.load()
                    self.ready, self.error = True, ""
                except Exception as e:
                    self.ready, self.error = False, str(e)
                    log.error("Suivi des mains indisponible : %s", e)
                    if self._on_error:
                        self._on_error(str(e))
                    tracker = None
            if job is None or tracker is None:
                continue
            frame, frame_seq, t, mirrored = job
            pw = int(cfg.get("process_width", 640))
            h, w = frame.shape[:2]
            if w > pw:
                frame = cv2.resize(frame, (pw, int(h * pw / w)), interpolation=cv2.INTER_AREA)
            t0 = time.perf_counter()
            try:
                hands = tracker.process(frame, t, mirrored)
            except Exception:
                log.exception("erreur d'inférence")
                hands = []
            self._seq += 1
            with self._lock:
                self._result = HandsResult(hands, t, frame_seq, self._seq, w / h, (time.perf_counter() - t0) * 1000)
        if tracker:
            tracker.close()
