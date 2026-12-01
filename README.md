# 🚀 Earth and Space Race

Jeu de course arcade en vue de dessus avec **mode survie** et **rotation automatique de circuits tous les 3 tours**, propulsé par le moteur custom **R2D2Engine2D** (C/OpenGL 3) et **Python 3.14.8t** (Free-Threaded / sans GIL).

---

## ✨ Fonctionnalités

* **Rotation dynamique de circuits :** Changement automatique de carte tous les **3 tours** (`race_earth1`, `race_space1`, et circuits additionnels).
* **Mode Survie & Anti-Camping :** La coque s'endommage lors des collisions ou à l'arrêt, et se régénère en roulant à pleine vitesse sur la piste.
* **IA Multi-cœurs haute performance :** Spatial Hash O(1) et exécution parallèle sur threads natifs Python 3.14t avec cadence adaptative (10 Hz à 100 Hz).
* **Rendu OpenGL 3 batché :** Architecture ECS ultra-légère (`World`, `Transform`, `KartPhysics`, `AIDriver`, `RaceProgress`) et HUD pixel-art procédural (minimap temps réel, classement, jauge de vie).
* **Personnalisation avant course :** Choix du circuit de départ, du véhicule, de l'échelle des karts et du nombre d'adversaires IA.

---

## 🎮 Contrôles

| Action | Touches |
| :--- | :--- |
| **Accélérer** | `Z` / `W` / `Flèche Haut` |
| **Freiner / Marche arrière** | `Flèche Bas` |
| **Tourner à gauche** | `Q` / `A` / `S` / `Flèche Gauche` |
| **Tourner à droite** | `D` / `Flèche Droite` |
| **Changer de véhicule en course** | `C` |
| **Valider (Menu / Rejouer)** | `Entrée` ou `Espace` |
| **Retour au menu / Quitter** | `Échap` |

---

## ⚙️ Installation & Lancement (Linux / Debian / Ubuntu)

Le script `setup.sh` installe automatiquement les dépendances OpenGL/GLFW, configure **Python 3.14.8t** (`--disable-gil`), récupère et compile le moteur **R2D2Engine2D**, puis génère le lanceur `./play.sh`.

```bash
# 1. Cloner le dépôt (avec le moteur custom)
git clone --recurse-submodules https://github.com
cd Earth_and_Space_Race

# 2. Lancer l'installation automatique
chmod +x setup.sh
./setup.sh

# 3. Démarrer le jeu
./play.sh
```

> **Note :** Si vous avez cloné le dépôt sans `--recurse-submodules`, `./setup.sh` initialisera ou clonerera automatiquement `R2D2Engine2D`.

---

## 📂 Architecture du projet

```text
Earth_and_Space_Race/
├── setup.sh              # Script d'installation complet (Python 3.14.8t + moteur)
├── R2D2Engine2D/         # Moteur 2D custom en C / OpenGL 3 (_r2d2)
└── game/
    ├── main.py           # Orchestrateur principal & rotation des circuits (3 tours)
    ├── ecs.py            # Mini-ECS (Entity Component System)
    ├── ai.py             # Flow-field BFS, capteurs raycast et IA multi-threads
    ├── player.py         # Contrôles joueur, physique kart et régénération
    ├── race_rules.py     # Collisions spatiales O(N), dégâts et classement live
    ├── renderer.py       # Batching OpenGL 3 et caméra dynamique
    ├── ui.py             # HUD pixel-art procédural & minimap
    ├── menu.py           # Menu principal natif OpenGL
    ├── load_assets.py    # Chargeur de cartes Tiled (.json / .tsx) et sprites
    ├── assets/           # Circuits Tiled et tilesets
    └── cars/             # Sprites des véhicules
```

---

## 🛠️ Technologies utilisées

* **Moteur :** [R2D2Engine2D](https://github.com) (C / OpenGL 3 / GLFW)
* **Langage :** Python 3.14.8t (Free-Threaded)
* **Éditeur de niveaux :** Tiled Map Editor (JSON / TSX)
