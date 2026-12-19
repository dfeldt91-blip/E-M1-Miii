#!/bin/sh
# Run the E-M1 Mark III emulator with the joystick_magnify mod.
# It opens the Center Button option, selects Magnify, leaves the menu, presses
# the joystick center and saves the enlarged live-view frame as a PNG.
set -e
NODE_DIR=${NODE_DIR:-/Users/daniel/.local/opt/node22/bin}
EMU_DIR=${EMU_DIR:-/Users/daniel/om-emu}
REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$REPO_DIR/emu_out}
mkdir -p "$OUT"
cd "$EMU_DIR"
PATH="$NODE_DIR:$PATH" node emu/bin/session.mjs --model E139 \
  --patch "$REPO_DIR/builder/mods.json#joystick_magnify" \
  --out "$OUT" \
  'wait:2000 call:0x601312bc:stop=0x601312d9 menu down down down down right down down down down right down ok wait:400 down wait:300 down wait:300 down wait:300 ok wait:600 menu wait:400 menu wait:400 js_press wait:900 read:0x61b04300:4 shot:final-magnify.png'
echo "screenshot: $OUT/final-magnify.png"
