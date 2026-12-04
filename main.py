"""Lancement de GESTURECAM : python main.py [--demo] [--minimized] [--video fichier.mp4]"""
import sys

from gesturecam.app import main

if __name__ == "__main__":
    sys.exit(main())
