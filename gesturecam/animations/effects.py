"""Effets visuels animés (particules 2D/3D) intégrés directement dans l'image vidéo.

Chaque effet gère ses particules dans des tableaux NumPy ; le dessin se fait sur deux couches :
- l'image (formes opaques, sprites, cœurs des étincelles) ;
- une couche de lueur additive à demi-résolution, floutée puis ajoutée (rendu « lumière »).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .sprites import SpriteCache, blit, hex_to_bgr

TAU = math.tau


class Canvas:
    """Surface de rendu passée aux effets pour une image."""

    def __init__(self, frame: np.ndarray, glow: np.ndarray, gs: float, sprites: SpriteCache, quality: str):
        self.frame = frame
        self.glow = glow
        self.gs = gs
        self.sprites = sprites
        self.quality = quality
        self.H, self.W = frame.shape[:2]
        self.flash = 0.0
        self.flash_color = np.array([255, 255, 255], np.float32)
        self.glow_used = False

    # -- primitives lumineuses ------------------------------------------------
    def glow_dot(self, x: float, y: float, r: float, color, intensity: float = 1.0) -> None:
        g = self.gs
        c = tuple(float(v) * float(intensity) for v in color)
        cv2.circle(self.glow, (int(x * g), int(y * g)), max(1, int(r * g)), c, -1, cv2.LINE_AA)
        self.glow_used = True

    def glow_line(self, p0, p1, color, thickness: float, intensity: float = 1.0) -> None:
        g = self.gs
        c = tuple(float(v) * float(intensity) for v in color)
        cv2.line(self.glow, (int(p0[0] * g), int(p0[1] * g)), (int(p1[0] * g), int(p1[1] * g)), c,
                 max(1, int(thickness * g)), cv2.LINE_AA)
        self.glow_used = True

    def glow_circle(self, x: float, y: float, r: float, color, thickness: float, intensity: float = 1.0) -> None:
        g = self.gs
        c = tuple(float(v) * float(intensity) for v in color)
        cv2.circle(self.glow, (int(x * g), int(y * g)), max(1, int(r * g)), c, max(1, int(thickness * g)), cv2.LINE_AA)
        self.glow_used = True

    def core_dot(self, x: float, y: float, r: float, color) -> None:
        cv2.circle(self.frame, (int(x), int(y)), max(1, int(round(r))), tuple(int(v) for v in color), -1, cv2.LINE_AA)

    def add_flash(self, amount: float, color=(255, 255, 255)) -> None:
        if amount > self.flash:
            self.flash = amount
            self.flash_color = np.array(color, np.float32)


def _lighten(color, k: float = 0.6):
    c = np.array(color, np.float32)
    return tuple((c + (255 - c) * k).astype(int).tolist())


def _ease_out_back(t: float) -> float:
    c1, c3 = 1.70158, 2.70158
    t = min(1.0, max(0.0, t))
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _ease_in_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Particles:
    """Ensemble de particules stockées en colonnes NumPy."""

    def __init__(self, **fields: int):
        self.dims = fields
        self.data = {k: np.zeros((0, d) if d > 1 else (0,), np.float32) for k, d in fields.items()}

    def __len__(self) -> int:
        return len(next(iter(self.data.values())))

    def __getitem__(self, k: str) -> np.ndarray:
        return self.data[k]

    def __setitem__(self, k: str, v: np.ndarray) -> None:
        self.data[k] = v

    def add(self, **vals: np.ndarray) -> None:
        n = len(next(iter(vals.values())))
        for k, d in self.dims.items():
            v = vals.get(k)
            if v is None:
                v = np.zeros((n, d) if d > 1 else (n,), np.float32)
            arr = np.asarray(v, np.float32).reshape((n, d) if d > 1 else (n,))
            self.data[k] = np.concatenate([self.data[k], arr])

    def keep(self, mask: np.ndarray) -> None:
        for k in self.data:
            self.data[k] = self.data[k][mask]


# ============================================================================ base


class Effect:
    default_colors: list[str] = ["#ffffff"]
    has_pre = False
    has_post = False

    def __init__(self, W: int, H: int, params: dict, origin: tuple[float, float], rng: np.random.Generator):
        self.W, self.H = W, H
        self.p = params
        self.rng = rng
        self.t = 0.0
        self.duration = float(params.get("duration", 3.0))
        self.size = float(params.get("size", 1.0))
        self.intensity = float(params.get("intensity", 1.0))
        self.speed = float(params.get("speed", 1.0))
        self.S = H / 720.0 * self.size  # échelle de référence
        self.ox, self.oy = origin[0] * W, origin[1] * H
        cols = params.get("colors") or self.default_colors
        self.colors = [hex_to_bgr(c) for c in cols] or [(255, 255, 255)]
        self.finished = False

    def color(self, i: int):
        return self.colors[i % len(self.colors)]

    def rand_colors(self, n: int) -> np.ndarray:
        return self.rng.integers(0, len(self.colors), n).astype(np.float32)

    def count(self, base: float) -> int:
        return max(1, int(round(base * self.intensity)))

    def step(self, dt: float) -> None:
        dt *= self.speed
        self.t += dt
        self.update(dt)
        if self.t > self.duration + 6.0:  # garde-fou : aucune animation ne traîne indéfiniment
            self.finished = True

    def update(self, dt: float) -> None:  # pragma: no cover - surchargé
        pass

    def pre(self, frame: np.ndarray) -> np.ndarray:
        return frame

    def draw(self, cv: Canvas) -> None:  # pragma: no cover - surchargé
        pass

    def post(self, cv: Canvas) -> None:
        pass

    def particle_count(self) -> int:
        return 0

    @property
    def done(self) -> bool:
        return self.finished


# ============================================================================ AMOUR


class HeartsEffect(Effect):
    """Un grand cœur éclot à l'endroit du geste puis se disperse en cœurs qui s'envolent."""

    default_colors = ["#ff2d6f", "#ff5c8a", "#ff8fab", "#e0115f", "#ff3b3b"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.parts = Particles(pos=2, vel=2, z=1, size=1, life=1, age=1, col=1, ph=1)
        self.to_emit = self.count(45)
        self.emitted = 0
        self.big = True

    def _spawn(self, n: int, burst: bool) -> None:
        r = self.rng
        z = r.uniform(0.45, 1.0, n)
        ang = r.uniform(-math.pi, 0, n) if burst else r.uniform(-2.4, -0.7, n)
        spd = (r.uniform(160, 380, n) if burst else r.uniform(90, 200, n)) * self.S
        pos = np.stack([self.ox + r.normal(0, 25 * self.S, n), self.oy + r.normal(0, 18 * self.S, n)], 1)
        vel = np.stack([np.cos(ang) * spd, np.sin(ang) * spd], 1)
        self.parts.add(pos=pos, vel=vel, z=z, size=r.uniform(34, 72, n) * self.S * z, life=r.uniform(1.8, 3.0, n),
                       age=np.zeros(n), col=self.rand_colors(n), ph=r.uniform(0, TAU, n))
        self.emitted += n

    def update(self, dt: float) -> None:
        if self.big and self.t > 0.75:
            self.big = False
            self._spawn(min(self.to_emit, self.count(18)), True)
        if not self.big and self.emitted < self.to_emit and self.t < self.duration * 0.75:
            rate = self.to_emit / max(0.5, self.duration * 0.6)
            n = int(rate * dt + self.rng.random())
            if n:
                self._spawn(min(n, self.to_emit - self.emitted), False)
        P = self.parts
        if len(P):
            P["age"] += dt
            drag = math.exp(-1.4 * dt)
            P["vel"] *= drag
            P["vel"][:, 1] -= 120 * self.S * P["z"] * dt  # flottaison
            P["pos"] += P["vel"] * dt
            P["pos"][:, 0] += np.sin(P["age"] * 3 + P["ph"]) * 40 * self.S * dt
            P.keep((P["age"] < P["life"]) & (P["pos"][:, 1] > -100))
        if self.t > self.duration and not len(P):
            self.finished = True
        if self.t > self.duration + 3:
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        S = self.S
        if self.big:
            tt = self.t / 0.75
            sc = _ease_out_back(min(1, tt * 1.6)) * (1 + 0.07 * math.sin(self.t * 16))
            size = 170 * S * sc
            op = 1.0 if tt < 0.85 else max(0.0, (1 - tt) / 0.15)
            if size > 4:
                rgb, a = cv.sprites.get("heart", self.color(0), int(size))
                blit(cv.frame, rgb, a, self.ox, self.oy - 20 * S, op)
                cv.glow_dot(self.ox, self.oy - 20 * S, size * 0.55, self.color(0), 0.55 * op)
        P = self.parts
        if not len(P):
            return
        order = np.argsort(P["z"])
        for i in order:
            age, life = P["age"][i], P["life"][i]
            op = min(1.0, age / 0.15) * min(1.0, (life - age) / (life * 0.35))
            pop = _ease_out_back(min(1.0, age / 0.35))
            size = int(P["size"][i] * pop)
            if size < 4:
                continue
            col = self.color(int(P["col"][i]))
            rgb, a = cv.sprites.get("heart", col, size)
            ang = math.sin(age * 2.5 + P["ph"][i]) * 14
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], op * (0.55 + 0.45 * P["z"][i]), ang)
            if P["z"][i] > 0.8:
                cv.glow_dot(P["pos"][i, 0], P["pos"][i, 1], size * 0.45, col, 0.25 * op)

    def particle_count(self) -> int:
        return len(self.parts) + (1 if self.big else 0)


class HeartRainEffect(Effect):
    default_colors = ["#ff2d6f", "#ff8fab", "#ffb3c6", "#e0115f"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.parts = Particles(pos=2, vel=2, z=1, size=1, rot=1, rv=1, col=1, ph=1)
        self.acc = 0.0

    def update(self, dt: float) -> None:
        r = self.rng
        if self.t < self.duration:
            self.acc += dt * 22 * self.intensity
            n = int(self.acc)
            self.acc -= n
            if n:
                z = r.uniform(0.4, 1.0, n)
                self.parts.add(pos=np.stack([r.uniform(0, self.W, n), np.full(n, -60 * self.S)], 1),
                               vel=np.stack([r.normal(0, 20, n), r.uniform(0.28, 0.5, n) * self.H * (0.6 + 0.4 * z)], 1),
                               z=z, size=r.uniform(26, 58, n) * self.S * z, rot=r.uniform(-30, 30, n),
                               rv=r.normal(0, 40, n), col=self.rand_colors(n), ph=r.uniform(0, TAU, n))
        P = self.parts
        if len(P):
            P["pos"] += P["vel"] * dt
            P["pos"][:, 0] += np.sin(self.t * 2 + P["ph"]) * 30 * self.S * dt
            P["rot"] += P["rv"] * dt
            P.keep(P["pos"][:, 1] < self.H + 80 * self.S)
        if self.t > self.duration and (not len(P) or self.t > self.duration + 1.5):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        fade = 1.0 if self.t < self.duration else max(0.0, 1 - (self.t - self.duration) / 1.5)
        for i in np.argsort(P["z"]):
            rgb, a = cv.sprites.get("heart", self.color(int(P["col"][i])), int(P["size"][i]))
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], fade * (0.5 + 0.5 * P["z"][i]), P["rot"][i])

    def particle_count(self) -> int:
        return len(self.parts)


# ============================================================================ FESTIF


class FireworksEffect(Effect):
    """Fusées lancées depuis le bas, explosant en gerbes 3D (sphère, anneau, saule, double)."""

    default_colors = ["#ff3b30", "#ffd60a", "#30d158", "#0a84ff", "#bf5af2", "#ff9f0a", "#64d2ff"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = self.count(6)
        span = max(0.5, self.duration * 0.6)
        self.launch_times = sorted([0.0] + list(r.uniform(0.15, span, n - 1)))
        self.rockets: list[dict] = []
        self.sparks = Particles(pos=3, vel=3, prev=2, life=1, age=1, col=1, kind=1)
        self.trail = Particles(pos=2, life=1, age=1)
        self.g = 520 * self.S
        self._flash = 0.0
        self._flash_col = self.color(0)

    def _launch(self, first: bool) -> None:
        r = self.rng
        x = self.ox if first else r.uniform(0.12, 0.88) * self.W
        apex = (self.oy - 120 * self.S) if first else r.uniform(0.12, 0.42) * self.H
        apex = float(np.clip(apex, 0.08 * self.H, 0.6 * self.H))
        h = self.H + 20 - apex
        vy = -math.sqrt(2 * self.g * h)
        self.rockets.append({"x": x, "y": self.H + 20.0, "vx": r.normal(0, 25) * self.S, "vy": vy,
                             "col": int(r.integers(0, len(self.colors)))})

    def _explode(self, rk: dict) -> None:
        r = self.rng
        n = self.count(120)
        kind = r.choice(["sphere", "sphere", "ring", "willow", "double"])
        u = r.normal(size=(n, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True) + 1e-6
        if kind == "ring":
            a = r.uniform(0, TAU, n)
            tilt = r.uniform(0.3, 1.2)
            u = np.stack([np.cos(a), np.sin(a) * math.cos(tilt), np.sin(a) * math.sin(tilt)], 1)
        spd = r.uniform(230, 300, n) * self.S * (1.25 if kind == "willow" else 1.0)
        col = np.full(n, rk["col"], np.float32)
        if kind == "double":
            half = n // 2
            spd[:half] *= 0.55
            col[:half] = (rk["col"] + 2) % len(self.colors)
        life = r.uniform(1.1, 1.7, n) * (1.7 if kind == "willow" else 1.0)
        pos = np.tile([rk["x"], rk["y"], 0.0], (n, 1))
        self.sparks.add(pos=pos, vel=u * spd[:, None], prev=pos[:, :2].copy(), life=life, age=np.zeros(n),
                        col=col, kind=np.full(n, 1.0 if kind == "willow" else 0.0))
        self._flash = 0.10 * self.intensity ** 0.5
        self._flash_col = self.color(rk["col"])

    def update(self, dt: float) -> None:
        self._flash = 0.0
        while self.launch_times and self.t >= self.launch_times[0]:
            self.launch_times.pop(0)
            self._launch(first=not self.rockets and self.t < 0.1)
        alive = []
        for rk in self.rockets:
            rk["vy"] += self.g * dt
            rk["x"] += rk["vx"] * dt
            rk["y"] += rk["vy"] * dt
            if rk["vy"] >= -40 * self.S:
                self._explode(rk)
            else:
                alive.append(rk)
                n = 3
                self.trail.add(pos=np.tile([rk["x"], rk["y"]], (n, 1)) + self.rng.normal(0, 2, (n, 2)),
                               life=self.rng.uniform(0.25, 0.5, n), age=np.zeros(n))
        self.rockets = alive
        P = self.sparks
        if len(P):
            P["prev"] = self._project(P["pos"])
            P["age"] += dt
            drag = math.exp(-1.6 * dt)
            P["vel"] *= drag
            grav = np.where(P["kind"] > 0.5, 1.6, 1.0) * self.g * 0.35
            P["vel"][:, 1] += grav * dt
            P["pos"] += P["vel"] * dt
            P.keep(P["age"] < P["life"])
        T = self.trail
        if len(T):
            T["age"] += dt
            T["pos"][:, 1] += 30 * self.S * dt
            T.keep(T["age"] < T["life"])
        if not self.launch_times and not self.rockets and not len(P) and not len(T):
            self.finished = True

    def _project(self, p3: np.ndarray) -> np.ndarray:
        # x, y sont en coordonnées écran ; z (profondeur) module taille et luminosité au dessin
        return p3[:, :2].copy()

    def draw(self, cv: Canvas) -> None:
        S = self.S
        if self._flash:
            cv.add_flash(self._flash, self._flash_col)
        for rk in self.rockets:
            c = _lighten(self.color(rk["col"]), 0.5)
            cv.glow_dot(rk["x"], rk["y"], 7 * S, c, 0.9)
            cv.core_dot(rk["x"], rk["y"], 2.2 * S, (255, 255, 255))
        T = self.trail
        for i in range(len(T)):
            k = 1 - T["age"][i] / T["life"][i]
            cv.glow_dot(T["pos"][i, 0], T["pos"][i, 1], 3 * S, (120, 200, 255), 0.6 * k)
        P = self.sparks
        if not len(P):
            return
        f = 900.0 * S
        depth = f / (f + P["pos"][:, 2])  # >1 vers l'avant
        k = 1 - P["age"] / P["life"]
        twinkle = (k > 0.3) | (self.rng.random(len(P)) > 0.45)
        for i in range(len(P)):
            if not twinkle[i]:
                continue
            col = self.color(int(P["col"][i]))
            if P["kind"][i] > 0.5:
                col = (60, 190, 255)  # saule doré
            br = float(np.clip(k[i] * depth[i], 0, 1.3))
            x, y = P["pos"][i, 0], P["pos"][i, 1]
            cv.glow_line(P["prev"][i], (x, y), col, 4.5 * S * depth[i], br)
            if k[i] > 0.25:
                cv.core_dot(x, y, 1.6 * S * depth[i], _lighten(col, 0.75))

    def particle_count(self) -> int:
        return len(self.sparks) + len(self.trail)


class ConfettiEffect(Effect):
    """Canons à confettis depuis les coins + pluie, avec rotation et retournement 3D."""

    default_colors = ["#ff3b30", "#ffcc00", "#34c759", "#007aff", "#af52de", "#ff2d55", "#5ac8fa", "#ff9500"]

    def __init__(self, *a, cannons: bool = True, **k):
        super().__init__(*a, **k)
        r = self.rng
        self.parts = Particles(pos=2, vel=2, w=1, h=1, ang=1, av=1, flip=1, fv=1, col=1, ph=1, circ=1)
        if cannons:
            n = self.count(90)
            for side in (0, 1):
                x0 = 0.04 * self.W if side == 0 else 0.96 * self.W
                base = -math.radians(62) if side == 0 else -math.radians(118)
                ang = base + r.normal(0, 0.18, n)
                spd = r.uniform(750, 1250, n) * self.S
                self._add(np.stack([np.full(n, x0), np.full(n, self.H + 5.0)], 1),
                          np.stack([np.cos(ang) * spd, np.sin(ang) * spd], 1))
        self.rain_left = self.count(70)

    def _add(self, pos: np.ndarray, vel: np.ndarray) -> None:
        r = self.rng
        n = len(pos)
        self.parts.add(pos=pos, vel=vel, w=r.uniform(9, 16, n) * self.S, h=r.uniform(5, 8, n) * self.S,
                       ang=r.uniform(0, TAU, n), av=r.normal(0, 6, n), flip=r.uniform(0, TAU, n),
                       fv=r.uniform(5, 13, n), col=self.rand_colors(n), ph=r.uniform(0, TAU, n),
                       circ=(r.random(n) < 0.15).astype(np.float32))

    def update(self, dt: float) -> None:
        r = self.rng
        if self.rain_left > 0 and self.t < min(1.6, self.duration):
            n = min(self.rain_left, int(self.count(70) * dt / 1.6 + r.random()))
            if n:
                self.rain_left -= n
                self._add(np.stack([r.uniform(0, self.W, n), r.uniform(-60, -10, n)], 1),
                          np.stack([r.normal(0, 30, n), r.uniform(80, 180, n) * self.S], 1))
        P = self.parts
        if len(P):
            v = P["vel"]
            v *= math.exp(-2.0 * dt)
            v[:, 1] += 900 * self.S * dt
            term = 170 * self.S
            v[:, 1] = np.minimum(v[:, 1], term)
            P["pos"] += v * dt
            P["pos"][:, 0] += np.sin(self.t * 3 + P["ph"]) * 60 * self.S * dt
            P["ang"] += P["av"] * dt
            P["flip"] += P["fv"] * dt
            P.keep((P["pos"][:, 1] < self.H + 40) | (P["vel"][:, 1] < 0))
        if self.t > 1.0 and not len(P):
            self.finished = True
        if self.t > self.duration + 2.5:
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        n = len(P)
        if not n:
            return
        fade = 1.0 if self.t < self.duration else max(0.0, 1 - (self.t - self.duration) / 2.5)
        cf = np.cos(P["flip"])
        hw = P["w"] / 2 * np.maximum(np.abs(cf), 0.12) * fade
        hh = P["h"] / 2 * fade
        ca, sa = np.cos(P["ang"]), np.sin(P["ang"])
        shade = 0.55 + 0.45 * np.abs(cf)
        for i in range(n):
            base = np.array(self.color(int(P["col"][i])), np.float32)
            col = tuple(int(c) for c in base * shade[i])
            x, y = P["pos"][i]
            if P["circ"][i] > 0.5:
                cv2.ellipse(cv.frame, (int(x), int(y)), (max(1, int(hw[i])), max(1, int(P["w"][i] * 0.35 * fade))),
                            math.degrees(P["ang"][i]), 0, 360, col, -1, cv2.LINE_AA)
                continue
            dx = np.array([ca[i], sa[i]]) * hw[i]
            dy = np.array([-sa[i], ca[i]]) * hh[i]
            c = np.array([x, y])
            pts = np.array([c - dx - dy, c + dx - dy, c + dx + dy, c - dx + dy], np.int32)
            cv2.fillConvexPoly(cv.frame, pts, col, cv2.LINE_AA)

    def particle_count(self) -> int:
        return len(self.parts)


# ============================================================================ FUN


class BalloonsEffect(Effect):
    default_colors = ["#ff3b30", "#ffcc00", "#34c759", "#007aff", "#af52de", "#ff2d55", "#ff9500", "#5ac8fa"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = self.count(10)
        z = np.sort(r.uniform(0.5, 1.0, n))
        self.b = []
        span = max(0.3, self.duration * 0.45)
        for i in range(n):
            bias = r.normal(self.ox, self.W * 0.25) if r.random() < 0.5 else r.uniform(0.05, 0.95) * self.W
            self.b.append({
                "x0": float(np.clip(bias, 0.05 * self.W, 0.95 * self.W)), "z": float(z[i]),
                "size": float(r.uniform(95, 140) * self.S * z[i]), "t0": float(r.uniform(0, span)),
                "vy": float(r.uniform(150, 230) * self.S * (0.6 + 0.4 * z[i])), "amp": float(r.uniform(15, 40) * self.S),
                "w": float(r.uniform(1.2, 2.2)), "ph": float(r.uniform(0, TAU)), "col": int(r.integers(0, len(self.colors))),
                "y": None,
            })

    def update(self, dt: float) -> None:
        all_gone = True
        for b in self.b:
            if self.t < b["t0"]:
                all_gone = False
                continue
            if b["y"] is None:
                b["y"] = self.H + b["size"]
            b["y"] -= b["vy"] * dt
            if b["y"] > -b["size"] * 2.6:
                all_gone = False
        if all_gone or self.t > self.duration + 6:
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        for b in self.b:
            if b["y"] is None:
                continue
            tt = self.t - b["t0"]
            x = b["x0"] + math.sin(tt * b["w"] + b["ph"]) * b["amp"]
            y = b["y"]
            tilt = math.cos(tt * b["w"] + b["ph"]) * 8
            s = b["size"]
            # ficelle ondulante
            pts = []
            for j in range(12):
                u = j / 11
                pts.append((x + math.sin(tt * 3 + u * 5) * 6 * self.S * u, y + s * 0.5 + u * s * 1.3))
            cv2.polylines(cv.frame, [np.array(pts, np.int32)], False, (225, 225, 225), max(1, int(1.4 * self.S)), cv2.LINE_AA)
            rgb, a = cv.sprites.get("balloon", self.color(b["col"]), int(s))
            blit(cv.frame, rgb, a, x, y, 0.75 + 0.25 * b["z"], tilt)

    def particle_count(self) -> int:
        return len(self.b)


class BubblesEffect(Effect):
    default_colors = ["#bde7ff", "#ffd1f0", "#d6ffd9", "#fff4c2"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.parts = Particles(pos=2, vel=2, size=1, age=1, life=1, ph=1, col=1)
        self.pops = Particles(pos=2, vel=2, age=1)
        self.acc = 0.0

    def update(self, dt: float) -> None:
        r = self.rng
        if self.t < self.duration * 0.8:
            self.acc += dt * 14 * self.intensity
            n = int(self.acc)
            self.acc -= n
            if n:
                x = np.clip(r.normal(self.ox, self.W * 0.2, n), 0, self.W)
                self.parts.add(pos=np.stack([x, np.full(n, self.H + 40.0)], 1),
                               vel=np.stack([r.normal(0, 20, n), -r.uniform(80, 170, n) * self.S], 1),
                               size=r.uniform(30, 95, n) * self.S, age=np.zeros(n), life=r.uniform(2.0, 4.5, n),
                               ph=r.uniform(0, TAU, n), col=self.rand_colors(n))
        P = self.parts
        if len(P):
            P["age"] += dt
            P["pos"] += P["vel"] * dt
            P["pos"][:, 0] += np.sin(P["age"] * 2.2 + P["ph"]) * 35 * self.S * dt
            popped = P["age"] >= P["life"]
            for i in np.where(popped)[0]:
                m = 8
                a = r.uniform(0, TAU, m)
                self.pops.add(pos=np.tile(P["pos"][i], (m, 1)),
                              vel=np.stack([np.cos(a), np.sin(a)], 1) * P["size"][i] * 2.2,
                              age=np.zeros(m))
            P.keep(~popped & (P["pos"][:, 1] > -100))
        Q = self.pops
        if len(Q):
            Q["age"] += dt
            Q["pos"] += Q["vel"] * dt
            Q.keep(Q["age"] < 0.35)
        if self.t > self.duration * 0.8 and not len(P) and not len(Q):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        for i in range(len(P)):
            wob = 1 + 0.06 * math.sin(P["age"][i] * 7 + P["ph"][i])
            rgb, a = cv.sprites.get("bubble", self.color(int(P["col"][i])), int(P["size"][i] * wob))
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], min(1.0, P["age"][i] * 3))
        Q = self.pops
        for i in range(len(Q)):
            k = 1 - Q["age"][i] / 0.35
            cv.glow_dot(Q["pos"][i, 0], Q["pos"][i, 1], 4 * self.S, (255, 255, 255), k)

    def particle_count(self) -> int:
        return len(self.parts) + len(self.pops)


# ============================================================================ MAGIC


class LightWaveEffect(Effect):
    """Ondes lumineuses concentriques qui déforment réellement l'image (réfraction)."""

    default_colors = ["#7df9ff", "#a78bfa", "#ffffff"]
    has_pre = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rings = [0.0, 0.2, 0.42][: max(1, min(3, int(round(2 * self.intensity + 0.5))))]
        self.maxr = math.hypot(self.W, self.H)
        self.v = 900 * self.S / max(0.3, self.duration / 2.2)
        self._grid = None

    def update(self, dt: float) -> None:
        last = self.rings[-1]
        if (self.t - last) * self.v > self.maxr + 200:
            self.finished = True

    def pre(self, frame: np.ndarray) -> np.ndarray:
        r = (self.t - self.rings[0]) * self.v
        if r <= 0 or r > self.maxr:
            return frame
        h, w = frame.shape[:2]
        sm = 4
        if self._grid is None or self._grid[0].shape != (h // sm, w // sm):
            yy, xx = np.mgrid[0:h // sm, 0:w // sm].astype(np.float32)
            self._grid = (xx * sm, yy * sm)
        gx, gy = self._grid
        dx, dy = gx - self.ox, gy - self.oy
        d = np.sqrt(dx * dx + dy * dy) + 1e-3
        width = 60 * self.S
        k = (d - r) / width
        fall = np.exp(-k * k) * max(0.0, 1 - r / self.maxr)
        amp = 18 * self.S * self.intensity ** 0.5
        off = np.sin(k * math.pi) * fall * amp
        mx = cv2.resize(gx + dx / d * off, (w, h), interpolation=cv2.INTER_LINEAR)
        my = cv2.resize(gy + dy / d * off, (w, h), interpolation=cv2.INTER_LINEAR)
        return cv2.remap(frame, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def draw(self, cv: Canvas) -> None:
        S = self.S
        for j, t0 in enumerate(self.rings):
            r = (self.t - t0) * self.v
            if r <= 0:
                continue
            k = max(0.0, 1 - r / (self.maxr * 0.85))
            col = self.color(j)
            cv.glow_circle(self.ox, self.oy, r, col, 26 * S * k + 4, 0.55 * k)
            cv.glow_circle(self.ox, self.oy, r, _lighten(col, 0.7), 6 * S * k + 2, 0.9 * k)
        if self.t < 0.35:
            k = 1 - self.t / 0.35
            cv.glow_dot(self.ox, self.oy, 90 * S, self.color(0), 0.8 * k)
            cv.add_flash(0.06 * k, self.color(0))

    def particle_count(self) -> int:
        return 10


class ParticleBurstEffect(Effect):
    """Explosion de particules lumineuses en 3D avec onde de choc."""

    default_colors = ["#00e5ff", "#ff4dff", "#ffffff", "#7c4dff", "#ffd54f"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = self.count(240)
        u = r.normal(size=(n, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True) + 1e-6
        spd = r.uniform(250, 950, n) * self.S
        self.parts = Particles(pos=3, vel=3, prev=2, life=1, age=1, col=1)
        pos = np.tile([self.ox, self.oy, 0.0], (n, 1))
        self.parts.add(pos=pos, vel=u * spd[:, None], prev=pos[:, :2].copy(),
                       life=r.uniform(0.7, 1.7, n), age=np.zeros(n), col=self.rand_colors(n))
        m = self.count(60)
        self.embers = Particles(pos=2, vel=2, life=1, age=1, col=1)
        a = r.uniform(0, TAU, m)
        sp = r.uniform(40, 160, m) * self.S
        self.embers.add(pos=np.tile([self.ox, self.oy], (m, 1)) + r.normal(0, 30 * self.S, (m, 2)),
                        vel=np.stack([np.cos(a) * sp, np.sin(a) * sp - 60 * self.S], 1),
                        life=r.uniform(1.2, max(1.3, self.duration), m), age=np.zeros(m), col=self.rand_colors(m))

    def update(self, dt: float) -> None:
        P = self.parts
        if len(P):
            P["prev"] = P["pos"][:, :2].copy()
            P["age"] += dt
            P["vel"] *= math.exp(-2.6 * dt)
            P["vel"][:, 1] += 120 * self.S * dt
            P["pos"] += P["vel"] * dt
            P.keep(P["age"] < P["life"])
        E = self.embers
        if len(E):
            E["age"] += dt
            E["vel"][:, 1] -= 30 * self.S * dt
            E["pos"] += E["vel"] * dt
            E.keep(E["age"] < E["life"])
        if not len(P) and not len(E):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        S = self.S
        if self.t < 0.5:
            k = 1 - self.t / 0.5
            cv.glow_circle(self.ox, self.oy, 40 * S + self.t * 1400 * S, self.color(0), 18 * S * k + 2, k)
            cv.glow_dot(self.ox, self.oy, 120 * S * (1 - k * 0.5), (255, 255, 255), 0.9 * k)
            cv.add_flash(0.25 * k * self.intensity ** 0.5, self.color(0))
        P = self.parts
        if len(P):
            f = 900.0 * S
            depth = np.clip(f / (f + P["pos"][:, 2]), 0.5, 2.0)
            kk = 1 - P["age"] / P["life"]
            for i in range(len(P)):
                col = self.color(int(P["col"][i]))
                x, y = P["pos"][i, 0], P["pos"][i, 1]
                cv.glow_line(P["prev"][i], (x, y), col, 6 * S * depth[i], kk[i])
                cv.core_dot(x, y, 1.8 * S * depth[i], _lighten(col, 0.7))
        E = self.embers
        for i in range(len(E)):
            k = 1 - E["age"][i] / E["life"][i]
            tw = 0.6 + 0.4 * math.sin(E["age"][i] * 18 + i)
            cv.glow_dot(E["pos"][i, 0], E["pos"][i, 1], 5 * S, self.color(int(E["col"][i])), k * tw)

    def particle_count(self) -> int:
        return len(self.parts) + len(self.embers)


class SparklesEffect(Effect):
    default_colors = ["#fff6a8", "#ffffff", "#ffd1ff", "#a5f3ff"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.parts = Particles(pos=2, vel=2, size=1, age=1, life=1, rot=1, col=1)
        self.acc = 0.0

    def update(self, dt: float) -> None:
        r = self.rng
        if self.t < self.duration * 0.75:
            self.acc += dt * 40 * self.intensity
            n = int(self.acc)
            self.acc -= n
            if n:
                near = r.random(n) < 0.7
                ang = r.uniform(0, TAU, n)
                rad = np.abs(r.normal(0, 130 * self.S, n))
                x = np.where(near, self.ox + np.cos(ang) * rad, r.uniform(0, self.W, n))
                y = np.where(near, self.oy + np.sin(ang) * rad, r.uniform(0, self.H, n))
                self.parts.add(pos=np.stack([x, y], 1), vel=np.stack([r.normal(0, 10, n), -r.uniform(10, 50, n) * self.S], 1),
                               size=r.uniform(16, 46, n) * self.S, age=np.zeros(n), life=r.uniform(0.6, 1.4, n),
                               rot=r.uniform(0, 45, n), col=self.rand_colors(n))
        P = self.parts
        if len(P):
            P["age"] += dt
            P["pos"] += P["vel"] * dt
            P["rot"] += 40 * dt
            P.keep(P["age"] < P["life"])
        if self.t > self.duration * 0.75 and not len(P):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        for i in range(len(P)):
            u = P["age"][i] / P["life"][i]
            s = math.sin(u * math.pi)
            size = int(P["size"][i] * s)
            if size < 4:
                continue
            col = self.color(int(P["col"][i]))
            rgb, a = cv.sprites.get("sparkle", col, size)
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], s, P["rot"][i])
            cv.glow_dot(P["pos"][i, 0], P["pos"][i, 1], size * 0.35, col, 0.6 * s)

    def particle_count(self) -> int:
        return len(self.parts)


class StarfallEffect(Effect):
    default_colors = ["#ffffff", "#fff3b0", "#b5e8ff"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = self.count(9)
        self.stars = []
        for _ in range(n):
            ang = math.radians(r.uniform(140, 160))
            spd = r.uniform(900, 1400) * self.S
            self.stars.append({"t0": float(r.uniform(0, max(0.2, self.duration * 0.7))),
                               "x": float(r.uniform(0.3, 1.2) * self.W), "y": float(r.uniform(-0.2, 0.3) * self.H),
                               "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd * 0.55,
                               "hist": [], "col": int(r.integers(0, len(self.colors))), "size": float(r.uniform(22, 40) * self.S)})

    def update(self, dt: float) -> None:
        alive = False
        for s in self.stars:
            if self.t < s["t0"]:
                alive = True
                continue
            s["hist"].append((s["x"], s["y"]))
            s["hist"] = s["hist"][-14:]
            s["x"] += s["vx"] * dt
            s["y"] += s["vy"] * dt
            if -200 < s["x"] < self.W + 300 and s["y"] < self.H + 200:
                alive = True
        if not alive:
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        for s in self.stars:
            if self.t < s["t0"] or not s["hist"]:
                continue
            col = self.color(s["col"])
            pts = s["hist"] + [(s["x"], s["y"])]
            n = len(pts)
            for j in range(1, n):
                k = j / n
                cv.glow_line(pts[j - 1], pts[j], col, 10 * self.S * k, k)
            rgb, a = cv.sprites.get("star", _lighten(col, 0.3), int(s["size"]))
            blit(cv.frame, rgb, a, s["x"], s["y"], 1.0, self.t * 200)
            cv.glow_dot(s["x"], s["y"], s["size"] * 0.6, col, 0.8)

    def particle_count(self) -> int:
        return len(self.stars) * 15


# ============================================================================ GAMING


def _bolt_path(rng, p0, p1, depth: int, disp: float) -> list[tuple[float, float]]:
    pts = [p0, p1]
    for _ in range(depth):
        new = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) + 1e-6
            o = rng.normal(0, disp)
            new += [(mx - dy / ln * o, my + dx / ln * o), b]
        pts = new
        disp *= 0.55
    return pts


class LightningEffect(Effect):
    default_colors = ["#9bdcff", "#c9a7ff", "#ffffff"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        n = self.count(3)
        self.bolts = [{"t0": float(self.rng.uniform(0, max(0.1, self.duration * 0.6))), "life": float(self.rng.uniform(0.25, 0.45)),
                       "path": None, "branches": [], "col": i} for i in range(n)]

    def _make(self, b: dict) -> None:
        r = self.rng
        x0 = float(np.clip(self.ox + r.normal(0, self.W * 0.2), 0, self.W))
        tx = self.ox + r.normal(0, 40 * self.S)
        ty = self.oy + r.normal(0, 30 * self.S)
        b["path"] = _bolt_path(r, (x0, -10.0), (tx, ty), 7, 90 * self.S)
        b["branches"] = []
        for _ in range(int(r.integers(1, 4))):
            i = int(r.integers(len(b["path"]) // 4, len(b["path"]) * 3 // 4))
            p = b["path"][i]
            end = (p[0] + r.normal(0, 160 * self.S), p[1] + r.uniform(60, 200) * self.S)
            b["branches"].append(_bolt_path(r, p, end, 5, 40 * self.S))

    def update(self, dt: float) -> None:
        if all(self.t > b["t0"] + b["life"] for b in self.bolts):
            self.finished = True
        for b in self.bolts:
            if b["t0"] <= self.t < b["t0"] + b["life"] and (b["path"] is None or self.rng.random() < 0.25):
                self._make(b)

    def draw(self, cv: Canvas) -> None:
        S = self.S
        for b in self.bolts:
            age = self.t - b["t0"]
            if age < 0 or age > b["life"] or b["path"] is None:
                continue
            if self.rng.random() < 0.25 and age > 0.05:
                continue  # scintillement
            col = self.color(b["col"])
            k = 1 - age / b["life"]
            for path, th in [(b["path"], 1.0)] + [(br, 0.5) for br in b["branches"]]:
                pts = np.array(path, np.int32)
                g = cv.gs
                cv2.polylines(cv.glow, [(pts * g).astype(np.int32)], False, tuple(float(c) * k for c in col),
                              max(1, int(16 * S * th * g)), cv2.LINE_AA)
                cv2.polylines(cv.frame, [pts], False, _lighten(col, 0.85), max(1, int(2.5 * S * th)), cv2.LINE_AA)
                cv.glow_used = True
            if age < 0.08:
                cv.add_flash(0.16 * self.intensity ** 0.5, col)
            ex, ey = b["path"][-1]
            cv.glow_dot(ex, ey, 34 * S, col, 0.6 * k)

    def particle_count(self) -> int:
        return 40 * len(self.bolts)


class PixelBurstEffect(Effect):
    default_colors = ["#ff004d", "#ffa300", "#ffec27", "#00e436", "#29adff", "#ff77a8"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = self.count(130)
        a = r.uniform(-math.pi, 0, n)
        sp = r.uniform(300, 800, n) * self.S
        self.parts = Particles(pos=2, vel=2, size=1, age=1, life=1, col=1)
        q = 4 * self.S
        self.parts.add(pos=np.tile([self.ox, self.oy], (n, 1)), vel=np.stack([np.cos(a) * sp, np.sin(a) * sp], 1),
                       size=np.round(r.uniform(6, 15, n) * self.S / q) * q + q, age=np.zeros(n),
                       life=r.uniform(1.0, 2.0, n), col=self.rand_colors(n))
        self.text = str(self.p.get("text") or "LEVEL UP!")

    def update(self, dt: float) -> None:
        P = self.parts
        if len(P):
            P["age"] += dt
            P["vel"][:, 1] += 1100 * self.S * dt
            P["pos"] += P["vel"] * dt
            P.keep((P["age"] < P["life"]) & (P["pos"][:, 1] < self.H + 30))
        if self.t > max(1.6, self.duration) and not len(P):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        for i in range(len(P)):
            s = int(P["size"][i])
            x, y = int(P["pos"][i, 0] // s * s), int(P["pos"][i, 1] // s * s)
            col = self.color(int(P["col"][i]))
            cv2.rectangle(cv.frame, (x, y), (x + s, y + s), col, -1)
            cv.glow_dot(x + s / 2, y + s / 2, s, col, 0.35)
        # texte rétro
        d = max(1.6, self.duration)
        if self.t < d:
            sc = _ease_out_back(min(1, self.t / 0.4)) * 1.7 * self.S
            op = min(1.0, (d - self.t) / 0.4)
            if sc > 0.2 and op > 0:
                font = cv2.FONT_HERSHEY_DUPLEX
                th = max(2, int(3 * self.S))
                (tw, tht), _ = cv2.getTextSize(self.text, font, sc, th)
                x = int(self.ox - tw / 2)
                y = int(self.oy - 90 * self.S - self.t * 40 * self.S)
                col = self.color(int(self.t * 10) % len(self.colors))
                cv2.putText(cv.frame, self.text, (x + 4, y + 4), font, sc, (30, 10, 40), th + 4, cv2.LINE_AA)
                cv2.putText(cv.frame, self.text, (x, y), font, sc, (255, 255, 255), th + 3, cv2.LINE_AA)
                cv2.putText(cv.frame, self.text, (x, y), font, sc, col, th, cv2.LINE_AA)
                cv.glow_dot(self.ox, y - tht / 2, tht * 0.8, col, 0.12 * op)

    def particle_count(self) -> int:
        return len(self.parts)


# ============================================================================ CINÉMATIQUE


class CinematicEffect(Effect):
    """Bandes cinéma, fuite de lumière chaude et reflet anamorphique."""

    default_colors = ["#ff9f43", "#ff6b6b", "#4dabff"]
    has_post = True

    def update(self, dt: float) -> None:
        if self.t > self.duration:
            self.finished = True

    def _env(self) -> float:
        d = self.duration
        return _ease_in_out(min(self.t / 0.7, 1.0, (d - self.t) / 0.7))

    def draw(self, cv: Canvas) -> None:
        e = self._env()
        S = self.S
        # fuite de lumière qui traverse l'image
        u = self.t / self.duration
        lx = -0.3 * self.W + u * 1.6 * self.W
        g = cv.gs
        cv2.ellipse(cv.glow, (int(lx * g), int(self.H * 0.3 * g)), (int(self.W * 0.28 * g), int(self.H * 0.5 * g)), 25, 0, 360,
                    tuple(float(c) * 0.11 * e * self.intensity for c in self.color(0)), -1, cv2.LINE_AA)
        cv2.ellipse(cv.glow, (int((lx + self.W * 0.2) * g), int(self.H * 0.75 * g)), (int(self.W * 0.2 * g), int(self.H * 0.35 * g)), -15, 0, 360,
                    tuple(float(c) * 0.08 * e * self.intensity for c in self.color(1)), -1, cv2.LINE_AA)
        # reflet anamorphique au point du geste
        pul = 0.75 + 0.25 * math.sin(self.t * 5)
        cv.glow_line((self.ox - self.W * 0.45, self.oy), (self.ox + self.W * 0.45, self.oy), self.color(2), 5 * S, 0.9 * e * pul)
        cv.glow_dot(self.ox, self.oy, 26 * S, (255, 255, 255), 0.8 * e * pul)
        cv.glow_used = True

    def post(self, cv: Canvas) -> None:
        bar = int(self.H * 0.12 * self._env())
        if bar > 0:
            cv.frame[:bar] = 0
            cv.frame[self.H - bar:] = 0

    def particle_count(self) -> int:
        return 5


class SpotlightEffect(Effect):
    default_colors = ["#fff1c1"]
    has_pre = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dust = Particles(pos=2, vel=2, ph=1)
        r = self.rng
        n = self.count(40)
        self.dust.add(pos=np.stack([self.ox + r.normal(0, 90 * self.S, n), self.oy + r.normal(0, 90 * self.S, n)], 1),
                      vel=r.normal(0, 12 * self.S, (n, 2)), ph=r.uniform(0, TAU, n))
        self._mask = None

    def update(self, dt: float) -> None:
        self.dust["pos"] += self.dust["vel"] * dt
        if self.t > self.duration:
            self.finished = True

    def _env(self) -> float:
        return _ease_in_out(min(self.t / 0.6, 1.0, (self.duration - self.t) / 0.6))

    def pre(self, frame: np.ndarray) -> np.ndarray:
        e = self._env()
        if e <= 0:
            return frame
        h, w = frame.shape[:2]
        if self._mask is None or self._mask.shape != (h, w):
            sm = 4
            yy, xx = np.mgrid[0:h // sm, 0:w // sm].astype(np.float32) * sm
            d = np.sqrt((xx - self.ox) ** 2 + (yy - self.oy) ** 2)
            rad = 210 * self.S
            m = np.clip(1 - (d - rad) / (rad * 0.8), 0, 1)
            self._mask = cv2.resize(m, (w, h))
        dark = 0.25
        f = (1 - e * (1 - dark)) + e * (1 - dark) * self._mask
        out = frame.astype(np.float32) * f[..., None]
        warm = np.array(self.color(0), np.float32) / 255.0
        out += (self._mask * e * 18)[..., None] * warm
        return np.clip(out, 0, 255).astype(np.uint8)

    def draw(self, cv: Canvas) -> None:
        e = self._env()
        D = self.dust
        for i in range(len(D)):
            tw = 0.5 + 0.5 * math.sin(self.t * 3 + D["ph"][i])
            cv.glow_dot(D["pos"][i, 0], D["pos"][i, 1], 2.5 * self.S, (255, 255, 255), 0.6 * e * tw)

    def particle_count(self) -> int:
        return len(self.dust)


# ============================================================================ composites / perso


class CompositeEffect(Effect):
    def __init__(self, W, H, params, origin, rng, children: list[Effect] | None = None):
        super().__init__(W, H, params, origin, rng)
        self.children = children or []
        self.has_pre = any(c.has_pre for c in self.children)
        self.has_post = any(c.has_post for c in self.children)

    def step(self, dt: float) -> None:
        for c in self.children:
            if not c.done:
                c.step(dt)
        self.t += dt
        self.finished = all(c.done for c in self.children)

    def pre(self, frame):
        for c in self.children:
            if c.has_pre and not c.done:
                frame = c.pre(frame)
        return frame

    def draw(self, cv):
        for c in self.children:
            if not c.done:
                c.draw(cv)

    def post(self, cv):
        for c in self.children:
            if c.has_post and not c.done:
                c.post(cv)

    def particle_count(self) -> int:
        return sum(c.particle_count() for c in self.children)


def make_festive(W, H, params, origin, rng) -> Effect:
    p = dict(params)
    conf = ConfettiEffect(W, H, {**p, "intensity": p.get("intensity", 1.0) * 0.9}, origin, rng)
    p2 = {**p, "colors": None, "intensity": p.get("intensity", 1.0) * 0.6}
    ball = BalloonsEffect(W, H, p2, origin, rng)
    spark = SparklesEffect(W, H, {**p2, "colors": ["#fff6a8", "#ffffff"]}, origin, rng)
    burst = ParticleBurstEffect(W, H, {**p2, "colors": ["#ffd60a", "#ffffff", "#ff2d55"], "intensity": 0.35}, origin, rng)
    return CompositeEffect(W, H, params, origin, rng, [burst, conf, ball, spark])


class SpriteEffect(Effect):
    """Animation personnalisée à partir d'une image importée (PNG avec transparence)."""

    def __init__(self, *a, image: str = "", mode: str = "rise", **k):
        super().__init__(*a, **k)
        self.shape = "img:" + image
        self.mode = mode
        self.parts = Particles(pos=2, vel=2, size=1, age=1, life=1, rot=1, rv=1)
        self.acc = 0.0
        if mode == "burst":
            r = self.rng
            n = self.count(18)
            a = r.uniform(0, TAU, n)
            sp = r.uniform(200, 500, n) * self.S
            self.parts.add(pos=np.tile([self.ox, self.oy], (n, 1)), vel=np.stack([np.cos(a) * sp, np.sin(a) * sp], 1),
                           size=r.uniform(50, 100, n) * self.S, age=np.zeros(n), life=r.uniform(1.0, self.duration, n),
                           rot=r.uniform(-30, 30, n), rv=r.normal(0, 90, n))

    def update(self, dt: float) -> None:
        r = self.rng
        if self.mode in ("rise", "rain") and self.t < self.duration * 0.7:
            self.acc += dt * 10 * self.intensity
            n = int(self.acc)
            self.acc -= n
            if n:
                if self.mode == "rise":
                    pos = np.stack([self.ox + r.normal(0, 60 * self.S, n), np.full(n, self.oy)], 1)
                    vel = np.stack([r.normal(0, 60, n) * self.S, -r.uniform(120, 260, n) * self.S], 1)
                else:
                    pos = np.stack([r.uniform(0, self.W, n), np.full(n, -60.0)], 1)
                    vel = np.stack([r.normal(0, 20, n), r.uniform(120, 240, n) * self.S], 1)
                self.parts.add(pos=pos, vel=vel, size=r.uniform(50, 100, n) * self.S, age=np.zeros(n),
                               life=np.full(n, 3.5), rot=r.uniform(-20, 20, n), rv=r.normal(0, 30, n))
        P = self.parts
        if len(P):
            P["age"] += dt
            if self.mode == "burst":
                P["vel"] *= math.exp(-2 * dt)
            P["pos"] += P["vel"] * dt
            P["rot"] += P["rv"] * dt
            P.keep((P["age"] < P["life"]) & (P["pos"][:, 1] > -150) & (P["pos"][:, 1] < self.H + 150))
        if self.t > self.duration * 0.7 and not len(P):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        for i in range(len(P)):
            u = P["age"][i] / P["life"][i]
            op = min(1.0, P["age"][i] / 0.2, (1 - u) / 0.3)
            rgb, a = cv.sprites.get(self.shape, (255, 255, 255), int(P["size"][i]))
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], max(0.0, op), P["rot"][i])

    def particle_count(self) -> int:
        return len(self.parts)


# ============================================================================ réactions façon FaceTime


class MiniHeartsEffect(Effect):
    """Mini-cœur (pouce-index croisés) : de petits cœurs brillants s'échappent des doigts."""

    default_colors = ["#ff2d6f", "#ff5c8a", "#ff8fab", "#ff3b3b"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.parts = Particles(pos=2, vel=2, size=1, age=1, life=1, col=1, ph=1)
        self.total = self.count(22)
        self.emitted = 0

    def update(self, dt: float) -> None:
        r = self.rng
        emit_t = min(1.6, self.duration * 0.5)
        if self.emitted < self.total and self.t < emit_t:
            n = min(self.total - self.emitted, int(self.total * dt / emit_t + r.random()))
            if n:
                ang = r.uniform(-2.3, -0.85, n)
                sp = r.uniform(110, 230, n) * self.S
                self.parts.add(pos=np.tile([self.ox, self.oy], (n, 1)) + r.normal(0, 6 * self.S, (n, 2)),
                               vel=np.stack([np.cos(ang) * sp, np.sin(ang) * sp], 1),
                               size=r.uniform(20, 46, n) * self.S, age=np.zeros(n), life=r.uniform(1.3, 2.2, n),
                               col=self.rand_colors(n), ph=r.uniform(0, TAU, n))
                self.emitted += n
        P = self.parts
        if len(P):
            P["age"] += dt
            P["vel"] *= math.exp(-1.2 * dt)
            P["vel"][:, 1] -= 60 * self.S * dt
            P["pos"] += P["vel"] * dt
            P.keep(P["age"] < P["life"])
        if self.emitted >= self.total and not len(P):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        P = self.parts
        if self.t < 0.3:
            cv.glow_dot(self.ox, self.oy, 40 * self.S, self.color(0), 0.7 * (1 - self.t / 0.3))
        for i in range(len(P)):
            age, life = P["age"][i], P["life"][i]
            pop = _ease_out_back(min(1.0, age / 0.25))
            op = min(1.0, (life - age) / (life * 0.3))
            size = int(P["size"][i] * pop)
            if size < 4:
                continue
            col = self.color(int(P["col"][i]))
            rgb, a = cv.sprites.get("heart", col, size)
            blit(cv.frame, rgb, a, P["pos"][i, 0], P["pos"][i, 1], op, math.sin(age * 4 + P["ph"][i]) * 12)
            cv.glow_dot(P["pos"][i, 0], P["pos"][i, 1], size * 0.4, col, 0.25 * op)

    def particle_count(self) -> int:
        return len(self.parts)


class BubbleReactionEffect(Effect):
    """Bulle de réaction (pouce levé / baissé) qui jaillit près de la main puis s'envole."""

    emoji = "👍"
    default_colors = ["#2f8cff"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        self.bx = float(np.clip(self.ox - 120 * self.S, 0.12 * self.W, 0.88 * self.W))
        self.by = float(np.clip(self.oy - 150 * self.S, 0.18 * self.H, 0.8 * self.H))
        n = self.count(6)
        self.minis = [{"t0": float(0.35 + i * 0.12), "dx": float(r.normal(0, 90 * self.S)), "sz": float(r.uniform(40, 70) * self.S),
                       "vy": float(r.uniform(160, 260) * self.S), "ph": float(r.uniform(0, TAU))} for i in range(n)]
        self.color_hex = (self.p.get("colors") or self.default_colors)[0]

    def update(self, dt: float) -> None:
        if self.t > max(2.2, self.duration):
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        from .qtrender import bubble_sprite

        S, d = self.S, max(2.2, self.duration)
        base = int(190 * S)
        rgb, a = bubble_sprite(self.emoji, base, self.color_hex)
        # bulle principale : apparition élastique, flottement, puis envol
        if self.t < d - 0.45:
            sc = _ease_out_back(min(1.0, self.t / 0.35))
            op = 1.0
            y = self.by - self.t * 25 * S
        else:
            u = (self.t - (d - 0.45)) / 0.45
            sc = 1 + 0.3 * u
            op = max(0.0, 1 - u)
            y = self.by - self.t * 25 * S - u * 80 * S
        if sc > 0.05:
            w = max(8, int(base * sc))
            rs = cv2.resize(rgb, (w, int(rgb.shape[0] * w / rgb.shape[1])), interpolation=cv2.INTER_LINEAR)
            as_ = cv2.resize(a, (w, rs.shape[0]), interpolation=cv2.INTER_LINEAR)
            blit(cv.frame, rs, as_, self.bx, y, op, math.sin(self.t * 3) * 4)
            cv.glow_dot(self.bx, y, w * 0.45, hex_to_bgr(self.color_hex), 0.25 * op)
        for m in self.minis:
            tt = self.t - m["t0"]
            if tt < 0 or tt > 1.6:
                continue
            w = max(8, int(m["sz"] * _ease_out_back(min(1.0, tt / 0.3))))
            rs = cv2.resize(rgb, (w, int(rgb.shape[0] * w / rgb.shape[1])), interpolation=cv2.INTER_AREA)
            as_ = cv2.resize(a, (w, rs.shape[0]), interpolation=cv2.INTER_AREA)
            x = self.bx + m["dx"] + math.sin(tt * 4 + m["ph"]) * 15 * S
            blit(cv.frame, rs, as_, x, self.by - 40 * S - tt * m["vy"], max(0.0, min(1.0, (1.6 - tt) / 0.4)))

    def particle_count(self) -> int:
        return 8


class ThumbsUpEffect(BubbleReactionEffect):
    emoji = "👍"
    default_colors = ["#2f8cff"]


class ThumbsDownEffect(BubbleReactionEffect):
    emoji = "👎"
    default_colors = ["#5b6b8c"]


class OkSignEffect(BubbleReactionEffect):
    emoji = "👌"
    default_colors = ["#18b76a"]


class RainEffect(Effect):
    """Averse : ciel qui s'assombrit, pluie en biais, éclaboussures et un éclair lointain."""

    default_colors = ["#cfe3ff"]
    has_pre = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.drops = Particles(pos=2, vel=1, len=1, z=1)
        self.splash = Particles(pos=2, age=1)
        self.acc = 0.0
        self.flash_t = float(self.rng.uniform(0.8, max(1.0, self.duration * 0.6)))
        self.slant = 0.18

    def _env(self) -> float:
        return _ease_in_out(min(self.t / 0.8, 1.0, (self.duration + 1.0 - self.t) / 1.0))

    def update(self, dt: float) -> None:
        r = self.rng
        if self.t < self.duration:
            self.acc += dt * 520 * self.intensity * (self.W / 1280)
            n = int(self.acc)
            self.acc -= n
            if n:
                z = r.uniform(0.4, 1.0, n)
                self.drops.add(pos=np.stack([r.uniform(-0.1, 1.1, n) * self.W, r.uniform(-60, 0, n)], 1),
                               vel=r.uniform(1300, 1900, n) * self.S * z, len=r.uniform(18, 38, n) * self.S * z, z=z)
        D = self.drops
        if len(D):
            D["pos"][:, 1] += D["vel"] * dt
            D["pos"][:, 0] -= D["vel"] * self.slant * dt
            land = (D["pos"][:, 1] > self.H * r.uniform(0.82, 1.0)) & (D["z"] > 0.75)
            if land.any():
                self.splash.add(pos=D["pos"][land], age=np.zeros(int(land.sum())))
            D.keep((D["pos"][:, 1] < self.H + 40) & ~land)
        Sp = self.splash
        if len(Sp):
            Sp["age"] += dt
            Sp.keep(Sp["age"] < 0.25)
        if self.t > self.duration + 1.0:
            self.finished = True

    def pre(self, frame: np.ndarray) -> np.ndarray:
        e = self._env()
        if e <= 0.01:
            return frame
        # assombrit et refroidit l'image, plus sombre en haut (nuages)
        h = frame.shape[0]
        grad = np.linspace(0.55, 0.85, h, dtype=np.float32)[:, None]
        f = 1 - e * (1 - grad)
        return (frame.astype(np.float32) * np.dstack([f * 1.02, f, f * 0.92])).clip(0, 255).astype(np.uint8)

    def draw(self, cv: Canvas) -> None:
        e = self._env()
        D = self.drops
        col = self.color(0)
        for i in range(len(D)):
            x, y = D["pos"][i]
            ln = D["len"][i]
            c = tuple(int(v * (0.55 + 0.45 * D["z"][i]) * e) for v in col)
            cv2.line(cv.frame, (int(x), int(y)), (int(x + ln * self.slant), int(y - ln)), c, 1 if D["z"][i] < 0.8 else 2, cv2.LINE_AA)
        Sp = self.splash
        for i in range(len(Sp)):
            k = Sp["age"][i] / 0.25
            cv2.ellipse(cv.frame, (int(Sp["pos"][i, 0]), int(Sp["pos"][i, 1])), (int((4 + 14 * k) * self.S), int((1 + 4 * k) * self.S)),
                        0, 180, 360, tuple(int(v * (1 - k)) for v in col), 1, cv2.LINE_AA)
        if 0 < self.t - self.flash_t < 0.12:
            cv.add_flash(0.22, (255, 240, 230))

    def particle_count(self) -> int:
        return len(self.drops) // 2


class LasersEffect(Effect):
    """Show laser : faisceaux colorés qui balaient l'image depuis les bords, ambiance de club."""

    default_colors = ["#ff2bd6", "#2bf0ff", "#7cff4f", "#ffe14d", "#8a5cff"]
    has_pre = True

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        n = max(4, self.count(8))
        self.beams = []
        for i in range(n):
            top = i % 2 == 0
            x = (i + 0.5) / n * self.W
            self.beams.append({"x": x, "y": -10.0 if top else self.H + 10.0, "base": math.pi / 2 if top else -math.pi / 2,
                               "amp": float(r.uniform(0.35, 0.75)), "w": float(r.uniform(1.2, 2.6)),
                               "ph": float(r.uniform(0, TAU)), "col": i})

    def _env(self) -> float:
        return _ease_in_out(min(self.t / 0.4, 1.0, (self.duration - self.t) / 0.5))

    def update(self, dt: float) -> None:
        if self.t > self.duration:
            self.finished = True

    def pre(self, frame: np.ndarray) -> np.ndarray:
        e = self._env()
        return cv2.convertScaleAbs(frame, alpha=1 - 0.4 * e) if e > 0.01 else frame

    def draw(self, cv: Canvas) -> None:
        e = self._env()
        L = math.hypot(self.W, self.H) * 1.1
        S = self.S
        for b in self.beams:
            ang = b["base"] + math.sin(self.t * b["w"] + b["ph"]) * b["amp"]
            x1, y1 = b["x"] + math.cos(ang) * L, b["y"] + math.sin(ang) * L
            col = self.color(b["col"])
            strobe = 0.75 + 0.25 * math.sin(self.t * 18 + b["ph"])
            cv.glow_line((b["x"], b["y"]), (x1, y1), col, 22 * S, 0.55 * e * strobe)
            cv.glow_line((b["x"], b["y"]), (x1, y1), _lighten(col, 0.6), 6 * S, 0.9 * e * strobe)
            cv2.line(cv.frame, (int(b["x"]), int(b["y"])), (int(x1), int(y1)), _lighten(col, 0.85), max(1, int(1.5 * S)), cv2.LINE_AA)
            cv.glow_dot(b["x"], b["y"], 30 * S, col, 0.8 * e)

    def particle_count(self) -> int:
        return 30 * len(self.beams)


# ============================================================================ effet spécial


class LovaroseEffect(Effect):
    """Coulées de liquide rose nacré qui éclaboussent et dégoulinent sur l'écran,
    puis le titre LOVAROSE apparaît en grand au centre."""

    default_colors = ["#ff6fae", "#ffd36e"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        r = self.rng
        self.text = str(self.p.get("text") or "LOVAROSE")
        self.duration = max(self.duration, 4.5)
        self.ls = 0.5 if self.W <= 1920 else 960.0 / self.W  # résolution de la couche liquide
        self.lw, self.lh = int(self.W * self.ls), int(self.H * self.ls)
        self.mask = np.zeros((self.lh, self.lw), np.uint8)
        n = self.count(7)
        self.splats = [{"t0": float(i * 0.16 + r.uniform(0, 0.1)),
                        "x": float(r.uniform(0.08, 0.92) * self.W), "y": float(r.uniform(0.04, 0.5) * self.H),
                        "r": float(r.uniform(34, 70) * self.S), "done": False} for i in range(n)]
        self.drips: list[dict] = []
        self.text_t0 = min(2.4, self.duration * 0.45)

    def _splat(self, sp: dict) -> None:
        r, ls = self.rng, self.ls
        cx, cy, rad = sp["x"] * ls, sp["y"] * ls, sp["r"] * ls
        cv2.circle(self.mask, (int(cx), int(cy)), int(rad), 255, -1, cv2.LINE_AA)
        for _ in range(int(r.integers(6, 11))):  # gouttelettes projetées
            a = r.uniform(0, TAU)
            d = rad * r.uniform(1.1, 2.4)
            cv2.circle(self.mask, (int(cx + math.cos(a) * d), int(cy + math.sin(a) * d)), int(max(2, rad * r.uniform(0.08, 0.28))), 255, -1, cv2.LINE_AA)
        for j in range(int(r.integers(1, 4))):  # coulées
            off = r.uniform(-0.7, 0.7) * sp["r"]
            self.drips.append({"x": sp["x"] + off, "y": sp["y"] + sp["r"] * 0.7, "w": float(r.uniform(9, 20) * self.S),
                               "v": float(r.uniform(90, 230) * self.S), "stop": float(r.uniform(0.35, 0.95) * self.H)})

    def update(self, dt: float) -> None:
        for sp in self.splats:
            if not sp["done"] and self.t >= sp["t0"]:
                sp["done"] = True
                self._splat(sp)
        ls = self.ls
        for d in self.drips:
            if d["y"] >= d["stop"] or d["v"] < 5:
                continue
            ny = d["y"] + d["v"] * dt
            d["v"] *= math.exp(-0.25 * dt) * (0.97 if self.rng.random() < 0.1 else 1.0)
            d["w"] = max(3 * self.S, d["w"] * math.exp(-0.08 * dt))
            cv2.line(self.mask, (int(d["x"] * ls), int(d["y"] * ls)), (int(d["x"] * ls), int(ny * ls)), 255,
                     max(1, int(d["w"] * ls)), cv2.LINE_AA)
            cv2.circle(self.mask, (int(d["x"] * ls), int(ny * ls)), max(1, int(d["w"] * 0.75 * ls)), 255, -1, cv2.LINE_AA)
            d["y"] = ny
        if self.t > self.duration:
            self.finished = True

    def draw(self, cv: Canvas) -> None:
        S = self.S
        # ---- couche liquide (alpha + reflets calculés depuis la forme)
        fade = 1.0 if self.t < self.text_t0 + 0.4 else max(0.0, 1 - (self.t - self.text_t0 - 0.4) / 1.2)
        if fade > 0.01 and self.mask.any():
            soft = cv2.GaussianBlur(self.mask, (0, 0), max(1.0, 2.2 * S * self.ls))
            sf = soft.astype(np.float32) / 255.0
            gx = cv2.Sobel(sf, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(sf, cv2.CV_32F, 0, 1, ksize=3)
            spec = np.clip((gx + gy) * 1.1, 0, 1) ** 2.0 * 0.7  # lumière venant d'en haut à gauche
            depth = np.clip(sf * 1.6, 0, 1)
            alpha = cv2.resize(depth * 0.88 * fade, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
            spec_u = cv2.resize(spec * fade, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
            base = np.array(self.color(0), np.float32)
            inner = cv2.resize(sf, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
            # cœur du liquide plus clair et nacré, bords plus soutenus
            col = base[None, None, :] * (0.78 + 0.32 * inner[..., None]) + 40 * inner[..., None]
            f = cv.frame.astype(np.float32)
            f = f * (1 - alpha[..., None]) + col * alpha[..., None]
            f += spec_u[..., None] * 255.0
            cv.frame[:] = np.clip(f, 0, 255).astype(np.uint8)
        # ---- titre
        tt = self.t - self.text_t0
        if tt > 0:
            from .qtrender import text_sprite

            cols = tuple(self.p.get("colors") or self.default_colors)
            h = int(self.H * 0.2 * self.size)
            rgb, a = text_sprite(self.text, h, cols[:2] if len(cols) >= 2 else (cols[0], cols[0]))
            maxw = int(self.W * 0.9)
            if rgb.shape[1] > maxw:
                k = maxw / rgb.shape[1]
                rgb = cv2.resize(rgb, (maxw, int(rgb.shape[0] * k)), interpolation=cv2.INTER_AREA)
                a = cv2.resize(a, (maxw, rgb.shape[0]), interpolation=cv2.INTER_AREA)
            sc = _ease_out_back(min(1.0, tt / 0.55))
            op = min(1.0, tt / 0.25, max(0.0, (self.duration - self.t) / 0.6))
            if sc > 0.05:
                w = max(8, int(rgb.shape[1] * sc))
                hh = max(4, int(rgb.shape[0] * sc))
                rs = cv2.resize(rgb, (w, hh), interpolation=cv2.INTER_LINEAR)
                as_ = cv2.resize(a, (w, hh), interpolation=cv2.INTER_LINEAR)
                # reflet qui balaie les lettres
                gx = (tt * 0.9 % 1.6 - 0.3) * w
                xs = np.arange(w, dtype=np.float32)[None, :] + np.arange(hh, dtype=np.float32)[:, None] * 0.5
                glint = np.exp(-((xs - gx) / (0.06 * w)) ** 2)[..., None] * 140
                rs = np.clip(rs.astype(np.float32) + glint * as_[..., None], 0, 255).astype(np.uint8)
                g = cv.gs
                cv2.ellipse(cv.glow, (int(self.W / 2 * g), int(self.H / 2 * g)), (int(w * 0.42 * g), int(hh * 0.35 * g)), 0, 0, 360,
                            tuple(float(c) * 0.16 * op for c in self.color(0)), -1, cv2.LINE_AA)
                cv.glow_used = True
                blit(cv.frame, rs, as_, self.W / 2, self.H / 2, op)
            if tt < 1.2:  # étincelles autour du titre
                r = self.rng
                for _ in range(6):
                    x = self.W / 2 + r.normal(0, self.W * 0.22)
                    y = self.H / 2 + r.normal(0, self.H * 0.1)
                    cv.glow_dot(x, y, 5 * S, (255, 255, 255), r.uniform(0.4, 1.0) * (1 - tt / 1.2))

    def particle_count(self) -> int:
        return 120
