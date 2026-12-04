"""Moteur de gestes : vote des formes, stabilisation, maintien immobile, temporisation, gestes continus."""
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
    held: float = 0.0  # durée de maintien du geste courant (s)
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

    def _smooth_labels(self, hands: list[Hand], labels: list[str | None]) -> list[str | None]:
        """Vote sur les 5 dernières formes de chaque main : supprime le scintillement d'une image."""
        out, keys = [], []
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
            if len(cnt) > 1 and cnt[1][1] == n and lab in (best, cnt[1][0]):
                best = lab  # égalité : la forme la plus récente l'emporte
            out.append(best)
        for k in list(self._label_hist):
            if k not in keys:
                del self._label_hist[k]
        return out

    def update(self, result: HandsResult, now: float | None = None) -> GestureState:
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
        pinch_thr = pinch_off if self.current in ("PINCH", "OK") else pinch_on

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
            if raw is None and len(hands) >= 2:  # main dominante neutre : l'autre main peut faire le geste
                j = 1 - p_idx if p_idx in (0, 1) else 1
                if labels[j] is not None:
                    raw, p_idx = labels[j], j
            c = hands[p_idx].palm_center
            pos = (float(c[0]), float(c[1]))

        # vitesse de la paume (les gestes déclencheurs doivent être tenus immobiles)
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

        # ---------------------------------------------------- stabilisation
        if raw is None and not hands and now - self.last_seen_hands < 0.25:
            raw = self.current  # courte perte de suivi : on garde le geste
        if raw != self.candidate:
            self.candidate, self.candidate_since = raw, now
        stable_time = float(cfg.get("stable_time", 0.10)) / sens
        if self.current and self.current.startswith("TWO_"):
            stable_time = max(stable_time, 0.25)  # tolère un raté de détection à deux mains
        if self.candidate != self.current and now - self.candidate_since >= stable_time:
            self.current, self.current_since, self.fired = self.candidate, now, False

        state.label = self.current
        if self.current is None:
            self.last_state = state
            return state
        state.held = now - self.current_since

        b = bindings.get(self.current)
        if not b or not b.get("enabled", True):
            self.last_state = state
            return state
        action = b.get("action") or "none"
        adef = ACTION_BY_ID.get(action, ACTION_BY_ID["none"])
        hold = float(b.get("hold", 0.5)) / sens
        held = now - self.current_since

        if adef.continuous:
            state.progress = min(1.0, held / hold) if hold > 0 else 1.0
            if held >= hold and hands:
                state.continuous.append(Continuous(self.current, action, {"rate": 1.0}))
            anim = b.get("animation")
            if anim and not self.fired and held >= hold:
                self.fired = True
                state.triggers.append(Trigger(self.current, "none", anim, b.get("param"), pos))
        else:
            cooldown = float(b.get("cooldown", 1.5))
            ready = now - self.last_fire.get(self.current, -1e9) >= cooldown
            if not self.fired and self._speed > 0.25 * sens:
                # main en mouvement : le maintien recommence (évite les déclenchements involontaires)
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
