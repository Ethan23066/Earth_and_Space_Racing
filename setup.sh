  GNU nano 8.4                                                                                                                                                         setup.sh
#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_PREFIX="/opt/python3148t"
PYTHON_BIN="$PYTHON_PREFIX/bin/python3.14t"

echo "=================================================="
echo " Installation de Earth and Space Race (3.14.8t)"
echo "=================================================="

echo "[1/4] Installation des paquets système requis (Debian/Ubuntu)..."
if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y \
        build-essential cmake git pkg-config curl \
        libssl-dev zlib1g-dev libbz2-dev libreadline-dev \
        libsqlite3-dev libffi-dev liblzma-dev uuid-dev \
        libglfw3-dev libgl1-mesa-dev libx11-dev libxrandr-dev \
        libxinerama-dev libxcursor-dev libxi-dev
fi

echo "[2/4] Vérification / Compilation de Python 3.14.8t (Free-Threaded)..."
if [ ! -x "$PYTHON_BIN" ]; then
    echo "Python 3.14.8t introuvable dans $PYTHON_PREFIX -> téléchargement et compilation..."
    TMP_PY="/tmp/python-3.14.8-build"
    rm -rf "$TMP_PY" && mkdir -p "$TMP_PY" && cd "$TMP_PY"
    curl -LO https://python.org
    tar -xzf Python-3.14.8.tgz
    cd Python-3.14.8
    ./configure --prefix="$PYTHON_PREFIX" --disable-gil --enable-optimizations
    make -j"$(nproc)"
    sudo make altinstall
    rm -rf "$TMP_PY"
else
    echo "OK : $("$PYTHON_BIN" --version) déjà installé."
fi

echo "[3/4] Récupération du jeu et compilation du moteur R2D2Engine2D..."
cd "$ROOT_DIR"

# Si setup.sh est lancé en dehors du dépôt (pas de .gitmodules ici), on clone le jeu d'abord
if [ ! -f ".gitmodules" ]; then
    if [ ! -d "Earth_and_Space_Racing" ]; then
        git clone https://github.com/Ethan23066/Earth_and_Space_Racing
    fi
    ROOT_DIR="$ROOT_DIR/Earth_and_Space_Racing"
    cd "$ROOT_DIR"
fi

# Initialise le sous-module R2D2Engine2D nativement défini dans .gitmodules
git submodule update --init --recursive --remote

cd "$ROOT_DIR/R2D2Engine2D"
rm -rf build && mkdir -p build && cd build
PY_INC=$("$PYTHON_BIN" -c "import sysconfig; print(sysconfig.get_path('include'))")
cmake .. \
    -DCMAKE_BUILD_TYPE=Release \
    -DPython3_EXECUTABLE="$PYTHON_BIN" \
    -DPython3_INCLUDE_DIR="$PY_INC"
cmake --build . -j"$(nproc)"

echo "[4/4] Création du lanceur rapide ./play.sh..."
cat << LAUNCH > "$ROOT_DIR/play.sh"
#!/usr/bin/env bash
cd "\$(dirname "\${BASH_SOURCE[0]}")"
exec "$PYTHON_BIN" game/main.py "\$@"
LAUNCH
chmod +x "$ROOT_DIR/play.sh"

echo "=================================================="
echo " Installation terminée avec succès !"
echo " Lancez le jeu avec : $ROOT_DIR/play.sh"
echo "=================================================="

