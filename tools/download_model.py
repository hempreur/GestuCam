"""Télécharge le modèle MediaPipe Hand Landmarker.

  python tools/download_model.py            -> dossier des données utilisateur
  python tools/download_model.py --assets   -> assets/models (embarqué dans l'exécutable)
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gesturecam.tracking.hand_tracker import MODEL_NAME, download_model, find_model  # noqa: E402


def main() -> int:
    path = find_model()
    if path is None:
        print("Téléchargement du modèle de main MediaPipe…")
        path = download_model(lambda f: print(f"\r  {f * 100:5.1f} %", end="", flush=True))
        print()
    print(f"Modèle : {path}")
    if "--assets" in sys.argv:
        dest = Path(__file__).resolve().parents[1] / "assets" / "models" / MODEL_NAME
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.resolve() != dest.resolve():
            shutil.copyfile(path, dest)
        print(f"Copié dans {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
