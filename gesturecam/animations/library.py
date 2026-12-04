"""Bibliothèque d'animations (catalogue, catégories, paramètres) et moteur de rendu."""
from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..core.paths import custom_animations_dir
from . import effects as fx
from .sprites import SpriteCache

log = logging.getLogger(__name__)

CATEGORIES = ["AMOUR", "FESTIF", "FUN", "MAGIC", "GAMING", "CINÉMATIQUE", "PERSONNALISÉ"]


@dataclass
class AnimationDef:
    id: str
    name: str
    category: str
    description: str
    factory: Callable
    duration: float = 3.0
    colors: tuple[str, ...] = ()
    custom: dict | None = None


def _cls(c):
    return lambda W, H, p, o, r: c(W, H, p, o, r)


BUILTIN: list[AnimationDef] = [
    AnimationDef("hearts", "Cœurs envolés", "AMOUR", "Un grand cœur éclot puis se disperse en cœurs qui s'envolent.",
                 _cls(fx.HeartsEffect), 3.5, tuple(fx.HeartsEffect.default_colors)),
    AnimationDef("heart_rain", "Pluie de cœurs", "AMOUR", "Des cœurs tombent doucement en tournoyant.",
                 _cls(fx.HeartRainEffect), 4.0, tuple(fx.HeartRainEffect.default_colors)),
    AnimationDef("mini_hearts", "Mini-cœurs", "AMOUR", "De petits cœurs s'échappent des doigts croisés.",
                 _cls(fx.MiniHeartsEffect), 2.5, tuple(fx.MiniHeartsEffect.default_colors)),
    AnimationDef("lovarose", "LOVAROSE", "AMOUR", "Coulées rose nacré qui dégoulinent, puis LOVAROSE en grand au centre.",
                 _cls(fx.LovaroseEffect), 6.0, tuple(fx.LovaroseEffect.default_colors)),
    AnimationDef("fireworks", "Feux d'artifice", "FESTIF", "Fusées et gerbes 3D : sphères, anneaux, saules dorés.",
                 _cls(fx.FireworksEffect), 4.0, tuple(fx.FireworksEffect.default_colors)),
    AnimationDef("confetti", "Confettis", "FESTIF", "Canons à confettis et pluie de papiers qui se retournent en 3D.",
                 _cls(fx.ConfettiEffect), 3.5, tuple(fx.ConfettiEffect.default_colors)),
    AnimationDef("festive", "Grande fête", "FESTIF", "Explosion, confettis, ballons et étincelles réunis.",
                 fx.make_festive, 4.0, tuple(fx.ConfettiEffect.default_colors)),
    AnimationDef("lasers", "Show laser", "FESTIF", "Faisceaux laser colorés qui balaient l'image.",
                 _cls(fx.LasersEffect), 4.0, tuple(fx.LasersEffect.default_colors)),
    AnimationDef("thumbs_up", "J'aime", "FUN", "Bulle « pouce levé » qui jaillit près de la main.",
                 _cls(fx.ThumbsUpEffect), 2.4, tuple(fx.ThumbsUpEffect.default_colors)),
    AnimationDef("thumbs_down", "Je n'aime pas", "FUN", "Bulle « pouce baissé ».",
                 _cls(fx.ThumbsDownEffect), 2.4, tuple(fx.ThumbsDownEffect.default_colors)),
    AnimationDef("ok_sign", "OK", "FUN", "Bulle « OK » qui jaillit près de la main.",
                 _cls(fx.OkSignEffect), 2.4, tuple(fx.OkSignEffect.default_colors)),
    AnimationDef("balloons", "Ballons", "FUN", "Ballons colorés qui s'élèvent avec leurs ficelles.",
                 _cls(fx.BalloonsEffect), 5.0, tuple(fx.BalloonsEffect.default_colors)),
    AnimationDef("bubbles", "Bulles", "FUN", "Bulles irisées qui montent et éclatent.",
                 _cls(fx.BubblesEffect), 4.0, tuple(fx.BubblesEffect.default_colors)),
    AnimationDef("light_wave", "Onde lumineuse", "MAGIC", "Anneaux de lumière qui déforment l'image en se propageant.",
                 _cls(fx.LightWaveEffect), 1.8, tuple(fx.LightWaveEffect.default_colors)),
    AnimationDef("particle_burst", "Explosion de lumière", "MAGIC", "Onde de choc et milliers d'étincelles en 3D.",
                 _cls(fx.ParticleBurstEffect), 2.5, tuple(fx.ParticleBurstEffect.default_colors)),
    AnimationDef("sparkles", "Étincelles magiques", "MAGIC", "Scintillements et poussière d'étoiles autour de la main.",
                 _cls(fx.SparklesEffect), 3.0, tuple(fx.SparklesEffect.default_colors)),
    AnimationDef("starfall", "Étoiles filantes", "MAGIC", "Étoiles filantes traversant l'image.",
                 _cls(fx.StarfallEffect), 3.0, tuple(fx.StarfallEffect.default_colors)),
    AnimationDef("lightning", "Éclairs", "GAMING", "Éclairs ramifiés qui frappent le point du geste.",
                 _cls(fx.LightningEffect), 1.5, tuple(fx.LightningEffect.default_colors)),
    AnimationDef("pixel_burst", "Level up", "GAMING", "Explosion de pixels rétro et texte « LEVEL UP! ».",
                 _cls(fx.PixelBurstEffect), 2.0, tuple(fx.PixelBurstEffect.default_colors)),
    AnimationDef("cinematic", "Ouverture cinéma", "CINÉMATIQUE", "Bandes cinéma, fuite de lumière et reflet anamorphique.",
                 _cls(fx.CinematicEffect), 5.0, tuple(fx.CinematicEffect.default_colors)),
    AnimationDef("rain", "Averse", "CINÉMATIQUE", "Le ciel s'assombrit, la pluie tombe, un éclair au loin.",
                 _cls(fx.RainEffect), 4.5, tuple(fx.RainEffect.default_colors)),
    AnimationDef("spotlight", "Projecteur", "CINÉMATIQUE", "Un projecteur isole le sujet, poussières en suspension.",
                 _cls(fx.SpotlightEffect), 4.0, tuple(fx.SpotlightEffect.default_colors)),
]

BUILTIN_BY_ID = {a.id: a for a in BUILTIN}
SPRITE_MODES = {"rise": "Envol", "rain": "Pluie", "burst": "Explosion"}


def all_animations(custom: list[dict]) -> list[AnimationDef]:
    out = list(BUILTIN)
    for c in custom:
        if not Path(c.get("image", "")).exists():
            continue
        image, mode = c["image"], c.get("mode", "rise")
        out.append(AnimationDef(
            "custom_" + c["id"], c.get("name", "Personnalisée"), "PERSONNALISÉ",
            f"Image importée — mode {SPRITE_MODES.get(mode, mode)}",
            (lambda image, mode: lambda W, H, p, o, r: fx.SpriteEffect(W, H, p, o, r, image=image, mode=mode))(image, mode),
            3.5, (), c))
    return out


def import_custom_animation(src: str | Path, name: str, mode: str) -> dict:
    """Copie l'image dans le dossier de l'application et renvoie l'entrée de configuration."""
    src = Path(src)
    if not SpriteCache.valid_image(src):
        raise ValueError("Ce fichier n'est pas une image lisible (PNG, JPG, WEBP…).")
    cid = uuid.uuid4().hex[:8]
    dest = custom_animations_dir() / f"{cid}{src.suffix.lower()}"
    shutil.copyfile(src, dest)
    return {"id": cid, "name": name or src.stem, "image": str(dest), "mode": mode}


def effect_params(anim: AnimationDef, settings: dict) -> dict:
    """Fusionne les paramètres par défaut et ceux de l'utilisateur."""
    s = settings.get(anim.id, {})
    return {
        "enabled": s.get("enabled", True),
        "duration": float(s.get("duration", anim.duration)),
        "size": float(s.get("size", 1.0)),
        "intensity": float(s.get("intensity", 1.0)),
        "speed": float(s.get("speed", 1.0)),
        "colors": list(s.get("colors") or anim.colors) or None,
    }


class AnimationEngine:
    """Gère les effets actifs et les compose sur l'image de sortie."""

    def __init__(self) -> None:
        self.sprites = SpriteCache()
        self.effects: list[fx.Effect] = []
        self.rng = np.random.default_rng()
        self._lock = threading.Lock()
        self._pending: list[tuple[str, tuple[float, float], dict | None]] = []
        self.catalog: dict[str, AnimationDef] = dict(BUILTIN_BY_ID)
        self.settings: dict = {}
        self.enabled = True
        self.max_particles = 1500
        self.quality = "balanced"
        self.last_ms = 0.0

    def configure(self, anim_cfg: dict, quality: str) -> None:
        self.settings = anim_cfg.get("effects", {})
        self.enabled = bool(anim_cfg.get("enabled", True))
        self.max_particles = int(anim_cfg.get("max_particles", 1500))
        self.quality = quality
        self.catalog = {a.id: a for a in all_animations(anim_cfg.get("custom", []))}

    def trigger(self, anim_id: str, origin: tuple[float, float] = (0.5, 0.5), overrides: dict | None = None) -> bool:
        """Programme une animation (thread-safe). origin : coordonnées normalisées de la sortie."""
        if anim_id not in self.catalog:
            return False
        with self._lock:
            self._pending.append((anim_id, origin, overrides))
        return True

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self.effects.clear()

    def particle_count(self) -> int:
        return sum(e.particle_count() for e in self.effects)

    def _spawn(self, W: int, H: int) -> None:
        with self._lock:
            pending, self._pending = self._pending, []
        for anim_id, origin, overrides in pending:
            a = self.catalog.get(anim_id)
            if a is None:
                continue
            params = effect_params(a, self.settings)
            if overrides:
                params.update(overrides)
            if not params.get("enabled", True) and not (overrides and overrides.get("force")):
                continue
            # budget de particules : on réduit l'intensité si l'écran est déjà chargé
            budget = self.max_particles * (0.5 if self.quality == "eco" else 1.0)
            load = self.particle_count()
            if load > budget:
                params["intensity"] *= max(0.25, budget / (load + 1))
            if self.quality == "eco":
                params["intensity"] *= 0.6
            ox = float(np.clip(origin[0], 0.05, 0.95))
            oy = float(np.clip(origin[1], 0.05, 0.95))
            try:
                self.effects.append(a.factory(W, H, params, (ox, oy), self.rng))
            except Exception:
                log.exception("création de l'animation %s", anim_id)
            if len(self.effects) > 12:  # évite l'accumulation
                self.effects.pop(0)

    def render(self, frame: np.ndarray, dt: float) -> np.ndarray:
        """Met à jour et dessine tous les effets sur frame (BGR uint8). Renvoie l'image composée."""
        H, W = frame.shape[:2]
        t0 = time.perf_counter()
        if not self.enabled:
            with self._lock:
                self._pending.clear()
        self._spawn(W, H)
        if not self.effects:
            self.last_ms = 0.0
            return frame
        for e in self.effects:
            e.step(dt)
        self.effects = [e for e in self.effects if not e.done]
        if not self.effects:
            return frame
        for e in self.effects:
            if e.has_pre:
                frame = e.pre(frame)
        gs = min(0.5, 960.0 / W)  # la lueur est floue : inutile de la calculer en pleine 4K
        glow = np.zeros((int(H * gs), int(W * gs), 3), np.uint8)
        cv = fx.Canvas(frame, glow, gs, self.sprites, self.quality)
        for e in self.effects:
            try:
                e.draw(cv)
            except Exception:
                log.exception("dessin de l'effet %s", type(e).__name__)
                e.finished = True
        if cv.glow_used:
            if self.quality != "eco":
                sigma = max(2.0, 7.0 * H / 720 * gs)  # même rendu quelle que soit la résolution
                blur = cv2.GaussianBlur(glow, (0, 0), sigma)
                glow = cv2.addWeighted(glow, 0.7, blur, 1.8, 0)
            up = cv2.resize(glow, (W, H), interpolation=cv2.INTER_LINEAR)
            frame = cv2.add(frame, up)
        cv.frame = frame
        for e in self.effects:
            if e.has_post:
                e.post(cv)
        if cv.flash > 0.005:
            add = (cv.flash_color * 0.5 + 127) * cv.flash
            frame = cv2.add(frame, (float(add[0]), float(add[1]), float(add[2]), 0.0))
        self.last_ms = (time.perf_counter() - t0) * 1000
        return frame


def preview_background(w: int, h: int, t: float) -> np.ndarray:
    """Fond animé utilisé pour la prévisualisation dans la bibliothèque."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h
    b = 40 + 50 * (1 - v) + 20 * np.sin(u * 3 + t * 0.5)
    g = 18 + 22 * (1 - v)
    r = 30 + 40 * u
    return np.dstack([b, g, r]).clip(0, 255).astype(np.uint8)
