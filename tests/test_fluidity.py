"""Image d'origine par défaut, garde-fou de fluidité et cadence constante de la webcam virtuelle."""
import json
import sys
import time
import types

import cv2
import numpy as np

from gesturecam.core.config import Settings
from gesturecam.filters.enhance import Enhancer
from gesturecam.render.pipeline import Pipeline


def test_migration_v5_resets_to_camera_image(tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"version": 4, "enhance_preset": "custom",
                             "enhance": {"denoise": 100, "sharpen": 100, "skin": 100, "auto_light": True},
                             "color": {"temperature": 100, "vibrance": -15},
                             "image": {"gamma": 0.7, "saturation": -12, "filter": "dream", "favorite_filter": "sepia"},
                             "camera": {"fps": 60}, "hardware": {"autofocus": False, "focus": 0.03}}))
    s = Settings(p)
    assert s.get("enhance.skin") == 0 and s.get("enhance.denoise") == 0 and s.get("enhance.sharpen") == 0
    assert s.get("color.temperature") == 0 and s.get("image.gamma") == 1.0 and s.get("image.filter") == "none"
    assert s.get("image.favorite_filter") == "sepia"  # les favoris sont conservés
    assert s.get("camera.fps") == 60  # le choix de l'utilisateur n'est pas touché par la migration
    assert s.get("hardware.autofocus") is True


def test_default_settings_leave_camera_image_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    s = Settings(tmp_path / "s.json")
    img = (np.random.default_rng(1).random((360, 640, 3)) * 255).astype(np.uint8)
    out = Enhancer().process(img, s.section("enhance"), s.section("color"), s.section("image"), 1 / 30)
    assert np.array_equal(out, img)


def _bare_pipeline(tmp_path, monkeypatch, fps=60):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    s = Settings(tmp_path / "s.json")
    s.set("output.fps", fps)
    s.set("camera.fps", fps)
    p = Pipeline(s, on_event=lambda k, d: None)
    p.restart_camera = lambda: None
    return p


def test_guard_lightens_then_drops_to_30fps(tmp_path, monkeypatch):
    p = _bare_pipeline(tmp_path, monkeypatch)
    p.stats.camera_fps, p.stats.fps = 60.0, 12.0  # webcam OK, traitement trop lent
    for _ in range(3):
        p._guard()
    assert p._force_fast and p._fast_mode(1920 * 1080)
    for _ in range(5):
        p._guard()
    assert p.settings.get("output.fps") == 30 and p.settings.get("camera.fps") == 30


def test_guard_blames_dark_room_not_processing(tmp_path, monkeypatch):
    p = _bare_pipeline(tmp_path, monkeypatch)
    msgs = []
    p.message = lambda text, d=1.6: msgs.append(text)
    p.stats.camera_fps, p.stats.fps = 12.0, 12.0  # c'est la webcam qui ralentit
    for _ in range(10):
        p._guard()
    assert p.settings.get("output.fps") == 60 and not p._force_fast
    assert msgs and "lumière" in msgs[0]


def test_guard_quiet_when_fluid(tmp_path, monkeypatch):
    p = _bare_pipeline(tmp_path, monkeypatch)
    p.stats.camera_fps, p.stats.fps = 60.0, 58.0
    for _ in range(20):
        p._guard()
    assert not p._force_fast and p.settings.get("output.fps") == 60


def test_virtual_camera_keeps_constant_rate(monkeypatch):
    sent = []

    class Cam:
        def __init__(self, w, h, fps, **kw):
            self.device = "Fake"

        def send(self, f):
            sent.append(time.perf_counter())

        def close(self):
            pass

    monkeypatch.setitem(sys.modules, "pyvirtualcam",
                        types.SimpleNamespace(Camera=Cam, PixelFormat=types.SimpleNamespace(BGR="BGR")))
    from gesturecam.output.virtual_camera import VirtualCamera

    vc = VirtualCamera()
    vc.start(320, 240, 30, "obs")
    t0 = time.time()
    while not vc.running and time.time() - t0 < 3:
        time.sleep(0.01)
    vc.send(np.zeros((240, 320, 3), np.uint8))  # une seule image, puis plus rien (traitement « en retard »)
    time.sleep(1.0)
    vc.stop()
    assert 24 <= len(sent) <= 34  # ~30 images/s envoyées quand même : pas de trou dans la visio
