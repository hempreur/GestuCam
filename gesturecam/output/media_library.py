"""Historique des captures (photos et vidéos) avec vignettes."""
from __future__ import annotations

import os
import sys
import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".avi"}


@dataclass
class MediaItem:
    path: Path
    kind: str  # photo | video
    mtime: float
    size: int


def list_media(photo_dir: str, video_dir: str, limit: int = 300) -> list[MediaItem]:
    items: list[MediaItem] = []
    seen: set[Path] = set()
    for folder in {photo_dir, video_dir}:
        p = Path(folder)
        if not p.is_dir():
            continue
        for f in p.iterdir():
            ext = f.suffix.lower()
            if f in seen or not f.is_file() or ext not in PHOTO_EXT | VIDEO_EXT:
                continue
            seen.add(f)
            st = f.stat()
            items.append(MediaItem(f, "photo" if ext in PHOTO_EXT else "video", st.st_mtime, st.st_size))
    items.sort(key=lambda m: m.mtime, reverse=True)
    return items[:limit]


def thumbnail(item: MediaItem, w: int = 240, h: int = 135) -> np.ndarray | None:
    img = None
    if item.kind == "photo":
        data = np.fromfile(str(item.path), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_REDUCED_COLOR_4)
    else:
        cap = cv2.VideoCapture(str(item.path))
        n = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if n and n > 10:
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(15, n - 1))
        ok, img = cap.read()
        cap.release()
        if not ok:
            img = None
    if img is None:
        return None
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    img = cv2.resize(img, (int(iw * s) + 1, int(ih * s) + 1), interpolation=cv2.INTER_AREA)
    y0, x0 = (img.shape[0] - h) // 2, (img.shape[1] - w) // 2
    return img[y0:y0 + h, x0:x0 + w].copy()


def open_path(path: str | Path) -> None:
    """Ouvre un fichier ou un dossier avec l'application par défaut du système."""
    path = str(path)
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
