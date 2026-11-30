#!/usr/bin/env python3
"""Build a camera-test monochrome clone pack for the E-M1 Mark III Art Filters.

  python3 tools/patch_art_clones.py IN.BIN OUT.BIN [--version 0x1800]

This starts only from the current official OM System firmware
(OLY_E_139_1600_0000_0000.BIN, SHA-256 4f9ea315...09aac), verifies every patch
site, writes a checksum-safe copy and never flashes anything. The older
1.5-based E1399999_Focus_Stack.BIN is deliberately rejected.

The pack adds four named entries in unused picture-mode variant slots. Every
clone uses a proven grain chain, so the result is monochrome; the tone curves
give them distinct looks.

  Tonalicious   Pop Art III      job 0x01030064  Grainy II curve, grain chain
  Silver Veil   Soft Focus II    job 0x01020065  Bleach Bypass I curve, grain chain
  Ink Wash      Gentle Sepia II  job 0x0102006c  Grainy I curve, grain chain
  Noir Grain    Grainy III       job 0x01030068  Dramatic Tone curve, grain chain

Stock tables are preserved. New curve/chain entries go into hash slots that
were zero, GUI lists are relocated into blob B's reference-free tail, and a
dispatch self-check refuses to build if any stock handler lookup changes.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olycompress  # noqa: E402
import olyfw  # noqa: E402
import patch_owner_title as ot  # noqa: E402

BASE = modcore.BASE
BLOB_B_OFF = modcore.BLOBS[1][0]
BLOB_B = modcore.BLOBS[1][1]
ALLOC = 0x612dcd17
REF_FREE_END = 0x612e0edc

SEC_CHAIN_TABLE = 0x6052dbb0
SEC_CHAIN_COUNT = 16
PRIM_CHAIN_TABLE = 0x6052dab0
PRIM_CHAIN_COUNT = 32
SEC_CHAIN_UPPER = 0x60384581
SEC_CHAIN_UPPER_STOCK = bytes.fromhex("fc c9 7b 00 02 01")   # 0x0102007b
SEC_CHAIN_UPPER_NEW = bytes.fromhex("fc c9 68 00 03 01")     # 0x01030068
SEC_CHAIN_HANDLER = 0x603845c1
PRIM_CHAIN_HANDLER = 0x6038497a
SEC_MISS_HANDLER = 0x60384927
PRIM_MISS_HANDLER = 0x60384ec7

CURVE_TABLE = 0x6053e22c
CURVE_COUNT = 128
CURVE_MISS_HANDLER = 0x603df38b

NAME_BASES = (0x60fb73c8, 0x60fb84a4, 0x60fb8eec,
              0x611d799c, 0x61238578, 0x612470f4)
NAME_LEN = 628
# 32 name records start at base+4; insert new names after them, before any
# setting rows or embedded descriptors. 0x60fb84a4's composite descriptor
# originally lives at base+0x184 and must move with the insertion.
NAME_INSERT = 4 + 32 * 12
COMPOSITE_DESC_OFF = 0x184
COMPOSITE_COUNT = 0x20
PM_DESCS = (0x611af718, 0x61206bc8, 0x6128837c)
PM_LEN = 648
PM_COND = 0x611ac538
NORMAL_PM = 0x6129f4a0
NORMAL_PM_LEN = 0x384
NORMAL_ROWS = 0x24
NORMAL_ROW_COUNT = 0x40
NORMAL_SUFFIX = NORMAL_ROWS + NORMAL_ROW_COUNT * 12
SCP_SMALL = 0x611ec718
SCP_LARGE = 0x611ec9a0
SCP_ICON_LEN = 648
SCP_MASTER = 0x611ef284
SCP_TEXT_DESC = 0x611ef038    # {list pointer, count}
SCP_TEXT = 0x611eb26c         # the 4 type-4 rows themselves
SCP_TEXT_HEAD = 0x611e78f4
SCP_TEXT_LEN = 48
SEL_MAP = 0x6129f8b4
SEL_MAP_COUNT = 42
SEL_MAP_SITE = 0x60eca3d8
SEL_BOUND_SITE = 0x60eca403
SEL_BOUND_STOCK = bytes.fromhex("af 2a")

# Each record is a dictionary. Values named sv/sid/pmv/scp match the stock
# name-list, language, Picture Mode and SCP value spaces. chain_table selects
# which of the two chain hash tables receives the entry; variant III keys are
# rejected by the primary table's range check and must use the secondary table.
CLONES = [
    dict(name="Tonalicious", code=0x64, variant=3,
         sv=0x005a000, sid=0xf1e, pmv=0x00000803, scp=0x00030008,
         curve=0x603df2ae, chain_table="sec", chain_resid=0x0001fffd,
         chain_handler=SEC_CHAIN_HANDLER,
         pmi=0x11da, si=0x115c, li=0x1136, bg=0x0149),
    dict(name="Silver Veil", code=0x65, variant=2,
         sv=0x005a001, sid=0xf1f, pmv=0x00000902, scp=0x00020009,
         curve=0x603df36e, chain_table="prim", chain_resid=0x0102005a,
         chain_handler=PRIM_CHAIN_HANDLER,
         pmi=0x11d3, si=0x1158, li=0x1132, bg=0x014a),
    dict(name="Ink Wash", code=0x6c, variant=2,
         sv=0x005a002, sid=0xf20, pmv=0x00001002, scp=0x00020010,
         curve=0x603df256, chain_table="prim", chain_resid=0x01020061,
         chain_handler=PRIM_CHAIN_HANDLER,
         pmi=0x11da, si=0x1165, li=0x113f, bg=0x015f),
    dict(name="Noir Grain", code=0x68, variant=3,
         sv=0x005a003, sid=0xf21, pmv=0x00000c03, scp=0x0003000c,
         curve=0x603df2c7, chain_table="sec", chain_resid=0x00020001,
         chain_handler=SEC_CHAIN_HANDLER,
         pmi=0x11bf, si=0x115c, li=0x1136, bg=0x0151),
]
N = len(CLONES)


def check(cond, msg):
    if not cond:
        sys.exit("patch_art_clones: " + msg)


def off(a):
    return a - BASE


def key_of(code, variant):
    """Full job key: 0x01 VV 00 MM."""
    return 0x01000000 | (variant << 16) | code


def table_at(main, address, count):
    return [tuple(struct.unpack_from("<II", main, off(address) + 8 * i))
            for i in range(count)]


def lookup(table, residual, count):
    """Compiler-style open addressing with zero as the miss sentinel."""
    i = residual & (count - 1)
    for _ in range(count):
        k, h = table[i]
        if k == residual:
            return h
        if k == 0:
            return None
        i = (i + 1) & (count - 1)
    return None


def chain_dispatch(sec, prim, key, upper):
    if 0x01010068 <= key <= upper:
        h = lookup(sec, (key - 0x01010067) & 0xffffffff, SEC_CHAIN_COUNT)
        if h is not None:
            return h
    return lookup(prim, (key - 11) & 0xffffffff, PRIM_CHAIN_COUNT)


def probe_slot(table, residual, count):
    i = residual & (count - 1)
    for _ in range(count):
        k = table[i][0]
        if k == residual:
            return i, True
        if k == 0:
            return i, False
        i = (i + 1) & (count - 1)
    return None, False


def free_slot(table, residual, count, miss_handler):
    i = residual & (count - 1)
    for _ in range(count):
        k, h = table[i]
        if k == 0:
            check(h == miss_handler,
                  "free slot %d has handler %#010x, not %#010x" %
                  (i, h, miss_handler))
            return i
        i = (i + 1) & (count - 1)
    sys.exit("patch_art_clones: no free hash slot for %#x" % residual)


def patch_main_tables(main):
    m = bytearray(main)
    before = {
        "curve": table_at(m, CURVE_TABLE, CURVE_COUNT),
        "sec": table_at(m, SEC_CHAIN_TABLE, SEC_CHAIN_COUNT),
        "prim": table_at(m, PRIM_CHAIN_TABLE, PRIM_CHAIN_COUNT),
    }

    check(bytes(m[off(SEC_CHAIN_UPPER):off(SEC_CHAIN_UPPER) + 6]) ==
          SEC_CHAIN_UPPER_STOCK, "secondary chain upper bound differs")
    m[off(SEC_CHAIN_UPPER):off(SEC_CHAIN_UPPER) + 6] = SEC_CHAIN_UPPER_NEW

    curve = list(before["curve"])
    sec = list(before["sec"])
    prim = list(before["prim"])

    for c in CLONES:
        key = key_of(c["code"], c["variant"])
        curve_resid = (key - 11) & 0xffffffff
        slot, found = probe_slot(curve, curve_resid, CURVE_COUNT)
        check(not found, "%s already has a tone-curve handler" % c["name"])
        at = free_slot(curve, curve_resid, CURVE_COUNT, CURVE_MISS_HANDLER)
        curve[at] = (curve_resid, c["curve"])
        print("  %-11s curve slot %3d key %#010x -> %#010x" %
              (c["name"], at, curve_resid, c["curve"]))

        if c["chain_table"] == "sec":
            table, count, miss = sec, SEC_CHAIN_COUNT, SEC_MISS_HANDLER
        elif c["chain_table"] == "prim":
            table, count, miss = prim, PRIM_CHAIN_COUNT, PRIM_MISS_HANDLER
        else:
            sys.exit("patch_art_clones: bad chain_table %r" % c["chain_table"])
        resid = c["chain_resid"] & 0xffffffff
        slot, found = probe_slot(table, resid, count)
        check(not found, "%s already has a chain handler" % c["name"])
        at = free_slot(table, resid, count, miss)
        table[at] = (resid, c["chain_handler"])
        print("  %-11s %s chain slot %3d key %#010x -> %#010x" %
              (c["name"], c["chain_table"], at, resid, c["chain_handler"]))

    # Leaving at least one zero slot in every table is mandatory: the firmware
    # uses zero as the miss sentinel and the secondary scan has no count limit.
    check(sum(1 for k, _h in sec if k == 0) >= 1, "secondary table has no miss slot")
    check(sum(1 for k, _h in prim if k == 0) >= 1, "primary table has no miss slot")
    check(sum(1 for k, _h in curve if k == 0) >= 1, "curve table has no miss slot")

    def write(table, address):
        for i, (k, h) in enumerate(table):
            struct.pack_into("<II", m, off(address) + 8 * i, k, h)

    write(curve, CURVE_TABLE)
    write(sec, SEC_CHAIN_TABLE)
    write(prim, PRIM_CHAIN_TABLE)

    after = {"curve": curve, "sec": sec, "prim": prim}
    allowed = {key_of(c["code"], c["variant"]) for c in CLONES}
    keys = {key_of(v, c) for v in range(4) for c in range(0x59, 0x80)}
    for tab, shift in ((before["curve"], 11), (after["curve"], 11),
                       (before["sec"], 0x01010067), (after["sec"], 0x01010067),
                       (before["prim"], 11), (after["prim"], 11)):
        for k, _h in tab:
            if k:
                keys.add((k + shift) & 0xffffffff)

    for key in sorted(keys):
        old_curve = lookup(before["curve"], (key - 11) & 0xffffffff, CURVE_COUNT)
        new_curve = lookup(after["curve"], (key - 11) & 0xffffffff, CURVE_COUNT)
        old_chain = chain_dispatch(before["sec"], before["prim"], key, 0x0102007b)
        new_chain = chain_dispatch(after["sec"], after["prim"], key, 0x01030068)
        if (old_curve, old_chain) != (new_curve, new_chain):
            check(key in allowed,
                  "stock dispatch changed for key %#010x: curve %s -> %s, "
                  "chain %s -> %s" % (key, old_curve, new_curve,
                                      old_chain, new_chain))

    for c in CLONES:
        key = key_of(c["code"], c["variant"])
        got = lookup(after["curve"], (key - 11) & 0xffffffff, CURVE_COUNT)
        check(got == c["curve"], "%s curve did not round-trip" % c["name"])
        got = chain_dispatch(after["sec"], after["prim"], key, 0x01030068)
        check(got == c["chain_handler"], "%s chain did not round-trip" % c["name"])

    print("  dispatch self-check: %d keys, %d intended changes, stock unchanged" %
          (len(keys), len(allowed)))
    return bytes(m)


class GuiAlloc:
    def __init__(self, gui):
        self.gui = gui
        self.a = ALLOC

    def take(self, n, align=4):
        self.a = (self.a + align - 1) & ~(align - 1)
        a = self.a
        check(a + n <= REF_FREE_END, "blob B allocation overflow at %#x" % a)
        self.a = a + n
        return a

    def put(self, a, data):
        o = a - BLOB_B
        self.gui[o:o + len(data)] = data


def rebase_copy(raw, old_base, new_base, old_len, split=None):
    """Rebase aligned u32 pointers from an old list into its relocated copy."""
    b = bytearray(raw)

    def conv(v):
        if not (old_base <= v < old_base + old_len):
            return v
        d = v - old_base
        if split and d >= split[0]:
            d += split[1]
        return new_base + d

    for i in range(0, len(b) - 3, 4):
        v = struct.unpack_from("<I", b, i)[0]
        nv = conv(v)
        if nv != v:
            struct.pack_into("<I", b, i, nv)
    return bytes(b)


def patch_gui(gui):
    alloc = GuiAlloc(gui)
    ranges = []       # (old base, new base, old length, insert offset, shift)

    def u32(a):
        return struct.unpack_from("<I", gui, a - BLOB_B)[0]

    def relocate(old, length, make_records, insert=None):
        """Copy a list and physically insert N records at INSERT.

        v2 appended the new rows after every list. That left them outside the
        first 32-name run, so the enumerators never saw them. Copying with a
        real insertion moves the following bytes and keeps the rows contiguous
        with the stock names.
        """
        raw = gui[old - BLOB_B:old - BLOB_B + length]
        check(len(raw) == length, "short read at %#x" % old)
        ins = length if insert is None else insert
        check(0 <= ins <= length, "bad insertion offset for %#x" % old)
        new = alloc.take(length + N * 12)
        recs = make_records(new)
        check(len(recs) == N * 12, "wrong record length for %#x" % old)
        data = bytearray(raw[:ins]) + recs + raw[ins:]

        # Rebase pointers inside the copied block. A pointer to an old offset
        # before the insertion stays put; one at/after it moves by the shift.
        for p in range(0, len(data) - 3, 4):
            v = struct.unpack_from("<I", data, p)[0]
            if old <= v < old + length:
                d = v - old
                if d >= ins:
                    d += N * 12
                struct.pack_into("<I", data, p, new + d)

        alloc.put(new, data)
        ranges.append((old, new, length, ins, N * 12))
        print("  GUI %#010x -> %#010x (+%d records at +%#x)" %
              (old, new, N, ins))
        return new

    # Six name lists: one type-4 record per clone, inserted after the 32
    # stock name rows. 0x60fb84a4 is composite; its descriptor count must
    # grow from 0x20 to 0x24 as well.
    name_maps = {}
    for base in NAME_BASES:
        new = relocate(
            base, NAME_LEN,
            lambda addr: b"".join(struct.pack("<IHHI", c["sv"], 4, c["sid"], addr)
                                  for c in CLONES),
            NAME_INSERT)
        name_maps[base] = new

    composite = name_maps[0x60fb84a4]
    comp_desc = composite + COMPOSITE_DESC_OFF + N * 12
    check(u32(comp_desc) == composite + 4,
          "composite name descriptor list pointer differs")
    check(u32(comp_desc + 4) == COMPOSITE_COUNT,
          "composite name descriptor count differs")
    struct.pack_into("<I", gui, comp_desc - BLOB_B + 4, COMPOSITE_COUNT + N)
    print("  GUI composite name count %#x -> %#x at %#010x" %
          (COMPOSITE_COUNT, COMPOSITE_COUNT + N, comp_desc + 4))

    # Three Live Control PM lists: one type-3 record per clone.
    pm_records = b"".join(struct.pack("<IHHI", c["pmv"], 3, c["pmi"], PM_COND)
                          for c in CLONES)
    for desc in PM_DESCS:
        sid, count = struct.unpack_from("<HH", gui, desc - BLOB_B)
        old = struct.unpack_from("<I", gui, desc - BLOB_B + 4)[0]
        check((sid, count) == (0x6f, 0x36),
              "PM descriptor %#x differs" % desc)
        relocate(old, PM_LEN, lambda addr, r=pm_records: r)
        struct.pack_into("<H", gui, desc - BLOB_B + 2, 0x36 + N)

    # Normal Picture Mode list: insert rows before the suffix sublists.
    new_normal = relocate(
        NORMAL_PM, NORMAL_PM_LEN,
        lambda addr: b"".join(struct.pack("<IHHI", c["pmv"], 3, c["pmi"], addr)
                              for c in CLONES),
        NORMAL_SUFFIX)
    struct.pack_into("<I", gui, 0x6129f83c - BLOB_B, ((0x40 + N) << 16) | 0)

    # SCP icon lists.
    small = bytearray(gui[SCP_SMALL - BLOB_B:SCP_SMALL - BLOB_B + SCP_ICON_LEN])
    large = bytearray(gui[SCP_LARGE - BLOB_B:SCP_LARGE - BLOB_B + SCP_ICON_LEN])
    icon_cond = struct.unpack_from("<I", small, 8)[0]
    check(icon_cond == SCP_TEXT_HEAD, "SCP icon cond differs")
    small_records = b"".join(struct.pack("<IHHI", c["scp"], 3, c["si"], icon_cond)
                             for c in CLONES)
    large_records = b"".join(struct.pack("<IHHI", c["scp"], 3, c["li"], icon_cond)
                             for c in CLONES)
    new_small = relocate(SCP_SMALL, SCP_ICON_LEN,
                         lambda addr, r=small_records: r)
    new_large = relocate(SCP_LARGE, SCP_ICON_LEN,
                         lambda addr, r=large_records: r)

    # SCP panel text list.
    text_records = b"".join(struct.pack("<IHHI", c["sv"], 4, c["sid"],
                                       SCP_TEXT_HEAD)
                            for c in CLONES)
    check(u32(SCP_TEXT_DESC) == SCP_TEXT,
          "SCP text descriptor list pointer differs")
    check(u32(SCP_TEXT_DESC + 4) == 4,
          "SCP text descriptor count differs")
    new_text = relocate(SCP_TEXT, SCP_TEXT_LEN,
                        lambda addr, r=text_records: r)

    # Relocate the selection map; the stock area ends exactly at an exception table.
    map_data = bytearray(gui[SEL_MAP - BLOB_B:SEL_MAP - BLOB_B + 8 * SEL_MAP_COUNT])
    map_data += b"".join(struct.pack("<II", c["pmv"], c["bg"]) for c in CLONES)
    new_map = alloc.take(len(map_data))
    alloc.put(new_map, map_data)
    ranges.append((SEL_MAP, new_map, 8 * SEL_MAP_COUNT, 8 * SEL_MAP_COUNT, 0))
    print("  GUI selection map %#010x -> %#010x (+%d pairs)" %
          (SEL_MAP, new_map, N))

    # Rebase every aligned pointer in blob B that still points into an old list.
    nref = 0
    for i in range(0, len(gui) - 3, 4):
        v = struct.unpack_from("<I", gui, i)[0]
        nv = v
        for old, new, length, ins, shift in ranges:
            if old <= v < old + length:
                d = v - old
                if d >= ins:
                    d += shift
                nv = new + d
                break
        if nv != v:
            struct.pack_into("<I", gui, i, nv)
            nref += 1
    check(nref >= 20, "only %d GUI pointers were rebased" % nref)

    # Counts and code immediates that are not plain list pointers.
    struct.pack_into("<IIIII", gui, SCP_MASTER - BLOB_B,
                     0x22, new_small, new_large, 54 + N, 0)
    struct.pack_into("<II", gui, SCP_TEXT_DESC - BLOB_B, new_text, 4 + N)
    struct.pack_into("<I", gui, SEL_MAP_SITE - BLOB_B + 2, new_map)
    check(bytes(gui[SEL_BOUND_SITE - BLOB_B:SEL_BOUND_SITE - BLOB_B + 2]) ==
          SEL_BOUND_STOCK, "selection-map loop bound differs")
    gui[SEL_BOUND_SITE - BLOB_B:SEL_BOUND_SITE - BLOB_B + 2] = \
        bytes([0xaf, 42 + N])

    # Static proof that every relocated copy has the four new rows where an
    # enumerator will find them: immediately after the 32 stock name records.
    for old, new in name_maps.items():
        for i, c in enumerate(CLONES):
            rec = struct.unpack_from("<IHHI", gui,
                                     new - BLOB_B + NAME_INSERT + 12 * i)
            check(rec == (c["sv"], 4, c["sid"], new),
                  "name row %d in %#010x copy did not round-trip" % (i, old))
    check(u32(comp_desc + 4) == COMPOSITE_COUNT + N,
          "composite name count did not round-trip (got %#x at %#010x)" %
          (u32(comp_desc + 4), comp_desc + 4))

    print("  GUI: %d pointers rebased, PM count %d, selection bound %d, "
          "alloc end %#x" % (nref, 0x36 + N, 42 + N, alloc.a))
    return bytes(gui), alloc.a


def patch_block1(blk1):
    d = bytearray(blk1)
    a, n = struct.unpack_from("<II", d, 16 * ot.SECTION)
    o = a - ot.B1_FLASH
    sec = d[o:o + n]
    tab_end = ot.TAB + 4 * ot.COUNT
    check(not (ot.RAM <= struct.unpack_from("<I", sec, ot.TAB - 4)[0] < ot.RAM + n),
          "language pointer table start differs")
    t = sec.find(ot.TRAILER.encode("utf-16le"))
    check(t > tab_end, "language trailer not found")
    t_end = t + len(ot.TRAILER.encode("utf-16le")) + 2
    used = []

    def allocate(raw):
        for lo, hi in ((tab_end, t), (t_end, n)):
            for at in range(lo + (lo & 1), hi - len(raw) + 1, 2):
                if any(at < b and a2 < at + len(raw) for a2, b in used):
                    continue
                if all(c == 0 for c in sec[at:at + len(raw)]):
                    sec[at:at + len(raw)] = raw
                    used.append((at, at + len(raw)))
                    return at
        sys.exit("patch_art_clones: no language space for %d bytes" % len(raw))

    for c in CLONES:
        p = struct.unpack_from("<I", sec, ot.TAB + 4 * c["sid"])[0]
        check(ot.string_at(sec, p) == "",
              "language sid %#x is not empty" % c["sid"])
        raw = c["name"].encode("utf-16le") + b"\0\0"
        at = allocate(raw)
        struct.pack_into("<I", sec, ot.TAB + 4 * c["sid"], ot.RAM + at)
        print("  language sid %#x = %r at section %#x" %
              (c["sid"], c["name"], at))

    for c in CLONES:
        p = struct.unpack_from("<I", sec, ot.TAB + 4 * c["sid"])[0]
        check(ot.string_at(sec, p) == c["name"],
              "language string %#x did not round-trip" % c["sid"])
    d[o:o + n] = sec
    return bytes(d)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1800

    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the current official OM System E-M1 III 1.6 firmware "
          "(%s); the 1.5 Focus_Stack file is no longer a supported base" %
          modcore.STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]

    print("Main block tables:")
    plains[0] = bytearray(patch_main_tables(plains[0]))

    print("Blob B GUI:")
    csz = struct.unpack_from("<I", plains[0], BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(plains[0], BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) ==
          bytes(plains[0][BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not recompress identically")
    gui, end = patch_gui(gui)

    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (modcore.BLOB_END - BASE) - (BLOB_B_OFF + 32),
          "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    plains[0][BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        plains[0][BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (csz - len(cg))
    struct.pack_into("<I", plains[0], BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(plains[0], BLOB_B_OFF) == bytes(gui),
          "blob B does not decode to the edited GUI")
    print("  blob B %#x -> %#x bytes, alloc end %#x" % (csz, len(cg), end))

    print("English language:")
    plains[1] = bytearray(patch_block1(plains[1]))

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again),
          "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(), ver))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
