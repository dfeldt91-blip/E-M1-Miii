#!/usr/bin/env python3
"""Probe the physical keys and the key -> event -> GUI message chain (E-M1 Mark III 1.6).

  python3 tools/probe_keys.py FW.BIN [KEY ...]

FW.BIN must be an E-M1 Mark III 1.6 file (the tables below are checked against
the stock layout and a different build is refused). KEY names a physical key
(default: MENU DEL PLAY OK INFO UP DOWN LEFT RIGHT).

Everything printed is read from the image, all addresses are runtime addresses
of the main block with both olycompress blobs expanded:

  0x601cc3xx..   UI_IN's key matrix entries {u32 code, u8 type, u8 polarity, u16}
  0x60b7b6f0     raw key code -> EV id table {u32 code, u32 EV id}, 0-terminated
  0x60b08bb8     EV id -> name table {u32 id, u32 char*}, 420 entries
  0x611925fc     GUI sendEvent index -> message map {u32 index, u16 message, u16 0}
  0x612a....     GUI message id -> name table {u16 message, u16 0, u32 char*}

This is a read-only probe: it never writes FW.BIN.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOBS = ((0x7e1fe0, 0x60803000), (0xc4afe0, 0x60c6c000))   # (header offset, runtime address)
KEY_SCAN = (0x601cc300, 0x601cc700)
XLAT = 0x60b7b6f0
EV_NAMES = 0x60b08bb8
GUI_MAP = 0x611925fc
MSG_SCAN = (0x612a0000, 0x612ae000)
NAMES = {0x04: "OK", 0x05: "UP", 0x06: "DOWN", 0x07: "LEFT", 0x08: "RIGHT",
         0x84: "DEL", 0x87: "PLAY", 0x89: "MENU", 0x1205: "INFO", 0x120a: "REC",
         0x121c: "LLPSW", 0x1901: "MODE_DIAL", 0x2402: "MONITOR"}
DEFAULT_KEYS = ("MENU", "DEL", "PLAY", "OK", "INFO", "UP", "DOWN", "LEFT", "RIGHT")


def check(cond, msg):
    if not cond:
        sys.exit("cannot probe: " + msg)


def runtime_image(main):
    m = bytearray(main)
    for hdr, rt in BLOBS:
        g = olycompress.unpack(main, hdr)
        m[rt - BASE:rt - BASE + len(g)] = g
    return bytes(m)


def u16(img, a):
    return struct.unpack_from("<H", img, a - BASE)[0]


def u32(img, a):
    return struct.unpack_from("<I", img, a - BASE)[0]


def cstr(img, a):
    o = a - BASE
    check(0 <= o < len(img), "string pointer %#x is outside the image" % a)
    e = img.index(b"\0", o, o + 96)
    s = img[o:e]
    check(s and all(32 <= c < 127 for c in s), "no ASCII string at %#x" % a)
    return s.decode("ascii")


def key_entries(img):
    """The 8-byte UI_IN key entries, at the stride that finds every known key once."""
    known = {0x89, 0x84, 0x87, 0x04, 0x05, 0x06, 0x07, 0x08, 0x1205}
    best = None
    for res in range(8):
        ents, o = [], KEY_SCAN[0] + res
        while o + 8 <= KEY_SCAN[1]:
            code, ty, pol, pad = struct.unpack_from("<IBBH", img, o - BASE)
            if ty in (1, 2) and pol in (0, 1) and pad == 0:
                ents.append((o, code, ty, pol))
            o += 8
        found = {e[1] for e in ents}
        score = sum(1 for k in known if list(e[1] for e in ents).count(k) == 1)
        if best is None or score > best[0]:
            best = (score, ents)
    score, ents = best
    check(score == len(known), "key matrix not found (best stride finds %d of %d known keys)" % (score, len(known)))
    return ents


def xlat_entries(img):
    rows, o = [], XLAT
    while u32(img, o):
        rows.append((o, u32(img, o), u32(img, o + 4)))
        o += 8
    check(len(rows) > 100, "key -> EV table looks empty (%d rows)" % len(rows))
    return rows


def ev_names(img):
    ev, o = {}, EV_NAMES
    while True:
        i, p = u32(img, o), u32(img, o + 4)
        try:
            s = cstr(img, p)
        except SystemExit:
            break
        if not s.startswith("EV"):
            break
        ev[i] = s
        o += 8
    return ev


def gui_map(img):
    out, o, last = {}, GUI_MAP, -1
    while True:
        idx, msg, pad = struct.unpack_from("<IHH", img, o - BASE)
        if pad or idx != last + 1:
            break
        out[idx] = msg
        last = idx
        o += 8
    check(len(out) > 200, "GUI index map looks short (%d entries)" % len(out))
    return out


def msg_names(img):
    names = {}
    for o in range(MSG_SCAN[0], MSG_SCAN[1], 4):
        m, pad = struct.unpack_from("<HH", img, o - BASE)
        if pad:
            continue
        p = u32(img, o + 4)
        try:
            s = cstr(img, p)
        except SystemExit:
            continue
        if s.startswith("EVT") and m not in names:
            names[m] = s
    return names


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    fw = olyfw.read(argv[0])
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    img = runtime_image(blocks[0]["plain"])

    keys = key_entries(img)
    xlat = xlat_entries(img)
    ev = ev_names(img)
    gui = gui_map(img)
    msg = msg_names(img)
    by_code = {code: (a, ty, pol) for a, code, ty, pol in keys}
    xmap = {}
    for _, code, evid in xlat:
        xmap.setdefault(code, evid)
    index_of = {}
    for i, m in gui.items():
        index_of.setdefault(m, i)

    # the anchors every patch in this repo relies on
    check(ev.get(0x48) == "EV_PRESS_MENU_KEY" and ev.get(0x54) == "EV_PRESS_DEL_KEY",
          "EV ids differ from the 1.6 layout")
    check(gui.get(0x17) == 0x900e and gui.get(0x27) == 0x9016, "GUI index map differs from 1.6")
    check(msg.get(0x900e) == "EVT_KEY_MENU_ON" and msg.get(0x9016) == "EVT_KEY_DELETE_ON",
          "GUI message names differ from 1.6")

    print("key matrix entries (%#x..%#x):" % KEY_SCAN)
    for a, code, ty, pol in keys:
        print("  %#010x  code %#06x %-10s type %d polarity %d"
              % (a, code, NAMES.get(code, ""), ty, pol))

    want = argv[1:] or list(DEFAULT_KEYS)
    print("\nkey chain:")
    for name in want:
        code = next((c for c, n in NAMES.items() if n == name), None)
        if code is None:
            try:
                code = int(name, 0)
            except ValueError:
                sys.exit("unknown key %r" % name)
        check(code in by_code, "key %#x is not in the key matrix" % code)
        a, ty, pol = by_code[code]
        print("%s  code %#06x  (entry %#x, type %d, polarity %d)" % (NAMES.get(code, "?"), code, a, ty, pol))
        for what, raw in (("press", 0x02000000 | code), ("release", 0x02010000 | code)):
            evid = xmap.get(raw)
            check(evid is not None, "raw code %#x is not in the EV table" % raw)
            ename = ev.get(evid, "?")
            # GUI index that carries this EV's ON/OFF message, if the EV name has one
            gname = ename.replace("EV_", "EVT_", 1)
            gidx = index_of.get(next((m for m, n in msg.items() if n == gname), -1))
            print("  %-8s %#010x -> EV %#04x %-24s %s"
                  % (what, raw, evid, ename,
                     "" if gidx is None else "-> GUI index %#04x %s" % (gidx, gname)))

    print("\nMENU / DEL GUI messages:")
    for m in (0x900e, 0x900f, 0x9016, 0x9017):
        print("  %#06x %-20s index %#04x" % (m, msg.get(m, "?"), index_of.get(m, -1)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
