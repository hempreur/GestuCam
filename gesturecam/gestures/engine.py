"""Moteur de gestes : stabilisation, maintien, temporisation, balayages et commandes continues."""
from __future__ import annotations

import time
from collections import deque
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
        labels = [self._label_hand(h, f, aspect, pinch_thr) for h, f in zip(hands, feats)]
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

        # ---------------------------------------------------- balayages
        if hands and labels[p_idx] in ("OPEN_PALM", "FOUR") and raw not in ("TWO_OPEN_SPREAD",):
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
        if self.candidate != self.current and now - self.candidate_since >= stable_time:
            self.current, self.current_since, self.fired = self.candidate, now, False
            self._prev.clear()

        state.label = self.current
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
