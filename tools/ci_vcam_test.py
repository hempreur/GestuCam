"""Test de bout en bout de la webcam virtuelle « GestureCam » (machine Windows, droits administrateur) :
1. l'appareil « GestureCam » apparaît dans la liste DirectShow des webcams (comme pour Zoom, Teams…) ;
2. une application tierce (ici OpenCV) l'ouvre et reçoit bien les images envoyées par GestureCam.
"""
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gesturecam.output import native_vcam as nv  # noqa: E402


def main() -> int:
    print("Pilote enregistré :", nv.is_registered(), nv.registered_path())
    if not nv.is_registered():
        return 1
    from pygrabber.dshow_graph import FilterGraph

    names = FilterGraph().get_input_devices()
    print("Webcams DirectShow visibles :", names)
    if "GestureCam" not in names:
        print("[ÉCHEC] « GestureCam » absente de la liste des webcams")
        return 1
    idx = names.index("GestureCam")

    cam = nv.NativeCamera(640, 360, 30)
    frame = np.zeros((360, 640, 3), np.uint8)
    frame[:] = (200, 40, 220)  # BGR : magenta
    cv2.putText(frame, "GestureCam", (150, 200), cv2.FONT_HERSHEY_DUPLEX, 2, (255, 255, 255), 3)
    stop = threading.Event()

    def sender():
        while not stop.is_set():
            cam.send(frame)
            time.sleep(1 / 30)

    th = threading.Thread(target=sender, daemon=True)
    th.start()
    time.sleep(0.5)
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    ok, got = False, None
    for _ in range(60):
        ok, got = cap.read()
        if ok and got is not None and got.mean() > 20:
            break
        time.sleep(0.1)
    cap.release()
    stop.set()
    th.join()
    cam.close()
    if not ok or got is None:
        print("[ÉCHEC] impossible de lire une image depuis « GestureCam »")
        return 1
    mean = got.reshape(-1, 3).mean(axis=0)
    print("Image reçue par l'application tierce :", got.shape, "moyenne BGR", mean.round(1))
    cv2.imwrite("vcam_received.png", got)
    if not (mean[0] > 120 and mean[2] > 120 and mean[1] < 110):
        print("[ÉCHEC] l'image reçue ne correspond pas à l'image envoyée")
        return 1
    print("[OK] La webcam GestureCam est reconnue et transmet les images de GestureCam")
    return 0


if __name__ == "__main__":
    sys.exit(main())
