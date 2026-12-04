# -*- mode: python ; coding: utf-8 -*-
# Spécification PyInstaller : pyinstaller gesturecam.spec --noconfirm --clean
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

datas = [("assets", "assets")]
datas += collect_data_files("mediapipe")
datas += collect_data_files("imageio_ffmpeg")  # inclut le binaire ffmpeg
binaries = collect_dynamic_libs("mediapipe") + collect_dynamic_libs("pyvirtualcam")
hiddenimports = ["pyvirtualcam", "imageio_ffmpeg"] + collect_submodules("mediapipe.tasks.python")
if sys.platform == "win32":
    hiddenimports += ["pygrabber.dshow_graph", "winreg"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "PyQt5", "PyQt6", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GestureCam",
    console=False,
    icon="assets/icon.ico",
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="GestureCam")
