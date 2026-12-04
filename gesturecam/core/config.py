"""Paramètres persistants (JSON) et profils d'effets."""
from __future__ import annotations

import copy
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from ..filters.enhance import default_color, default_enhance
from ..gestures.catalog import default_bindings
from .paths import data_dir, default_photo_dir, default_video_dir, profiles_dir

log = logging.getLogger(__name__)

CONFIG_VERSION = 5


def default_config() -> dict:
    return {
        "version": CONFIG_VERSION,
        "camera": {"index": 0, "width": 1920, "height": 1080, "fps": 30, "mirror": True, "api": "dshow",
                   "fourcc": "MJPG"},
        "output": {"width": 1280, "height": 720, "fps": 30},
        "virtual_camera": {"start_on_launch": False, "backend": "auto", "include_hud": False, "max_height": 1080},
        "tracking": {
            "enabled": True,
            "max_hands": 2,
            "detection_confidence": 0.5,
            "presence_confidence": 0.4,
            "tracking_confidence": 0.4,
            "process_width": 640,
            "smoothing": 0.5,
            "handedness": "right",  # main dominante : "right" ou "left"
        },
        "gestures": {
            "sensitivity": 1.0,
            "pinch_on": 0.30,
            "pinch_off": 0.42,
            "stable_time": 0.10,
            "spread_threshold": 0.45,
            "show_landmarks": True,
            "show_hud": True,
            "bindings": default_bindings(),
            "custom": [],  # gestes appris : {id, name, samples:[[63 floats]], threshold}
        },
        "viewport": {"max_zoom": 4.0, "zoom_speed": 1.0, "pan_speed": 1.0, "smoothing": 0.25},
        "image": {
            "brightness": 0.0,  # -100..100
            "contrast": 0.0,  # -100..100
            "saturation": 0.0,  # -100..100
            "exposure": 0.0,  # -100..100 (logiciel si le matériel ne le permet pas)
            "gamma": 1.0,
            "sharpness": 0.0,  # 0..100
            "filter": "none",
            "filter_strength": 1.0,
            "favorite_filter": "cinema",
            "vignette": 0.0,  # 0..100
            "bg_blur": False,
            "bg_blur_strength": 60.0,
            "favorites": [],
            "grain": 0.0,
            "bloom": 0.0,
        },
        "hardware": {"autofocus": True, "focus": 0.5, "auto_exposure": True, "exposure": 0.5,
                     "auto_wb": True, "wb_temperature": 4600},
        "enhance": default_enhance(),
        "color": default_color(),
        "enhance_preset": "raw",
        "animations": {"enabled": True, "max_particles": 1500, "effects": {}, "custom": []},
        "capture": {
            "photo_dir": str(default_photo_dir()),
            "video_dir": str(default_video_dir()),
            "photo_format": "jpg",
            "video_format": "mp4",
            "video_scale": 1.0,
            "video_fps": 30,
            "photo_countdown": 0,
        },
        "performance": {"mode": "balanced"},  # quality | balanced | eco
        "ui": {"autostart": False, "start_minimized": False, "last_page": 0, "confirm_quit": False},
        "active_profile": "Par défaut",
    }


def deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def migrate(raw: dict) -> dict:
    """Met à niveau un fichier de paramètres d'une version précédente."""
    v = int(raw.get("version", 1))
    if v < 2:
        cam = raw.setdefault("camera", {})
        # v1 capturait en 1280x720 : la capture 1080p réduite en 720p donne une image bien plus fine
        if cam.get("width") == 1280 and cam.get("height") == 720:
            cam["width"], cam["height"] = 1920, 1080
        # v1 pouvait laisser la webcam en exposition manuelle : on repart en automatique
        hw = raw.setdefault("hardware", {})
        hw["auto_exposure"] = True
        hw["autofocus"] = True
        raw["version"] = 2
    if v < 3:
        # détection à deux mains plus tolérante
        tr = raw.setdefault("tracking", {})
        if tr.get("detection_confidence", 0.6) >= 0.6:
            tr["detection_confidence"] = 0.5
        tr["presence_confidence"] = 0.4
        if tr.get("tracking_confidence", 0.5) >= 0.5:
            tr["tracking_confidence"] = 0.4
        # réactions façon FaceTime
        apple = {"THUMBS_UP": ("none", "thumbs_up"), "THUMBS_DOWN": ("none", "thumbs_down"),
                 "TWO_THUMBS_UP": (None, "fireworks"), "TWO_V": (None, "confetti")}
        b = raw.setdefault("gestures", {}).setdefault("bindings", {})
        for gid, (action, anim) in apple.items():
            if gid in b and isinstance(b[gid], dict):
                if action is not None:
                    b[gid]["action"] = action
                b[gid]["animation"] = anim
        raw["version"] = 3
    if v < 4:
        # nouvelle liste de gestes (GCamtools) : suppression du superflu, voile noir, filtres, OK
        from ..gestures.catalog import REMOVED_ACTIONS, REMOVED_GESTURES

        defaults = default_bindings()
        b = raw.setdefault("gestures", {}).setdefault("bindings", {})
        for gid in list(b):
            if gid in REMOVED_GESTURES:
                del b[gid]
            elif isinstance(b[gid], dict) and b[gid].get("action") in REMOVED_ACTIONS:
                b[gid]["action"] = "none"
        for gid in ("FIST", "THREE", "ROCK", "OK", "OPEN_PALM"):
            b[gid] = defaults[gid]
        for k in ("swipe_distance", "swipe_time"):
            raw["gestures"].pop(k, None)
        raw["version"] = 4
    if v < 5:
        # l'image de la webcam telle quelle, sans retouche logicielle (les retouches restent disponibles)
        from ..filters.enhance import PRESETS

        raw["enhance"] = dict(PRESETS["raw"][1])
        raw["color"] = dict(PRESETS["raw"][2])
        raw["enhance_preset"] = "raw"
        img = raw.setdefault("image", {})
        img.update({"brightness": 0.0, "contrast": 0.0, "saturation": 0.0, "exposure": 0.0, "gamma": 1.0,
                    "sharpness": 0.0, "filter": "none", "vignette": 0.0, "grain": 0.0, "bloom": 0.0})
        # les anciens gestes de réglage pouvaient bloquer la mise au point en manuel (image floue)
        hw = raw.setdefault("hardware", {})
        hw.update({"autofocus": True, "auto_exposure": True, "auto_wb": True})
        raw["version"] = 5
    return raw


class Settings:
    """Paramètres thread-safe avec accès par chemin pointé ("camera.fps")."""

    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "settings.json")
        self._lock = threading.RLock()
        self.data = default_config()
        self.revision = 0  # incrémenté à chaque modification (reconfiguration des moteurs)
        self.load()

    # ------------------------------------------------------------------ I/O
    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            raw = migrate(raw)
            with self._lock:
                self.data = deep_merge(default_config(), raw)
                # nouveaux gestes ajoutés dans une version ultérieure
                for gid, b in default_bindings().items():
                    self.data["gestures"]["bindings"].setdefault(gid, b)
                from ..gestures.catalog import REMOVED_GESTURES

                for gid in REMOVED_GESTURES:  # deep_merge réintroduit les valeurs par défaut historiques
                    self.data["gestures"]["bindings"].pop(gid, None)
                self.revision += 1
        except Exception:  # fichier corrompu : on repart des valeurs par défaut
            log.exception("Paramètres illisibles, valeurs par défaut utilisées")
            backup = self.path.with_suffix(".corrupt.json")
            try:
                self.path.replace(backup)
            except OSError:
                pass

    def save(self) -> None:
        with self._lock:
            text = json.dumps(self.data, indent=2, ensure_ascii=False)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.path)

    # ------------------------------------------------------------- accès
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            node: Any = self.data
            for part in key.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            parts = key.split(".")
            node = self.data
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
            self.revision += 1

    def touch(self) -> None:
        """Signale une modification faite directement dans un sous-dictionnaire."""
        with self._lock:
            self.revision += 1

    def section(self, key: str) -> dict:
        v = self.get(key)
        return v if isinstance(v, dict) else {}

    def reset(self) -> None:
        with self._lock:
            self.data = default_config()
            self.revision += 1


# ------------------------------------------------------------------ profils

PROFILE_KEYS = ["gestures.bindings", "gestures.sensitivity", "animations", "image"]


def _safe_name(name: str) -> str:
    s = re.sub(r"[^\w\- ]", "_", name, flags=re.UNICODE).strip()
    return s or "profil"


class ProfileManager:
    """Profils d'effets : associations de gestes, animations et réglages d'image."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def list(self) -> list[str]:
        names = sorted(p.stem for p in profiles_dir().glob("*.json"))
        if "Par défaut" not in names:
            names.insert(0, "Par défaut")
        return names

    def _path(self, name: str) -> Path:
        return profiles_dir() / f"{_safe_name(name)}.json"

    def save(self, name: str) -> None:
        payload = {k: self.settings.get(k) for k in PROFILE_KEYS}
        payload["name"] = name
        self._path(name).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self.settings.set("active_profile", name)
        self.settings.save()

    def load(self, name: str) -> bool:
        p = self._path(name)
        if name == "Par défaut" and not p.exists():
            d = default_config()
            payload = {k: _get(d, k) for k in PROFILE_KEYS}
        elif p.exists():
            payload = json.loads(p.read_text(encoding="utf-8"))
        else:
            return False
        for k in PROFILE_KEYS:
            if k in payload:
                cur = self.settings.get(k)
                val = payload[k]
                if isinstance(cur, dict) and isinstance(val, dict):
                    val = deep_merge(cur if k != "gestures.bindings" else default_bindings(), val)
                self.settings.set(k, val)
        self.settings.set("active_profile", name)
        self.settings.save()
        return True

    def delete(self, name: str) -> None:
        p = self._path(name)
        if p.exists():
            p.unlink()

    def export(self, name: str, dest: Path) -> None:
        self.save(name)
        dest.write_text(self._path(name).read_text(encoding="utf-8"), encoding="utf-8")

    def import_file(self, src: Path) -> str:
        payload = json.loads(src.read_text(encoding="utf-8"))
        name = payload.get("name") or src.stem
        self._path(name).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return name


def _get(d: dict, key: str) -> Any:
    node: Any = d
    for p in key.split("."):
        node = node[p]
    return node
