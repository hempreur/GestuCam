<p align="center"><img src="assets/logo.png" width="520" alt="GCamtools"></p>

# GCamtools

**Caméra intelligente • Effets avancés • Contrôle par gestes**

GCamtools transforme votre webcam : vous zoomez, masquez la caméra, changez de filtre ou déclenchez des animations façon FaceTime d'un simple geste de la main. GCamtools ajoute aussi à Windows une webcam nommée **« GCamtools »**, que vous choisissez dans Zoom, Teams, Discord, Google Meet, OBS ou votre navigateur : vos correspondants voient l'image finale, avec les filtres, les effets et les animations.

Tout le traitement se fait sur votre ordinateur : aucune image ne quitte votre PC.

---

## Installation

1. Ouvrez la page **[Releases](https://github.com/hempreur/GestuCam/releases)** et téléchargez **`GCamtools-Setup-2.0.0.exe`**.
2. Lancez-le. Acceptez l'autorisation administrateur : elle sert à installer la webcam **GCamtools** dans Windows.
3. Ouvrez GCamtools. Au premier lancement, l'application propose de télécharger les modèles MediaPipe (≈ 8 Mo). C'est son seul accès à Internet.

Windows SmartScreen peut afficher « Windows a protégé votre ordinateur » car l'exécutable n'est pas signé : cliquez **Informations complémentaires → Exécuter quand même**.

**Version portable** : `GCamtools-Windows-portable.zip`. Décompressez l'archive, lancez `GCamtools.exe`, puis allez dans **Paramètres → Installer la webcam GCamtools**.

**Depuis les sources** (Python 3.10 à 3.12) : `install.bat`, puis `launch.bat`.

---

## Gestes

| Geste | Effet |
|---|---|
| 🤏 Pincer le pouce et l'index | **Zoom +** progressif |
| 🤙 Écarter le pouce et l'index (en L) | **Zoom −** progressif |
| ✊ Poing fermé | **Caméra masquée** : voile noir, aussi dans la webcam virtuelle et les enregistrements |
| ✋ Main ouverte | **Réactive la caméra** masquée ; tenue immobile 1 s, elle **recentre** le zoom |
| 🤟 Trois doigts | **Filtre suivant** |
| 🤘 Cornes | Éclairs |
| 👌 OK | Émoticône OK |
| ✌ Signe V | Photo + ballons |
| 👍 / 👎 | Bulle « J'aime » / « Je n'aime pas » |
| 🖐 Quatre doigts (pouce replié) | Efface les animations en cours |
| 🫶 Cœur à deux mains | Cœurs |
| 👍👍 / 👎👎 | Feux d'artifice / averse |
| ✌✌ | Confettis |
| 🤘🤘 | Show laser |
| 🙌 Deux mains ouvertes très écartées | Explosion de lumière |

Tant que la caméra est masquée, les autres gestes sont ignorés. Il suffit d'ouvrir la main pour la réactiver.

Les gestes qui déclenchent quelque chose se tiennent à peu près immobiles une fraction de seconde : bouger la main ne déclenche rien par accident. Toutes les associations se modifient dans **Contrôle Gestes** (action, animation, durée de maintien, délai, activation). Vous pouvez aussi y calibrer le pincement et apprendre vos propres gestes.

**Détection** : MediaPipe suit jusqu'à deux mains. Chaque main reçoit un identifiant stable. La forme des doigts est lue en 2D puis confirmée en 3D, ce qui évite les erreurs quand un doigt pointe vers la caméra. Les formes sont votées sur plusieurs images. Une main perdue un court instant est conservée.

---

## L'interface

- **Accueil** :
  - l'aperçu, avec les pastilles LIVE / REC / CAMÉRA MASQUÉE et la résolution réelle ;
  - les boutons photo, enregistrement, webcam GCamtools et plein écran (F11) ;
  - le panneau **Contrôle par Gestes**, avec la main détectée affichée en hologramme et la sensibilité ;
  - le bandeau **Filtres vidéo**, dont les vignettes montrent votre propre image ; recherche et favoris par clic droit ;
  - les **Réglages rapides** : qualité vidéo jusqu'en 4K 60 i/s, mode de rendu, arrière-plan flou, beauté visage, auto-exposition.
- **Effets & Filtres** :
  - la bibliothèque d'animations : aperçu, couleurs, durée, taille, intensité, vitesse, association à un geste, import d'images PNG, profils ;
  - les filtres ;
  - **Image & couleurs** : ambiances, lumière et blancs automatiques, débruitage, netteté, température, teinte, réglages matériels de la webcam, comparaison avant/après.
- **Contrôle Gestes** : l'éditeur des gestes.
- **Galerie** : photos et vidéos, formats, dossiers, retardateur.
- **Paramètres** : caméra, résolutions, webcam virtuelle, détection, performances, démarrage automatique.
- **À propos**.

**Arrière-plan flou** : un vrai détourage de la personne (MediaPipe Selfie Segmenter) floute uniquement le décor.

---

## Webcam GCamtools dans vos visios

1. Cliquez **Activer dans vos visios** (barre latérale) ou le bouton webcam sous l'aperçu.
2. Dans Zoom, Teams, Discord, Meet, OBS ou votre navigateur, choisissez la webcam **« GCamtools »**. Si le logiciel était déjà ouvert, redémarrez-le.

La webcam GCamtools est un pilote DirectShow : elle est reconnue par la très grande majorité des logiciels. L'application **Caméra** de Windows 11 ne la liste pas. Les visios ne dépassant pas le 1080p, GCamtools leur envoie au plus du 1080p par défaut (**Paramètres → Taille envoyée**).

OBS Virtual Camera et Unity Capture restent utilisables en alternative (**Paramètres → Pilote**).

---

## 4K et performances

Choisissez **4K 60FPS** dans **Réglages rapides**. Pour suivre le rythme en 4K, GCamtools :

- décode le flux de la webcam sur plusieurs cœurs ;
- traite les images en deux étages parallèles ;
- allège automatiquement les traitements coûteux ;
- encode les vidéos avec la carte graphique (NVIDIA, Intel, AMD) quand elle le permet.

La fréquence réelle s'affiche sur l'aperçu. Pour un PC modeste, choisissez **Mode rendu → Économie**.

---

## Dépannage

| Problème | Solution |
|---|---|
| Image sombre | **Effets & Filtres → Image & couleurs → Tout en automatique** |
| Mains non détectées | Vérifiez que les modèles sont installés (**Paramètres → Détection**) et éclairez vos mains |
| Pincement capricieux | **Contrôle Gestes → Lancer la calibration** |
| La webcam GCamtools n'apparaît pas | **Paramètres → Installer la webcam GCamtools**, puis redémarrez le logiciel de visio |
| Image saccadée | **Mode rendu → Économie**, ou une qualité vidéo inférieure |

Diagnostic : `GCamtools.exe --selftest`. Journaux : `%APPDATA%\GestureCam\logs\gesturecam.log`.

---

## Développement

```
gesturecam/
├── camera/      capture (DirectShow / Media Foundation, décodage MJPEG parallèle, réglages matériels)
├── tracking/    MediaPipe : mains (suivi multi-mains, 3D) et détourage
├── gestures/    catalogue, classifieur 2D/3D, moteur (vote, maintien, temporisation), calibration, apprentissage
├── filters/     amélioration d'image, couleurs, filtres
├── animations/  effets à particules et réactions façon FaceTime
├── render/      pipeline en deux étages, cadrage, voile noir, indicateurs
├── output/      webcam GCamtools native, pyvirtualcam, enregistrement FFmpeg, galerie
└── ui/          interface PySide6 (fenêtre néon sans bordure, 6 écrans)
```

Tests : `python -m pytest -q`. Les builds Windows (exécutable, installateur, pilote de webcam testé avec une application tierce) sont produits par `.github/workflows/build-windows.yml`.

Crédits : MediaPipe (Apache 2.0), Qt / PySide6 (LGPL), OpenCV (Apache 2.0), FFmpeg (LGPL), Softcam (MIT).
