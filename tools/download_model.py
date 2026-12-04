"""Télécharge les modèles MediaPipe (mains + détourage).

  python tools/download_model.py            -> dossier des données utilisateur
  python tools/download_model.py --assets   -> assets/models (embarqués dans l'exécutable)
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gesturecam.tracking.hand_tracker import MODELS, download_model, find_model  # noqa: E402


def main() -> int:
    for name in MODELS:
        path = find_model(name)
        if path is None:
            print(f"Téléchargement de {name}…")
            path = download_model(name=name)
        print(f"Modèle : {path}")
        if "--assets" in sys.argv:
            dest = Path(__file__).resolve().parents[1] / "assets" / "models" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if path.resolve() != dest.resolve():
                shutil.copyfile(path, dest)
            print(f"Copié dans {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
