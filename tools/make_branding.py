"""Prépare les visuels GCamtools à partir du logo fourni (fond blanc) :
assets/logo.png (fond transparent), assets/emblem.png (caméra seule), assets/icon.png / icon.ico.

    python tools/make_branding.py chemin/vers/logo.png
"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def white_to_alpha(src: np.ndarray) -> np.ndarray:
    if src.ndim == 3 and src.shape[2] == 4 and src[..., 3].min() < 250:
        return src.copy()  # le logo a déjà un fond transparent
    img = src[..., :3].astype(np.float32)
    h, w = img.shape[:2]
    light = (img.min(axis=2) > 200).astype(np.uint8)
    # fond = zone claire reliée aux bords (les blancs à l'intérieur des lettres sont conservés)
    n, lab = cv2.connectedComponents(light, connectivity=4)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bg = np.isin(lab, list(border))
    # halo lumineux : décomposition « blanc -> transparence » uniquement dans le fond
    a = np.max((255.0 - img) / 255.0, axis=2)
    a = np.clip((a - 0.03) / 0.97, 0, 1) ** 0.8
    F = np.clip((img - (1 - a[..., None]) * 255.0) / np.maximum(a[..., None], 1e-3), 0, 255)
    alpha = np.where(bg, a, 1.0)
    color = np.where(bg[..., None], F, img)
    return np.dstack([color, alpha * 255]).astype(np.uint8)


def crop(rgba: np.ndarray, thr: int = 10, pad: int = 8) -> np.ndarray:
    ys, xs = np.where(rgba[..., 3] > thr)
    return rgba[max(0, ys.min() - pad):ys.max() + pad, max(0, xs.min() - pad):xs.max() + pad]


def main(path: str) -> int:
    src = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if src is None:
        print("Image illisible")
        return 1
    rgba = crop(white_to_alpha(src), 235, 70)
    (ROOT / "assets").mkdir(exist_ok=True)
    lh, lw = rgba.shape[:2]
    word = rgba[int(lh * 0.578):int(lh * 0.905), int(lw * 0.045):int(lw * 0.94)].copy()  # « GCamtools »
    # supprime les fragments de la caméra et de la main au-dessus des lettres (hors du « G » et du « l »)
    wh, ww = word.shape[:2]
    band = int(wh * 0.1)
    keep = np.zeros((band, ww), np.float32)
    keep[:, : int(ww * 0.2)] = 1.0  # haut du « G »
    keep[:, int(ww * 0.86):] = 1.0  # haut du « l » et du « s »
    keep = cv2.GaussianBlur(keep, (0, 0), 6)
    word[:band, :, 3] = (word[:band, :, 3] * keep).astype(np.uint8)
    cv2.imwrite(str(ROOT / "assets" / "wordmark.png"), word)
    k = 1000 / lw
    cv2.imwrite(str(ROOT / "assets" / "logo.png"), cv2.resize(rgba, (1000, int(lh * k)), interpolation=cv2.INTER_AREA))
    # emblème : la caméra centrale (zone fixe du logo d'origine, proportions relatives)
    H, W = src.shape[:2]
    full = white_to_alpha(src)
    cx, cy, r = int(W * 0.4945), int(H * 0.381), int(H * 0.205)  # objectif de la caméra
    sq = full[cy - r:cy + r, cx - r:cx + r].copy()
    s = sq.shape[0]
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    d = np.sqrt((xx - s / 2) ** 2 + (yy - s / 2) ** 2) / (s / 2)
    disc = np.clip((0.97 - d) / 0.03, 0, 1)
    sq[..., 3] = (sq[..., 3].astype(np.float32) * disc).astype(np.uint8)
    cv2.imwrite(str(ROOT / "assets" / "emblem.png"), sq)
    icon = cv2.resize(sq, (256, 256), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(ROOT / "assets" / "icon.png"), icon)
    try:
        from PIL import Image

        Image.fromarray(cv2.cvtColor(icon, cv2.COLOR_BGRA2RGBA)).save(
            ROOT / "assets" / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    except Exception as e:
        print("icône .ico non générée :", e)
    print("OK", rgba.shape, sq.shape)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
