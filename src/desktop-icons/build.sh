#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

CC="${CC:-gcc}"
mkdir -p build

# gtk-layer-shell de este empaquetado no instala un .pc; se agrega a mano.
"$CC" -O2 -Wall -Wextra -std=c11 \
    $(pkg-config --cflags gtk+-3.0) \
    desktop-icons.c \
    -o build/desktop-icons-instance \
    $(pkg-config --libs gtk+-3.0) \
    -I/usr/include/gtk-layer-shell \
    -lgtk-layer-shell

printf 'Compilado: %s\n' "$(pwd)/build/desktop-icons-instance"
