#!/usr/bin/env python3
"""Per-effect module toggles for the built-in Art Filters (E-M1 Mark III 1.6).

Each effect is a group of processing-chain modules. Disabling one re-points
the documented module immediates at the chain end marker 0x603843b0, so the
filter keeps its tone/colour but loses that effect pass.

The patch sites are the camera-test sites from docs/ART_FILTER_CHAIN.md.
Every site is verified against its stock 16-bit immediate before writing;
nothing is patched if the firmware does not match. These are experimental:
0x603843b0 performs slot cleanup and is not a proven no-op, so each toggle
needs a camera test.

Only the main block is touched (runtime base 0x60021020).
"""
import struct

BASE = 0x60021020
END_MARKER = 0x603843b0

# effect id -> metadata + {site address: stock module address}
EFFECTS = {
    "watercolor_passes": {
        "label": "Watercolor passes",
        "targets": "Watercolor I/II",
        "summary": "Removes the four Watercolor texture passes; tone and colour remain.",
        "sites": {
            0x60384c80: 0x60387606,
            0x60384c8d: 0x60387716,
            0x60384ca5: 0x6038781d,
            0x60384cb9: 0x60387978,
        },
    },
    "diorama_blur": {
        "label": "Diorama blur",
        "targets": "Diorama I/II",
        "summary": "Keeps Diorama's tone/colour but removes its miniature blur passes.",
        "sites": {
            0x60384a78: 0x6038619b,
            0x60384aa2: 0x6038605d,
        },
    },
    "instant_film_texture": {
        "label": "Instant Film texture",
        "targets": "Instant Film",
        "summary": "Removes Instant Film's texture/finisher passes.",
        "sites": {
            0x60384e0a: 0x60387a4c,
            0x60384e5d: 0x60387c2a,
            0x60384e8b: 0x60387c2a,
            0x60384ea6: 0x603870db,
        },
    },
    "key_line_passes": {
        "label": "Key Line extraction",
        "targets": "Key Line I/II",
        "summary": "Removes Key Line's line/fill/combine passes.",
        "sites": {
            0x6038482c: 0x60386a81,
            0x6038483b: 0x60386e97,
            0x60384c04: 0x6038685b,
            0x60384c1f: 0x6038696b,
            0x60384c37: 0x60386bab,
            0x60384c4b: 0x60386d06,
        },
    },
    "dramatic_tone_passes": {
        "label": "Dramatic Tone passes",
        "targets": "Dramatic Tone I/II",
        "summary": "Removes Dramatic Tone's staging/main/callback passes.",
        "sites": {
            0x6038469f: 0x6038621c,
            0x603846b7: 0x60386283,
            0x603846fa: 0x6038639c,
        },
    },
    "vintage_pass": {
        "label": "Vintage pass",
        "targets": "Vintage I/II/III",
        "summary": "Removes the Vintage final pass.",
        "sites": {
            0x60384d68: 0x60388596,
        },
    },
    "bleach_bypass_1_pass": {
        "label": "Bleach Bypass I pass",
        "targets": "Bleach Bypass I",
        "summary": "Removes Bleach Bypass I's pass installer.",
        "sites": {
            0x603848aa: 0x60385dbe,
        },
    },
    "pop_art_effect_pass": {
        "label": "Pop Art effect pass",
        "targets": "Pop Art I/II (and other users of the pass)",
        "summary": "Removes the Pop Art / Diorama setup and Pop Art / Cross setup passes.",
        "sites": {
            0x6038485d: 0x60386fc2,
            0x60384887: 0x60387254,
            0x60384cc9: 0x60386fc2,
        },
    },
    "frame_vignette": {
        "label": "Frame / vignette",
        "targets": "every framed Art Filter",
        "summary": "Removes the frame/vignette ISP stage from the art chain.",
        "sites": {
            0x6038b6a0: 0x6038b70d,
        },
    },
}

# Shown in the UI: real requests that are not decoded yet.
NOT_DECODED = [
    ("Sharpness", "the Art Filter sharpness stage is not located"),
    ("Shading strength", "the frame/vignette path is decoded, but no strength control is mapped"),
    ("Soft Focus softness", "the 3x3 blur generator is proven, but not tied to a named filter"),
]


def off(address):
    return address - BASE


def sites_for(effects):
    """Merge the patch sites of every effect that is turned off.

    effects maps effect id -> bool (True = stock effect kept)."""
    merged = {}
    for eid, enabled in effects.items():
        if enabled:
            continue
        meta = EFFECTS.get(eid)
        if meta is None:
            raise ValueError("unknown effect %r" % eid)
        for address, module in meta["sites"].items():
            merged.setdefault(address, set()).add(module)
    return merged


def apply_effects(main, effects):
    """Return a patched copy of the main block. effects: id -> bool."""
    merged = sites_for(effects)
    block = bytearray(main)
    for address in sorted(merged):
        expected = merged[address]
        got = struct.unpack_from("<H", block, off(address) + 2)[0]
        if got == END_MARKER & 0xffff:
            continue  # already disabled by another toggle
        if got not in {m & 0xffff for m in expected}:
            raise ValueError(
                "effect site %#x holds %#06x, expected %s - refusing to patch"
                % (address, got, " or ".join("%#06x" % (m & 0xffff) for m in sorted(expected))))
        struct.pack_into("<H", block, off(address) + 2, END_MARKER & 0xffff)
    return bytes(block)


def verify_effects(main, effects):
    """List (effect label, site) pairs that are not disabled in main."""
    bad = []
    for eid, enabled in effects.items():
        if enabled:
            continue
        meta = EFFECTS.get(eid)
        if meta is None:
            bad.append((eid, "unknown effect"))
            continue
        for address in meta["sites"]:
            got = struct.unpack_from("<H", main, off(address) + 2)[0]
            if got != END_MARKER & 0xffff:
                bad.append((meta["label"], "%#x holds %#06x" % (address, got)))
    return bad
