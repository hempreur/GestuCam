"""Adapte la bibliothèque libre Softcam (MIT, github.com/tshino/softcam) pour créer la webcam virtuelle
Windows « GestureCam » : nom du périphérique, identifiant COM et mémoire partagée propres à GestureCam.

Utilisé par la construction automatique (.github/workflows/build-windows.yml) :
    python tools/patch_softcam.py <dossier softcam>
"""
import sys
from pathlib import Path

# Identifiant COM de la webcam GestureCam : {4F314CCA-3B3A-4657-A9EC-786830E6CDBE}
GUID_STR = "4F314CCA-3B3A-4657-A9EC-786830E6CDBE"
GUID_DEF = "0x4f314cca, 0x3b3a, 0x4657, 0xa9, 0xec, 0x78, 0x68, 0x30, 0xe6, 0xcd, 0xbe"

REPLACEMENTS = {
    "src/softcam/softcam.cpp": [
        ("// {AEF3B972-5FA5-4647-9571-358EB472BC9E}", "// {" + GUID_STR + "}"),
        ("0xaef3b972, 0x5fa5, 0x4647, 0x95, 0x71, 0x35, 0x8e, 0xb4, 0x72, 0xbc, 0x9e", GUID_DEF),
        ('L"DirectShow Softcam"', 'L"GestureCam"'),
    ],
    "src/softcamcore/DShowSoftcam.cpp": [
        ('L"DirectShow Softcam Stream"', 'L"GestureCam Stream"'),
    ],
    "src/softcamcore/FrameBuffer.cpp": [
        ('"DirectShow Softcam/NamedMutex"', '"GestureCam VirtualCam/NamedMutex"'),
        ('"DirectShow Softcam/SharedMemory"', '"GestureCam VirtualCam/SharedMemory"'),
    ],
}


def main(root: str) -> int:
    base = Path(root)
    for rel, reps in REPLACEMENTS.items():
        p = base / rel
        text = p.read_text(encoding="utf-8-sig")
        for old, new in reps:
            if old not in text:
                print(f"[ERREUR] motif introuvable dans {rel} : {old}")
                return 1
            text = text.replace(old, new)
        p.write_text(text, encoding="utf-8")
        print(f"[OK] {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "softcam"))
