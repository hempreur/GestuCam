import time

import numpy as np
import pytest

from gesturecam.animations.library import BUILTIN, AnimationEngine, import_custom_animation
from gesturecam.core.config import ProfileManager, Settings
from gesturecam.filters.filters import FILTER_IDS, ImageProcessor
from gesturecam.render.viewport import Viewport


@pytest.mark.parametrize("anim", [a.id for a in BUILTIN])
def test_every_animation_renders_and_finishes(anim):
    eng = AnimationEngine()
    eng.configure({"effects": {}}, "balanced")
    bg = np.full((360, 640, 3), 30, np.uint8)
    assert eng.trigger(anim, (0.5, 0.5))
    changed, t0 = False, time.perf_counter()
    for _ in range(30 * 14):
        out = eng.render(bg.copy(), 1 / 30)
        changed |= bool(np.any(out != bg))
        if not eng.effects and _ > 5:
            break
    assert changed, "l'animation doit modifier l'image"
    assert not eng.effects, "l'animation doit se terminer"
    assert time.perf_counter() - t0 < 20


def test_many_animations_in_a_row_stay_fast():
    eng = AnimationEngine()
    eng.configure({"effects": {}, "max_particles": 1500}, "balanced")
    bg = np.zeros((720, 1280, 3), np.uint8)
    times = []
    for i in range(90):
        if i % 10 == 0:
            for a in ("fireworks", "confetti", "hearts", "particle_burst"):
                eng.trigger(a, (0.3 + 0.04 * (i // 10), 0.5))
        t = time.perf_counter()
        eng.render(bg.copy(), 1 / 30)
        times.append(time.perf_counter() - t)
    assert len(eng.effects) <= 12
    assert np.median(times) < 0.05  # < 50 ms même sous charge (machine de test)


def test_disabled_effect_not_triggered_unless_forced():
    eng = AnimationEngine()
    eng.configure({"effects": {"hearts": {"enabled": False}}}, "balanced")
    eng.trigger("hearts")
    eng.render(np.zeros((90, 160, 3), np.uint8), 1 / 30)
    assert not eng.effects
    eng.trigger("hearts", overrides={"force": True})
    eng.render(np.zeros((90, 160, 3), np.uint8), 1 / 30)
    assert eng.effects


def test_custom_sprite_animation(tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    import cv2

    img = np.zeros((64, 64, 4), np.uint8)
    cv2.circle(img, (32, 32), 28, (0, 200, 255, 255), -1)
    src = tmp_path / "étoile perso.png"
    cv2.imencode(".png", img)[1].tofile(str(src))
    entry = import_custom_animation(src, "Perso", "burst")
    eng = AnimationEngine()
    eng.configure({"effects": {}, "custom": [entry]}, "balanced")
    assert eng.trigger("custom_" + entry["id"])
    bg = np.zeros((360, 640, 3), np.uint8)
    out = None
    for _ in range(10):
        out = eng.render(bg.copy(), 1 / 30)
    assert out is not None and out.max() > 100
    with pytest.raises(ValueError):
        bad = tmp_path / "x.png"
        bad.write_text("pas une image")
        import_custom_animation(bad, "x", "rise")


@pytest.mark.parametrize("f", FILTER_IDS)
def test_filters(f):
    p = ImageProcessor()
    img = (np.random.default_rng(0).random((180, 320, 3)) * 255).astype(np.uint8)
    out = p.apply_filter(img, f, 1.0)
    assert out.shape == img.shape and out.dtype == np.uint8
    if f != "none":
        assert np.any(out != img)


def test_adjustments_and_post():
    p = ImageProcessor()
    img = np.full((90, 160, 3), 100, np.uint8)
    assert p.adjust(img, {"brightness": 50}).mean() > 100
    assert p.adjust(img, {"brightness": -50}).mean() < 100
    sat = p.adjust(np.dstack([np.full((10, 10), 50, np.uint8), np.full((10, 10), 100, np.uint8),
                              np.full((10, 10), 200, np.uint8)]), {"saturation": -100})
    assert np.ptp(sat[0, 0]) <= 2
    out = p.post(img, {"vignette": 80, "grain": 30, "bloom": 50})
    assert out[0, 0].mean() < out[45, 80].mean() + 30


def test_viewport_zoom_pan_and_mapping():
    v = Viewport()
    v.max_zoom = 4
    v.zoom_by(10)
    assert v.target_zoom == 4
    v.pan_by(1, 1)
    assert v.target_cx == pytest.approx(1 - 0.125)
    for _ in range(200):
        v.update(1 / 30)
    frame = np.zeros((720, 1280, 3), np.uint8)
    frame[700:, 1200:] = 255
    out = v.render(frame, 640, 360)
    assert out.shape == (360, 640, 3) and out.mean() > 0
    x, y = v.map_point(0.875, 0.875, 1280, 720, 640, 360)
    assert x == pytest.approx(0.5, abs=0.02) and y == pytest.approx(0.5, abs=0.02)
    v.reset()
    for _ in range(200):
        v.update(1 / 30)
    assert v.zoom == pytest.approx(1, abs=1e-3)


def test_settings_and_profiles(tmp_path, monkeypatch):
    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    s = Settings(tmp_path / "s.json")
    s.set("image.brightness", 42)
    s.save()
    s2 = Settings(tmp_path / "s.json")
    assert s2.get("image.brightness") == 42
    pm = ProfileManager(s2)
    pm.save("Soirée")
    s2.set("image.brightness", 0)
    assert pm.load("Soirée") and s2.get("image.brightness") == 42
    assert "Soirée" in pm.list()
    (tmp_path / "s.json").write_text("{corrompu")
    s3 = Settings(tmp_path / "s.json")
    assert s3.get("camera.fps") == 30


def test_enhancer_brightens_dark_image_and_reduces_noise():
    from gesturecam.filters.enhance import PRESETS, Enhancer

    rng = np.random.default_rng(1)
    base = np.full((360, 640, 3), 40, np.uint8)
    _n, enh, col = PRESETS["natural"]
    e = Enhancer()
    for _ in range(40):
        noisy = np.clip(base + rng.normal(0, 6, base.shape), 0, 255).astype(np.uint8)
        out = e.process(noisy, enh, col, {}, 1 / 30)
    assert out.mean() > 70, "une image sombre doit être éclaircie"
    flat = out.astype(np.float32)
    assert flat.std() < 6 * (out.mean() / 40), "le bruit ne doit pas être amplifié autant que la lumière"
    raw = Enhancer().process(noisy, PRESETS["raw"][1], PRESETS["raw"][2], {}, 1 / 30)
    assert np.array_equal(raw, noisy), "le préréglage Brut ne modifie pas l'image"


def test_enhancer_white_balance_and_color_controls():
    from gesturecam.filters.enhance import Enhancer

    img = np.zeros((180, 320, 3), np.uint8)
    img[:] = (170, 120, 90)  # dominante bleue
    e = Enhancer()
    enh = {"auto_light": False, "auto_wb": True}
    for _ in range(60):
        out = e.process(img, enh, {}, {}, 1 / 30)
    m = out.reshape(-1, 3).mean(0)
    assert m[0] - m[2] < (170 - 90) * 0.6, "la balance des blancs réduit la dominante"
    warm = Enhancer().process(img, {"auto_light": False, "auto_wb": False}, {"temperature": 80}, {}, 1 / 30)
    assert warm[..., 2].mean() > img[..., 2].mean() and warm[..., 0].mean() < img[..., 0].mean()
    hue = Enhancer().process(img, {"auto_light": False, "auto_wb": False}, {"hue": 120}, {}, 1 / 30)
    assert not np.array_equal(hue, img)


def test_settings_migration_v1(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("GESTURECAM_HOME", str(tmp_path))
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"version": 1, "camera": {"width": 1280, "height": 720},
                             "hardware": {"auto_exposure": False}}))
    s = Settings(p)
    assert s.get("camera.width") == 1920 and s.get("hardware.auto_exposure") is True
    # v5 : image d'origine de la caméra, sans retouche
    assert s.get("enhance.auto_light") is False and s.get("enhance_preset") == "raw" and "temperature" in s.get("color")


def test_background_blur_keeps_person_sharp():
    from gesturecam.tracking.segmenter import blur_background

    rng = np.random.default_rng(0)
    out = (rng.random((360, 640, 3)) * 255).astype(np.uint8)
    mask = np.zeros((144, 256), np.float32)
    mask[:, 64:192] = 1.0  # personne au centre
    res = blur_background(out, mask, (0, 0, 640, 360), (640, 360), 80)
    center = np.abs(res[:, 260:380].astype(int) - out[:, 260:380].astype(int)).mean()
    border = np.abs(res[:, :100].astype(int) - out[:, :100].astype(int)).mean()
    assert center < 3 and border > 30
