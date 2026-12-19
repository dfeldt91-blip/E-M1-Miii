#!/usr/bin/env python3
"""Probe the Picture Profile grain path (E-M1 Mark III, firmware 1.6).

  python3 tools/probe_grain_profile.py STOCK.BIN

STOCK.BIN is the official 1.6 firmware (OLY_E_139_1600_0000_0000.BIN).
Read-only: prints a report, writes nothing.

The report covers:

  - the grain-family settings in the name table (Monochrome Profile granular /
    level / shading, per set and active) with validator type, property and
    component entries;
  - every snapshot field writer for +26118 (mono level), +26119 (grain) and
    +26120 (shading): which property key fills each field, per builder;
  - the image-parameter consumer gate that copies the three fields into the
    imgpro parameter block (+5550..+5552) only for picture-mode type 12;
  - the hidden SCP Film Grain item (id 0x3e) in the first SCP table: its icon
    and label lists, the English strings, and the fact that no setting binds
    to it;
  - the 37-record setting->SCP map: no grain-family setting is in it.

See docs/GRAIN_PICTURE_PROFILES.md.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import mn103  # noqa: E402

import olyfw  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
BLOB_B = 0x60c6c000
NAME_TAB, NAME_STRIDE = 0x20403f0, 52
REC, REC_N, REC_STRIDE = 0x604da438, 0x58e, 20
COMP_TAB, COMP_N, COMP_STRIDE, COMP_END = 0x60469774, 144, 34, 0xc80
PROP_MAP = 0x604e4d90
# Language block: section 8 of block 1, English UTF-16 strings.
B1_FLASH, LANG_SECTION, LANG_TAB, LANG_COUNT, LANG_RAM = 0x42400000, 8, 0x32c9c, 3929, 0xa402b560
# First SCP table (icon/text pickers): 81 rows of 0x34 bytes, id at +0.
SCP_ROWS, SCP_ROWS_N, SCP_ROW_STRIDE = 0x611eeb9c, 0x51, 0x34
SCP_ROW_GRAIN = 0x611ef048          # row id 0x3e = Film Grain
# 37-record setting -> SCP map, 16-byte records {key, pair, index, value}.
SCP_MAP, SCP_MAP_N = 0x611c22b8, 37
PROP_GET = 0x6005fa9c

GRAIN_SETTINGS = [0x3ce, 0x3cf, 0x3d0, 0x3d1, 0x3d8, 0x3d9, 0x3da, 0x3db,
                  0x3dc, 0x3dd, 0x3de, 0x3df]
# Snapshot +26118..+26120 field index (byte offset in the snapshot struct).
FIELD_LEVEL, FIELD_GRAIN, FIELD_SHADE = 26118, 26119, 26120


def read_names(block2):
    names = {}
    for i in range(4000):
        off = NAME_TAB + i * NAME_STRIDE
        if off + NAME_STRIDE > len(block2):
            break
        s = block2[off:off + NAME_STRIDE].split(b"\0")[0]
        if s:
            names[i] = s.decode("ascii", "ignore")
    return names


def read_records(main):
    recs = {}
    for i in range(REC_N):
        off = REC - BASE + i * REC_STRIDE
        sid, attr, l1, l2, n, elem, _x, typ, _y = struct.unpack_from("<HHIIHHBBH", main, off)
        recs[sid] = dict(attr=attr, list1=l1, list2=l2, bytes=n, elem=elem, type=typ)
    return recs


def read_components(main):
    out = {}
    for k in range(COMP_N):
        off = COMP_TAB - BASE + k * COMP_STRIDE
        sid = struct.unpack_from("<H", main, off)[0]
        comps = []
        for j in range(16):
            c = struct.unpack_from("<H", main, off + 2 + 2 * j)[0]
            if c == COMP_END:
                break
            comps.append(c)
        out[sid] = comps
    return out


def language_section(block1):
    a, n = struct.unpack_from("<II", block1, 16 * LANG_SECTION)
    return block1[a - B1_FLASH:a - B1_FLASH + n]


def string_table(block1):
    sec = language_section(block1)

    def text(sid):
        if sid >= LANG_COUNT:
            return None
        ptr = struct.unpack_from("<I", sec, LANG_TAB + 4 * sid)[0]
        off = ptr - LANG_RAM
        if off < 0 or off >= len(sec):
            return None
        end = off
        while end + 1 < len(sec) and sec[end:end + 2] != b"\0\0":
            end += 2
        return sec[off:end].decode("utf-16le", "replace")
    return text


def decode_range(rt, start, end):
    """Linear MN103 sweep of [START, END): yields (pc, raw, text, info)."""
    off, pc = start - BASE, start
    while pc < end:
        d = mn103.decode(rt, off, pc)
        if d is None:
            yield pc, rt[off:off + 1], None, None
            off += 1
            pc += 1
            continue
        size, text, info = d
        yield pc, rt[off:off + size], text, info
        off += size
        pc += size


def snapshot_writers(rt, start, end):
    """Find `MOV key,d0 ; ... CALL 0x6005fa9c ... ; MOVxx d0,(field,aN)` runs."""
    pending = None
    last_key = None
    out = []
    for pc, raw, text, info in decode_range(rt, start, end):
        if text is None:
            continue
        if text.startswith("MOV 0x") and text.endswith(",d0"):
            pending = int(text.split()[1].split(",")[0], 16)
        elif info and info.get("target") == PROP_GET:
            last_key = pending
            pending = None
        elif last_key is not None and text.startswith(("MOVBU d0,(", "MOVHU d0,(", "MOV d0,(")):
            disp = int(text.split("(")[1].split(",")[0])
            out.append((pc, last_key, disp, text))
            last_key = None
    return out


def scp_row(gui, addr):
    """One 0x34-byte row: {id, listA, listB, n, ...} plus extra {list, n} pairs."""
    w = struct.unpack_from("<13I", gui, addr - BLOB_B)
    row = dict(id=w[0], lists=[(w[1], w[3]), (w[2], w[3])], tail=[])
    rest = w[4:]
    for k in range(len(rest) - 1):
        # extra lists are not uniformly aligned: accept any {blob pointer, small count} pair
        if BLOB_B <= rest[k] < 0x612f1000 and 1 <= rest[k + 1] <= 0x200 \
                and (rest[k], rest[k + 1]) not in row["tail"]:
            row["tail"].append((rest[k], rest[k + 1]))
    return row


def dump_list(gui, addr, n, text):
    print("    %#x (%d entries)" % (addr, n))
    for k in range(n):
        val, typ, field, cond = struct.unpack_from("<IHHI", gui, addr - BLOB_B + 12 * k)
        label = text(field) if typ == 4 else ""
        print("      %d: value %#x type %d field %#x cond %#x%s"
              % (k, val, typ, field, cond, ("  %r" % label) if label else ""))


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 1
    fw = olyfw.read(argv[0])
    blocks = olyfw.unpack_blocks(fw)
    main_block = blocks[0]["plain"]
    rt = modcore.runtime_image(main_block)
    gui = rt[BLOB_B - BASE:]
    names = read_names(blocks[2]["plain"])
    recs = read_records(main_block)
    comps = read_components(main_block)
    text = string_table(blocks[1]["plain"])

    def name(sid):
        return names.get(sid, "?")

    print("== Grain-family settings")
    print("%-8s %-44s %-28s %-12s %s" % ("sid", "name", "validator", "property", "components"))
    for sid in GRAIN_SETTINGS:
        r = recs.get(sid)
        rtxt = "-"
        if r:
            rtxt = "type %d, %dB, %dx%d" % (r["type"], r["bytes"],
                                           r["bytes"] // max(r["elem"], 1), r["elem"])
        p, i = struct.unpack_from("<HH", rt, PROP_MAP - BASE + 4 * sid)
        ptxt = ("%#06x/%d" % (p, i)) if p else "-"
        ctxt = ", ".join("%#x %s" % (c, name(c)) for c in comps.get(sid, [])) or "-"
        print("%#08x %-44s %-28s %-12s %s" % (sid, name(sid), rtxt, ptxt, ctxt))

    print("\n== Validator value lists")
    for sid in (0x3cf, 0x3d0, 0x3d1, 0x3d8, 0x3dc):
        r = recs.get(sid)
        if not r:
            continue
        vals = []
        for k in range(r["bytes"] // max(r["elem"], 1)):
            if r["type"] == 2:
                vals.append(struct.unpack_from("<b", rt, r["list1"] - BASE + k)[0])
            elif r["type"] == 5:
                vals.append(struct.unpack_from("<H", rt, r["list1"] - BASE + 2 * k)[0])
            else:
                vals.append(rt[r["list1"] - BASE + k])
        print("  %#06x %-40s [%s]" % (sid, name(sid), ", ".join(str(v) for v in vals)))

    print("\n== Snapshot fields +26118 level / +26119 grain / +26120 shading")
    builders = [(0x602c3300, 0x602c33b0, "still snapshot"),
                (0x6147cf80, 0x6147d040, "profile snapshot"),
                (0x6147e150, 0x6147e210, "per-set profile snapshot"),
                (0x6147f460, 0x6147f4d0, "second profile snapshot")]
    for start, end, label in builders:
        rows = [r for r in snapshot_writers(rt, start, end) if r[2] in
                (FIELD_LEVEL, FIELD_GRAIN, FIELD_SHADE)]
        if not rows:
            continue
        print("  %s (%#x..%#x)" % (label, start, end))
        for pc, key, disp, ins in rows:
            what = {FIELD_LEVEL: "mono level", FIELD_GRAIN: "grain", FIELD_SHADE: "shading"}[disp]
            print("    %#x  property %#06x -> +%d (%s)  [%s]" % (pc, key, disp, what, ins))

    print("\n== Image-parameter consumer (imgpro builder)")
    for pc, raw, ins, info in decode_range(rt, 0x60419140, 0x604191a0):
        if ins:
            print("  %08x  %-20s %s" % (pc, raw.hex(" "), ins))

    print("\n== Hidden SCP Film Grain item (first SCP table, id 0x3e)")
    row = scp_row(gui, SCP_ROW_GRAIN)
    print("  row %#x: id %#x" % (SCP_ROW_GRAIN, row["id"]))
    for lst, n in row["lists"] + row["tail"]:
        dump_list(gui, lst, n, text)
    print("  labels: title %r" % text(0xad4))
    for sid in (0xad5, 0xad6, 0xad7, 0xad8):
        print("          %#06x %r" % (sid, text(sid)))

    print("\n== Setting -> SCP map (%d records)" % SCP_MAP_N)
    grain_keys = []
    for k in range(SCP_MAP_N):
        key, pair, idx, val = struct.unpack_from("<IIII", gui, SCP_MAP - BLOB_B + 16 * k)
        sid = key & 0xffff
        if sid in GRAIN_SETTINGS or sid in (0x386, 0x3c7):
            grain_keys.append((k, key, pair, idx, val))
    if grain_keys:
        for k, key, pair, idx, val in grain_keys:
            print("  record %d: key %#x %s pair %#x index %#x value %#x"
                  % (k, key, name(key & 0xffff), pair, idx, val))
    else:
        print("  (no grain-family setting)")

    print("\n== Summary")
    print("  grain setting: 0x3ce MODE_MONOCHROME_CREATOR_GRANULAR (property 0xf769),"
          " per set 0x3cf-0x3d1 (property 0xf779[0..2])")
    print("  snapshot +26119 is filled for every picture mode, but the imgpro builder"
          " copies it only when the picture-mode type is 12")
    print("  SCP item 0x3e is fully defined (icons + Off/Low/Medium/High labels) but no"
          " setting->SCP record binds it to a setting")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
