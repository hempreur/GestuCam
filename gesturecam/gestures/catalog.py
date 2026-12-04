"""Catalogue des gestes reconnus et des actions disponibles."""
from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------- gestes


@dataclass(frozen=True)
class GestureDef:
    id: str
    label: str
    hands: int  # 1, 2, ou 0 pour un geste dynamique (balayage)
    description: str


GESTURES: list[GestureDef] = [
    GestureDef("OPEN_PALM", "Main ouverte", 1, "Les cinq doigts tendus, paume vers la caméra."),
    GestureDef("FIST", "Poing fermé", 1, "Main fermée : saisir et déplacer l'image."),
    GestureDef("POINT", "Index pointé", 1, "Seul l'index est tendu : déplace le cadrage."),
    GestureDef("V", "Signe V", 1, "Index et majeur tendus."),
    GestureDef("THREE", "Trois doigts", 1, "Index, majeur et annulaire tendus."),
    GestureDef("FOUR", "Quatre doigts", 1, "Quatre doigts tendus, pouce replié."),
    GestureDef("THUMBS_UP", "Pouce levé", 1, "Pouce vers le haut, autres doigts repliés."),
    GestureDef("THUMBS_DOWN", "Pouce baissé", 1, "Pouce vers le bas, autres doigts repliés."),
    GestureDef("PINCH", "Pincement", 1, "Pouce et index qui se touchent."),
    GestureDef("SPREAD", "Pouce-index écartés", 1, "Pouce et index tendus en L, bien écartés."),
    GestureDef("ROCK", "Cornes", 1, "Index et auriculaire tendus."),
    GestureDef("CALL", "Shaka", 1, "Pouce et auriculaire tendus."),
    GestureDef("OK", "OK", 1, "Pouce et index en cercle, trois autres doigts tendus."),
    GestureDef("FINGER_HEART", "Mini-cœur (doigts croisés)", 1,
               "Pouce croisé sur l'index, comme un petit cœur coréen."),
    GestureDef("WAVE", "Agiter la main", 0, "Main ouverte agitée de gauche à droite (au moins 3 allers-retours)."),
    GestureDef("SWIPE_LEFT", "Balayage gauche", 0, "Mouvement rapide de la main vers la gauche."),
    GestureDef("SWIPE_RIGHT", "Balayage droite", 0, "Mouvement rapide de la main vers la droite."),
    GestureDef("TWO_HEART", "Cœur à deux mains", 2, "Pouces et index des deux mains joints en cœur."),
    GestureDef("TWO_THUMBS_UP", "Deux pouces levés", 2, "Les deux pouces vers le haut."),
    GestureDef("TWO_THUMBS_DOWN", "Deux pouces baissés", 2, "Les deux pouces vers le bas."),
    GestureDef("TWO_ROCK", "Deux cornes", 2, "Index et auriculaire tendus sur les deux mains."),
    GestureDef("TWO_V", "Deux signes V", 2, "Un signe V avec chaque main."),
    GestureDef("TWO_OPEN_SPREAD", "Deux mains écartées", 2, "Deux mains ouvertes, très écartées."),
    GestureDef("TWO_FISTS", "Deux poings", 2, "Deux poings : écarter/rapprocher pour zoomer."),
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
    ActionDef("grab_pan", "Saisir et déplacer l'image", True, "L'image suit le mouvement de la main."),
    ActionDef("follow_pan", "Déplacer le cadrage (joystick)", True, "Le cadrage glisse dans la direction de la main."),
    ActionDef("two_hand_zoom", "Zoom à deux mains", True, "Écarter les mains zoome, les rapprocher dézoome."),
    ActionDef("adjust_value", "Régler le paramètre actif", True, "Monter/descendre la main règle le paramètre."),
    # déclenchées une fois
    ActionDef("photo", "Prendre une photo", False, ""),
    ActionDef("toggle_record", "Démarrer / arrêter l'enregistrement", False, ""),
    ActionDef("reset_zoom", "Réinitialiser le zoom", False, ""),
    ActionDef("next_filter", "Filtre suivant", False, ""),
    ActionDef("prev_filter", "Filtre précédent", False, ""),
    ActionDef("toggle_favorite_filter", "Activer / désactiver le filtre favori", False, ""),
    ActionDef("toggle_effects", "Activer / désactiver les animations", False, ""),
    ActionDef("clear_animations", "Effacer les animations en cours", False, ""),
    ActionDef("toggle_adjust_mode", "Mode réglage (luminosité, contraste…)", False, ""),
    ActionDef("cycle_adjust_param", "Paramètre de réglage suivant", False, ""),
    ActionDef("toggle_hud", "Afficher / masquer l'indicateur de geste", False, ""),
    ActionDef("toggle_mirror", "Miroir horizontal", False, ""),
    ActionDef("toggle_virtual_camera", "Activer / couper la caméra virtuelle", False, ""),
    ActionDef("toggle_vignette", "Effet vignette", False, ""),
    ActionDef("toggle_bloom", "Effet lueur (bloom)", False, ""),
]

ACTION_BY_ID = {a.id: a for a in ACTIONS}

ADJUST_PARAMS = [
    ("brightness", "Luminosité"),
    ("contrast", "Contraste"),
    ("saturation", "Saturation"),
    ("exposure", "Exposition"),
    ("focus", "Mise au point"),
]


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
        "OPEN_PALM": b("reset_zoom", "light_wave", hold=1.0, cooldown=2.0),
        "FIST": b("grab_pan", None, hold=0.15, cooldown=0.0),
        "POINT": b("follow_pan", None, hold=0.25, cooldown=0.0),
        "V": b("photo", "balloons", hold=0.6, cooldown=2.5),
        "THREE": b("cycle_adjust_param", None, hold=0.6, cooldown=1.0),
        "FOUR": b("clear_animations", None, hold=0.8, cooldown=1.5),
        # réactions façon FaceTime
        "THUMBS_UP": b("none", "thumbs_up", hold=0.5, cooldown=2.5),
        "THUMBS_DOWN": b("none", "thumbs_down", hold=0.5, cooldown=2.5),
        "FINGER_HEART": b("none", "mini_hearts", hold=0.4, cooldown=2.0),
        "WAVE": b("none", "lovarose", hold=0.0, cooldown=6.0),
        "PINCH": b("zoom_in", None, hold=0.2, cooldown=0.0),
        "SPREAD": b("zoom_out", None, hold=0.2, cooldown=0.0),
        "ROCK": b("toggle_adjust_mode", "lightning", hold=0.8, cooldown=1.5),
        "CALL": b("toggle_record", None, hold=1.2, cooldown=3.0),
        "OK": b("toggle_hud", None, hold=1.0, cooldown=2.0),
        "SWIPE_LEFT": b("prev_filter", None, hold=0.0, cooldown=0.8),
        "SWIPE_RIGHT": b("next_filter", None, hold=0.0, cooldown=0.8),
        "TWO_HEART": b("none", "hearts", hold=0.4, cooldown=2.5),
        "TWO_THUMBS_UP": b("none", "fireworks", hold=0.4, cooldown=3.0),
        "TWO_THUMBS_DOWN": b("none", "rain", hold=0.4, cooldown=3.0),
        "TWO_V": b("none", "confetti", hold=0.4, cooldown=3.0),
        "TWO_ROCK": b("none", "lasers", hold=0.4, cooldown=3.0),
        "TWO_OPEN_SPREAD": b("none", "particle_burst", hold=0.4, cooldown=2.5),
        "TWO_FISTS": b("two_hand_zoom", None, hold=0.15, cooldown=0.0),
    }
