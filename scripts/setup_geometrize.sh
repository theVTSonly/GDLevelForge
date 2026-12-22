#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_DIR="$PROJECT_ROOT/tools"
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT

if ! command -v git >/dev/null 2>&1 || ! command -v qmake >/dev/null 2>&1 || ! command -v make >/dev/null 2>&1; then
    echo "Dépendances manquantes. Installe : sudo apt install build-essential qt5-qmake qtbase5-dev git" >&2
    exit 1
fi

git clone --depth 1 --recurse-submodules --shallow-submodules \
    https://github.com/Tw1ddle/geometrize-lib-example.git "$BUILD_DIR/geometrize-lib-example"

cd "$BUILD_DIR/geometrize-lib-example"
qmake geometrize-lib-example.pro
make -j"$(nproc)"

mkdir -p "$TOOLS_DIR"
install -m 755 geometrize_lib_example "$TOOLS_DIR/geometrize_lib_example"
echo "Geometrize prêt : $TOOLS_DIR/geometrize_lib_example"
