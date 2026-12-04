"""Emplacements des fichiers de l'application (données, modèles, captures)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "GestureCam"  # dossier de données (inchangé pour conserver les réglages)
BRAND = "GCamtools"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Racine des ressources embarquées (dossier source ou bundle PyInstaller)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    return resource_root() / "assets"


def data_dir() -> Path:
    """Dossier des données utilisateur (%APPDATA%\\GestureCam sous Windows)."""
    override = os.environ.get("GESTURECAM_HOME")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / APP_DIR_NAME
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def models_dir() -> Path:
    d = data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def profiles_dir() -> Path:
    d = data_dir() / "profiles"
    d.mkdir(parents=True, exist_ok=True)
    return d


def custom_animations_dir() -> Path:
    d = data_dir() / "animations"
    d.mkdir(parents=True, exist_ok=True)
    return d


def logs_dir() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _user_folder(kind: str) -> Path:
    home = Path.home()
    names = {"pictures": ["Pictures", "Images"], "videos": ["Videos", "Vidéos"]}[kind]
    for n in names:
        if (home / n).is_dir():
            return home / n
    return home / names[0]


def default_photo_dir() -> Path:
    return _user_folder("pictures") / BRAND


def default_video_dir() -> Path:
    return _user_folder("videos") / BRAND
