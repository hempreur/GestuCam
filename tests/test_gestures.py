import numpy as np
import pytest

from gesturecam.core.config import default_config
from gesturecam.gestures.classifier import classify_hand, classify_two_hands, extract
from gesturecam.gestures.engine import GestureEngine
from gesturecam.gestures.learning import GestureRecorder
from tests.synthetic_hands import ASPECT, fist, make_hand, open_palm, pinch, result, thumbs_up, v_sign

CASES = [
    ((True, True, True, True), "side", False, "OPEN_PALM"),
    ((False, False, False, False), "folded", False, "FIST"),
    ((True, False, False, False), "folded", False, "POINT"),
    ((True, True, False, False), "folded", False, "V"),
    ((True, True, True, False), "folded", False, "THREE"),
    ((True, True, True, True), "folded", False, "FOUR"),
    ((False, False, False, False), "up", False, "THUMBS_UP"),
    ((False, False, False, False), "down", False, "THUMBS_DOWN"),
    ((False, False, False, False), "folded", True, "PINCH"),
    ((False, True, True, True), "folded", True, "OK"),
    ((True, False, False, False), "side", False, "SPREAD"),
    ((True, False, False, True), "folded", False, "ROCK"),
    ((False, False, False, True), "side", False, "CALL"),
]


@pytest.mark.parametrize("fingers,thumb,pinch_,expected", CASES)
@pytest.mark.parametrize("handed", ["Right", "Left"])
def test_static_gestures(fingers, thumb, pinch_, expected, handed):
    h = make_hand(fingers, thumb, pinch_, handedness=handed)
    assert classify_hand(extract(h, ASPECT), 0.3) == expected


def test_heart_two_hands():
    # pointes des index jointes en haut, pouces joints en bas
    a = make_hand((True, False, False, False), "side", handedness="Right", center=(0.55, 0.6),
                  overrides={8: (-0.5, -1.6), 4: (-0.5, -0.2)})
    b = make_hand((True, False, False, False), "side", handedness="Left", center=(0.45, 0.6),
                  overrides={8: (-0.5, -1.6), 4: (-0.5, -0.2)})
    fa, fb = extract(a, ASPECT), extract(b, ASPECT)
    assert classify_two_hands(fa, fb, None, None, 0.45) == "TWO_HEART"


def test_two_hand_combos():
    for maker, expected in ((thumbs_up, "TWO_THUMBS_UP"), (v_sign, "TWO_V"), (fist, "TWO_FISTS")):
        a, b = maker(center=(0.3, 0.6)), maker(center=(0.7, 0.6), handedness="Left")
        fa, fb = extract(a, ASPECT), extract(b, ASPECT)
        ga, gb = classify_hand(fa, 0.3), classify_hand(fb, 0.3)
        assert classify_two_hands(fa, fb, ga, gb, 0.45) == expected
    a, b = open_palm(center=(0.15, 0.6)), open_palm(center=(0.85, 0.6), handedness="Left")
    fa, fb = extract(a, ASPECT), extract(b, ASPECT)
    assert classify_two_hands(fa, fb, "OPEN_PALM", "OPEN_PALM", 0.45) == "TWO_OPEN_SPREAD"


def _engine():
    e = GestureEngine()
    e.configure(default_config()["gestures"], "right")
    return e


def test_hold_cooldown_and_trigger():
    e = _engine()
    t, fired = 0.0, []
    for i in range(60):  # 2 s de signe V à 30 i/s
        st = e.update(result(v_sign(), seq=i + 1), now=t)
        fired += st.triggers
        t += 1 / 30
    assert len(fired) == 1, "un seul déclenchement tant que le geste est maintenu"
    tr = fired[0]
    assert tr.gesture == "V" and tr.action == "photo" and tr.animation == "balloons"
    # relâcher puis refaire immédiatement : bloqué par le délai (2,5 s)
    for i in range(5):
        e.update(result(seq=100 + i), now=t)
        t += 1 / 30
    again = []
    for i in range(20):
        again += e.update(result(v_sign(), seq=200 + i), now=t).triggers
        t += 1 / 30
    assert again == []


def test_no_accidental_trigger_on_flicker():
    e = _engine()
    t, fired = 0.0, []
    for i in range(40):  # alternance rapide de formes : jamais stable
        h = v_sign() if i % 2 else fist()
        fired += e.update(result(h, seq=i + 1), now=t).triggers
        t += 1 / 30
    assert not [f for f in fired if f.gesture == "V"]


def test_continuous_zoom_and_two_hand_zoom():
    e = _engine()
    t, actions = 0.0, set()
    for i in range(30):
        st = e.update(result(pinch(), seq=i + 1), now=t)
        actions |= {c.action for c in st.continuous}
        t += 1 / 30
    assert "zoom_in" in actions
    e = _engine()
    ratios = []
    for i in range(40):
        d = 0.15 + i * 0.005
        a = fist(center=(0.5 - d, 0.6))
        b = fist(center=(0.5 + d, 0.6), handedness="Left")
        st = e.update(result(a, b, seq=i + 1), now=t)
        ratios += [c.data["ratio"] for c in st.continuous if c.action == "two_hand_zoom"]
        t += 1 / 30
    assert ratios and all(r > 1.0 for r in ratios)


def test_adjust_mode_reroutes_pinch():
    e = _engine()
    t, acts = 0.0, set()
    for i in range(30):
        st = e.update(result(pinch(center=(0.5, 0.6 - i * 0.004)), seq=i + 1), now=t, adjust_mode=True)
        acts |= {c.action for c in st.continuous}
        t += 1 / 30
    assert "adjust_value" in acts and "zoom_in" not in acts


def test_swipe():
    e = _engine()
    t, fired = 0.0, []
    for i in range(12):
        x = 0.25 + i * 0.05
        fired += e.update(result(open_palm(center=(x, 0.6)), seq=i + 1), now=t).triggers
        t += 1 / 30
    assert any(f.gesture == "SWIPE_RIGHT" and f.action == "next_filter" for f in fired)


def test_left_handed_primary():
    e = GestureEngine()
    e.configure(default_config()["gestures"], "left")
    t = 0.0
    for i in range(20):
        st = e.update(result(v_sign(handedness="Right", center=(0.2, 0.6)),
                             fist(handedness="Left", center=(0.8, 0.6)), seq=i + 1), now=t)
        t += 1 / 30
    assert st.label == "FIST"  # la main gauche est prioritaire en mode gaucher


def test_custom_gesture_learning_and_matching():
    rec = GestureRecorder("Spock", duration=0.0, countdown=0.0)
    rec.samples = []
    rec.t0 -= 0.0
    # alimente directement des échantillons (phase « recording » contournée pour le test)
    from gesturecam.gestures.classifier import normalize_for_learning
    rng = np.random.default_rng(0)
    for _ in range(20):
        h = make_hand((True, True, False, True), "side")
        h.landmarks[:, :2] += rng.normal(0, 0.002, (21, 2))
        rec.samples.append(normalize_for_learning(h, ASPECT))
    entry = rec.build()
    assert entry and entry["name"] == "Spock"
    cfg = default_config()["gestures"]
    cfg["custom"] = [entry]
    cfg["bindings"]["custom:" + entry["id"]] = {"action": "none", "animation": "sparkles", "hold": 0.3,
                                                 "cooldown": 1, "enabled": True, "param": None}
    e = GestureEngine()
    e.configure(cfg, "right")
    t, fired = 0.0, []
    for i in range(30):
        st = e.update(result(make_hand((True, True, False, True), "side"), seq=i + 1), now=t)
        fired += st.triggers
        t += 1 / 30
    assert st.label == "custom:" + entry["id"]
    assert fired and fired[0].animation == "sparkles"
    # un autre geste ne doit pas être confondu
    e2 = GestureEngine()
    e2.configure(cfg, "right")
    for i in range(10):
        st = e2.update(result(fist(), seq=i + 1), now=i / 30)
    assert st.label == "FIST"
