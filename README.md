# GDLevelForge

Éditeur Linux pour inspecter et automatiser des niveaux Geometry Dash. La scène utilise PySide6, une grille de 30 unités par bloc, le zoom molette et le déplacement avec clic-molette.

## Installation (Ubuntu/Debian)

`gmdkit` exige Python 3.12+. Vérifie `python3 --version`, puis installe les dépendances système et l'application :

```bash
sudo apt update
sudo apt install python3.12 python3.12-venv python3-pip ffmpeg
cd ~/Documents/App/GDLevelForge
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
gdlevelforge
```

Pour lancer sans installation editable :

```bash
cd ~/Documents/App/GDLevelForge
source .venv/bin/activate
PYTHONPATH=src python -m gdlevelforge.app
```

## Projet communautaire et tests

Je considère désormais GDLevelForge comme un projet communautaire : il appartient à toutes celles et ceux qui veulent l’utiliser et le faire évoluer. Je ne prévois plus de le maintenir ni de réaliser moi-même les améliorations listées plus bas. Ce sont des pistes ouvertes aux contributeurs intéressés. Toute pull request est la bienvenue et sera acceptée.

Le projet a été testé uniquement dans la configuration de son auteur, sous Linux avec Python 3.12; les autres configurations n’ont pas été vérifiées.

## Licence

Le code source original de GDLevelForge est distribué sous licence MIT (voir [LICENSE](LICENSE)). Cette licence ne couvre pas les atlas et sprites de Geometry Dash présents dans `assets/`; ils restent soumis aux droits de leurs ayants droit. Le dépôt ne donne pas de permission supplémentaire pour redistribuer ces ressources.

## Fonctions

- Barre de menus organisée en **Fichier**, **Édition**, **Fenêtre** et **Outils**; le menu Fenêtre permet d’afficher ou masquer les panneaux, et le choix AZERTY/QWERTY se trouve dans **Outils → Disposition du clavier**.
- Lancement immédiat sur un niveau vierge enregistrable; **Nouveau** réinitialise la session et **Ouvrir** remplace directement son contenu.
- Édition du titre, de la description, du morceau officiel ou d’un ID de morceau Newgrounds depuis **Infos du niveau…**.
- Bibliothèque fondée sur les métadonnées gmdkit : tous les objets marqués comme triggers sont rangés dans **Déclencheurs** et peuvent être configurés en double-cliquant dans la grille ou avec **Configurer le trigger sélectionné**.
- Le panneau de trigger sépare les réglages essentiels des réglages avancés; les propriétés booléennes, numériques, enum et HSV connues de gmdkit sont modifiables, ainsi que position, rotation et groupes.
- Les triggers avec propriétés RGB ou HSV ont un sélecteur visuel de couleur; les points Keyframe (ID 3032) sont configurables et reliés à l’écran par groupe cible, avec une option pour masquer ces liaisons.
- La bibliothèque propose un seul trigger couleur générique (ID 899), dont le canal se choisit dans la configuration; les anciens IDs de preset restent reconnus à l’ouverture des niveaux.
- Ouverture `.gmd` via [gmdkit](https://github.com/UHDanke/gmdkit).
- Conteneurs `.gdlvl` et `.gdlevel` : décodage Base64 URL-safe + Gzip/Zlib avant lecture du plist avec gmdkit, puis ré-encodage à l'export.
- Grille interactive, zoom/panoramique, aperçu des objets compris par gmdkit.
- Repères de sol à `y=0` et de début de niveau à `x=0`; StartPos (ID 31) est rangé dans **Déclencheurs** et affiché avec son icône d’atlas d’origine.
- 3 000+ sprites chargés depuis les atlas HD locaux dans `assets/atlases`, avec découpage plist et correspondance ID→image fournie par gmdkit.
- PNG découpés manuellement dans `assets/sprites` prioritaires sur l'extraction plist intégrée.
- Échelles X/Y indépendantes, teinte basée sur les canaux du niveau, et vrais objets Texte affichés comme texte plutôt que comme StartPos.
- Déplacement de la grille par clic droit, clic-molette ou espace + clic gauche.
- Sélection additive avec **Maj + clic** ou **Maj + glisser** autour d’objets.
- **Ctrl+C** copie la sélection; **Ctrl+V** et **Ctrl+D** la placent à droite de l’original, par pas horizontaux de 30 unités.
- **Ctrl+Z** annule; **Ctrl+Maj+Z** ou **Ctrl+Y** rétablit. L’historique couvre les placements, suppressions, déplacements, configurations de triggers et ajouts des outils d’import/génération.
- Échap désactive le mode de placement d’objet.
- Fond de prévisualisation chargeable depuis une image PNG/JPG/WebP via **Outils**.
- Suppression des objets strictement identiques et génération Move/Alpha par pas avec groupes croissants.
- Import PNG basse résolution (jusqu'à 80 × 80) en blocs sur la scène.
- Import de formes Geometrize dans le niveau avec positions, dimensions, rotations et couleurs.
- Analyse locale du tempo d’un MP3 : choix d’un trigger, placement d’un exemplaire à chaque beat et affichage des repères dans la grille. FFmpeg est requis; l’utilisateur choisit son fichier audio local.
- Import de GIF/vidéo en animation pixelisée : les frames deviennent des blocs colorés regroupés et des Toggle triggers les alternent au fil du défilement. Résolution, cadence, durée, position et vitesse de défilement sont réglables; le générateur limite l’import à 20 000 blocs.
- Export sous un autre nom pour préserver le niveau source.

## Activer Geometrize dans l’application

Le moteur Geometrize est en C++; il est compilé une fois puis appelé directement par GDLevelForge. Sous Ubuntu/Debian :

```bash
sudo apt install build-essential qt5-qmake qtbase5-dev git
cd ~/Documents/App/GDLevelForge
bash scripts/setup_geometrize.sh
```

Dans l’application, sélectionne un objet du niveau comme point d’ancrage, puis choisis **Outils → Image / Geometrize…**, ouvre un PNG et choisis **Formes Geometrize**. La fenêtre suivante permet de limiter le nombre de formes ou de laisser le moteur appliquer sa valeur par défaut. Les images de travail sont réduites à 160 px maximum pour limiter les échecs et le temps de calcul. **Blocs pixel** reste disponible pour la conversion simple. Le script télécharge le petit exemple CLI officiel et place son exécutable dans `tools/`.

## Pistes ouvertes aux contributeurs

- Ajouter une association automatique entre l’analyse des beats et un morceau Newgrounds ou Geometry Dash; pour l’instant, il faut fournir un MP3 local.
- Améliorer la fidélité visuelle des conversions GIF/vidéo et réduire le nombre de blocs générés.

## Limites

`gmdkit` est en développement alpha et sa documentation précise que la sérialisation peut modifier la représentation et supprimer des caractères inconnus. Garde des sauvegardes. Tous les objets compris par le parseur restent dans le backend, mais l'aperçu ne montre que ceux exposant l'interface d'objet de base. Les triggers générés utilisent les valeurs par défaut de gmdkit; leurs propriétés spécifiques de durée, cible, easing et opacité restent à régler. Les groupes sont appliqués quand l'interface gmdkit les expose. L'import PNG en blocs associe les pixels aux canaux de couleur déjà présents; vérifie le fichier exporté dans le jeu.

Le support `.gdlvl` décompresse le conteneur Base64/Gzip autour du plist. Ce MVP n'est pas une garantie de round-trip sans perte pour tous les niveaux 2.209; les plist binaires ou variantes inconnues peuvent échouer.

Les atlas inclus proviennent du dossier de ressources donné lors du développement; le dossier source `Images/Geometry-dash-icones-ressources` n'est plus requis au lancement. Le fond image est uniquement visuel dans l'éditeur et n'est pas injecté dans les propriétés du niveau exporté.
