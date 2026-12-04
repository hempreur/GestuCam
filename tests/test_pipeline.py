"""Tests d'intégration : gestes -> actions -> animations -> caméra virtuelle / enregistrement / photo."""
import sys
import time
import types

import cv2
import numpy as np
import pytest

from gesturecam.core.config import Settings
from gesturecam.render.pipeline import Pipeline
from gesturecam.tracking.hand_tracker import HandsResult
from tests.synthetic_hands import ASPECT, open_palm, pinch, v_sign


class FakeTracker:
    """Remplace MediaPipe : renvoie des mains synthétiques programmées par le test."""

    def __init__(self):
        self.hands = []
        self.seq = 0
        self.ready = True

    def configure(self, cfg):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def reload(self):
        pass

    def submit(self, frame, frame_seq, t, mirrored):
        self.seq += 1
        self._res = HandsResult(list(self.hands), t, frame_seq, self.seq, ASPECT)

    def result(self):
        return getattr(self, "_res", HandsResult())


class FakeCam:
    frames: list = []

    def __init__(self, width, height, fps, fmt=None, backend=None, **kw):
        self.width, self.height = width, height
        self.device = "FakeVirtualCam"
        FakeCam.frames = []

    def send(self, frame):
        assert frame.shape == (self.height, self.width, 3)
        FakeCam.frames.append(frame.copy())

    def close(self):
        pass


@pytest.fixture
def black_video(tmp_path):
    path = tmp_path / "black.avi"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (640, 360))
    for _ in range(30):
        vw.write(np.zeros((360, 640, 3), np.uint8))
    vw.release()
    return str(path)


@pytest.fixture
def pipeline(tmp_path, monkeypatch, black_video):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path / "home"))
    fake_mod = types.SimpleNamespace(Camera=FakeCam, PixelFormat=types.SimpleNamespace(BGR="BGR"))
    monkeypatch.setitem(sys.modules, "pyvirtualcam", fake_mod)
    s = Settings(tmp_path / "settings.json")
    s.set("output.width", 640)
    s.set("output.height", 360)
    s.set("camera.mirror", False)
    s.set("capture.photo_dir", str(tmp_path / "photos"))
    s.set("capture.video_dir", str(tmp_path / "videos"))
    events = []
    p = Pipeline(s, on_event=lambda k, d: events.append((k, d)))
    p.tracker = FakeTracker()
    p.source_override = black_video
    p.events = events
    p.start()
    p.set_virtual_camera(True)
    deadline = time.time() + 5
    while not p.vcam.running and time.time() < deadline:
        time.sleep(0.05)
    yield p
    p.stop()


def _colorful(frame) -> float:
    return float((frame.max(axis=2) > 60).mean())


def _wait(cond, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_virtual_camera_receives_animations_from_gesture(pipeline):
    p = pipeline
    assert p.vcam.running and p.vcam.device == "FakeVirtualCam", p.events
    assert _wait(lambda: len(FakeCam.frames) > 5)
    assert max(_colorful(f) for f in FakeCam.frames[-5:]) < 0.001  # vidéo noire sans animation
    p.tracker.hands = [v_sign(center=(0.5, 0.6))]  # signe V : photo + ballons
    assert _wait(lambda: any(k == "photo" for k, _ in p.events)), "la photo doit être prise"
    p.tracker.hands = []
    assert _wait(lambda: max(_colorful(f) for f in FakeCam.frames[-3:]) > 0.005), \
        "les ballons doivent apparaître dans la sortie caméra virtuelle"
    photo = next(d for k, d in p.events if k == "photo")
    assert photo.exists()


def test_test_binding_hearts_visible_in_output(pipeline):
    p = pipeline
    _wait(lambda: len(FakeCam.frames) > 3)
    p.test_binding("TWO_HEART")
    assert _wait(lambda: max(_colorful(f) for f in FakeCam.frames[-3:]) > 0.01)
    f = FakeCam.frames[-1]
    # les cœurs sont roses/rouges : canal R dominant
    m = f.max(axis=2) > 60
    assert f[..., 2][m].mean() > f[..., 1][m].mean()


def test_pinch_zooms_and_open_palm_resets(pipeline):
    p = pipeline
    p.tracker.hands = [pinch()]
    assert _wait(lambda: p.viewport.target_zoom > 1.3)
    p.tracker.hands = [open_palm()]
    assert _wait(lambda: p.viewport.target_zoom == 1.0, timeout=4)


def test_recording_contains_animation(pipeline, tmp_path):
    p = pipeline
    p.toggle_record()
    assert _wait(lambda: p.recorder.recording)
    p.trigger_animation("fireworks", (0.5, 0.5), {"force": True})
    time.sleep(2.0)
    p.toggle_record()
    assert _wait(lambda: any(k == "record" and not d[0] for k, d in p.events))
    path = next(d[1] for k, d in p.events if k == "record" and not d[0])
    cap = cv2.VideoCapture(str(path))
    n, colorful = 0, 0.0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        n += 1
        colorful = max(colorful, _colorful(fr))
    assert n >= 45  # ~2 s à 30 i/s
    assert colorful > 0.001


def test_filter_swipe_and_effect_toggle(pipeline):
    p = pipeline
    p.perform_action("next_filter")
    assert _wait(lambda: p.settings.get("image.filter") != "none")
    p.perform_action("toggle_effects")
    assert _wait(lambda: p.settings.get("animations.enabled") is False)
    p.perform_action("toggle_effects")
    assert _wait(lambda: p.settings.get("animations.enabled") is True)


def test_zoom_in_out_with_realistic_gestures(pipeline):
    from tests.synthetic_hands import make_hand
    from tests.test_gestures import REAL_PINCHES

    p = pipeline
    p.tracker.hands = [make_hand((False,) * 4, "folded", overrides=REAL_PINCHES["pulpe sur pulpe"])]
    assert _wait(lambda: p.viewport.target_zoom > 1.5), "le pincement doit zoomer"
    z = p.viewport.target_zoom
    p.tracker.hands = [make_hand((True, False, False, False), "side")]  # pouce-index écartés (L)
    assert _wait(lambda: p.viewport.target_zoom < z - 0.3), "pouce-index écartés doit dézoomer"
    p.tracker.hands = []
    p.set_zoom(2.5)
    assert _wait(lambda: abs(p.viewport.target_zoom - 2.5) < 1e-6), "le curseur de zoom de l'interface doit fonctionner"


def test_fist_veils_camera_and_open_hand_restores(pipeline):
    from tests.synthetic_hands import fist, open_palm

    p = pipeline
    p.trigger_animation("fireworks", (0.5, 0.5), {"force": True})
    assert _wait(lambda: len(FakeCam.frames) > 5 and _colorful(FakeCam.frames[-1]) > 0.0005)
    p.tracker.hands = [fist()]
    assert _wait(lambda: p.privacy), "le poing doit masquer la caméra"
    assert _wait(lambda: FakeCam.frames[-1].mean() < 3), "la sortie doit être noire (animations comprises)"
    p.tracker.hands = [make_three()]
    time.sleep(1.0)
    assert p.privacy and p.settings.get("image.filter") == "none", "les autres gestes sont ignorés sous le voile"
    p.tracker.hands = [open_palm()]
    assert _wait(lambda: not p.privacy), "ouvrir la main doit réactiver la caméra"
    assert p.viewport.target_zoom == 1.0


def make_three():
    from tests.synthetic_hands import make_hand

    return make_hand((True, True, True, False), "folded")


def test_three_fingers_next_filter(pipeline):
    p = pipeline
    p.tracker.hands = [make_three()]
    assert _wait(lambda: p.settings.get("image.filter") != "none")
