"""Enregistrement vidéo (FFmpeg H.264/VP9/MJPEG ou OpenCV en secours) et capture photo."""
from __future__ import annotations

import logging
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)

VIDEO_FORMATS = {"mp4": "MP4 (H.264)", "mkv": "MKV (H.264)", "webm": "WebM (VP9)", "avi": "AVI (MJPEG)"}
PHOTO_FORMATS = {"jpg": "JPEG", "png": "PNG", "webp": "WebP"}


def timestamp_name(prefix: str, ext: str) -> str:
    return f"{prefix}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.{ext}"


def save_photo(frame: np.ndarray, folder: str | Path, fmt: str = "jpg") -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / timestamp_name("GestureCam", fmt)
    i = 1
    while path.exists():
        path = folder / timestamp_name(f"GestureCam_{i}", fmt)
        i += 1
    params = {"jpg": [cv2.IMWRITE_JPEG_QUALITY, 95], "webp": [cv2.IMWRITE_WEBP_QUALITY, 95], "png": []}[fmt]
    ok, buf = cv2.imencode("." + fmt, frame, params)
    if not ok:
        raise IOError("Encodage de la photo impossible")
    buf.tofile(str(path))  # compatible chemins Unicode
    return path


_HW_ENCODERS = [
    ("h264_nvenc", ["-preset", "p4", "-rc", "vbr", "-cq", "21", "-b:v", "0"]),  # NVIDIA
    ("h264_qsv", ["-preset", "faster", "-global_quality", "21"]),  # Intel
    ("h264_amf", ["-quality", "speed", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22"]),  # AMD
]
_hw_lock = threading.Lock()
_hw_choice: tuple[str, list[str]] | None | bool = False  # False = pas encore testé


def hardware_encoder() -> tuple[str, list[str]] | None:
    """Encodeur H.264 matériel disponible (carte graphique), testé une fois réellement."""
    global _hw_choice
    with _hw_lock:
        if _hw_choice is not False:
            return _hw_choice  # type: ignore[return-value]
        exe = ffmpeg_exe()
        _hw_choice = None
        if exe:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
            for name, args in _HW_ENCODERS:
                try:
                    r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                                        "color=black:s=320x240:d=0.2", "-c:v", name, *args, "-f", "null", "-"],
                                       capture_output=True, timeout=8, creationflags=flags)
                    if r.returncode == 0:
                        _hw_choice = (name, args)
                        log.info("Encodeur matériel : %s", name)
                        break
                except Exception:
                    continue
        return _hw_choice  # type: ignore[return-value]


def ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class Recorder:
    """Écriture asynchrone ; la durée réelle est respectée (images dupliquées/sautées selon l'horloge)."""

    def __init__(self) -> None:
        self._q: "queue.Queue[tuple[np.ndarray, float] | None]" = queue.Queue(maxsize=90)
        self._thread: threading.Thread | None = None
        self.recording = False
        self.path: Path | None = None
        self.t0 = 0.0
        self.error = ""
        self.dropped = 0
        self.encoder = ""
        # test des encodeurs matériels en arrière-plan (évite une attente au premier enregistrement)
        threading.Thread(target=hardware_encoder, daemon=True).start()

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self.t0 if self.recording else 0.0

    def start(self, folder: str | Path, fmt: str, width: int, height: int, fps: int) -> Path:
        if self.recording:
            return self.path  # type: ignore[return-value]
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        width -= width % 2
        height -= height % 2
        self.path = folder / timestamp_name("GestureCam", fmt)
        self.size = (width, height)
        self.fps = fps
        self.error = ""
        self.dropped = 0
        writer = self._open(self.path, fmt, width, height, fps)
        self.recording = True
        self.t0 = time.perf_counter()
        self._thread = threading.Thread(target=self._run, args=(writer,), name="RecorderThread", daemon=True)
        self._thread.start()
        log.info("Enregistrement démarré : %s", self.path)
        return self.path

    def stop(self) -> Path | None:
        if not self.recording:
            return None
        self.recording = False
        self._q.put(None)
        if self._thread:
            self._thread.join(timeout=15)
        self._thread = None
        log.info("Enregistrement terminé : %s", self.path)
        return self.path

    def write(self, frame: np.ndarray) -> None:
        if not self.recording:
            return
        try:
            self._q.put_nowait((frame, time.perf_counter()))
        except queue.Full:
            self.dropped += 1

    # ---------------------------------------------------------------- interne
    def _open(self, path: Path, fmt: str, w: int, h: int, fps: int):
        exe = ffmpeg_exe()
        if exe:
            big = w * h > 2_200_000 or fps > 40
            x264 = ["-c:v", "libx264", "-preset", "ultrafast" if big else "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
            hw = hardware_encoder() if fmt in ("mp4", "mkv") else None
            h264 = ["-c:v", hw[0], *hw[1], "-pix_fmt", "yuv420p"] if hw else x264
            self.encoder = hw[0] if hw else ("libx264" if fmt in ("mp4", "mkv") else fmt)
            codec = {
                "mp4": [*h264, "-movflags", "+faststart"],
                "mkv": h264,
                "webm": ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "0", "-crf", "33", "-row-mt", "1"],
                "avi": ["-c:v", "mjpeg", "-q:v", "3"],
            }[fmt]
            # entrée en YUV 4:2:0 (conversion OpenCV) : deux fois moins de données dans le tuyau qu'en BGR
            cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}",
                   "-r", str(fps), "-i", "-", *codec, str(path)]
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
            return ("ffmpeg", proc)
        fourcc = {"mp4": "mp4v", "mkv": "XVID", "webm": "VP80", "avi": "MJPG"}[fmt]
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*fourcc), fps, (w, h))
        if not vw.isOpened():
            raise IOError("Impossible de créer le fichier vidéo (codec indisponible)")
        return ("cv2", vw)

    def _run(self, writer) -> None:
        kind, obj = writer
        written = 0
        last: np.ndarray | None = None
        try:
            while True:
                item = self._q.get()
                if item is None:
                    break
                frame, ts = item
                if frame.shape[1] != self.size[0] or frame.shape[0] != self.size[1]:
                    frame = cv2.resize(frame, self.size, interpolation=cv2.INTER_AREA)
                target = int((ts - self.t0) * self.fps) + 1
                n = max(0, target - written)
                if written == 0:
                    n = max(1, n)
                if n:
                    yuv_frame = frame
                    for _ in range(min(n, self.fps)):  # rattrape au plus 1 s de retard
                        self._emit(kind, obj, yuv_frame)
                        written += 1
                last = frame
            # complète jusqu'à la durée réelle
            if last is not None:
                target = int((time.perf_counter() - self.t0) * self.fps)
                for _ in range(max(0, min(target - written, self.fps))):
                    self._emit(kind, obj, last)
        except Exception as e:
            self.error = str(e)
            log.exception("enregistrement")
        finally:
            if kind == "ffmpeg":
                try:
                    obj.stdin.close()
                    obj.wait(timeout=10)
                    err = obj.stderr.read().decode(errors="ignore").strip()
                    if obj.returncode != 0:
                        self.error = err or f"ffmpeg code {obj.returncode}"
                        log.error("ffmpeg : %s", self.error)
                except Exception:
                    log.exception("fermeture ffmpeg")
            else:
                obj.release()

    @staticmethod
    def _emit(kind: str, obj, frame: np.ndarray) -> None:
        if kind == "ffmpeg":
            yuv = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420)
            obj.stdin.write(memoryview(np.ascontiguousarray(yuv)).cast("B"))
        else:
            obj.write(frame)
