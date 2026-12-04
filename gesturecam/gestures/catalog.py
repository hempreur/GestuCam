"""Catalogue des gestes reconnus et des actions disponibles."""
from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------- gestes


@dataclass(frozen=True)
class GestureDef:
    id: str
    label: str
    hands: int  # 1 ou 2
    description: str


GESTURES: list[GestureDef] = [
    GestureDef("PINCH", "Pincement", 1, "Pouce et index qui se touchent : zoom avant progressif."),
    GestureDef("SPREAD", "Pouce-index écartés", 1, "Pouce et index tendus en L : zoom arrière progressif."),
    GestureDef("FIST", "Poing fermé", 1, "Masque la caméra (voile noir). Ouvrez la main pour la réactiver."),
    GestureDef("OPEN_PALM", "Main ouverte", 1, "Réactive la caméra masquée ; maintenue immobile, recentre le zoom."),
    GestureDef("THREE", "Trois doigts", 1, "Index, majeur et annulaire tendus : filtre suivant."),
    GestureDef("V", "Signe V", 1, "Index et majeur tendus."),
    GestureDef("FOUR", "Quatre doigts", 1, "Quatre doigts tendus, pouce replié."),
    GestureDef("THUMBS_UP", "Pouce levé", 1, "Pouce vers le haut, autres doigts repliés."),
    GestureDef("THUMBS_DOWN", "Pouce baissé", 1, "Pouce vers le bas, autres doigts repliés."),
    GestureDef("ROCK", "Cornes", 1, "Index et auriculaire tendus."),
    GestureDef("OK", "OK", 1, "Pouce et index en cercle, trois autres doigts tendus."),
    GestureDef("TWO_HEART", "Cœur à deux mains", 2, "Pouces et index des deux mains joints en cœur."),
    GestureDef("TWO_THUMBS_UP", "Deux pouces levés", 2, "Les deux pouces vers le haut."),
    GestureDef("TWO_THUMBS_DOWN", "Deux pouces baissés", 2, "Les deux pouces vers le bas."),
    GestureDef("TWO_V", "Deux signes V", 2, "Un signe V avec chaque main."),
    GestureDef("TWO_ROCK", "Deux cornes", 2, "Index et auriculaire tendus sur les deux mains."),
    GestureDef("TWO_OPEN_SPREAD", "Deux mains écartées", 2, "Deux mains ouvertes, très écartées."),
]

GESTURE_BY_ID = {g.id: g for g in GESTURES}


def gesture_label(gid: str, custom: list[dict] | None = None) -> str:
    if gid in GESTURE_BY_ID:
        return GESTURE_BY_ID[gid].label
    if gid.startswith("custom:") and custom:
        for c in custom:
            if "custom:" + c["id"] == gid:
                return c.get("name", gid)
    return gid


# --------------------------------------------------------------------- actions


@dataclass(frozen=True)
class ActionDef:
    id: str
    label: str
    continuous: bool
    description: str


ACTIONS: list[ActionDef] = [
    ActionDef("none", "Aucune action", False, ""),
    # continues (appliquées tant que le geste est maintenu)
    ActionDef("zoom_in", "Zoom avant progressif", True, "Zoome tant que le geste est maintenu."),
    ActionDef("zoom_out", "Zoom arrière progressif", True, "Dézoome tant que le geste est maintenu."),
    # déclenchées une fois
    ActionDef("camera_off", "Masquer la caméra (voile noir)", False, "Ouvrir la main réactive la caméra."),
    ActionDef("next_filter", "Filtre suivant", False, ""),
    ActionDef("prev_filter", "Filtre précédent", False, ""),
    ActionDef("photo", "Prendre une photo", False, ""),
    ActionDef("toggle_record", "Démarrer / arrêter l'enregistrement", False, ""),
    ActionDef("reset_zoom", "Recentrer (zoom ×1)", False, ""),
    ActionDef("toggle_favorite_filter", "Activer / désactiver le filtre favori", False, ""),
    ActionDef("toggle_effects", "Activer / désactiver les animations", False, ""),
    ActionDef("clear_animations", "Effacer les animations en cours", False, ""),
    ActionDef("toggle_bg_blur", "Flou d'arrière-plan", False, ""),
    ActionDef("toggle_mirror", "Miroir horizontal", False, ""),
    ActionDef("toggle_virtual_camera", "Activer / couper la caméra virtuelle", False, ""),
]

ACTION_BY_ID = {a.id: a for a in ACTIONS}


def default_bindings() -> dict[str, dict]:
    """Associations geste -> action / animation par défaut."""

    def b(action="none", animation=None, hold=0.5, cooldown=1.5, enabled=True, param=None):
        return {
            "action": action,
            "animation": animation,
            "hold": hold,
            "cooldown": cooldown,
            "enabled": enabled,
            "param": param,
        }

    return {
        "PINCH": b("zoom_in", None, hold=0.2, cooldown=0.0),
        "SPREAD": b("zoom_out", None, hold=0.2, cooldown=0.0),
        "FIST": b("camera_off", None, hold=0.45, cooldown=1.0),
        "OPEN_PALM": b("reset_zoom", "light_wave", hold=1.2, cooldown=2.0),
        "THREE": b("next_filter", None, hold=0.5, cooldown=1.2),
        "V": b("photo", "balloons", hold=0.6, cooldown=2.5),
        "FOUR": b("clear_animations", None, hold=0.8, cooldown=1.5),
        "THUMBS_UP": b("none", "thumbs_up", hold=0.5, cooldown=2.5),
        "THUMBS_DOWN": b("none", "thumbs_down", hold=0.5, cooldown=2.5),
        "ROCK": b("none", "lightning", hold=0.6, cooldown=1.8),
        "OK": b("none", "ok_sign", hold=0.5, cooldown=2.5),
        "TWO_HEART": b("none", "hearts", hold=0.35, cooldown=2.5),
        "TWO_THUMBS_UP": b("none", "fireworks", hold=0.4, cooldown=3.0),
        "TWO_THUMBS_DOWN": b("none", "rain", hold=0.4, cooldown=3.0),
        "TWO_V": b("none", "confetti", hold=0.4, cooldown=3.0),
        "TWO_ROCK": b("none", "lasers", hold=0.4, cooldown=3.0),
        "TWO_OPEN_SPREAD": b("none", "particle_burst", hold=0.4, cooldown=2.5),
    }


REMOVED_GESTURES = {"SWIPE_LEFT", "SWIPE_RIGHT", "WAVE", "FINGER_HEART", "CALL", "POINT", "TWO_FISTS"}
REMOVED_ACTIONS = {"grab_pan", "follow_pan", "two_hand_zoom", "adjust_value", "toggle_adjust_mode",
                   "cycle_adjust_param", "toggle_hud", "toggle_vignette", "toggle_bloom"}
