#!/usr/bin/env bash
set -e

# Se place à la racine du jeu (même si lancé depuis un autre dossier)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== EARTH AND SPACE RACE (R2D2Engine2D) ==="

# 1. Compilation automatique du moteur C++ si _r2d2 n'est pas encore compilé
if ! ls R2D2Engine2D/build/_r2d2*.so >/dev/null 2>&1; then
    echo "[MOTEUR] Module C++ _r2d2 introuvable, compilation en cours..."
    mkdir -p R2D2Engine2D/build
    cmake -S R2D2Engine2D -B R2D2Engine2D/build
    cmake --build R2D2Engine2D/build -j"$(nproc)"
fi

# 2. Détection du meilleur binaire Python (priorité à Python 3.14t free-threaded)
PYTHON_BIN=""
for cand in "/opt/python3148t/bin/python3.14t" "python3.14t" "python3.14" "python3"; do
    if command -v "$cand" >/dev/null 2>&1; then
        PYTHON_BIN="$cand"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "[ERREUR] Aucun interpréteur Python 3 trouvé."
    exit 1
fi

echo "[LANCEMENT] Interpréteur utilisé : $PYTHON_BIN"
exec "$PYTHON_BIN" game/main.py "$@"
