"""Webcam virtuelle native « GestureCam » (Windows, DirectShow).

Le pilote est une DLL (Softcam adaptée, licence MIT) enregistrée une fois dans Windows. Elle apparaît
sous le nom « GestureCam » dans Zoom, Teams, Discord, Google Meet, OBS, Skype, les navigateurs…
GestureCam lui envoie ses images par mémoire partagée via l'API scCreateCamera / scSendFrame.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from ..core.paths import assets_dir, data_dir

log = logging.getLogger(__name__)

CLSID = "{4F314CCA-3B3A-4657-A9EC-786830E6CDBE}"
DEVICE_NAME = "GestureCam"
DLL_NAME = "GestureCamVirtualCam.dll"
RELEASES_URL = "https://github.com/hempreur/GestuCam/releases/latest/download/GestureCam-VirtualCam-driver.zip"


def dll_dirs() -> list[Path]:
    return [assets_dir() / "vcam", data_dir() / "vcam"]


def dll_path(arch: str = "x64") -> Path | None:
    for d in dll_dirs():
        p = d / arch / DLL_NAME
        if p.exists():
            return p
    return None


def is_registered() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{CLSID}\InprocServer32", 0,
                             winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        path, _ = winreg.QueryValueEx(key, "")
        winreg.CloseKey(key)
        return bool(path) and Path(path).exists()
    except OSError:
        return False


def registered_path() -> str:
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{CLSID}\InprocServer32", 0,
                             winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        path, _ = winreg.QueryValueEx(key, "")
        winreg.CloseKey(key)
        return path
    except OSError:
        return ""


def _elevated(commands: list[str]) -> bool:
    """Exécute des commandes avec les droits administrateur (fenêtre UAC) et attend la fin."""
    import tempfile

    bat = Path(tempfile.gettempdir()) / "gesturecam_vcam.bat"
    bat.write_text("@echo off\r\n" + "\r\n".join(commands) + "\r\n", encoding="mbcs" if sys.platform == "win32" else "utf-8")
    ps = f"Start-Process -FilePath '{str(bat).replace(chr(39), chr(39) * 2)}' -Verb RunAs -Wait -WindowStyle Hidden"
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True, creationflags=flags)
    try:
        bat.unlink()
    except OSError:
        pass
    if r.returncode != 0:
        log.error("élévation refusée ou échouée : %s", r.stderr.strip())
        return False
    return True


def _stable_copy() -> tuple[Path, Path | None]:
    """Le pilote enregistré doit rester à un emplacement fixe : on le copie dans les données utilisateur
    (utile pour la version portable, qui peut être déplacée)."""
    import shutil

    dest_root = Path(os.environ.get("ProgramData", str(data_dir()))) / "GestureCam" / "vcam"
    out: list[Path | None] = []
    for arch in ("x64", "x86"):
        src = dll_path(arch)
        if src is None:
            out.append(None)
            continue
        dst = dest_root / arch / DLL_NAME
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copyfile(src, dst)
            out.append(dst)
        except OSError:
            out.append(src)
    if out[0] is None:
        raise FileNotFoundError("Pilote GestureCam introuvable (GestureCamVirtualCam.dll).")
    return out[0], out[1]  # type: ignore[return-value]


def install() -> bool:
    """Enregistre la webcam GestureCam (64 bits + 32 bits). Demande les droits administrateur."""
    if sys.platform != "win32":
        return False
    x64, x86 = _stable_copy()
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    cmds = [f'"{windir}\\System32\\regsvr32.exe" /s "{x64}"']
    if x86 is not None:
        cmds.append(f'"{windir}\\SysWOW64\\regsvr32.exe" /s "{x86}"')
    return _elevated(cmds) and is_registered()


def uninstall() -> bool:
    if sys.platform != "win32":
        return False
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    cmds = []
    reg = registered_path()
    if reg:
        cmds.append(f'"{windir}\\System32\\regsvr32.exe" /u /s "{reg}"')
    x86 = Path(reg).parent.parent / "x86" / DLL_NAME if reg else None
    if x86 and x86.exists():
        cmds.append(f'"{windir}\\SysWOW64\\regsvr32.exe" /u /s "{x86}"')
    if not cmds:
        return True
    return _elevated(cmds) and not is_registered()


def download_driver(progress=None) -> Path:
    """Télécharge le pilote depuis la dernière version publiée (installations depuis les sources)."""
    import io
    import urllib.request
    import zipfile

    dest = data_dir() / "vcam"
    with urllib.request.urlopen(RELEASES_URL, timeout=60) as r:
        data = r.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(dest)
    if progress:
        progress(1.0)
    return dest


class NativeCamera:
    """Émetteur d'images vers la webcam GestureCam."""

    def __init__(self, width: int, height: int, fps: float):
        if sys.platform != "win32":
            raise RuntimeError("La webcam GestureCam native n'existe que sous Windows.")
        if not is_registered():
            raise RuntimeError("La webcam GestureCam n'est pas installée (Paramètres → Installer la webcam GestureCam).")
        if width % 4 or height % 4:
            raise ValueError("La largeur et la hauteur doivent être des multiples de 4.")
        path = dll_path("x64") or Path(registered_path())
        self._dll = ctypes.CDLL(str(path))
        self._dll.scCreateCamera.restype = ctypes.c_void_p
        self._dll.scCreateCamera.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_float]
        self._dll.scDeleteCamera.argtypes = [ctypes.c_void_p]
        self._dll.scSendFrame.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._dll.scIsConnected.restype = ctypes.c_bool
        self._dll.scIsConnected.argtypes = [ctypes.c_void_p]
        # framerate 0 : chaque image est transmise immédiatement (source temps réel)
        self._cam = self._dll.scCreateCamera(width, height, 0.0)
        if not self._cam:
            raise RuntimeError("Impossible de créer la webcam GestureCam (déjà utilisée par une autre instance ?).")
        self.width, self.height = width, height
        self.device = DEVICE_NAME

    def send(self, frame: np.ndarray) -> None:
        buf = np.ascontiguousarray(frame, dtype=np.uint8)
        self._dll.scSendFrame(self._cam, buf.ctypes.data_as(ctypes.c_void_p))

    @property
    def connected(self) -> bool:
        return bool(self._dll.scIsConnected(self._cam))

    def close(self) -> None:
        if getattr(self, "_cam", None):
            self._dll.scDeleteCamera(self._cam)
            self._cam = None
