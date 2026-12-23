#!/bin/sh
# Refaz as imagens de assets/tv_commercial (cerca de 15 minutos em dois núcleos). Precisa de gcc e do OpenCV do Python.
set -e
here="$(cd "$(dirname "$0")" && pwd)"; work="$(mktemp -d)"
for name in cart plate; do gcc -O3 -march=native -ffast-math -o "$work/$name" "$here/$name.c" -lm -lpthread; done
"$work/plate" 1 1440 270 700 "$work/P1.bin" 11
"$work/plate" 2 1920 1080 260 "$work/P2.bin" 0
for layer in 1 2; do "$work/cart" $layer 1700 1300 320 "$work/C$layer.bin" 14 13; done
"$work/cart" 3 1700 1300 260 "$work/C3.bin" 14 13
python3 "$here/pack.py" "$work" plate cart
