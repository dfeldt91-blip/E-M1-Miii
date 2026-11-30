#!/usr/bin/env python3
"""patch_seven_custom_slots_v3c00.py - UNFINISHED DRAFT, DO NOT BUILD.

  python3 tools/patch_seven_custom_slots_v3c00.py IN.BIN OUT.BIN [--report]

This file is a research draft only. It is not a validated firmware builder and
now refuses to generate an image. The camera-negative `0x3b00` result showed
that a narrow clean-descriptor change does not address the remaining
Gradation/Saturation/Contrast and reader-path failures. A rebuild requires a
fresh label and a complete per-slot design for `0xcd`/`0xce`/`0xcf`/`0xd0`,
the cache/mirror/synchronizer paths, and all core base-look readers.

E-M1 Mark III official 1.6 only. Input must be
`OLY_E_139_1600_0000_0000.BIN` with SHA-256
4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac.

This build starts from camera-tested `0x3600`: full Custom detail route, Probe
A's seven `{pipeline 6, filter i}` compounds, canonical getter/setter SID bank,
six repointed effect-SID rows, and the synthesized name table. `0x3600` boots
and keeps SCP settings per slot, but the six-look picker still cross-talks
because rendering and EXIF read property word `0x9d11` directly.

`0x3700` tried to fix that with three direct SID-read stubs. Camera result was
negative: Gradation regained two blank options, saturation/contrast became
inert, EXIF reported Muted for every slot, and the picker still cross-talked.
Those three direct hooks are therefore NOT included here.

`0x3800` had an inert sign-extended compare. `0x3900` fixed that but redirected
filter 6 to `0x6be9[6]`. `0x3a00` kept `BHI` and still redirected filter 6.
`0x3b00` fixed the branch and passed all emulator checks, but the camera still
cross-talked, Gradation still had two blank options, and Saturation/Contrast
were still inert. Those labels are consumed and must not be reused.

The root cause is now identified: property descriptor `0x9d11` has descriptor
flags `0x0001` (signed byte), while `0x6be9` has flags `0x0006`. Feeding raw
`0x6be9` values into the `0x9d11` rendering/EXIF path gives the wrong width
and converter domain. `0x3c00` instead uses six clean, unused descriptors with
the same flags `0x0001` and converter `0` as `0x9d11`:

  0 -> 0xe941   1 -> 0x3761   2 -> 0xe1b1
  3 -> 0xf171   4 -> 0x8b01   5 -> 0x4bf1

Property-table entries for SIDs `0x136..0x13b` are repointed from
`{0x6be9, converter 0..5}` to `{clean descriptor, 0}`, so the canonical picker
stores base-look values in the same domain as stock `0x9d11`. The low-level
property getter maps mode-0 reads of `0x9d11` to the same clean descriptor for
the active filter. Filter 6 (original Custom) keeps stock `0x9d11`.

The `0x2b00` seed-8 change is NOT applied. No new main-menu slot or Art Filter
slot is added, and no literal EXIF patch is made. The user alone flashes and
tests; this tool only writes a file.

Version `0x3c00` is reserved by this unfinished draft. It has not been used by
any released artifact; do not build or flash from this file.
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
VERSION = 0x3C00
DRAFT = True

# Indexed by the 0x6af filter component. This is the per-slot identity field
# that remains stable across all seven Probe A compounds; the raw 0x6f getter
# returns pipeline 6 for every slot and cannot select the bank.
BANK_VALUES = [0x0136, 0x0137, 0x0138, 0x0139, 0x013A, 0x013B, 0x00D3, 0x00D3]
CONSUMED_VERSIONS = frozenset((
    0x2500, 0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x2B00,
    0x2C00, 0x2D00, 0x2E00, 0x2F00, 0x3000, 0x3100, 0x3200,
    0x3300, 0x3400, 0x3401, 0x3402, 0x3403, 0x3500, 0x3600, 0x3700,
    0x3800, 0x3900, 0x3A00, 0x3B00,
))

# Low-level property-word getter. `0x9d11` is Custom's base-look property word;
# the canonical SID hook cannot see it because it is not a setting ID. Descriptor
# `0x9d11` has flags 0x0001, while `0x6be9` has flags 0x0006, so aliasing raw
# `0x6be9` storage into the rendering path is not equivalent. The six clean
# descriptors below have the same flags 0x0001 and converter 0 as `0x9d11`.
BASE_LOOK_DESCRIPTORS = [0xE941, 0x3761, 0xE1B1, 0xF171, 0x8B01, 0x4BF1]
BASE_LOOK_BANK = 0x600D8A60           # free 0xff padding after the name table
PROPERTY_TABLE = 0x604E4D90           # 4 bytes per SID: {u16 descriptor, u16 converter}
PROPERTY_GET_PATCH = 0x6005FA9C
PROPERTY_GET_RETURN = 0x6005FAA1          # after the replaced five-byte prologue
PROPERTY_GET_NONZERO = 0x6005FAB2         # original `CMP 0,a0 ; BNE` target
PROPERTY_GET_STUB = 0x600D8810
STOCK_PROPERTY_GET_COMPARE = bytes.fromhex("8782b000c9")  # MOV d1,d3; MOV d0,d2; CMP 0,a0; BNE


def patch_bank(m):
    area = hook.off(hook.BANK)
    check(set(m[area:area + 2 * len(BANK_VALUES)]) == {0xFF},
          "SID bank area is not free 0xff padding")
    data = struct.pack("<%dH" % len(BANK_VALUES), *BANK_VALUES)
    m[area:area + len(data)] = data
    print("  bank %#x: %s" % (hook.BANK, [hex(x) for x in BANK_VALUES]))
    return m


def patch_base_look_bank(m):
    """Install the six clean signed-byte descriptors used as base-look storage."""
    at = off(BASE_LOOK_BANK)
    size = 2 * len(BASE_LOOK_DESCRIPTORS)
    check(set(m[at:at + size]) == {0xFF},
          "clean descriptor bank area is not free 0xff padding")
    struct.pack_into("<%dH" % len(BASE_LOOK_DESCRIPTORS), m, at,
                     *BASE_LOOK_DESCRIPTORS)
    print("  clean descriptor bank %#x: %s"
          % (BASE_LOOK_BANK, [hex(x) for x in BASE_LOOK_DESCRIPTORS]))
    return m


def patch_base_look_property_entries(m):
    """Give virtual SIDs 0x136..0x13b the same property domain as 0xd3."""
    for i, sid in enumerate(range(0x136, 0x13C)):
        at = off(PROPERTY_TABLE + 4 * sid)
        desc, conv = struct.unpack_from("<HH", m, at)
        check(desc == 0x6BE9 and conv == i,
              "unexpected stock property entry for SID %#x" % sid)
        struct.pack_into("<HH", m, at, BASE_LOOK_DESCRIPTORS[i], 0)
    print("  property entries 0x136..0x13b -> clean descriptors, converter 0")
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


def _make_property_stub(base):
    """Property getter stub: 0x9d11 -> clean base-look descriptor[filter].

    Entry registers are d0=property word, d1=variant/index, a0=lookup mode,
    a1..a3=context. Only the mode-0 read of Custom's base-look word is
    translated. The nested canonical-SID getter is free to use the low stack
    words, so caller registers are saved 44..60 bytes above SP before it runs.
    The stock prologue (`MOV d1,d3 ; MOV d0,d2 ; CMP 0,a0`) is replayed before
    returning either to the original mode-0 path or its mode-nonzero branch.

    The substituted descriptors have the same flags 0x0001 and converter 0 as
    `0x9d11`, so the original variant (`d1`, normally 0) is preserved.
    """
    stub = hook.Stub(base)
    # imm16 would sign-extend 0x9d11 to 0xffff9d11 and miss the compare.
    stub.add("MOV imm32,Dn", {"Dn": 2}, {"imm32": 0x00009D11})
    stub.add("CMP Dm,Dn", {"Dm": 2, "Dn": 0})
    stub.add("BNE (d8,PC)", target="replay")
    stub.add("MOV Am,Dn", {"Am": 0, "Dn": 2})
    stub.add("CMP imm8,Dn", {"Dn": 2}, {"imm8": 0})
    stub.add("BNE (d8,PC)", target="replay")
    stub.add("ADD imm8,SP", imms={"imm8": -64})
    stub.add("MOV Dm,(d8,SP)", {"Dm": 1}, {"d8": 60})
    stub.add("MOV Am,(d8,SP)", {"Am": 0}, {"d8": 56})
    stub.add("MOV Am,(d8,SP)", {"Am": 1}, {"d8": 52})
    stub.add("MOV Am,(d8,SP)", {"Am": 2}, {"d8": 48})
    stub.add("MOV Am,(d8,SP)", {"Am": 3}, {"d8": 44})
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x006F})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 6})
    stub.add("BNE (d8,PC)", target="fallback")
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x06AF})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=hook.GET_ORIGINAL_GETTER)
    # Filter 6 is original Custom: its SID 0xd3 uses {0x9d11,0}, so it must
    # fall back. BCC after CMP is unsigned >=, so 6..255 take the fallback;
    # only 0..5 map to SIDs 0x136..0x13b / clean descriptors.
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 6})
    stub.add("BCC (d8,PC)", target="fallback")
    # d0 is the filter. Index the u16 clean-descriptor bank and leave d1 alone.
    stub.add("ADD Dm,Dn", {"Dm": 0, "Dn": 0})
    stub.add("MOV Dm,An", {"Dm": 0, "An": 0})
    stub.add("ADD imm32,An", {"An": 0}, {"imm32": BASE_LOOK_BANK})
    stub.add("MOVHU (Am),Dn", {"Am": 0, "Dn": 0})
    stub.add("BRA (d8,PC)", target="restore")
    stub.label("fallback")
    stub.add("MOV (d8,SP),Dn", {"Dn": 1}, {"d8": 60})
    stub.add("MOV imm32,Dn", {"Dn": 0}, {"imm32": 0x00009D11})
    stub.label("restore")
    stub.add("MOV (d8,SP),An", {"An": 3}, {"d8": 44})
    stub.add("MOV (d8,SP),An", {"An": 2}, {"d8": 48})
    stub.add("MOV (d8,SP),An", {"An": 1}, {"d8": 52})
    stub.add("MOV (d8,SP),An", {"An": 0}, {"d8": 56})
    stub.add("ADD imm8,SP", imms={"imm8": 64})
    stub.label("replay")
    stub.add("MOV Dm,Dn", {"Dm": 1, "Dn": 3})
    stub.add("MOV Dm,Dn", {"Dm": 0, "Dn": 2})
    stub.add("CMP imm8,An", {"An": 0}, {"imm8": 0})
    stub.add("BNE (d8,PC)", target="nonzero")
    stub.add("JMP label", imms={"d32": 0}, target=PROPERTY_GET_RETURN)
    stub.label("nonzero")
    stub.add("JMP label", imms={"d32": 0}, target=PROPERTY_GET_NONZERO)
    return stub.assemble("property base-look banker")


def patch_property_getter(m):
    at = hook.off(PROPERTY_GET_PATCH)
    check(bytes(m[at:at + len(STOCK_PROPERTY_GET_COMPARE)]) ==
          STOCK_PROPERTY_GET_COMPARE,
          "property getter patch site does not match stock bytes")
    code = _make_property_stub(PROPERTY_GET_STUB)
    sat = hook.off(PROPERTY_GET_STUB)
    check(set(m[sat:sat + len(code)]) == {0xFF},
          "property getter stub area is not free 0xff padding")
    m[sat:sat + len(code)] = code
    hook_bytes = hook._hook_bytes(PROPERTY_GET_PATCH, PROPERTY_GET_STUB,
                                  STOCK_PROPERTY_GET_COMPARE)
    check(len(hook_bytes) == len(STOCK_PROPERTY_GET_COMPARE),
          "property getter hook length differs from stock")
    m[at:at + len(hook_bytes)] = hook_bytes
    print("  property getter %#x -> %#x; %d-byte stub"
          % (PROPERTY_GET_PATCH, PROPERTY_GET_STUB, len(code)))
    return m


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

    actual = {i & ~3 for i, (x, y) in enumerate(zip(stock_gui, gui)) if x != y}
    expected = detail_expected | effect_expected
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
    prop_code = _make_property_stub(PROPERTY_GET_STUB)
    areas = [
        ("bank", hook.BANK, 2 * len(BANK_VALUES)),
        ("property getter stub", PROPERTY_GET_STUB, len(prop_code)),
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
    check(hook.BANK + 2 * len(BANK_VALUES) <= PROPERTY_GET_STUB,
          "bank reaches the property getter stub")
    check(PROPERTY_GET_STUB + len(prop_code) <= hook.GET_STUB,
          "property getter stub reaches the canonical getter stub")
    check(hook.GET_STUB + len(get_code) <= hook.SET_STUB,
          "getter stub reaches the setter stub")
    check(hook.SET_STUB + len(set_code) <= synth.SYNTH_NAME_TABLE,
          "setter stub reaches the synthesized name table")
    print("  patch layout: bank %#x, property getter %d B, getter %d B,"
          " setter %d B, names %d B; no overlap"
          % (hook.BANK, len(prop_code), len(get_code), len(set_code),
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
    prop_code = _make_property_stub(PROPERTY_GET_STUB)
    for addr, code in ((PROPERTY_GET_STUB, prop_code),
                       (hook.GET_STUB, get_code), (hook.SET_STUB, set_code),
                       (synth.SYNTH_NAME_TABLE, synth.SYNTH_NAME_RECORDS)):
        allowed.update(range(off(addr), off(addr) + len(code)))
    for site in (hook.GET_PATCH, hook.SET_PATCH):
        allowed.update(range(off(site), off(site) + len(hook.STOCK_GET_COMPARE)))
    allowed.update(range(off(PROPERTY_GET_PATCH),
                         off(PROPERTY_GET_PATCH) + len(STOCK_PROPERTY_GET_COMPARE)))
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
    if DRAFT:
        print("refusing to build: unfinished research draft; no camera-safe design")
        return 1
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
    check(ver == VERSION, "this builder is fixed to version 0x3b00")
    check(ver not in CONSUMED_VERSIONS,
          "version collides with an existing build")

    verify_layout()
    old_csz = struct.unpack_from("<I", b0["plain"], BLOB_B_OFF + 16)[0]
    patched = probe_a.patch_validator(b0["plain"])
    patched = bytearray(patched)
    patched = patch_bank(patched)
    patched = patch_hooks(patched)
    patched = patch_property_getter(patched)
    patched = hook.patch_effect_validators(patched)
    patched = synth.patch_synth_name_table(patched)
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
