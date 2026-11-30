#!/usr/bin/env python3
"""patch_seven_custom_slots_v3d00.py - INCOMPLETE full-redesign research candidate.

  python3 tools/patch_seven_custom_slots_v3d00.py IN.BIN OUT.BIN [--report]

DO NOT FLASH THE OUTPUT OF THIS BUILDER. It is deterministic and emulator-clean,
but the full compound Custom bundle is not virtualized: 0xcd/0xce/0xcf/0xd0,
0xd1/0xd2, 0x134, and 0x6f5 still have no proven per-slot physical storage.

E-M1 Mark III official 1.6 only. Input must be
`OLY_E_139_1600_0000_0000.BIN` with SHA-256
4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac.

The assistant does not flash and does not camera-test. Restore official 1.6
before flashing any candidate. Hardware acceptance remains open until the
user reports it.

This fresh `0x3d00` label is a full redesign, not a reuse of camera-negative
`0x3b00` or the withdrawn `0x3c00` research draft.

Baseline inherited from camera-tested `0x3600`:

  - full Custom detail route from `0x3300`;
  - Probe A's seven `{pipeline 6, filter i}` compounds;
  - the filter-indexed SID bank and canonical getter/setter hooks;
  - six repointed effect-SID rows and the synthesized six-name table;
  - standard GUI order `7,0,1,2,5,3,6`, with no new main-menu or Art slot.

What this redesign changes:

  1. Virtual SIDs `0x136..0x13b` are repointed from `{0x6be9, converter 0..5}`
     to six clean, unused, signed-byte descriptors with converter 0. Stock
     `0xd3` uses descriptor `0x9d11` with flags `0x0001` and default `0`;
     `0x6be9` has flags `0x0006`. Feeding raw `0x6be9` variants into the
     `0x9d11` rendering/EXIF path was the wrong domain and explains the
     camera-negative `0x3b00` result.
  2. The low-level property getter at `0x6005fa9c` maps a mode-0 read of
     `0x9d11` to the active slot's clean descriptor for filters `0..5`.
     Original Custom (filter `6`) keeps stock `0x9d11`.
  3. The three direct singleton SID-read sites from `0x3700` are restored:
     `0x60df498f`, `0x60df786d`, and `0x60e079c3`. They now pass the clean
     virtual SIDs, so the base-look selector and SCP actuator receive values
     in the same domain as stock Custom.
  4. The main-menu Custom bank synchronizer `0x602d9cc1` no longer skips
     non-original-Custom GUI rows: `CMP 6,d0 ; BEQ` becomes an unconditional
     branch into the bridge body. This lets each of the seven standard rows
     feed its own Saturation/Contrast/Gradation settings into the main-menu
     Custom view.
  5. The `0x2b00` seed-8 change is NOT applied. No new slot, no Art Filter
     slot, and no literal EXIF patch is added.

Version `0x3d00` is fresh. Consumed labels `0x2500..0x3b00` and withdrawn
`0x3c00` must not be reused. Because this label produced a deterministic
research artifact, it is now consumed too; do not reuse it.

Status: this builder is retained only to reproduce the deterministic artifact
and its checks. A real full redesign needs explicit relaxation of the
storage/SID constraints and a fresh label (for example `0x3e00`). See
docs/V3D00_RESEARCH_CANDIDATE.md for the evidence and the hard blocker.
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
VERSION = 0x3D00

# Indexed by the 0x6af filter component. This is the per-slot identity field
# that remains stable across all seven Probe A compounds; the raw 0x6f getter
# returns pipeline 6 for every slot and cannot select the bank.
BANK_VALUES = [0x0136, 0x0137, 0x0138, 0x0139, 0x013A, 0x013B, 0x00D3, 0x00D3]
CONSUMED_VERSIONS = frozenset((
    0x2500, 0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x2B00,
    0x2C00, 0x2D00, 0x2E00, 0x2F00, 0x3000, 0x3100, 0x3200,
    0x3300, 0x3400, 0x3401, 0x3402, 0x3403, 0x3500, 0x3600, 0x3700,
    0x3800, 0x3900, 0x3A00, 0x3B00, 0x3C00,
))

# Clean, unused descriptor words with the same {count=1, default=0} domain as
# stock 0x9d11. They replace {0x6be9, converter 0..5} for virtual SIDs
# 0x136..0x13b so picker writes and low-level readers agree on value encoding.
BASE_LOOK_DESCRIPTORS = [0xE941, 0x3761, 0xE1B1, 0xF171, 0x8B01, 0x4BF1]
PROPERTY_TABLE = 0x604E4D90
PROPERTY_SIDS = tuple(range(0x136, 0x13C))
STOCK_PROPERTY_ENTRIES = tuple((0x6BE9, i) for i in range(6))
BASE_LOOK_WORD = 0x00009D11

# Low-level property-word getter. `0x9d11` is Custom's base-look property word;
# the canonical SID hook cannot see it because it is not a setting ID. For
# filters 0..5 the stub substitutes a clean descriptor with converter 0.
# Filter 6 keeps stock `0x9d11`, which is the property entry for banked SID
# `0xd3`.
PROPERTY_GET_PATCH = 0x6005FA9C
PROPERTY_GET_RETURN = 0x6005FAA1          # after the replaced five-byte prologue
PROPERTY_GET_NONZERO = 0x6005FAB2         # original `CMP 0,a0 ; BNE` target
STOCK_PROPERTY_GET_COMPARE = bytes.fromhex("8782b000c9")  # MOV d1,d3; MOV d0,d2; CMP 0,a0; BNE

# Verified 0xff padding layout. The v3700 direct-stub slots are deliberately
# moved because they collided with the v3b00 property-getter stub.
SID_BANK = hook.BANK                      # 0x600D8800, 16 bytes
DESC_BANK = 0x600D8810                    # 6 u16 descriptors, 12 bytes
PROPERTY_GET_STUB = 0x600D8820
DIRECT_SID_SITES = [
    (0x60DF498F, bytes.fromhex("2cd300f0f2"), 0x600D8889, 0x60DF4992),
    (0x60DF786D, bytes.fromhex("2cd300f0f2"), 0x600D88CF, 0x60DF7870),
    (0x60E079C3, bytes.fromhex("2cd300f0f2"), 0x600D8959, 0x60E079C6),
]
GET_STUB = 0x600D8913
SET_STUB = 0x600D899D
PATCH_LIMIT = 0x600D8A48                  # before the synthesized name table

# Main-menu Custom synchronizer. Stock runs the bridge only for GUI 6; forcing
# the branch lets every Probe A Custom row synchronize its own settings.
SYNC_PATCH = 0x602D9CCF
STOCK_SYNC_COMPARE = bytes.fromhex("a006c805cc")
PATCHED_SYNC_COMPARE = bytes.fromhex("ca05cbcbcb")  # BRA 0x602d9cd6 + NOPs

# UI property cache. A hit returns before the low-level property getter, so a
# banked getter would never see the active slot. The proven one-byte change
# turns the hit branch into an unconditional miss callback branch.
CACHE_BRANCH = 0x60D00969
STOCK_CACHE_BRANCH = 0xC3                 # BLE 0x60d00980
PATCHED_CACHE_BRANCH = 0xCA               # BRA 0x60d00980


def patch_bank(m):
    area = hook.off(hook.BANK)
    check(set(m[area:area + 2 * len(BANK_VALUES)]) == {0xFF},
          "SID bank area is not free 0xff padding")
    data = struct.pack("<%dH" % len(BANK_VALUES), *BANK_VALUES)
    m[area:area + len(data)] = data
    print("  bank %#x: %s" % (hook.BANK, [hex(x) for x in BANK_VALUES]))
    return m


def patch_descriptor_bank(m):
    """Install six clean signed-byte descriptors for per-slot base look."""
    at = hook.off(DESC_BANK)
    size = 2 * len(BASE_LOOK_DESCRIPTORS)
    check(set(m[at:at + size]) == {0xFF},
          "clean descriptor bank area is not free 0xff padding")
    struct.pack_into("<%dH" % len(BASE_LOOK_DESCRIPTORS), m, at,
                     *BASE_LOOK_DESCRIPTORS)
    print("  clean descriptor bank %#x: %s"
          % (DESC_BANK, [hex(x) for x in BASE_LOOK_DESCRIPTORS]))
    return m


def patch_property_entries(m):
    """Repoint SIDs 0x136..0x13b to the clean descriptor domain."""
    for i, sid in enumerate(PROPERTY_SIDS):
        at = hook.off(PROPERTY_TABLE + 4 * sid)
        desc, conv = struct.unpack_from("<HH", m, at)
        expected_desc, expected_conv = STOCK_PROPERTY_ENTRIES[i]
        check(desc == expected_desc and conv == expected_conv,
              "unexpected stock property entry for SID %#x" % sid)
        struct.pack_into("<HH", m, at, BASE_LOOK_DESCRIPTORS[i], 0)
    print("  property entries 0x136..0x13b -> clean descriptors, converter 0")
    return m


def verify_property_domain(m):
    """Postcondition: picker storage and low-level bank use one domain."""
    for i, sid in enumerate(PROPERTY_SIDS):
        at = hook.off(PROPERTY_TABLE + 4 * sid)
        desc, conv = struct.unpack_from("<HH", m, at)
        check(desc == BASE_LOOK_DESCRIPTORS[i] and conv == 0,
              "property entry for SID %#x is not in the clean domain" % sid)
    at = hook.off(DESC_BANK)
    got = struct.unpack_from("<%dH" % len(BASE_LOOK_DESCRIPTORS), m, at)
    check(list(got) == BASE_LOOK_DESCRIPTORS,
          "clean descriptor bank was modified")
    at = hook.off(PROPERTY_TABLE + 4 * 0xD3)
    desc, conv = struct.unpack_from("<HH", m, at)
    check(desc == BASE_LOOK_WORD and conv == 0,
          "stock SID 0xd3 property domain changed")
    print("  property domain verified: 0xd3=%#x; 0x136..0x13b=clean, conv 0"
          % BASE_LOOK_WORD)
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
    """Property getter stub: 0x9d11 -> clean_descriptor[filter].

    Entry registers are d0=property word, d1=variant/index, a0=lookup mode,
    a1..a3=context. Only the mode-0 read of Custom's base-look word is
    translated. The nested canonical-SID getter is free to use the low stack
    words, so caller registers are saved 44..60 bytes above SP before it runs.
    The stock prologue (`MOV d1,d3 ; MOV d0,d2 ; CMP 0,a0`) is replayed before
    returning either to the original mode-0 path or its mode-nonzero branch.

    The substituted descriptors have the same signed-byte flags and converter 0
    as `0x9d11`, so the original variant (`d1`, normally 0) is preserved.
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
    # only 0..5 map to the clean descriptors used by SIDs 0x136..0x13b.
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 6})
    stub.add("BCC (d8,PC)", target="fallback")
    # d0 is the filter. Index the u16 clean-descriptor bank and leave d1 alone.
    stub.add("ADD Dm,Dn", {"Dm": 0, "Dn": 0})
    stub.add("MOV Dm,An", {"Dm": 0, "An": 0})
    stub.add("ADD imm32,An", {"An": 0}, {"imm32": DESC_BANK})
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


def patch_cache_branch(gui):
    """Force the blob-B UI property cache to always use the miss callback."""
    at = off_b(CACHE_BRANCH)
    check(gui[at] == STOCK_CACHE_BRANCH,
          "cache-hit branch at %#x is not stock BLE" % CACHE_BRANCH)
    gui[at] = PATCHED_CACHE_BRANCH
    print("  cache branch %#x: BLE -> BRA (always take the miss callback)"
          % CACHE_BRANCH)
    return gui


def patch_synchronizer(m):
    at = hook.off(SYNC_PATCH)
    check(bytes(m[at:at + len(STOCK_SYNC_COMPARE)]) == STOCK_SYNC_COMPARE,
          "synchronizer patch site does not match stock bytes")
    m[at:at + len(PATCHED_SYNC_COMPARE)] = PATCHED_SYNC_COMPARE
    print("  synchronizer %#x: Custom-only gate forced open" % SYNC_PATCH)
    return m


def patch_hooks(m):
    for site, stock, description in (
            (hook.GET_PATCH, hook.STOCK_GET_COMPARE, "getter"),
            (hook.SET_PATCH, hook.STOCK_SET_COMPARE, "setter")):
        at = hook.off(site)
        check(bytes(m[at:at + len(stock)]) == stock,
              "%s patch site does not match stock compare sequence" % description)

    get_code = _make_stub(GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    for addr, code, description in ((GET_STUB, get_code, "getter"),
                                    (SET_STUB, set_code, "setter")):
        at = hook.off(addr)
        check(set(m[at:at + len(code)]) == {0xFF},
              "%s stub area is not free 0xff padding" % description)
        m[at:at + len(code)] = code
        print("  %s stub %#x: %d bytes" % (description, addr, len(code)))

    get_hook = hook._hook_bytes(hook.GET_PATCH, GET_STUB,
                                hook.STOCK_GET_COMPARE)
    set_hook = hook._hook_bytes(hook.SET_PATCH, SET_STUB,
                                hook.STOCK_SET_COMPARE)
    m[hook.off(hook.GET_PATCH):hook.off(hook.GET_PATCH) + len(get_hook)] = get_hook
    m[hook.off(hook.SET_PATCH):hook.off(hook.SET_PATCH) + len(set_hook)] = set_hook
    print("  getter hook %#x -> %#x; setter hook %#x -> %#x"
          % (hook.GET_PATCH, GET_STUB, hook.SET_PATCH, SET_STUB))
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
    synth.verify_scp_selector_fields(gui)

    detail_expected = _detail_expected_diff(stock_gui)
    gui, effect_expected = patch_effect_rows(gui)
    gui = full.patch_detail_router(gui)
    gui, direct_expected = patch_direct_reads(gui)
    gui = patch_cache_branch(gui)
    cache_expected = {off_b(CACHE_BRANCH) & ~3}

    actual = {i & ~3 for i, (x, y) in enumerate(zip(stock_gui, gui)) if x != y}
    expected = detail_expected | effect_expected | direct_expected | cache_expected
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
    get_code = _make_stub(GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    prop_code = _make_property_stub(PROPERTY_GET_STUB)
    direct_sizes = [len(_make_direct_stub(base, ret))
                    for _site, _stock, base, ret in DIRECT_SID_SITES]
    areas = [
        ("SID bank", hook.BANK, 2 * len(BANK_VALUES)),
        ("descriptor bank", DESC_BANK, 2 * len(BASE_LOOK_DESCRIPTORS)),
        ("property getter stub", PROPERTY_GET_STUB, len(prop_code)),
        ("direct stub 0x60df498f", DIRECT_SID_SITES[0][2], direct_sizes[0]),
        ("direct stub 0x60df786d", DIRECT_SID_SITES[1][2], direct_sizes[1]),
        ("direct stub 0x60e079c3", DIRECT_SID_SITES[2][2], direct_sizes[2]),
        ("getter stub", GET_STUB, len(get_code)),
        ("synth names", synth.SYNTH_NAME_TABLE, len(synth.SYNTH_NAME_RECORDS)),
        ("setter stub", SET_STUB, len(set_code)),
    ]
    for i, (name, addr, size) in enumerate(areas):
        check(size > 0, "%s area is empty" % name)
        check(addr + size <= PATCH_LIMIT,
              "%s crosses the patch limit %#x" % (name, PATCH_LIMIT))
        if addr < hook.STUB_LIMIT:
            check(addr + size <= hook.STUB_LIMIT,
                  "%s crosses the stub limit %#x" % (name, hook.STUB_LIMIT))
        check(addr + size <= full.RESERVED_LO or full.RESERVED_HI <= addr,
              "%s overlaps the reserved region" % name)
        for other, oaddr, osize in areas[i + 1:]:
            check(addr + size <= oaddr or oaddr + osize <= addr,
                  "%s overlaps %s" % (name, other))
    print("  patch layout: SID bank, descriptor bank, property getter %d B,"
          " three direct stubs %s B, getter %d B, names %d B, setter %d B;"
          " no overlap"
          % (len(prop_code), direct_sizes, len(get_code),
             len(synth.SYNTH_NAME_RECORDS), len(set_code)))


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
    allowed.update(range(off(DESC_BANK),
                         off(DESC_BANK) + 2 * len(BASE_LOOK_DESCRIPTORS)))
    for sid in PROPERTY_SIDS:
        allowed.update(range(off(PROPERTY_TABLE + 4 * sid),
                             off(PROPERTY_TABLE + 4 * sid) + 4))
    get_code = _make_stub(GET_STUB, hook.GET_FAST, hook.GET_NONFAST, "getter")
    set_code = _make_stub(SET_STUB, hook.SET_FAST, hook.SET_NONFAST, "setter")
    prop_code = _make_property_stub(PROPERTY_GET_STUB)
    for addr, code in ((PROPERTY_GET_STUB, prop_code),
                       (GET_STUB, get_code), (SET_STUB, set_code),
                       (synth.SYNTH_NAME_TABLE, synth.SYNTH_NAME_RECORDS)):
        allowed.update(range(off(addr), off(addr) + len(code)))
    for _site, _stock, base, ret in DIRECT_SID_SITES:
        code = _make_direct_stub(base, ret)
        allowed.update(range(off(base), off(base) + len(code)))
    for site in (hook.GET_PATCH, hook.SET_PATCH):
        allowed.update(range(off(site), off(site) + len(hook.STOCK_GET_COMPARE)))
    allowed.update(range(off(PROPERTY_GET_PATCH),
                         off(PROPERTY_GET_PATCH) + len(STOCK_PROPERTY_GET_COMPARE)))
    allowed.update(range(off(SYNC_PATCH),
                         off(SYNC_PATCH) + len(PATCHED_SYNC_COMPARE)))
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

    ver = VERSION
    if "--version" in argv:
        i = argv.index("--version")
        check(i + 1 < len(argv), "--version requires a value")
        ver = int(argv[i + 1], 0)
    check(ver == VERSION, "this builder is fixed to version 0x3d00")
    check(ver not in CONSUMED_VERSIONS,
          "version collides with an existing build")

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

    verify_layout()
    old_csz = struct.unpack_from("<I", b0["plain"], BLOB_B_OFF + 16)[0]
    patched = probe_a.patch_validator(b0["plain"])
    patched = bytearray(patched)
    patched = patch_bank(patched)
    patched = patch_descriptor_bank(patched)
    patched = patch_property_entries(patched)
    patched = patch_hooks(patched)
    patched = patch_property_getter(patched)
    patched = patch_direct_stubs(patched)
    patched = patch_synchronizer(patched)
    patched = verify_property_domain(patched)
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
