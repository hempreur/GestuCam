"""Énumération des webcams (noms DirectShow sous Windows)."""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

import cv2

log = logging.getLogger(__name__)

# Noms des caméras virtuelles à ne pas proposer comme source (évite la boucle de retour).
VIRTUAL_NAMES = ("obs virtual camera", "unity video capture", "obs-camera")


@dataclass
class CameraDevice:
    index: int
    name: str
    is_virtual: bool = False


def default_backend() -> int:
    if sys.platform == "win32":
        return cv2.CAP_DSHOW
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    return cv2.CAP_V4L2 if hasattr(cv2, "CAP_V4L2") else cv2.CAP_ANY


def list_cameras(max_probe: int = 6) -> list[CameraDevice]:
    """Liste les caméras. Sous Windows, les index suivent l'ordre DirectShow."""
    if sys.platform == "win32":
        try:
            from pygrabber.dshow_graph import FilterGraph  # type: ignore

            names = FilterGraph().get_input_devices()
            return [
                CameraDevice(i, n, any(v in n.lower() for v in VIRTUAL_NAMES)) for i, n in enumerate(names)
            ]
        except Exception:
            log.warning("pygrabber indisponible : détection des caméras par sondage")
    found: list[CameraDevice] = []
    for i in range(max_probe):
        cap = cv2.VideoCapture(i, default_backend())
        ok = cap.isOpened()
        cap.release()
        if ok:
            found.append(CameraDevice(i, f"Caméra {i}"))
    return found
