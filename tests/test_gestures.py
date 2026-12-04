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


def test_finger_heart_vs_pinch():
    # pouce croisé sur le milieu de l'index, bouts séparés
    fh = make_hand((False, False, False, False), "folded",
                   overrides={6: (-0.38, -1.3), 7: (-0.45, -1.55), 8: (-0.42, -1.8),
                              2: (-0.45, -0.6), 3: (-0.5, -1.05), 4: (-0.5, -1.45)})
    assert classify_hand(extract(fh, ASPECT), 0.3) == "FINGER_HEART"
    assert classify_hand(extract(pinch(), ASPECT), 0.3) == "PINCH"


def test_two_hand_new_reactions():
    from tests.synthetic_hands import make_hand as mk
    for fingers, thumb, expected in (((False,) * 4, "down", "TWO_THUMBS_DOWN"),
                                     ((True, False, False, True), "folded", "TWO_ROCK")):
        a, b = mk(fingers, thumb, center=(0.3, 0.6)), mk(fingers, thumb, center=(0.7, 0.6), handedness="Left")
        fa, fb = extract(a, ASPECT), extract(b, ASPECT)
        assert classify_two_hands(fa, fb, classify_hand(fa, 0.3), classify_hand(fb, 0.3), 0.45) == expected


def test_wave_triggers_once_and_does_not_reset_zoom():
    e = _engine()
    t, fired = 0.0, []
    for i in range(60):  # 2 s d'oscillation rapide de la main ouverte
        x = 0.5 + 0.08 * np.sin(i / 30 * 2 * np.pi * 2.0)
        fired += e.update(result(open_palm(center=(x, 0.55)), seq=i + 1), now=t).triggers
        t += 1 / 30
    gestures = [f.gesture for f in fired]
    assert gestures.count("WAVE") == 1 and fired[0].animation == "lovarose"
    assert "OPEN_PALM" not in gestures and "SWIPE_LEFT" not in gestures and "SWIPE_RIGHT" not in gestures


def test_two_hand_gesture_survives_brief_loss():
    """Une main perdue 3 images au milieu d'un geste à deux mains ne doit pas casser le maintien."""
    e = _engine()
    t, fired = 0.0, []
    for i in range(30):
        a, b = thumbs_up(center=(0.3, 0.6)), thumbs_up(center=(0.7, 0.6), handedness="Left")
        hands = (a,) if i in (6, 7, 8) else (a, b)
        fired += e.update(result(*hands, seq=i + 1), now=t).triggers
        t += 1 / 30
    assert [f.gesture for f in fired] == ["TWO_THUMBS_UP"]


def test_label_flicker_is_smoothed():
    e = _engine()
    t, labels = 0.0, []
    for i in range(30):
        h = fist() if i % 7 == 3 else v_sign()  # une image erronée de temps en temps
        h.track_id = 1
        labels.append(e.update(result(h, seq=i + 1), now=t).label)
        t += 1 / 30
    assert labels[-15:] == ["V"] * 15


def test_hand_tracks_stable_ids_and_sides():
    from gesturecam.tracking.hand_tracker import HandTracks
    tr = HandTracks()
    left, right = open_palm(center=(0.3, 0.6)), open_palm(center=(0.7, 0.6))
    ids = None
    for i in range(10):
        # MediaPipe inverse l'ordre et se trompe de côté une image sur deux
        dets = [(right.landmarks, "Right", 0.9), (left.landmarks, "Right" if i % 2 else "Left", 0.6)]
        if i % 2:
            dets.reverse()
        hands = tr.update(dets, i / 30, True, 0.5)
        cur = {round(float(h.palm_center[0]), 1): (h.track_id, h.handedness) for h in hands}
        ids = ids or cur
        assert cur == ids
    assert ids[0.3][1] == "Left" and ids[0.7][1] == "Right"
    hands = tr.update([(right.landmarks, "Right", 0.9)], 10 / 30, True, 0.5)  # une main perdue
    assert len(hands) == 2 and sum(h.ghost for h in hands) == 1


def test_wave_detected_despite_blur_flicker_and_dropouts():
    """Main agitée floue : formes de doigts erronées, main perdue certaines images."""
    rng = np.random.default_rng(3)
    shapes = [open_palm, fist, v_sign, lambda **k: make_hand((True, True, True, False), "folded", **k)]
    e = _engine()
    t, fired, shown = 0.0, [], []
    for i in range(75):  # 2,5 s, ~2,5 allers-retours par seconde, 25 i/s
        x = 0.5 + 0.09 * np.sin(i / 25 * 2 * np.pi * 2.5)
        if i % 6 == 5:
            hands = ()  # perte de suivi (flou de mouvement)
        else:
            h = shapes[int(rng.integers(0, len(shapes)))](center=(x, 0.55))
            h.track_id = 7
            hands = (h,)
        st = e.update(result(*hands, seq=i + 1), now=t)
        fired += st.triggers
        shown.append(st.label)
        t += 1 / 25
    assert [f.gesture for f in fired] == ["WAVE"]
    assert "WAVE" in shown  # l'indicateur affiche « Agiter la main » pendant le mouvement


def test_moving_fist_is_not_a_wave():
    e = _engine()
    t, fired = 0.0, []
    for i in range(60):
        x = 0.5 + 0.1 * np.sin(i / 25 * 2 * np.pi * 2.0)
        h = fist(center=(x, 0.55))
        h.track_id = 3
        fired += e.update(result(h, seq=i + 1), now=t).triggers
        t += 1 / 25
    assert not [f for f in fired if f.gesture == "WAVE"]


REAL_PINCHES = {
    "pulpe sur pulpe": {6: (-0.38, -1.3), 7: (-0.45, -1.45), 8: (-0.5, -1.62), 2: (-0.45, -0.6), 3: (-0.55, -1.1), 4: (-0.47, -1.44)},
    "pouce sous l'index": {6: (-0.38, -1.3), 7: (-0.46, -1.5), 8: (-0.52, -1.66), 2: (-0.45, -0.6), 3: (-0.55, -1.1), 4: (-0.5, -1.47)},
    "bouts joints": {6: (-0.38, -1.3), 7: (-0.45, -1.48), 8: (-0.5, -1.5), 2: (-0.45, -0.6), 3: (-0.55, -1.1), 4: (-0.52, -1.46)},
}


@pytest.mark.parametrize("name", list(REAL_PINCHES))
def test_real_pinch_shapes_are_pinch_not_finger_heart(name):
    """Régression v1.2.0 : un pincement pulpe contre pulpe était pris pour un mini-cœur (zoom cassé)."""
    for others in ((False, False, False), (True, False, False), (False, True, True)):
        h = make_hand((False, *others), "folded", overrides=REAL_PINCHES[name])
        assert classify_hand(extract(h, ASPECT), 0.3) == "PINCH"


def test_pinch_zoom_not_interrupted_by_hand_drift():
    """Un pincement qui dérive un peu de gauche à droite doit continuer à zoomer."""
    e = _engine()
    t, zoom_frames = 0.0, 0
    for i in range(60):
        x = 0.5 + 0.05 * np.sin(i / 25 * 2 * np.pi * 1.5)
        h = make_hand((False,) * 4, "folded", overrides=REAL_PINCHES["pulpe sur pulpe"], center=(x, 0.55))
        h.track_id = 2
        st = e.update(result(h, seq=i + 1), now=t)
        zoom_frames += any(c.action == "zoom_in" for c in st.continuous)
        assert not [f for f in st.triggers if f.gesture == "WAVE"]
        t += 1 / 25
    assert zoom_frames > 45
