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
    track_id: int = 0  # identifiant stable d'une image à l'autre
    ghost: bool = False  # main momentanément perdue, position conservée
    world: np.ndarray | None = None  # (21, 3) coordonnées 3D en mètres (forme réelle de la main)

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


SEG_MODEL_NAME = "selfie_segmenter_landscape.tflite"
SEG_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter_landscape/float16/latest/"
    "selfie_segmenter_landscape.tflite"
)
MODELS = {MODEL_NAME: (MODEL_URL, 1_000_000), SEG_MODEL_NAME: (SEG_MODEL_URL, 50_000)}


def find_model(name: str = MODEL_NAME) -> Path | None:
    min_size = MODELS.get(name, ("", 1))[1]
    for p in (models_dir() / name, assets_dir() / "models" / name):
        if p.exists() and p.stat().st_size > min_size:
            return p
    return None


def missing_models() -> list[str]:
    return [n for n in MODELS if find_model(n) is None]


def download_model(progress: Callable[[float], None] | None = None, name: str | None = None) -> Path:
    """Télécharge les modèles officiels MediaPipe manquants (main ≈ 7,5 Mo, détourage ≈ 0,25 Mo).
    Seul accès réseau de l'application ; aucune image n'est envoyée."""
    names = [name] if name else (missing_models() or [MODEL_NAME])
    last = None
    for i, n in enumerate(names):
        last = _download_one(n, (lambda f, i=i: progress((i + f) / len(names))) if progress else None)
    return last  # type: ignore[return-value]


def _download_one(name: str, progress: Callable[[float], None] | None) -> Path:
    url = MODELS[name][0]
    dest = models_dir() / name
    tmp = dest.with_suffix(".part")
    log.info("Téléchargement du modèle %s depuis %s", name, url)
    with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:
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
        self.tracks = HandTracks()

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
        dets = []
        worlds = res.hand_world_landmarks or [None] * len(res.hand_landmarks or [])
        for lms, handed, wl in zip(res.hand_landmarks or [], res.handedness or [], worlds):
            arr = np.array([[p.x, p.y, p.z] for p in lms], dtype=np.float32)
            world = np.array([[p.x, p.y, p.z] for p in wl], dtype=np.float32) if wl else None
            label = handed[0].category_name if handed else "Right"
            score = float(handed[0].score) if handed else 0.5
            # MediaPipe suppose une image miroir ; sinon on inverse
            if not mirrored:
                label = "Left" if label == "Right" else "Right"
            dets.append((arr, label, score, world))
        return self.tracks.update(dets, t, mirrored, self.smoothing)


class HandTracks:
    """Suivi multi-mains : identifiants stables, vote gauche/droite, tolérance aux pertes brèves.

    MediaPipe renvoie les mains dans un ordre variable et se trompe souvent de côté quand deux mains
    sont proches ; on associe donc chaque détection à la piste la plus proche, on lisse chaque piste
    séparément et on décide de la latéralité par vote sur les dernières images.
    """

    GRACE = 0.22  # s pendant lesquelles une main perdue est conservée

    def __init__(self) -> None:
        self.tracks: list[dict] = []
        self._next = 1

    def reset(self) -> None:
        self.tracks.clear()

    def update(self, dets: list, t: float, mirrored: bool, smoothing: float) -> list[Hand]:
        mc, beta = smoothing_to_params(smoothing)
        centers = [d[0][[0, 5, 9, 17], :2].mean(axis=0) for d in dets]
        sizes = [float(np.linalg.norm(d[0][0, :2] - d[0][9, :2])) + 1e-3 for d in dets]
        # association gloutonne par distance (2 mains : optimal en pratique)
        pairs = []
        for i, c in enumerate(centers):
            for j, tr in enumerate(self.tracks):
                d = float(np.linalg.norm(c - tr["center"]))
                if d < max(0.25, 4.0 * sizes[i]):
                    pairs.append((d, i, j))
        pairs.sort()
        used_d, used_t, assign = set(), set(), {}
        for d, i, j in pairs:
            if i in used_d or j in used_t:
                continue
            used_d.add(i)
            used_t.add(j)
            assign[i] = j
        for i, det in enumerate(dets):
            arr, label, score = det[0], det[1], det[2]
            world = det[3] if len(det) > 3 else None
            if i in assign:
                tr = self.tracks[assign[i]]
            else:
                tr = {"id": self._next, "filter": OneEuroFilter(mc, beta), "votes": [], "first": t}
                self._next += 1
                self.tracks.append(tr)
            tr["filter"].min_cutoff, tr["filter"].beta = mc, beta
            if world is not None:
                both = tr["filter"](np.vstack([arr, world * 10.0]), t)  # lissage commun image + 3D
                tr["lm"], tr["world"] = both[:21], both[21:] / 10.0
            else:
                tr["lm"], tr["world"] = tr["filter"](arr, t), None
            tr["center"] = centers[i]
            tr["last"] = t
            tr["score"] = score
            tr["votes"] = (tr["votes"] + [(label, score)])[-12:]
            tr["seen"] = True
        # pistes expirées
        self.tracks = [tr for tr in self.tracks if t - tr.get("last", t) <= self.GRACE]
        hands: list[Hand] = []
        for tr in self.tracks:
            right = sum(s for lab, s in tr["votes"] if lab == "Right")
            left = sum(s for lab, s in tr["votes"] if lab == "Left")
            tr["label"] = "Right" if right >= left else "Left"
            ghost = not tr.pop("seen", False)
            hands.append(Hand(tr["lm"], tr["label"], tr.get("score", 0.5), tr["id"], ghost, tr.get("world")))
        # deux mains du même côté : on tranche par la position horizontale
        if len(hands) == 2 and hands[0].handedness == hands[1].handedness:
            a, b = sorted(hands, key=lambda h: h.palm_center[0])
            # image miroir : la main droite de l'utilisateur apparaît à droite
            a.handedness, b.handedness = ("Left", "Right") if mirrored else ("Right", "Left")
        return hands[:2]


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
            # 30 analyses/s suffisent aux gestes : au-delà on prendrait du processeur à la vidéo (caméra 60 i/s)
            wait = getattr(self, "_last_infer", 0.0) + 1 / 30 - time.perf_counter()
            if wait > 0:
                self._stop.wait(wait)
            self._last_infer = time.perf_counter()
            pw = int(cfg.get("process_width", 640))
            h, w = frame.shape[:2]
            if w > pw:
                frame = cv2.resize(frame, (pw, int(h * pw / w)), interpolation=cv2.INTER_AREA)
            if mirrored:
                frame = cv2.flip(frame, 1)  # image miroir analysée en petite taille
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
