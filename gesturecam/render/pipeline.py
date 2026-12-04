"""Pipeline vidéo : capture -> suivi -> gestes -> cadrage -> filtres -> animations -> sorties.

Tourne dans son propre thread ; l'interface reçoit les images d'aperçu par callback et
n'est jamais bloquée. La sortie (caméra virtuelle, enregistrement, photo) contient l'image
finale avec zoom, filtres et animations.
"""
from __future__ import annotations

import logging
import math
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import cv2
import numpy as np

from ..animations.library import AnimationEngine
from ..camera.camera_engine import CameraEngine, CameraStatus
from ..core.config import Settings
from ..filters.enhance import Enhancer
from ..filters.filters import FILTER_IDS, FILTER_NAMES, ImageProcessor
from ..gestures.calibration import Calibrator
from ..gestures.catalog import ACTION_BY_ID, gesture_label
from ..gestures.engine import GestureEngine, GestureState, Trigger
from ..gestures.learning import GestureRecorder
from ..output.recorder import Recorder, save_photo
from ..output.virtual_camera import VirtualCamera
from ..tracking.hand_tracker import HandsResult, TrackerThread
from ..tracking.segmenter import SegmenterThread, blur_background
from .overlay import draw_hud, draw_landmarks
from .viewport import Viewport

log = logging.getLogger(__name__)

PERF = {  # résolution d'analyse et qualité des animations selon le mode de performances
    "quality": {"process_width": 960, "anim": "quality"},
    "balanced": {"process_width": 640, "anim": "balanced"},
    "eco": {"process_width": 480, "anim": "eco"},
}


@dataclass
class Stats:
    fps: float = 0.0
    camera_fps: float = 0.0
    infer_ms: float = 0.0
    frame_ms: float = 0.0
    anim_ms: float = 0.0
    latency_ms: float = 0.0
    particles: int = 0
    hands: int = 0
    gesture: str | None = None
    gesture_label: str = ""
    progress: float = 0.0
    zoom: float = 1.0
    recording: bool = False
    rec_time: float = 0.0
    vcam: bool = False
    privacy: bool = False
    hand_labels: list = field(default_factory=list)
    fast: bool = False
    decode_parallel: bool = False


class Pipeline:
    def __init__(self, settings: Settings,
                 on_frame: Callable[[np.ndarray, Stats], None] | None = None,
                 on_event: Callable[[str, Any], None] | None = None):
        self.settings = settings
        self.on_frame = on_frame
        self.on_event = on_event
        self.camera = CameraEngine(on_status=self._camera_status)
        self.tracker = TrackerThread(on_error=lambda e: self._event("tracker_error", e))
        self.segmenter = SegmenterThread()
        self.gestures = GestureEngine()
        self.viewport = Viewport()
        self.processor = ImageProcessor()
        self.enhancer = Enhancer()
        self.compare = False  # aperçu avant/après (aperçu seulement, jamais dans la sortie)
        self.animations = AnimationEngine()
        self.vcam = VirtualCamera(on_status=lambda ok, m: self._event("vcam", (ok, m)))
        self.recorder = Recorder()
        self.stats = Stats()
        self._cmds: "queue.Queue[tuple[str, tuple]]" = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._rev = -1
        self.privacy = False  # caméra masquée (voile noir)
        self._privacy_level = 0.0  # 0 = image visible, 1 = noir complet (fondu)
        self._message: tuple[str, float] | None = None
        self._photo_at: float | None = None
        self._photo_flash = 0.0
        self._learning: GestureRecorder | None = None
        self._calib: Calibrator | None = None
        self._last_res_seq = -1
        self._last_hw_push = 0.0
        self.last_output: np.ndarray | None = None
        self.last_source: np.ndarray | None = None
        self.last_state = GestureState()
        self.source_override: int | str | None = None
        self._render_q: "queue.Queue[dict]" = queue.Queue(maxsize=1)
        self._rthread: threading.Thread | None = None
        self._a_ms = 0.0
        self._overload = 0
        self.preview_size = (1600, 900)
        self.ui_perf: dict = {}  # images/s et temps d'affichage mesurés par l'interface
        self._perf_log_t = 0.0
        self._slow_s = 0  # secondes consécutives sous le rythme demandé (traitement trop lourd)
        self._cam_slow_s = 0  # secondes consécutives où la webcam elle-même est lente
        self._cam_warned = False
        self._force_fast = False  # taille de l'aperçu à l'écran (mise à jour par l'interface)

    # ================================================================ cycle de vie
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._start_camera()
        self.tracker.start()
        if self.settings.get("virtual_camera.start_on_launch"):
            self.set_virtual_camera(True)
        self._thread = threading.Thread(target=self._run, name="PipelineThread", daemon=True)
        self._thread.start()
        self._rthread = threading.Thread(target=self._render_loop, name="RenderThread", daemon=True)
        self._rthread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3.0)
        self._thread = None
        if getattr(self, "_rthread", None):
            self._rthread.join(timeout=3.0)
        self._rthread = None
        if self.recorder.recording:
            self.recorder.stop()
        self.vcam.stop()
        self.tracker.stop()
        self.segmenter.stop()
        self.camera.stop()

    def _start_camera(self) -> None:
        self._force_fast = False  # nouveau réglage : on réévalue
        self._slow_s = self._cam_slow_s = 0
        c = self.settings.section("camera")
        src = self.source_override if self.source_override is not None else c.get("index", 0)
        self.camera.start(src, int(c.get("width", 1920)), int(c.get("height", 1080)), int(c.get("fps", 30)),
                          c.get("api", "dshow"), c.get("fourcc", "MJPG"))
        self.enhancer.reset()

    def restart_camera(self) -> None:
        self._cmd("restart_camera")

    # ================================================================ commandes UI (thread-safe)
    def _cmd(self, name: str, *args) -> None:
        self._cmds.put((name, args))

    def take_photo(self) -> None:
        self._cmd("action", "photo", None)

    def toggle_record(self) -> None:
        self._cmd("action", "toggle_record", None)

    def reset_zoom(self) -> None:
        self._cmd("action", "reset_zoom", None)

    def set_zoom(self, z: float) -> None:
        self._cmd("set_zoom", z)

    def perform_action(self, action: str, param=None) -> None:
        self._cmd("action", action, param)

    def trigger_animation(self, anim_id: str, origin=(0.5, 0.55), overrides: dict | None = None) -> None:
        self.animations.trigger(anim_id, origin, overrides)

    def test_binding(self, gesture_id: str) -> None:
        self._cmd("test_binding", gesture_id)

    def start_learning(self, name: str) -> None:
        self._cmd("start_learning", name)

    def start_calibration(self) -> None:
        self._cmd("start_calibration")

    def set_virtual_camera(self, on: bool) -> None:
        if on:
            o = self.settings.section("output")
            w, h = int(o.get("width", 1280)), int(o.get("height", 720))
            # les logiciels de visio plafonnent à 1080p : inutile d'envoyer de la 4K (sauf choix contraire)
            mh = int(self.settings.get("virtual_camera.max_height", 1080) or 0)
            if mh and h > mh:
                w, h = int(w * mh / h), mh
            self.vcam.start(w, h, min(60, int(o.get("fps", 30))), self.settings.get("virtual_camera.backend", "auto"))
        else:
            self.vcam.stop()

    def apply_hardware(self) -> None:
        hw = self.settings.section("hardware")
        caps = self.camera.status.caps
        cam = self.camera
        if hw.get("autofocus", True) and hw.get("auto_exposure", True) and hw.get("auto_wb", True):
            cam.set_property("reset_auto", True)  # tout automatique (corrige une webcam restée en manuel)
            return
        if caps.autofocus:
            cam.set_property("autofocus", bool(hw.get("autofocus", True)))
        if caps.focus and not hw.get("autofocus", True):
            cam.set_property("focus", float(hw.get("focus", 0.5)))
        if caps.exposure:
            if hw.get("auto_exposure", True):
                cam.set_property("auto_exposure", True)
            else:
                cam.set_property("exposure", float(hw.get("exposure", 0.5)))
        if caps.white_balance:
            if hw.get("auto_wb", True):
                cam.set_property("auto_wb", True)
            else:
                cam.set_property("wb_temperature", float(hw.get("wb_temperature", 4600)))

    def reset_camera_auto(self) -> None:
        for k in ("autofocus", "auto_exposure", "auto_wb"):
            self.settings.set(f"hardware.{k}", True)
        self.camera.set_property("reset_auto", True)

    def open_driver_settings(self) -> None:
        self.camera.set_property("settings_dialog", True)

    # ================================================================ événements
    def _event(self, kind: str, data: Any = None) -> None:
        if self.on_event:
            try:
                self.on_event(kind, data)
            except Exception:
                log.exception("callback événement %s", kind)

    def _camera_status(self, st: CameraStatus) -> None:
        self._event("camera", st)
        if st.state == "running":
            self.apply_hardware()

    def message(self, text: str, duration: float = 1.6) -> None:
        self._message = (text, time.perf_counter() + duration)

    # ================================================================ boucle principale
    def _reconfigure(self) -> None:
        s = self.settings
        perf = PERF.get(s.get("performance.mode", "balanced"), PERF["balanced"])
        tr = dict(s.section("tracking"))
        tr["process_width"] = perf["process_width"]
        self.tracker.configure({k: tr.get(k) for k in ("max_hands", "detection_confidence", "presence_confidence",
                                                         "tracking_confidence", "smoothing", "process_width")})
        self.gestures.configure(s.section("gestures"), tr.get("handedness", "right"))
        vp = s.section("viewport")
        self.viewport.max_zoom = float(vp.get("max_zoom", 4.0))
        self.viewport.smoothing = float(vp.get("smoothing", 0.25))
        self.animations.configure(s.section("animations"), perf["anim"])

    def _run(self) -> None:
        last_seq = 0
        last_t = time.perf_counter()
        while not self._stop.is_set():
            self._process_commands()
            if self.settings.revision != self._rev:
                self._rev = self.settings.revision
                self._reconfigure()
            item = self.camera.wait_frame(last_seq, timeout=0.25)
            if item is None:
                continue
            last_seq = item.seq
            now = time.perf_counter()
            dt = min(0.1, now - last_t)
            last_t = now
            try:
                self._process_frame(item.frame, item.seq, item.timestamp, now, dt)
            except Exception:
                log.exception("erreur de traitement d'image")

    def _process_commands(self) -> None:
        while True:
            try:
                name, args = self._cmds.get_nowait()
            except queue.Empty:
                return
            try:
                if name == "action":
                    self._do_action(args[0], args[1], (0.5, 0.5))
                elif name == "set_zoom":
                    self.viewport.set_zoom(float(args[0]))
                elif name == "restart_camera":
                    self._start_camera()
                elif name == "test_binding":
                    b = self.settings.get("gestures.bindings", {}).get(args[0])
                    if b:
                        self._fire(Trigger(args[0], b.get("action", "none"), b.get("animation"), b.get("param"), (0.5, 0.55)), test=True)
                elif name == "start_learning":
                    self._learning = GestureRecorder(args[0])
                elif name == "start_calibration":
                    self._calib = Calibrator()
            except Exception:
                log.exception("commande %s", name)

    # ------------------------------------------------------------------------------
    # ------------------------------------------------------------------------------
    # Étage A (thread PipelineThread) : gestes, cadrage, amélioration, filtres.
    # Étage B (thread RenderThread)   : animations, sorties, aperçu.
    # Les deux étages tournent en parallèle (OpenCV libère le GIL) : en 4K le débit double.
    def _process_frame(self, frame: np.ndarray, seq: int, cap_ts: float, now: float, dt: float) -> None:
        s = self.settings
        t0 = time.perf_counter()
        mirror = bool(s.get("camera.mirror", True))
        self.last_source = frame
        h, w = frame.shape[:2]
        ow, oh = int(s.get("output.width", 1280)), int(s.get("output.height", 720))
        ow -= ow % 2
        oh -= oh % 2

        # --- suivi des mains (asynchrone) et gestes
        tracking = bool(s.get("tracking.enabled", True))
        if tracking:
            self.tracker.submit(frame, seq, now, mirror)
            res = self.tracker.result()
        else:
            res = HandsResult()
        if res.seq != self._last_res_seq:
            self._last_res_seq = res.seq
            state = self.gestures.update(res, now)
            self.last_state = state
            if self.privacy and state.label == "OPEN_PALM" and state.held >= 0.25:
                # ouvrir la main réactive la caméra (sans déclencher l'action « main ouverte »)
                self.privacy = False
                self.gestures.fired = True
                state.triggers = []
                self._event("privacy", False)
            for tr in state.triggers:
                self._fire(tr)
            for c in state.continuous:
                self._continuous(c.action, c.data, state.dt)
            if self._learning:
                self._learning.feed(res)
            if self._calib:
                self._calib.feed(res)
        state = self.last_state if tracking else GestureState()

        # --- cadrage (le miroir n'est appliqué qu'à la zone recadrée)
        self.viewport.update(dt)
        crop = self.viewport.crop_rect(w, h, ow, oh)
        out = self.viewport.render(frame, ow, oh, mirror)

        # --- amélioration d'image, couleurs et filtres
        img = s.section("image")
        before = out.copy() if self.compare and self.on_frame else None
        self.enhancer.fast = self._fast_mode(ow * oh)
        out = self.enhancer.process(out, s.section("enhance"), s.section("color"), img, dt, True)
        if img.get("bg_blur"):
            if not self.segmenter.running:
                self.segmenter.start()
            self.segmenter.submit(frame, now, mirror)
            m = self.segmenter.mask()
            if m is not None:
                out = blur_background(out, m, crop, (w, h), float(img.get("bg_blur_strength", 60)))
        elif self.segmenter.running:
            self.segmenter.stop()
        out = self.processor.apply_filter(out, img.get("filter", "none"), float(img.get("filter_strength", 1.0)))
        out = self.processor.post(out, img)
        a_ms = (time.perf_counter() - t0) * 1000
        self._a_ms += (a_ms - self._a_ms) * 0.1

        job = {"out": out, "before": before, "state": state, "res": res, "crop": crop, "wh": (w, h),
               "now": now, "cap_ts": cap_ts, "a_ms": a_ms}
        try:
            self._render_q.put_nowait(job)
        except queue.Full:  # l'étage B est en retard : on remplace l'image en attente
            try:
                self._render_q.get_nowait()
            except queue.Empty:
                pass
            self._render_q.put_nowait(job)
        self._check_learning_and_calibration()

    def _fast_mode(self, pixels: int) -> bool:
        """Allège les traitements coûteux en très haute définition ou si l'ordinateur ne suit pas."""
        mode = self.settings.get("performance.mode", "balanced")
        if mode == "eco" or self._force_fast:
            return True
        budget = 1000.0 / max(15, int(self.settings.get("output.fps", 30)))
        if self._a_ms > budget * 1.05:
            self._overload = min(60, self._overload + 1)
        elif self._a_ms < budget * 0.55:
            self._overload = max(0, self._overload - 1)
        if mode == "quality":
            return self._overload >= 30
        return pixels > 2_200_000 or self._overload >= 15

    def _render_loop(self) -> None:
        last_t = None
        fps_t0, fps_n = time.perf_counter(), 0
        while not self._stop.is_set():
            try:
                job = self._render_q.get(timeout=0.25)
            except queue.Empty:
                continue
            now = job["now"]
            dt = 1 / 30 if last_t is None else min(0.1, max(0.001, now - last_t))
            last_t = now
            try:
                self._stage_b(job, dt)
            except Exception:
                log.exception("erreur de rendu")
            fps_n += 1
            t = time.perf_counter()
            if t - fps_t0 >= 1.0:
                self.stats.fps = fps_n / (t - fps_t0)
                self.stats.camera_fps = self.camera.status.fps
                fps_t0, fps_n = t, 0
                self._guard()
                if t - self._perf_log_t >= 10.0:
                    self._perf_log_t = t
                    self._log_perf()

    def _guard(self) -> None:
        """Garde-fou de fluidité (appelé chaque seconde) : si l'ordinateur ne suit pas le rythme demandé,
        on allège les traitements, puis on passe en 30 i/s, en le signalant. Si c'est la webcam elle-même
        qui ralentit (pièce sombre), on le dit au lieu d'accuser le traitement."""
        target = int(self.settings.get("output.fps", 30) or 30)
        st = self.stats
        if self.source_override is not None or target <= 0:  # mode démo / fichier vidéo : rien à surveiller
            return
        if st.fps >= target * 0.85:
            self._slow_s = 0
            self._cam_slow_s = 0
            return
        if st.camera_fps < target * 0.85:  # la webcam ne livre pas assez d'images : rien à alléger ici
            self._slow_s = 0
            self._cam_slow_s += 1
            if self._cam_slow_s == 5 and not self._cam_warned:
                self._cam_warned = True
                log.warning("la webcam ne fournit que %.0f i/s au lieu de %d (pièce sombre : la webcam allonge "
                            "son temps de pose)", st.camera_fps, target)
                self.message(f"Webcam limitée à {st.camera_fps:.0f} i/s : ajoutez de la lumière", 6.0)
            return
        self._cam_slow_s = 0
        self._slow_s += 1
        if self._slow_s == 3 and not self._force_fast:
            self._force_fast = True
            log.warning("garde-fou : traitements allégés (%.0f i/s pour %d demandées)", st.fps, target)
            self.message("Traitements allégés pour garder une image fluide", 3.0)
        elif self._slow_s >= 8 and target > 30:
            self._slow_s = 0
            log.warning("garde-fou : passage de %d à 30 i/s (%.0f i/s obtenues)", target, st.fps)
            self.settings.set("camera.fps", 30)
            self.settings.set("output.fps", 30)
            self.message(f"{target} i/s trop lourd : passage en 30 i/s stables", 6.0)
            self._event("settings_changed", "camera")
            self.restart_camera()
            if self.vcam.running:
                self.set_virtual_camera(True)

    def _log_perf(self) -> None:
        """Bilan de performance dans le journal (toutes les 10 s) pour diagnostiquer une baisse d'images/s."""
        st, ui = self.stats, self.ui_perf
        log.info("perf : caméra %.1f i/s, sortie %.1f i/s, étape A %.1f ms, image %.1f ms, mains %.1f ms, "
                 "interface %.1f i/s (%.1f ms), allégé=%s, décodage parallèle=%s, filtre=%s, %dx%d@%s",
                 st.camera_fps, st.fps, self._a_ms, st.frame_ms, st.infer_ms, ui.get("fps", 0.0), ui.get("ms", 0.0),
                 st.fast, self.camera.parallel_decode, self.settings.get("image.filter", "none"),
                 self.settings.get("output.width", 0), self.settings.get("output.height", 0),
                 self.settings.get("output.fps", 0))

    def _stage_b(self, job: dict, dt: float) -> None:
        s = self.settings
        t0 = time.perf_counter()
        out, state, res = job["out"], job["state"], job["res"]
        now = time.perf_counter()
        oh, ow = out.shape[:2]

        # --- animations
        out = self.animations.render(out, dt)

        # --- voile noir (caméra masquée par le poing), avec fondu
        target = 1.0 if self.privacy else 0.0
        self._privacy_level += (target - self._privacy_level) * min(1.0, dt / 0.12)
        if abs(self._privacy_level - target) < 0.01:
            self._privacy_level = target
        if self._privacy_level > 0.001:
            out = self._veil(out, self._privacy_level)

        # --- photo différée (compte à rebours)
        if self._photo_at is not None and now >= self._photo_at:
            self._photo_at = None
            self._save_photo(out)

        # --- HUD
        info = self._hud_info(state, now)
        show_hud = bool(s.get("gestures.show_hud", True))
        include_hud = bool(s.get("virtual_camera.include_hud", False))
        if include_hud and show_hud:
            draw_hud(out, info)

        # --- sorties (image finale, pleine résolution)
        self.last_output = out
        self.vcam.send(out)
        self.recorder.write(out)

        # --- aperçu : réduit pour l'interface (inutile d'afficher de la 4K dans une fenêtre)
        if self.on_frame:
            # aperçu calculé directement à la taille affichée (l'interface n'a plus rien à redimensionner)
            tw, th = self.preview_size
            k = min(1.0, tw / ow, th / oh)
            pw, ph_ = max(2, int(ow * k)), max(2, int(oh * k))
            preview = cv2.resize(out, (pw, ph_), interpolation=cv2.INTER_AREA) if k < 0.999 \
                else (out.copy() if not include_hud else out)
            ph = preview.shape[0]
            if s.get("gestures.show_landmarks", True) and state.hands:
                x0, y0, cw, ch = job["crop"]
                w, h = job["wh"]
                pts = []
                for hnd in state.hands:
                    p = hnd.landmarks[:, :2].astype(np.float32).copy()
                    p[:, 0] = (p[:, 0] * w - x0) / cw * pw
                    p[:, 1] = (p[:, 1] * h - y0) / ch * ph
                    pts.append(p)
                draw_landmarks(preview, pts, state.hand_labels)
            if self._privacy_level > 0.5:
                self._veil_hint(preview)
            if show_hud and not include_hud:
                draw_hud(preview, info)
            elif info.get("big"):
                draw_hud(preview, {"big": info["big"]})
            before = job["before"]
            if before is not None:
                if before.shape[:2] != preview.shape[:2]:
                    before = cv2.resize(before, (preview.shape[1], preview.shape[0]), interpolation=cv2.INTER_AREA)
                self._draw_compare(preview, before)
            if self._photo_flash > 0:
                self._photo_flash = max(0.0, self._photo_flash - dt * 3)
            st = self.stats
            st.frame_ms = job["a_ms"] + (time.perf_counter() - t0) * 1000
            st.latency_ms = (time.perf_counter() - job["cap_ts"]) * 1000
            st.infer_ms = res.infer_ms
            st.anim_ms = self.animations.last_ms
            st.particles = self.animations.particle_count()
            st.hands = len(state.hands)
            st.gesture = state.label
            st.gesture_label = gesture_label(state.label, s.get("gestures.custom", [])) if state.label else ""
            st.progress = state.progress
            st.hand_labels = list(state.hand_labels)
            st.zoom = self.viewport.zoom
            st.recording = self.recorder.recording
            st.rec_time = self.recorder.elapsed
            st.vcam = self.vcam.running
            st.privacy = self.privacy
            st.fast = self.enhancer.fast
            st.decode_parallel = self.camera.parallel_decode
            self.on_frame(preview, st)

    @staticmethod
    def _draw_compare(preview: np.ndarray, before: np.ndarray) -> None:
        h, w = preview.shape[:2]
        half = w // 2
        preview[:, :half] = before[:, :half]
        cv2.line(preview, (half, 0), (half, h), (255, 255, 255), 2, cv2.LINE_AA)
        s = h / 720
        for text, x in (("AVANT", int(20 * s)), ("APRES", half + int(20 * s))):
            cv2.putText(preview, text, (x, h - int(24 * s)), cv2.FONT_HERSHEY_DUPLEX, 0.8 * s, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.putText(preview, text, (x, h - int(24 * s)), cv2.FONT_HERSHEY_DUPLEX, 0.8 * s, (255, 255, 255), 1, cv2.LINE_AA)

    def _hud_info(self, state: GestureState, now: float) -> dict:
        s = self.settings
        info: dict = {
            "label": gesture_label(state.label, s.get("gestures.custom", [])) if state.label else None,
            "progress": state.progress,
            "zoom": self.viewport.zoom,
            "recording": self.recorder.recording,
            "rec_time": self.recorder.elapsed,
            "photo_flash": self._photo_flash,
        }
        if self._message and now < self._message[1]:
            info["message"] = self._message[0]
        if self._photo_at is not None:
            info["big"] = (f"Photo dans {math.ceil(self._photo_at - now)}", "", None)
        if self._learning:
            L = self._learning
            ph = L.phase
            if ph == "countdown":
                info["big"] = (f"Préparez le geste : {math.ceil(L.remaining())}", L.name, None)
            elif ph == "recording":
                info["big"] = ("Enregistrement du geste…", f"{len(L.samples)} échantillons", 1 - L.remaining() / L.duration)
        if self._calib and not self._calib.finished:
            info["big"] = ("Calibration", self._calib.instruction, self._calib.progress())
        return info

    def _check_learning_and_calibration(self) -> None:
        if self._learning and self._learning.phase == "done":
            L, self._learning = self._learning, None
            entry = L.build()
            if entry is None:
                self._event("learning_done", None)
                self.message("Geste non enregistré : main non visible")
            else:
                customs = list(self.settings.get("gestures.custom", []))
                customs.append(entry)
                self.settings.set("gestures.custom", customs)
                bindings = dict(self.settings.get("gestures.bindings", {}))
                bindings["custom:" + entry["id"]] = {"action": "none", "animation": "sparkles", "hold": 0.5,
                                                     "cooldown": 2.0, "enabled": True, "param": None}
                self.settings.set("gestures.bindings", bindings)
                self.settings.save()
                self.message(f"Geste « {entry['name']} » appris")
                self._event("learning_done", entry)
        if self._calib and self._calib.finished:
            C, self._calib = self._calib, None
            r = C.result()
            if r:
                self.settings.set("gestures.pinch_on", r["pinch_on"])
                self.settings.set("gestures.pinch_off", r["pinch_off"])
                self.settings.save()
                self.message("Calibration réussie")
            else:
                self.message("Calibration incomplète, réessayez")
            self._event("calibration_done", r)

    # ================================================================ actions
    def _fire(self, tr: Trigger, test: bool = False) -> None:
        if self.privacy and not test:
            return  # caméra masquée : seule la main ouverte (gérée à part) a un effet
        ow, oh = int(self.settings.get("output.width", 1280)), int(self.settings.get("output.height", 720))
        src = self.last_source
        if src is not None and not test:
            h, w = src.shape[:2]
            pos = self.viewport.map_point(tr.pos[0], tr.pos[1], w, h, ow, oh)
        else:
            pos = tr.pos
        if tr.animation and self.settings.get("animations.enabled", True):
            self.animations.trigger(tr.animation, pos)
        if tr.action and tr.action != "none":
            self._do_action(tr.action, tr.param, pos)
        self._event("gesture", tr)

    def _do_action(self, action: str, param, pos) -> None:
        s = self.settings
        adef = ACTION_BY_ID.get(action)
        if adef is None or adef.continuous:
            return
        if action == "photo":
            cd = int(s.get("capture.photo_countdown", 0))
            self._photo_at = time.perf_counter() + cd
        elif action == "toggle_record":
            if self.recorder.recording:
                path = self.recorder.stop()
                self.message("Enregistrement terminé")
                self._event("record", (False, path, self.recorder.error))
            else:
                c = s.section("capture")
                o = s.section("output")
                sc = float(c.get("video_scale", 1.0))
                try:
                    path = self.recorder.start(c.get("video_dir"), c.get("video_format", "mp4"),
                                               int(o.get("width", 1280) * sc), int(o.get("height", 720) * sc),
                                               int(c.get("video_fps", 30)))
                    self.message("Enregistrement démarré")
                    self._event("record", (True, path, ""))
                except Exception as e:
                    log.exception("démarrage enregistrement")
                    self.message("Enregistrement impossible")
                    self._event("record", (False, None, str(e)))
        elif action == "reset_zoom":
            self.viewport.reset()
        elif action in ("next_filter", "prev_filter"):
            cur = s.get("image.filter", "none")
            i = FILTER_IDS.index(cur) if cur in FILTER_IDS else 0
            i = (i + (1 if action == "next_filter" else -1)) % len(FILTER_IDS)
            s.set("image.filter", FILTER_IDS[i])
            self.message(f"Filtre : {FILTER_NAMES[FILTER_IDS[i]]}")
            self._event("settings_changed", "image")
        elif action == "toggle_favorite_filter":
            fav = param or s.get("image.favorite_filter", "cinema")
            new = "none" if s.get("image.filter") == fav else fav
            s.set("image.filter", new)
            self.message(f"Filtre : {FILTER_NAMES.get(new, new)}")
            self._event("settings_changed", "image")
        elif action == "toggle_effects":
            on = not s.get("animations.enabled", True)
            s.set("animations.enabled", on)
            if not on:
                self.animations.clear()
            self.message("Animations activées" if on else "Animations désactivées")
            self._event("settings_changed", "animations")
        elif action == "clear_animations":
            self.animations.clear()
        elif action == "camera_off":
            if not self.privacy:
                self.privacy = True
                self._event("privacy", True)
        elif action == "toggle_bg_blur":
            on = not s.get("image.bg_blur", False)
            s.set("image.bg_blur", on)
            self.message("Flou d'arrière-plan activé" if on else "Flou d'arrière-plan désactivé")
            self._event("settings_changed", "image")
        elif action == "toggle_mirror":
            s.set("camera.mirror", not s.get("camera.mirror", True))
            self._event("settings_changed", "camera")
        elif action == "toggle_virtual_camera":
            self.set_virtual_camera(not self.vcam.running)

    def _save_photo(self, frame: np.ndarray) -> None:
        c = self.settings.section("capture")
        try:
            path = save_photo(frame, c.get("photo_dir"), c.get("photo_format", "jpg"))
            self._photo_flash = 0.8
            self.message("Photo enregistrée")
            self._event("photo", path)
        except Exception as e:
            log.exception("photo")
            self.message("Échec de la photo")
            self._event("error", f"Photo impossible : {e}")

    # ---------------------------------------------------------------- gestes continus
    def _continuous(self, action: str, data: dict, dt: float) -> None:
        zs = float(self.settings.get("viewport.zoom_speed", 1.0))
        if action == "zoom_in":
            self.viewport.zoom_by(math.exp(0.9 * zs * dt))
        elif action == "zoom_out":
            self.viewport.zoom_by(math.exp(-0.9 * zs * dt))

    def set_privacy(self, on: bool) -> None:
        self.privacy = bool(on)
        self._event("privacy", self.privacy)

    @staticmethod
    def _veil(img: np.ndarray, level: float) -> np.ndarray:
        """Voile noir : image assombrie jusqu'au noir, avec un petit pictogramme « caméra masquée »."""
        out = cv2.convertScaleAbs(img, alpha=max(0.0, 1.0 - level))
        if level > 0.6:
            h, w = out.shape[:2]
            s = h / 720
            c = (w // 2, h // 2)
            col = tuple(int(70 * min(1.0, (level - 0.6) / 0.4)) for _ in range(3))
            cv2.rectangle(out, (c[0] - int(44 * s), c[1] - int(26 * s)), (c[0] + int(26 * s), c[1] + int(26 * s)), col,
                          max(2, int(4 * s)), cv2.LINE_AA)
            pts = np.array([[c[0] + int(30 * s), c[1] - int(10 * s)], [c[0] + int(54 * s), c[1] - int(24 * s)],
                            [c[0] + int(54 * s), c[1] + int(24 * s)], [c[0] + int(30 * s), c[1] + int(10 * s)]], np.int32)
            cv2.polylines(out, [pts], True, col, max(2, int(4 * s)), cv2.LINE_AA)
            cv2.line(out, (c[0] - int(60 * s), c[1] - int(44 * s)), (c[0] + int(64 * s), c[1] + int(44 * s)), col,
                     max(2, int(5 * s)), cv2.LINE_AA)
        return out

    @staticmethod
    def _veil_hint(preview: np.ndarray) -> None:
        h, w = preview.shape[:2]
        s = h / 720
        text = "Camera masquee - ouvrez la main pour la reactiver"
        (tw, _th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 0.7 * s, 1)
        cv2.putText(preview, text, ((w - tw) // 2, h // 2 + int(90 * s)), cv2.FONT_HERSHEY_DUPLEX, 0.7 * s,
                    (170, 170, 190), 1, cv2.LINE_AA)
