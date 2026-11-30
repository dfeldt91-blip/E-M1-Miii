#!/usr/bin/env python3
"""patch_seven_custom_slots_v3700.py - per-slot base-look reader fix.

  python3 tools/patch_seven_custom_slots_v3700.py IN.BIN OUT.BIN [--report]

E-M1 Mark III official 1.6 only. Input must be
`OLY_E_139_1600_0000_0000.BIN` with SHA-256
4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac.

This build keeps everything from camera-tested `0x3600`: the full Custom detail
route, Probe A's seven `{pipeline 6, filter i}` compounds, the canonical
getter/setter SID bank, and the six repointed effect-SID rows. `0x3600` boots
and keeps SCP settings per slot, but changing one six-look picker still changes
every slot because three base-look readers call the stock `0xd3` getter through
a singleton vtable and bypass the canonical hook.

The new layer adds narrow banked read stubs at:

  0x60df498f  Custom base-look SCP selector
  0x60df786d  Custom generic-setting remap
  0x60e079c3  Custom detail SCP actuator

Each site's five-byte `MOV 0xd3,d0 ; CALLS (a2)` sequence is replaced by a
five-byte JMP to a hand-assembled stub. The stub saves live address registers,
reads pipeline `0x6f` and filter `0x6af` through the unpatched getter, maps
logical `0xd3` through the same u16 bank at `0x600d8800`, restores registers,
and jumps back to the original `CALLS (a2)`.

The bank remains:

  filter 0 (GUI 7) -> 0x0136, filter 1 (GUI 0) -> 0x0137,
  filter 2 (GUI 1) -> 0x0138, filter 3 (GUI 2) -> 0x0139,
  filter 4 (GUI 5) -> 0x013a, filter 5 (GUI 3) -> 0x013b,
  filter 6 (GUI 6) -> 0x00d3 (stock Custom).

The `0x2b00` seed-8 change is NOT applied. No new main-menu slot or Art Filter
slot is added, and no literal EXIF patch is made. The user alone flashes and
tests; this tool only writes a file.

Version is a fresh, unused label: 0x3700.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_probe_a_seven_compounds as probe_a  # noqa: E402
import patch_seven_custom_slots_v2b00 as hook  # noqa: E402
import patch_seven_custom_slots_v3200 as synth  # noqa: E402
import patch_seven_custom_slots_v3300 as full  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, LIST, ELEM, off, off_b, check,
)

BASE_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
VERSION = 0x3700

# Indexed by the 0x6af filter component. This is the per-slot identity field
# that remains stable across all seven Probe A compounds; the raw 0x6f getter
# returns pipeline 6 for every slot and cannot select the bank.
BANK_VALUES = [0x0136, 0x0137, 0x0138, 0x0139, 0x013A, 0x013B, 0x00D3, 0x00D3]
CONSUMED_VERSIONS = frozenset((
    0x2500, 0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x2B00,
    0x2C00, 0x2D00, 0x2E00, 0x2F00, 0x3000, 0x3100, 0x3200,
    0x3300, 0x3400, 0x3401, 0x3402, 0x3403, 0x3500, 0x3600,
))

# Direct singleton getter sites that bypass the canonical hook. Each entry is
# (site, stock five bytes, stub base, return address). The stubs fit in the
# verified 0xff padding before the canonical getter stub at 0x600d8900.
DIRECT_SID_SITES = [
    (0x60DF498F, bytes.fromhex("2cd300f0f2"), 0x600D8810, 0x60DF4992),
    (0x60DF786D, bytes.fromhex("2cd300f0f2"), 0x600D8860, 0x60DF7870),
    (0x60E079C3, bytes.fromhex("2cd300f0f2"), 0x600D88B0, 0x60E079C6),
]


def patch_bank(m):
    area = hook.off(hook.BANK)
    check(set(m[area:area + 2 * len(BANK_VALUES)]) == {0xFF},
          "SID bank area is not free 0xff padding")
    data = struct.pack("<%dH" % len(BANK_VALUES), *BANK_VALUES)
    m[area:area + len(data)] = data
    print("  bank %#x: %s" % (hook.BANK, [hex(x) for x in BANK_VALUES]))
    return m


def _make_direct_stub(base, return_addr):
    """Bank logical SID 0xd3 for a direct singleton vtable getter call.

    On entry `a1` is the getter's out pointer, `a2` is the vtable getter, and
    `a3` may be live at the caller. The original getter calls only need `d0`,
    so save the three live address registers on our own stack frame. The stub
    returns to the stock `CALLS (a2)` instruction, with `d0` holding the banked
    SID for that call.
    """
    stub = hook.Stub(base)
    stub.add("ADD imm8,SP", imms={"imm8": -12})
    stub.add("MOV Am,(d8,SP)", {"Am": 1}, {"d8": 8})
    stub.add("MOV Am,(d8,SP)", {"Am": 2}, {"d8": 4})
    stub.add("MOV Am,(d8,SP)", {"Am": 3}, {"d8": 0})
    # The raw 0x6f getter returns pipeline 6 for every Probe A slot.
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x006F})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 6})
    stub.add("BNE (d8,PC)", target="fallback")
    # 0x6af is the distinct per-slot filter component: 0..6.
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x06AF})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 7})
    stub.add("BHI (d8,PC)", target="fallback")
    # u16 bank: byte offset is filter * 2.
    stub.add("ADD Dm,Dn", {"Dm": 0, "Dn": 0})
    stub.add("MOV Dm,An", {"Dm": 0, "An": 0})
    stub.add("ADD imm32,An", {"An": 0}, {"imm32": hook.BANK})
    stub.add("MOVHU (Am),Dn", {"Am": 0, "Dn": 0})
    stub.add("BRA (d8,PC)", target="done")
    stub.label("fallback")
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x00D3})
    stub.label("done")
    stub.add("MOV (d8,SP),An", {"An": 3}, {"d8": 0})
    stub.add("MOV (d8,SP),An", {"An": 2}, {"d8": 4})
    stub.add("MOV (d8,SP),An", {"An": 1}, {"d8": 8})
    stub.add("ADD imm8,SP", imms={"imm8": 12})
    stub.add("JMP label", imms={"d32": 0}, target=return_addr)
    return stub.assemble("direct-SID banker")


def patch_direct_stubs(m):
    for site, stock, base, return_addr in DIRECT_SID_SITES:
        code = _make_direct_stub(base, return_addr)
        at = hook.off(base)
        check(set(m[at:at + len(code)]) == {0xFF},
              "direct-SID stub area %#x is not free 0xff padding" % base)
        m[at:at + len(code)] = code
        print("  direct-SID stub %#x for %#x: %d bytes"
              % (base, site, len(code)))
    return m


def _make_stub(base, fast, nonfast, description):
    """Getter/setter stub: SID 0xd3 -> bank[filter] when pipeline is Custom."""
    stub = hook.Stub(base)
    stub.add("MOV imm16,Dn", {"Dn": 1}, {"imm16": 0x00D3})
    stub.add("CMP Dm,Dn", {"Dm": 1, "Dn": 2})
    stub.add("BNE (d8,PC)", target="done")
    # The raw 0x6f accessor reports pipeline 6 for every Probe A slot.
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x006F})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 6})
    stub.add("BNE (d8,PC)", target="fallback")
    # 0x6af is the distinct per-slot filter component: 0..6.
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x06AF})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 7})
    stub.add("BHI (d8,PC)", target="fallback")
    # The bank is an array of u16 words, so the byte offset is filter * 2.
    stub.add("ADD Dm,Dn", {"Dm": 0, "Dn": 0})
    stub.add("MOV Dm,An", {"Dm": 0, "An": 0})
    stub.add("ADD imm32,An", {"An": 0}, {"imm32": hook.BANK})
    stub.add("MOVHU (Am),Dn", {"Am": 0, "Dn": 2})
    stub.add("BRA (d8,PC)", target="done")
    stub.label("fallback")
    stub.add("MOV imm16,Dn", {"Dn": 2}, {"imm16": 0x00D3})
    stub.label("done")
    stub.add("MOV imm16,Dn", {"Dn": 1}, {"imm16": 0x1770})
    stub.add("CMP Dm,Dn", {"Dm": 1, "Dn": 2})
    stub.add("BLT (d8,PC)", target="nonfast")
    stub.add("CMP Dm,Dn", {"Dm": 1, "Dn": 2})
    stub.add("BGT (d8,PC)", target="nonfast")
    stub.add("JMP label", imms={"d32": 0}, target=fast)
    stub.label("nonfast")
    stub.add("JMP label", imms={"d32": 0}, target=nonfast)
    return stub.assemble(description)


def patch_hooks(m):
    for site, stock, description in (
            (hook.GET_PATCH, hook.STOCK_GET_COMPARE, "getter"),
            (hook.SET_PATCH, hook.STOCK_SET_COMPARE, "setter")):
        at = hook.off(site)
        check(bytes(m[at:at + len(stock)]) == stock,
              "%s patch site does not match stock compare sequence" % description)

    get_code = _make_stub(hook.GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(hook.SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    for addr, code, description in ((hook.GET_STUB, get_code, "getter"),
                                    (hook.SET_STUB, set_code, "setter")):
        at = hook.off(addr)
        check(set(m[at:at + len(code)]) == {0xFF},
              "%s stub area is not free 0xff padding" % description)
        m[at:at + len(code)] = code
        print("  %s stub %#x: %d bytes" % (description, addr, len(code)))

    get_hook = hook._hook_bytes(hook.GET_PATCH, hook.GET_STUB,
                                hook.STOCK_GET_COMPARE)
    set_hook = hook._hook_bytes(hook.SET_PATCH, hook.SET_STUB,
                                hook.STOCK_SET_COMPARE)
    m[hook.off(hook.GET_PATCH):hook.off(hook.GET_PATCH) + len(get_hook)] = get_hook
    m[hook.off(hook.SET_PATCH):hook.off(hook.SET_PATCH) + len(set_hook)] = set_hook
    print("  getter hook %#x -> %#x; setter hook %#x -> %#x"
          % (hook.GET_PATCH, hook.GET_STUB, hook.SET_PATCH, hook.SET_STUB))
    return m


def _detail_expected_diff(stock_gui):
    """Return every u32 offset the full Custom template must change."""
    expected = set()
    for addr, stock_source, stock_handler, did in full.DETAIL_DESCRIPTORS:
        fields = struct.unpack_from("<6I", stock_gui, off_b(addr))
        check(fields[0] == did and fields[2] == stock_source
              and fields[4] == stock_handler,
              "unexpected stock full-Custom descriptor at %#x" % addr)
        for a, new in ((addr + 8, full.CUSTOM_SOURCE),
                       (addr + 16, full.CUSTOM_HANDLER)):
            if struct.unpack_from("<I", stock_gui, off_b(a))[0] != new:
                expected.add(off_b(a))
    for src in full.PROTOTYPE_SOURCES:
        base = full.PROTOTYPE_BASE + full.PROTOTYPE_STRIDE * (src - 0x5)
        nxt = base + full.PROTOTYPE_STRIDE
        got = (
            struct.unpack_from("<I", stock_gui, off_b(base + 0x18))[0],
            struct.unpack_from("<I", stock_gui, off_b(base + 0x1C))[0],
            struct.unpack_from("<I", stock_gui, off_b(base + 0x20))[0],
            struct.unpack_from("<I", stock_gui, off_b(nxt + 0x00))[0],
            struct.unpack_from("<I", stock_gui, off_b(nxt + 0x04))[0],
        )
        check(got == full.EXPECTED_PROTOTYPES[src],
              "unexpected stock prototype at source %#x" % src)
        for a, new in ((base + 0x18, full.CUSTOM_BUILDER_KEY),
                       (base + 0x1C, full.CUSTOM_DETAIL_PTR),
                       (base + 0x20, full.CUSTOM_ROW_COUNT),
                       (nxt + 0x00, full.CUSTOM_EXT_PTR),
                       (nxt + 0x04, full.CUSTOM_EXT_COUNT)):
            if struct.unpack_from("<I", stock_gui, off_b(a))[0] != new:
                expected.add(off_b(a))
    return expected


def patch_effect_rows(gui):
    """Repoint the six physical effect SIDs to the Custom six-look picker."""
    before = bytes(gui)
    expected = set()
    for addr, sid in hook.EFFECT_ROWS:
        at = off_b(addr)
        row = bytes(gui[at:at + 36])
        check(struct.unpack_from("<I", row, 0)[0] == sid,
              "descriptor row %#x has the wrong SID" % addr)
        check(row[4:6] == b"\x04\x00" and row[6:8] == b"\x48\x02",
              "descriptor row %#x flags/title differ from stock" % addr)
        check(row[8:12] == b"\x38\xc5\x1a\x61" and
              row[24:28] == b"\x38\xc5\x1a\x61",
              "descriptor row %#x c/c2 differs from stock" % addr)
        check(row[16:18] == b"\x04\x00" and row[32:34] == b"\x04\x00",
              "descriptor row %#x counts differ from stock" % addr)
        gui[at + 6:at + 8] = b"\xcb\x00"
        gui[at + 12:at + 16] = struct.pack("<I", 0x611B6F38)
        gui[at + 16:at + 18] = b"\x06\x00"
        gui[at + 28:at + 32] = struct.pack("<I", synth.CUSTOM_NAME_LIST)
        gui[at + 32:at + 34] = b"\x06\x00"
        expected.update((at + k for k in (
            6, 7, 12, 13, 14, 15, 16, 28, 29, 30, 31, 32)))
        print("  descriptor row %#x (SID %#x): Custom title/list/name/count"
              % (addr, sid))
    actual = {i for i, (x, y) in enumerate(zip(before, gui)) if x != y}
    check(actual <= expected,
          "effect rows changed outside the intended bytes: %s"
          % sorted(hex(x) for x in actual - expected)[:16])
    return gui, {i & ~3 for i in actual}


def patch_direct_reads(gui):
    """Replace the three stock direct `0xd3` reads with banked stub jumps."""
    before = bytes(gui)
    expected = set()
    for site, stock, base, _return_addr in DIRECT_SID_SITES:
        at = off_b(site)
        check(bytes(gui[at:at + len(stock)]) == stock,
              "direct SID site %#x does not match stock bytes" % site)
        hook_bytes = hook._hook_bytes(site, base, stock)
        check(len(hook_bytes) == len(stock),
              "direct SID hook length differs from stock at %#x" % site)
        gui[at:at + len(hook_bytes)] = hook_bytes
        expected.update({(at + i) & ~3 for i in range(len(stock))})
        print("  direct SID read %#x -> banker %#x" % (site, base))
    actual = {i & ~3 for i in range(len(gui)) if before[i] != gui[i]}
    check(actual == expected,
          "direct SID reads changed outside the intended words: %s"
          % sorted(hex(x) for x in actual ^ expected)[:16])
    return gui, expected


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) ==
          bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")
    stock_gui = bytes(gui)

    detail_expected = _detail_expected_diff(stock_gui)
    gui, effect_expected = patch_effect_rows(gui)
    gui = full.patch_detail_router(gui)
    gui, direct_expected = patch_direct_reads(gui)

    actual = {i & ~3 for i, (x, y) in enumerate(zip(stock_gui, gui)) if x != y}
    expected = detail_expected | effect_expected | direct_expected
    check(actual == expected,
          "blob B changed outside the intended logical words: %s"
          % sorted(hex(x) for x in actual ^ expected)[:16])
    for o in sorted(expected):
        check(o % 4 == 0, "unaligned blob B edit at %#x" % o)

    packed = olycompress.pack(bytes(gui))
    check(len(packed) <= off(BLOB_END) - (BLOB_B_OFF + 32),
          "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    main = bytearray(main)
    main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(packed)] = packed
    if len(packed) < csz:
        main[BLOB_B_OFF + 32 + len(packed):old_end] = \
            b"\xff" * (old_end - BLOB_B_OFF - 32 - len(packed))
    struct.pack_into("<I", main, BLOB_B_OFF + 16, len(packed))
    check(olycompress.unpack(bytes(main), BLOB_B_OFF) == bytes(gui),
          "recompressed blob B does not decode to the edits")
    print("  blob B %#x -> %#x compressed bytes; %d logical words changed"
          % (csz, len(packed), len(expected)))
    return bytes(main)


def verify_layout():
    """Prove the new code/data areas are disjoint and inside their slots."""
    get_code = _make_stub(hook.GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(hook.SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    direct_sizes = [len(_make_direct_stub(base, ret))
                    for _site, _stock, base, ret in DIRECT_SID_SITES]
    areas = [
        ("bank", hook.BANK, 2 * len(BANK_VALUES)),
        ("direct 0x60df498f", DIRECT_SID_SITES[0][2], direct_sizes[0]),
        ("direct 0x60df786d", DIRECT_SID_SITES[1][2], direct_sizes[1]),
        ("direct 0x60e079c3", DIRECT_SID_SITES[2][2], direct_sizes[2]),
        ("getter stub", hook.GET_STUB, len(get_code)),
        ("setter stub", hook.SET_STUB, len(set_code)),
        ("synth names", synth.SYNTH_NAME_TABLE, len(synth.SYNTH_NAME_RECORDS)),
    ]
    for i, (name, addr, size) in enumerate(areas):
        check(size > 0, "%s area is empty" % name)
        for other, oaddr, osize in areas[i + 1:]:
            check(addr + size <= oaddr or oaddr + osize <= addr,
                  "%s overlaps %s" % (name, other))
        if addr < hook.STUB_LIMIT:
            check(addr + size <= hook.STUB_LIMIT,
                  "%s crosses the stub limit %#x" % (name, hook.STUB_LIMIT))
    check(hook.GET_STUB + len(get_code) <= hook.SET_STUB,
          "getter stub reaches the setter stub")
    check(hook.SET_STUB + len(set_code) <= synth.SYNTH_NAME_TABLE,
          "setter stub reaches the synthesized name table")
    print("  patch layout: bank %#x, direct %s, getter %d B, setter %d B,"
          " names %d B; no overlap"
          % (hook.BANK, [hex(x) for x in direct_sizes],
             len(get_code), len(set_code),
             len(synth.SYNTH_NAME_RECORDS)))


def verify_reserved_regions(stock, patched):
    for addr in range(full.RESERVED_LO, full.RESERVED_HI, 4):
        o = off(addr)
        check(bytes(stock[o:o + 4]) == bytes(patched[o:o + 4]),
              "reserved region touched at %#x" % addr)
    print("  reserved region %#x..%#x untouched"
          % (full.RESERVED_LO, full.RESERVED_HI - 1))


def verify_main_diff_scope(stock, patched, old_csz, new_csz):
    """Allow only the exact code/data words this builder is meant to touch."""
    allowed = set()
    for i in range(7):
        base = off(LIST) + ELEM * i
        allowed.update(range(base, base + 8))  # pipeline and filter words only
    allowed.update(range(off(hook.BANK), off(hook.BANK) + 2 * len(BANK_VALUES)))
    get_code = _make_stub(hook.GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(hook.SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    for _site, _stock, base, ret in DIRECT_SID_SITES:
        code = _make_direct_stub(base, ret)
        allowed.update(range(off(base), off(base) + len(code)))
    for addr, code in ((hook.GET_STUB, get_code), (hook.SET_STUB, set_code),
                       (synth.SYNTH_NAME_TABLE, synth.SYNTH_NAME_RECORDS)):
        allowed.update(range(off(addr), off(addr) + len(code)))
    for site in (hook.GET_PATCH, hook.SET_PATCH):
        allowed.update(range(off(site), off(site) + len(hook.STOCK_GET_COMPARE)))
    for addr, _sid in hook.EFFECT_VALIDATORS:
        allowed.update(range(off(addr) + 4, off(addr) + 14))
    blob_hi = BLOB_B_OFF + 32 + max(old_csz, new_csz)
    allowed.update(range(BLOB_B_OFF + 16, blob_hi))
    actual = {i for i, (x, y) in enumerate(zip(stock, patched)) if x != y}
    check(len(stock) == len(patched), "main plaintext length changed")
    check(actual <= allowed,
          "main plaintext changed outside the intended ranges: %s"
          % sorted(hex(x) for x in actual - allowed)[:16])
    print("  main plaintext diff confined to validator words, hooks/bank/names,"
          " validator records, and blob B (%d bytes)"
          % len(actual))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == BASE_SHA256,
          "input is not the supported official 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")

    ver = VERSION
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(ver == VERSION, "this builder is fixed to version 0x3700")
    check(ver not in CONSUMED_VERSIONS,
          "version collides with an existing build")

    verify_layout()
    old_csz = struct.unpack_from("<I", b0["plain"], BLOB_B_OFF + 16)[0]
    patched = probe_a.patch_validator(b0["plain"])
    patched = bytearray(patched)
    patched = patch_bank(patched)
    patched = patch_hooks(patched)
    patched = hook.patch_effect_validators(patched)
    patched = synth.patch_synth_name_table(patched)
    patched = patch_direct_stubs(patched)
    patched = patch_blob_b(bytes(patched))
    new_csz = struct.unpack_from("<I", patched, BLOB_B_OFF + 16)[0]
    verify_reserved_regions(b0["plain"], patched)
    verify_main_diff_scope(b0["plain"], patched, old_csz, new_csz)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0] ==
                  struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head),
                                 patched if i == 0 else b["plain"],
                                 bytes(tail))
    check(len(out) == len(fw), "firmware size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again),
          "output block checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
    check(rebuilt == out, "output round trip failed")
    for i, b in enumerate(again):
        check(b["plain"] == (patched if i == 0 else blocks[i]["plain"]),
              "block %d plaintext changed unexpectedly" % i)

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#x"
          % (dst, hashlib.sha256(out).hexdigest(), ver))

    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        ranges = []
        for i in diff:
            if ranges and i == ranges[-1][1] + 1:
                ranges[-1][1] = i
            else:
                ranges.append([i, i])
        print("  file bytes changed: %d in %d ranges" % (len(diff), len(ranges)))
        for lo, hi in ranges:
            print("    %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
