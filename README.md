# GESTURECAM

**Webcam intelligente pilotée par les gestes des mains, avec animations « façon FaceTime » intégrées au flux vidéo.**

GestureCam ajoute à Windows une webcam nommée **« GestureCam »**, reconnue par Zoom, Teams, Discord, Google Meet, OBS, Skype et les navigateurs.

Zoomez, cadrez, prenez des photos, lancez un enregistrement, changez de filtre ou déclenchez des feux d'artifice… sans toucher la souris. L'image finale (zoom + filtres + animations) est envoyée à la webcam virtuelle **GestureCam**, utilisable dans Zoom, Teams, Discord, Google Meet, OBS ou votre navigateur.

Tout le traitement est local : aucune image ne quitte votre ordinateur.

---

## Sommaire

1. [Fonctionnalités](#fonctionnalités)
2. [Configuration requise](#configuration-requise)
3. [Installation](#installation)
4. [Premier lancement](#premier-lancement)
5. [Gestes par défaut](#gestes-par-défaut)
6. [Animations](#animations)
7. [Caméra virtuelle](#caméra-virtuelle)
8. [Photos et vidéos](#photos-et-vidéos)
9. [Performances](#performances)
10. [Générer l'exécutable Windows](#générer-lexécutable-windows)
11. [Dépannage](#dépannage)
12. [Architecture du projet](#architecture-du-projet)
13. [Tests](#tests)
14. [Confidentialité](#confidentialité)
15. [Limites connues](#limites-connues)

---

## Fonctionnalités

| Domaine | Détail |
|---|---|
| **Contrôle gestuel** | 14 gestes à une main (dont le mini-cœur pouce-index croisés), main agitée, 2 balayages, 7 gestes à deux mains, gestes personnalisés appris ; suivi multi-mains robuste (identifiants stables, tolérance aux pertes brèves) |
| **Réactions façon FaceTime** | Cœurs, mini-cœurs, « J'aime » / « Je n'aime pas », feux d'artifice, averse, ballons, confettis, show laser — et l'effet spécial LOVAROSE |
| **4K** | Capture et sortie jusqu'en 3840×2160 à 60 i/s : décodage MJPEG multi-cœurs, traitement en deux étages parallèles, encodage vidéo matériel (NVIDIA, Intel, AMD) |
| **Zoom & cadrage** | Pincement = zoom avant, pouce-index écartés = zoom arrière, deux poings = zoom à deux mains, poing = saisir et déplacer, index = déplacer le cadrage, main ouverte maintenue = recentrer |
| **Réglages par geste** | Mode réglage (cornes) : luminosité, contraste, saturation, exposition (matérielle si possible), mise au point (si la webcam le permet) |
| **Animations** | 15 effets 2D/3D originaux en 7 catégories (AMOUR, FESTIF, FUN, MAGIC, GAMING, CINÉMATIQUE, PERSONNALISÉ), import de vos propres images PNG |
| **Bibliothèque** | Prévisualisation animée, activation, durée, taille, intensité, vitesse, couleurs, association à un geste, profils d'effets (enregistrer, charger, exporter, importer) |
| **Qualité d'image** | Lumière automatique (corrige une image sombre), balance des blancs automatique, réduction du bruit (temporelle + couleur), ombres / hautes lumières, clarté, netteté, lissage de la peau, comparaison avant/après, ambiances prêtes à l'emploi |
| **Couleurs** | Température, teinte, saturation, vibrance, rouge/vert/bleu, décalage de teinte ; réglages matériels de la webcam (exposition, mise au point, balance des blancs) |
| **Filtres** | 16 filtres (Cinéma, Noir & blanc, Film noir, Sépia, Vintage, Chaud, Froid, Cyberpunk, Rêve, Néon, Pop art, BD, Crayon, Thermique, Pixel, Négatif), intensité réglable, vignette, grain, bloom, netteté, gamma |
| **Caméra virtuelle** | Webcam native « GestureCam » (pilote DirectShow intégré), ou OBS Virtual Camera / Unity Capture en alternative ; zoom, filtres et animations intégrés |
| **Captures** | Photo (JPEG/PNG/WebP, retardateur), vidéo (MP4/MKV H.264, WebM VP9, AVI MJPEG via FFmpeg), dossiers au choix, historique avec vignettes |
| **Fiabilité** | Lissage One Euro, stabilisation, détection de maintien, temporisation, hystérésis du pincement, mode gaucher/droitier, calibration |
| **Windows** | Démarrage automatique, zone de notification, installateur, exécutable `.exe` |

---

## Configuration requise

- Windows 10 ou Windows 11, 64 bits
- **Python 3.10, 3.11 ou 3.12 (64 bits)** si vous installez depuis les sources — [python.org](https://www.python.org/downloads/windows/), cochez « Add python.exe to PATH »
- Une webcam (USB ou intégrée)
- Processeur récent conseillé (Intel Core i5 / Ryzen 5 de 2017 ou plus) ; un mode « Économie » existe pour les PC modestes
- Pour la caméra virtuelle : **OBS Studio** (gratuit) ou **Unity Capture** (voir plus bas)

---

## Installation

### Le plus simple : télécharger la version Windows

Ouvrez la page **[Releases](https://github.com/hempreur/GestuCam/releases)** du dépôt et prenez la dernière version :

- **`GestureCam-Setup-1.2.1.exe`** (recommandé) : installateur. Il installe aussi la webcam **GestureCam** dans Windows (autorisation administrateur demandée une fois) ;
- **`GestureCam-Windows-portable.zip`** : version portable, à décompresser puis lancer `GestureCam.exe` ; installez ensuite la webcam via **Paramètres → Installer la webcam GestureCam**.

Ces fichiers sont construits automatiquement sur une machine Windows par GitHub Actions à chaque mise à jour (`.github/workflows/build-windows.yml`), après les tests et un autodiagnostic de l'exécutable. Windows SmartScreen peut afficher « Windows a protégé votre ordinateur » car l'exécutable n'est pas signé : cliquez **Informations complémentaires → Exécuter quand même**.

### Depuis les sources

1. Téléchargez le projet (bouton **Code → Download ZIP** sur GitHub) et décompressez-le, par exemple dans `C:\GestureCam`.
2. Double-cliquez sur **`install.bat`**. Le script :
   - vérifie Python ;
   - crée un environnement virtuel `.venv` ;
   - installe les dépendances (`requirements.txt`) ;
   - télécharge le modèle MediaPipe de reconnaissance des mains (≈ 7,5 Mo) ;
   - crée un raccourci **GestureCam** sur le Bureau.
3. Lancez **`launch.bat`** (ou le raccourci).

Options de lancement :

```bat
launch.bat --debug          :: console + journaux détaillés
launch.bat --demo           :: source vidéo de démonstration (sans webcam)
launch.bat --minimized      :: démarre réduit dans la zone de notification
.venv\Scripts\python main.py --video mon_clip.mp4   :: fichier vidéo comme source
.venv\Scripts\python main.py --selftest             :: autodiagnostic
```

### Avec l'exécutable

Si vous avez généré (ou reçu) `dist\GestureCam\`, lancez `GestureCam.exe`. Avec l'installateur `GestureCam-Setup-1.2.1.exe`, suivez simplement l'assistant.

---

## Premier lancement

1. Si le modèle de main n'est pas encore présent, GestureCam propose de le télécharger (seul accès Internet de l'application).
2. Choisissez votre webcam dans **Accueil → Caméra**.
3. Montrez votre main : son squelette s'affiche et le geste reconnu apparaît en bas de l'image, avec un anneau de progression pour les gestes à maintenir.
4. Conseillé : **Gestes → Lancer la calibration** (9 secondes) pour adapter le pincement à votre main.
5. Pour utiliser GestureCam dans vos visios : installez un pilote de caméra virtuelle (voir plus bas) puis cliquez **Caméra virtuelle**.

---

## Gestes par défaut

Tous ces gestes se modifient dans l'écran **Gestes** (action, animation, durée de maintien, délai entre deux déclenchements, activation). Le bouton ▶ de chaque ligne teste l'association sur la vidéo.

| Geste | Action | Animation |
|---|---|---|
| ✋ Main ouverte (immobile 1 s) | Réinitialiser le zoom | Onde lumineuse |
| 👋 Main agitée (3 allers-retours, quelle que soit la forme des doigts) | — | **LOVAROSE** : coulées rose nacré puis le titre en grand |
| 🫰 Mini-cœur (pouce croisé sur l'index) | — | Mini-cœurs |
| ✊ Poing fermé | Saisir et déplacer l'image | — |
| ☝ Index pointé | Déplacer le cadrage (joystick) | — |
| ✌ Signe V | Prendre une photo | Ballons |
| 🤟 Trois doigts | Paramètre de réglage suivant | — |
| 🖐 Quatre doigts (pouce replié) | Effacer les animations | — |
| 👍 Pouce levé | — | Bulle « J'aime » |
| 👎 Pouce baissé | — | Bulle « Je n'aime pas » |
| 🤏 Pincement | Zoom avant progressif | — |
| 🤙 Pouce-index écartés (L) | Zoom arrière progressif | — |
| 🤘 Cornes | Mode réglage | Éclairs |
| 🤙 Shaka (1,2 s) | Démarrer/arrêter l'enregistrement | — |
| 👌 OK | Afficher/masquer l'indicateur | — |
| 👈 Balayage gauche / 👉 droite | Filtre précédent / suivant | — |
| 🫶 Cœur à deux mains | — | Cœurs envolés |
| 👍👍 Deux pouces levés | — | Feux d'artifice |
| 👎👎 Deux pouces baissés | — | Averse |
| ✌✌ Deux signes V | — | Confettis |
| 🤘🤘 Deux cornes | — | Show laser |
| 🙌 Deux mains ouvertes très écartées | — | Explosion de lumière |
| ✊✊ Deux poings | Zoom à deux mains (écarter = zoomer) | — |

Ces associations reprennent l'esprit des réactions de FaceTime (dessins originaux, aucune ressource Apple). Les gestes déclencheurs doivent être tenus à peu près immobiles : on évite ainsi les déclenchements pendant qu'on bouge la main.

**Deux mains** : chaque main reçoit un identifiant suivi d'image en image, sa latéralité (gauche/droite) est décidée par vote, sa forme est lissée sur plusieurs images, et une main perdue un court instant (mains qui se touchent pour le cœur) est conservée 0,2 s. Pour de meilleurs résultats : mains entières dans le champ, à 50 cm – 1,5 m de la caméra.

**Mode réglage** (cornes 🤘) : un panneau s'affiche. Pincez et montez/descendez la main pour régler le paramètre ; faites « trois doigts » pour passer au suivant (luminosité → contraste → saturation → exposition → mise au point). Refaites les cornes pour sortir.

**Gestes personnalisés** : **Gestes → Mode apprentissage**, donnez un nom, cliquez **Apprendre**, puis tenez votre geste immobile 3 s après le décompte. Il apparaît dans la liste (★) et peut recevoir une action et une animation comme les autres.

**Gaucher** : **Gestes → Main dominante → Gaucher**. Quand deux mains sont visibles, la main dominante pilote les gestes à une main.

**Sensibilité** : plus élevée = réaction plus rapide ; plus basse = moins de déclenchements accidentels.

---

## Animations

| Catégorie | Animations |
|---|---|
| AMOUR | Cœurs envolés, Pluie de cœurs, Mini-cœurs, LOVAROSE |
| FESTIF | Feux d'artifice (gerbes 3D : sphère, anneau, saule, double), Confettis (retournement 3D), Grande fête, Show laser |
| FUN | Ballons, Bulles, J'aime, Je n'aime pas |
| MAGIC | Onde lumineuse (déformation réelle de l'image), Explosion de lumière, Étincelles magiques, Étoiles filantes |
| GAMING | Éclairs, Level up (pixels rétro) |
| CINÉMATIQUE | Ouverture cinéma (bandes, fuite de lumière, reflet anamorphique), Projecteur, Averse |
| PERSONNALISÉ | Vos images PNG importées (modes Envol, Pluie, Explosion) |

Toutes les formes sont générées par le programme (aucune ressource Apple). Les animations partent de l'endroit où le geste est fait, se combinent entre elles et sont limitées par un budget de particules pour rester fluides.

Écran **Animations** : catégories, vignettes, aperçu animé (sur l'image de votre caméra ou un fond neutre), réglages de durée, taille, intensité, vitesse et couleurs, association directe à un geste, bouton **Jouer sur la caméra**, import d'image et **profils d'effets** (un profil enregistre gestes, animations et réglages d'image ; exportable en `.json`).

---

## Caméra virtuelle

GestureCam envoie l'image **finale** (zoom, cadrage, filtres, animations) à une webcam virtuelle.

### Webcam « GestureCam » (recommandée)

GestureCam fournit son propre pilote : une webcam nommée **« GestureCam »** apparaît dans la liste des caméras de tous les logiciels qui utilisent les webcams Windows (DirectShow) : Zoom, Microsoft Teams, Discord, Google Meet et autres sites dans Chrome, Edge ou Firefox, OBS Studio, Skype, etc.

1. **Installateur** : la webcam est installée automatiquement. **Version portable ou sources** : **Paramètres → Sortie & caméra virtuelle → Installer la webcam GestureCam** (une fenêtre d'autorisation administrateur s'ouvre une seule fois).
2. Cliquez **Caméra virtuelle** dans GestureCam.
3. Dans votre logiciel de visio, choisissez la webcam **« GestureCam »**. Si le logiciel était déjà ouvert, redémarrez-le pour qu'il voie la nouvelle webcam.

Le pilote est basé sur [Softcam](https://github.com/tshino/softcam) (licence MIT), adapté et compilé automatiquement pour GestureCam en 64 et 32 bits. La construction automatique vérifie qu'une application tierce voit « GestureCam » et reçoit bien ses images.

Désinstallation : **Paramètres → Désinstaller**, ou désinstallation de GestureCam depuis Windows.

Les deux pilotes ci-dessous restent disponibles en alternative (**Paramètres → Pilote**), grâce à [pyvirtualcam](https://github.com/letmaik/pyvirtualcam).

### Option 1 — OBS Virtual Camera

1. Installez [OBS Studio](https://obsproject.com/download) (version 26 ou plus) — ou lancez `tools\install_virtualcam.bat` et choisissez 1 (installation via `winget`).
2. Si GestureCam affiche « Aucun pilote de caméra virtuelle détecté » : ouvrez OBS une fois, cliquez **Démarrer la caméra virtuelle**, puis **Arrêter** et fermez OBS.
3. Dans GestureCam, cliquez **Caméra virtuelle** (Accueil) ou **Paramètres → Démarrer**.
4. Dans Zoom, Teams, Discord, Google Meet, votre navigateur… choisissez la webcam **« OBS Virtual Camera »**.

> Ne démarrez pas en même temps la caméra virtuelle d'OBS lui-même : un seul logiciel peut l'alimenter.

### Option 2 — Unity Capture (sans OBS)

1. Lancez `tools\install_virtualcam.bat` et choisissez 2 (téléchargement depuis GitHub puis enregistrement du pilote, droits administrateur demandés).
2. Dans GestureCam : **Paramètres → Sortie & caméra virtuelle → Pilote = Unity Capture**.
3. Dans vos applications, choisissez **« Unity Video Capture »**.

### Utilisation dans OBS Studio

Ajoutez une source **Périphérique de capture vidéo** et sélectionnez « Unity Video Capture » (option 2). Avec l'option 1, OBS peut ne pas proposer sa propre caméra virtuelle comme source : utilisez alors une **Capture de fenêtre** de GestureCam (avec OBS 29.1 et suivants, Unity Capture n'est plus reconnu non plus).

### Réglages utiles

- **Paramètres → Résolution de sortie** : 1280×720 conseillé (1920×1080 possible sur PC puissant).
- **Inclure l'indicateur de geste dans la sortie** : désactivé par défaut (vos correspondants ne voient que l'image et les animations).
- **Activer la caméra virtuelle au démarrage** : pratique avec le démarrage automatique.

---

## Qualité d'image et couleurs

Écran **Image** :

- **Ambiances** : Naturel (par défaut), Lumineux, Chaleureux, Studio, Basse lumière, Brut.
- **Amélioration automatique** : lumière automatique (éclaircit une image sombre sans brûler les blancs), blancs automatiques, réduction du bruit, netteté, clarté, lissage de la peau.
- **Lumière** : exposition, luminosité, contraste, ombres, hautes lumières, gamma.
- **Couleur** : température (froid ↔ chaud), teinte (vert ↔ magenta), saturation, vibrance, rouge, vert, bleu, décalage de teinte.
- **Webcam (matériel)** : mise au point, exposition et balance des blancs de la webcam elle-même (si elle le permet), **Tout en automatique**, et **Pilote…** pour les réglages du fabricant (gain, contre-jour, anti-scintillement 50 Hz).
- **Comparer avant / après** : coupe l'aperçu en deux pour juger l'effet des réglages.

Pour la meilleure qualité : **Paramètres → Caméra** en **1920×1080**, format **MJPG** (le défaut), sortie 1280×720. Si l'image reste sombre, cliquez **Tout en automatique** dans l'écran Image : une webcam restée en exposition manuelle (y compris par un autre logiciel) repasse en automatique.

## Photos et vidéos

- Photo : signe V, bouton 📷, ou menu de la zone de notification. Retardateur 3/5/10 s possible.
- Vidéo : shaka maintenu 1,2 s, bouton ⏺. Encodage FFmpeg (fourni par `imageio-ffmpeg`) en H.264, VP9 ou MJPEG ; la durée réelle est respectée même si la fréquence d'images varie.
- Écran **Captures** : dossiers, formats, résolution (100/75/50 % de la sortie), images/s, historique avec vignettes, ouverture, suppression.
- Dossiers par défaut : `Images\GestureCam` et `Vidéos\GestureCam`.

Les captures contiennent les filtres et les animations, mais pas l'indicateur de geste ni le squelette des mains.

---

## 4K et performances

**4K 60 i/s** : **Paramètres → Caméra → 3840 × 2160 (4K)** et **60 i/s**, puis **Appliquer**. En 4K, GestureCam :

- décode le flux MJPEG de la webcam sur plusieurs cœurs (indiqué « Décodage parallèle actif » sur l'Accueil) ;
- traite chaque image en deux étages qui tournent en parallèle (cadrage + amélioration, puis animations + sorties) ;
- passe automatiquement en **mode allégé** pour les traitements coûteux (débruitage temporel, clarté et netteté légères) quand la définition est très élevée ou que l'ordinateur ne suit pas ;
- n'affiche à l'écran qu'un aperçu réduit, la sortie restant en pleine définition ;
- enregistre avec l'encodeur de la carte graphique s'il existe (NVIDIA NVENC, Intel Quick Sync, AMD AMF).

La fréquence réellement atteinte dépend du processeur ; elle est affichée en direct sur l'Accueil. Les logiciels de visio n'utilisant pas plus que le 1080p, la caméra virtuelle envoie par défaut au maximum du 1080p (**Paramètres → Taille envoyée** pour changer) : une capture 4K réduite en 1080p donne l'image la plus fine possible dans une visio.


GestureCam sépare le travail en threads : **capture** (webcam), **reconnaissance** (MediaPipe, toujours sur la dernière image disponible), **rendu** (cadrage, filtres, animations, sorties), **caméra virtuelle** et **enregistrement**. L'interface n'est jamais bloquée et l'analyse des mains ne ralentit pas la vidéo.

**Paramètres → Performances** :

| Mode | Analyse des mains | Animations |
|---|---|---|
| Qualité maximale | 960 px | complètes |
| Équilibré (défaut) | 640 px | complètes |
| Économie | 480 px | intensité réduite, sans flou lumineux |

Pour un PC modeste : mode Économie, capture 960×540 à 30 i/s, sortie 960×540, « Particules maximum » à 800. L'écran Accueil affiche en direct les images/s, la latence et le temps d'analyse.

---

## Générer l'exécutable Windows

```bat
install.bat        :: une seule fois
build_exe.bat
```

Résultat : `dist\GestureCam\GestureCam.exe` (dossier complet à distribuer, modèle de main inclus).

Installateur (optionnel) : installez [Inno Setup 6](https://jrsoftware.org/isinfo.php), ouvrez `installer\gesturecam.iss` et compilez → `dist\GestureCam-Setup-1.2.1.exe`.

Vérification : `GestureCam.exe --selftest` affiche un diagnostic (MediaPipe, modèle, pipeline, animations, photo, vidéo, pilote de caméra virtuelle).

---

## Dépannage

| Problème | Solution |
|---|---|
| « Impossible d'ouvrir la caméra » | Fermez les autres applications qui utilisent la webcam (Teams, navigateur…), vérifiez **Paramètres Windows → Confidentialité → Caméra**, essayez une autre caméra ou résolution. |
| Mains non détectées | Vérifiez que le modèle est installé (**Paramètres → Détection**), éclairez votre visage et vos mains, baissez la « Confiance de détection ». |
| Gestes déclenchés par erreur | Baissez la **Sensibilité**, augmentez le **Maintien** ou le **Délai** du geste concerné, ou désactivez-le. |
| Pincement capricieux | **Gestes → Lancer la calibration**. |
| « Aucun pilote de caméra virtuelle » | Voir [Caméra virtuelle](#caméra-virtuelle). |
| La visio affiche une image noire | Démarrez la caméra virtuelle dans GestureCam **avant** de sélectionner la webcam dans la visio ; redémarrez la visio. |
| Mise au point / exposition grisées | La webcam ne permet pas ces réglages via DirectShow ; l'exposition logicielle reste disponible. Le bouton **Paramètres avancés du pilote** ouvre les réglages du fabricant. |
| Image saccadée | Mode Économie, résolution plus basse, moins de particules. |

Journaux : `%APPDATA%\GestureCam\logs\gesturecam.log`. Paramètres : `%APPDATA%\GestureCam\settings.json` (supprimez-le pour tout réinitialiser).

---

## Architecture du projet

```
GestuCam/
├── main.py                      Point d'entrée
├── gesturecam/
│   ├── app.py                   Démarrage, options, autodiagnostic (--selftest)
│   ├── core/                    Paramètres JSON, profils, chemins, journaux, démarrage auto Windows
│   ├── camera/                  Moteur webcam (thread de capture, DirectShow, réglages matériels), liste des caméras
│   ├── tracking/                MediaPipe Hand Landmarker (thread dédié), filtre One Euro
│   ├── gestures/                Catalogue gestes/actions, classifieur, moteur (maintien, délais, balayages,
│   │                            commandes continues), apprentissage, calibration
│   ├── animations/              Sprites procéduraux, effets à particules 2D/3D, bibliothèque et moteur de rendu
│   ├── filters/                 Réglages (LUT), filtres créatifs, vignette/grain/bloom
│   ├── render/                  Pipeline vidéo, zoom/cadrage, indicateur à l'écran
│   ├── output/                  Caméra virtuelle, enregistrement FFmpeg, photos, historique
│   └── ui/                      Interface PySide6 : thème, icônes, composants, 6 écrans
├── assets/                      Icône (et modèle embarqué lors du build)
├── tools/                       Téléchargement du modèle, installation du pilote de caméra virtuelle
├── installer/                   Script Inno Setup
├── tests/                       Tests unitaires et d'intégration (pytest)
├── install.bat · launch.bat · build_exe.bat · gesturecam.spec
└── requirements.txt · requirements-dev.txt
```

Flux d'une image :

```
Webcam ─► CaptureThread ─► miroir ─┬─► TrackerThread (MediaPipe) ─► GestureEngine ─► actions / animations
                                   └─► Viewport (zoom, cadrage) ─► réglages + filtre ─► AnimationEngine
                                         ─► caméra virtuelle · enregistrement · photo
                                         ─► aperçu (+ squelette et indicateur) ─► interface
```

---

## Tests

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

Les tests couvrent : la reconnaissance des 13 formes de main (main droite et gauche), les gestes à deux mains, le maintien, la temporisation, l'anti-déclenchement, les commandes continues, le mode réglage, les balayages, les gestes appris, chacune des 15 animations, les 17 filtres, le cadrage, les profils, et des scénarios complets : un signe V simulé prend une photo et les ballons apparaissent **dans les images envoyées à la caméra virtuelle** ; les animations sont présentes dans les vidéos enregistrées.

---

## Confidentialité

- Toute l'analyse vidéo est faite sur votre ordinateur.
- Aucune image, vidéo ou donnée d'usage n'est envoyée sur Internet ; aucune télémétrie.
- Seul accès réseau : téléchargement du modèle officiel MediaPipe depuis `storage.googleapis.com` (une fois, avec votre accord).

---

## Limites connues

- La webcam « GestureCam » est un périphérique DirectShow : elle est reconnue par la très grande majorité des logiciels, mais l'application **Caméra** de Windows 11 (qui ne liste que les caméras Media Foundation) ne l'affiche pas.
- **Unity Capture** n'est plus reconnu comme source par OBS Studio 29.1 et suivants ; il fonctionne dans les autres applications.
- Mise au point et exposition matérielles dépendent de la webcam et de son pilote.
- Les gestes personnalisés appris concernent une seule main.
