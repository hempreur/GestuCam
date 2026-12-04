"""Moteur de gestes : stabilisation, maintien, temporisation, balayages et commandes continues."""
from __future__ import annotations

import time
from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

from ..tracking.hand_tracker import INDEX_TIP, THUMB_TIP, Hand, HandsResult
from .catalog import ACTION_BY_ID
from .classifier import (
    CustomGestureMatcher, HandFeatures, classify_hand, classify_two_hands, extract,
    normalize_for_learning,
)


@dataclass
class Trigger:
    gesture: str
    action: str
    animation: str | None
    param: object
    pos: tuple[float, float]  # coordonnées normalisées de l'image source


@dataclass
class Continuous:
    gesture: str
    action: str
    data: dict


@dataclass
class GestureState:
    label: str | None = None
    progress: float = 0.0
    hand_labels: list[str | None] = field(default_factory=list)
    hands: list[Hand] = field(default_factory=list)
    triggers: list[Trigger] = field(default_factory=list)
    continuous: list[Continuous] = field(default_factory=list)
    dt: float = 0.0
    wave: int = 0  # allers-retours détectés (0 à 3)


class GestureEngine:
    def __init__(self) -> None:
        self.cfg: dict = {}
        self.handedness = "right"
        self._matcher = CustomGestureMatcher([])
        self._custom_sig: object = None
        self.reset()

    def reset(self) -> None:
        self.current: str | None = None
        self.current_since = 0.0
        self.candidate: str | None = None
        self.candidate_since = 0.0
        self.fired = False
        self.last_fire: dict[str, float] = {}
        self.last_seen_hands = 0.0
        self.last_update = None
        self._prev: dict[str, object] = {}
        self._swipe_hist: deque[tuple[float, float, float]] = deque(maxlen=30)
        self._wave_hists: dict[object, deque] = {}
        self._wave_shown_until = 0.0
        self._label_hist: dict[object, deque] = {}
        self._speed = 0.0
        self._last_center: tuple[float, np.ndarray] | None = None
        self.last_state = GestureState()

    def configure(self, gestures_cfg: dict, handedness: str) -> None:
        self.cfg = gestures_cfg
        self.handedness = handedness
        customs = gestures_cfg.get("custom", [])
        sig = [(c.get("id"), len(c.get("samples", [])), c.get("threshold")) for c in customs]
        if sig != self._custom_sig:
            self._matcher = CustomGestureMatcher(customs)
            self._custom_sig = sig

    # ----------------------------------------------------------------------
    def _primary(self, hands: list[Hand]) -> int:
        want = "Right" if self.handedness == "right" else "Left"
        for i, h in enumerate(hands):
            if h.handedness == want:
                return i
        return 0

    def _label_hand(self, hand: Hand, feat: HandFeatures, aspect: float, pinch_thr: float) -> str | None:
        if self._matcher.entries:
            cid, _ = self._matcher.match(normalize_for_learning(hand, aspect))
            if cid:
                return "custom:" + cid
        return classify_hand(feat, pinch_thr)

    def update(self, result: HandsResult, now: float | None = None, adjust_mode: bool = False) -> GestureState:
        now = time.perf_counter() if now is None else now
        dt = 0.0 if self.last_update is None else min(0.2, now - self.last_update)
        self.last_update = now
        cfg = self.cfg
        sens = max(0.2, float(cfg.get("sensitivity", 1.0)))
        bindings: dict = cfg.get("bindings", {})
        hands = result.hands
        aspect = result.aspect

        # hystérésis du pincement : seuil plus large une fois le pincement engagé
        pinch_on = float(cfg.get("pinch_on", 0.30)) * (0.7 + 0.3 * sens)
        pinch_off = float(cfg.get("pinch_off", 0.42)) * (0.7 + 0.3 * sens)
        engaged = self.current in ("PINCH", "OK")
        pinch_thr = pinch_off if engaged else pinch_on

        feats = [extract(h, aspect) for h in hands]
        raw_labels = [self._label_hand(h, f, aspect, pinch_thr) for h, f in zip(hands, feats)]
        labels = self._smooth_labels(hands, raw_labels)
        state = GestureState(hand_labels=labels, hands=hands, dt=dt)

        raw: str | None = None
        pos = (0.5, 0.5)
        p_idx = self._primary(hands) if hands else -1
        if len(hands) >= 2:
            j = 1 - p_idx if p_idx in (0, 1) else 1
            raw = classify_two_hands(feats[p_idx], feats[j], labels[p_idx], labels[j],
                                     float(cfg.get("spread_threshold", 0.45)))
            if raw:
                if raw == "TWO_HEART":
                    pts = np.vstack([hands[k].landmarks[[INDEX_TIP, THUMB_TIP], :2] for k in (p_idx, j)])
                    c = pts.mean(axis=0)
                else:
                    c = (hands[p_idx].palm_center + hands[j].palm_center) / 2
                pos = (float(c[0]), float(c[1]))
        if raw is None and hands:
            raw = labels[p_idx]
            c = hands[p_idx].palm_center
            pos = (float(c[0]), float(c[1]))
        if hands:
            self.last_seen_hands = now
            c = hands[p_idx].palm_center
            if self._last_center is not None and now > self._last_center[0]:
                v = float(np.linalg.norm(c - self._last_center[1])) / (now - self._last_center[0])
                self._speed += (v - self._speed) * 0.35
            self._last_center = (now, c.copy())
        else:
            self._last_center = None
            self._speed = 0.0

        # ---------------------------------------------------- main agitée (« coucou »)
        # Basé uniquement sur le MOUVEMENT de la paume : quand on agite la main, l'image est floue et la
        # forme des doigts n'est pas fiable (voire la main disparaît une ou deux images).
        waving = 0
        for i, h in enumerate(hands):
            key = h.track_id or f"i{i}"
            hist = self._wave_hists.setdefault(key, deque(maxlen=120))
            if not h.ghost:
                hist.append((now, float(h.palm_center[0]), labels[i], h.palm_size))
        for key in list(self._wave_hists):
            hist = self._wave_hists[key]
            if not hist or now - hist[-1][0] > 0.6:  # main absente depuis trop longtemps
                del self._wave_hists[key]
                continue
            waving = max(waving, self._count_reversals(hist, now))
        if waving >= 3:
            self._wave_hists.clear()
            b = bindings.get("WAVE", {})
            if b.get("enabled", True) and now - self.last_fire.get("WAVE", -1e9) >= float(b.get("cooldown", 6.0)):
                self.last_fire["WAVE"] = now
                state.triggers.append(Trigger("WAVE", b.get("action", "none"), b.get("animation"), b.get("param"), (0.5, 0.45)))
            self.fired = True
            self._wave_shown_until = now + 0.8
        state.wave = waving

        # ---------------------------------------------------- balayages
        if hands and not waving and labels[p_idx] in ("OPEN_PALM", "FOUR") and raw not in ("TWO_OPEN_SPREAD",):
            c = hands[p_idx].palm_center
            self._swipe_hist.append((now, float(c[0]), float(c[1])))
            swipe = self._detect_swipe(now, float(cfg.get("swipe_distance", 0.28)) / sens,
                                       float(cfg.get("swipe_time", 0.35)))
            if swipe:
                b = bindings.get(swipe, {})
                if b.get("enabled", True) and now - self.last_fire.get(swipe, -1e9) >= float(b.get("cooldown", 0.8)):
                    self.last_fire[swipe] = now
                    state.triggers.append(Trigger(swipe, b.get("action", "none"), b.get("animation"), b.get("param"), pos))
                    self._swipe_hist.clear()
                    # un balayage annule le maintien en cours (évite un reset du zoom accidentel)
                    self.fired = True
        else:
            self._swipe_hist.clear()

        # ---------------------------------------------------- stabilisation
        if raw is None and hands == [] and now - self.last_seen_hands < 0.25:
            raw = self.current  # courte perte de suivi : on garde le geste
        if raw != self.candidate:
            self.candidate, self.candidate_since = raw, now
        stable_time = float(cfg.get("stable_time", 0.10)) / sens
        if self.current and self.current.startswith("TWO_"):
            stable_time = max(stable_time, 0.25)  # les gestes à deux mains tolèrent un raté de détection
        if self.candidate != self.current and now - self.candidate_since >= stable_time:
            self.current, self.current_since, self.fired = self.candidate, now, False
            self._prev.clear()

        state.label = self.current
        cur_b = bindings.get(self.current) or {}
        cur_continuous = ACTION_BY_ID.get(cur_b.get("action") or "none", ACTION_BY_ID["none"]).continuous
        if (waving >= 1 or now < self._wave_shown_until) and not cur_continuous:
            # retour visuel : « Agiter la main » + progression, au lieu des formes de doigts floues.
            # Les gestes continus (zoom, déplacement) ne sont jamais interrompus par cette détection.
            state.label = "WAVE"
            state.progress = 1.0 if now < self._wave_shown_until else min(1.0, waving / 3)
            self.last_state = state
            return state
        if self.current is None:
            self.last_state = state
            return state

        b = bindings.get(self.current)
        if not b or not b.get("enabled", True):
            self.last_state = state
            return state
        action = b.get("action") or "none"
        if adjust_mode and action == "zoom_in":
            action = "adjust_value"
        elif adjust_mode and action == "zoom_out":
            action = "none"
        adef = ACTION_BY_ID.get(action, ACTION_BY_ID["none"])
        hold = float(b.get("hold", 0.5)) / sens
        held = now - self.current_since

        if adef.continuous:
            state.progress = min(1.0, held / hold) if hold > 0 else 1.0
            if held >= hold and hands:
                data = self._continuous_data(action, hands, p_idx)
                if data is not None:
                    state.continuous.append(Continuous(self.current, action, data))
            # une animation associée à un geste continu se déclenche une fois
            anim = b.get("animation")
            if anim and not self.fired and held >= hold:
                self.fired = True
                state.triggers.append(Trigger(self.current, "none", anim, b.get("param"), pos))
        else:
            cooldown = float(b.get("cooldown", 1.5))
            ready = now - self.last_fire.get(self.current, -1e9) >= cooldown
            # un geste déclencheur doit être tenu à peu près immobile : évite les déclenchements
            # pendant qu'on bouge la main (et la remise à zéro du zoom quand on fait coucou)
            if not self.fired and (waving or self._speed > 0.55 * sens):
                self.current_since = now
                held = 0.0
            if self.fired:
                state.progress = 1.0
            else:
                state.progress = min(1.0, held / hold) if hold > 0 else 1.0
                if held >= hold and ready and (action != "none" or b.get("animation")):
                    self.fired = True
                    self.last_fire[self.current] = now
                    state.triggers.append(Trigger(self.current, action, b.get("animation"), b.get("param"), pos))
        self.last_state = state
        return state

    # ----------------------------------------------------------------------
    def _smooth_labels(self, hands: list[Hand], labels: list[str | None]) -> list[str | None]:
        """Vote sur les 5 dernières formes de chaque main : supprime le scintillement d'une image."""
        out = []
        keys = []
        for i, (h, lab) in enumerate(zip(hands, labels)):
            key = h.track_id or f"i{i}"
            keys.append(key)
            hist = self._label_hist.setdefault(key, deque(maxlen=5))
            if h.ghost and hist:
                out.append(Counter(hist).most_common(1)[0][0])
                continue
            hist.append(lab)
            cnt = Counter(hist).most_common()
            best, n = cnt[0]
            # en cas d'égalité, la forme la plus récente l'emporte
            if len(cnt) > 1 and cnt[1][1] == n and lab in (best, cnt[1][0]):
                best = lab
            out.append(best)
        for k in list(self._label_hist):
            if k not in keys:
                del self._label_hist[k]
        return out

    def _count_reversals(self, hist, now: float, window: float = 1.8) -> int:
        """Nombre d'allers-retours nets dans la fenêtre (amplitude relative à la taille de la main)."""
        pts = [(x, lab, ps) for t, x, lab, ps in hist if now - t <= window]
        if len(pts) < 5:
            return 0
        # une main qui saisit/pointe/pince sert à déplacer ou zoomer : ce n'est pas un coucou
        busy = sum(1 for _x, lab, _p in pts if lab in ("FIST", "POINT", "PINCH", "SPREAD"))
        if busy > len(pts) * 0.6:
            return 0
        palm = float(np.median([p for _x, _l, p in pts]))
        amp = max(0.018, 0.3 * palm)
        xs = [x for x, _l, _p in pts]
        rev, direction, ext, start = 0, 0, xs[0], xs[0]
        for x in xs[1:]:
            if direction == 0:
                if x - start > amp:
                    direction, ext = 1, x
                elif start - x > amp:
                    direction, ext = -1, x
            elif direction == 1:
                if x > ext:
                    ext = x
                elif ext - x > amp:
                    rev, direction, ext = rev + 1, -1, x
            else:
                if x < ext:
                    ext = x
                elif x - ext > amp:
                    rev, direction, ext = rev + 1, 1, x
        return rev

    def _detect_swipe(self, now: float, dist: float, window: float) -> str | None:
        hist = [h for h in self._swipe_hist if now - h[0] <= window]
        if len(hist) < 3:
            return None
        t1, x1, y1 = hist[-1]
        for t0, x0, y0 in hist:
            dx, dy = x1 - x0, y1 - y0
            if abs(dx) >= dist and abs(dy) < abs(dx) * 0.6:
                return "SWIPE_RIGHT" if dx > 0 else "SWIPE_LEFT"
        return None

    def _continuous_data(self, action: str, hands: list[Hand], p: int) -> dict | None:
        hand = hands[p]
        c = hand.palm_center
        if action in ("zoom_in", "zoom_out"):
            return {"rate": 1.0}
        if action == "grab_pan":
            prev = self._prev.get("grab")
            self._prev["grab"] = c.copy()
            if prev is None:
                return None
            d = c - prev
            return {"dx": float(d[0]), "dy": float(d[1])}
        if action == "follow_pan":
            anchor = self._prev.setdefault("anchor", c.copy())
            d = c - anchor  # type: ignore[operator]
            dead = 0.03
            vx = 0.0 if abs(d[0]) < dead else float(d[0] - np.sign(d[0]) * dead)
            vy = 0.0 if abs(d[1]) < dead else float(d[1] - np.sign(d[1]) * dead)
            return {"vx": vx, "vy": vy}
        if action == "two_hand_zoom":
            if len(hands) < 2:
                return None
            dist = float(np.linalg.norm(hands[0].palm_center - hands[1].palm_center))
            prev = self._prev.get("dist")
            self._prev["dist"] = dist
            if prev is None or prev < 1e-4:
                return None
            return {"ratio": dist / float(prev)}  # type: ignore[arg-type]
        if action == "adjust_value":
            pt = (hand.landmarks[THUMB_TIP, :2] + hand.landmarks[INDEX_TIP, :2]) / 2
            prev = self._prev.get("adj")
            self._prev["adj"] = pt.copy()
            if prev is None:
                return None
            return {"dy": float(prev[1] - pt[1])}  # type: ignore[index]
        return None
