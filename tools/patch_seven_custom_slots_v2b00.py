#!/usr/bin/env python3
"""patch_seven_custom_slots_v2b00.py - second hook build: SCP selector link.

  python3 tools/patch_seven_custom_slots_v2b00.py IN.BIN OUT.BIN [--report]

E-M1 Mark III official 1.6 only. Input must be
`OLY_E_139_1600_0000_0000.BIN` with SHA-256
4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac.

This adds the proven SCP child-selector link to the camera-negative `0x2a00`
layers. The resulting build was camera-tested and caused a boot loop. DO NOT
USE OR REBUILD THIS VARIANT. Keep it only for audit. The user alone flashes and
tests. The assistant never flashes.

Layers:

  0. Camera-proven Probe A: seven distinct pipeline-6 compounds for SID 0x6f.
  1. At 0x600d8800, an eight-entry u16 bank indexed by the main GUI value:
       0->0x0137, 1->0x0138, 2->0x0139, 3->0x013b, 4->0x00d3,
       5->0x013a, 6->0x00d3, 7->0x0136.
  2. Hand-assembled getter/setter stubs at 0x600d8900/0x600d8980. The patch
     sites are after the stock `EXTHU d2` instruction, so the stub receives the
     zero-extended incoming SID in d2. For SID 0xd3 only, the stub calls the
     unpatched original getter with SID 0x6f, then replaces d2 with bank[G].
     The recursion guard is the SID test itself: SID 0x6f falls straight back
     into the stock comparison path. The setter keeps its value in a2.
  3. Validator records 0x604da820+0x14*i and six decompressed blob-B descriptor
     rows are repointed to Custom's six-look list/ALT/name tables. The physical
     effect SIDs keep their {0x6be9, converter 0..5} property entries, so their
     stored values stay independent.
  4. New in `0x2b00`: seven `0x611c1f70 record +4` u16 fields are changed to
     `0x0008`. PROVEN chain: record +4 -> builder id 3 -> 0x60df44b1 -> child
     +0x40 -> 0x611cab38 key 8 -> 0x60df4964 -> six rows at 0x611c9ac4.

Deliberately not included: Art Filter slots, a new main-menu slot, any literal
EXIF patch, Probe B lower live-cell edits, a move to property word 0x9d11, use
of the reserved 0x600d7000-0x600d7800 area, the NOP at `0x60e079b2`, and any
per-slot base-look initialization.

Version is fresh: 0x2b00.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import mn103  # noqa: E402
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_probe_a_seven_compounds as probe_a  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B, BLOB_B_OFF, BLOB_END, off, off_b, check,
)

BASE_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
VERSION = 0x2B00
CONSUMED_VERSIONS = frozenset((0x2500, 0x2600, 0x2700, 0x2800, 0x2900, 0x2A00))

BANK = 0x600D8800
BANK_VALUES = [0x0137, 0x0138, 0x0139, 0x013B, 0x00D3, 0x013A, 0x00D3, 0x0136]

GET_PATCH = 0x602EEED6
GET_FAST = 0x602EEEDF
GET_NONFAST = 0x602EEEEE
GET_ORIGINAL_GETTER = 0x602EEED1
GET_STUB = 0x600D8900

SET_PATCH = 0x602EEF39
SET_FAST = 0x602EEF42
SET_NONFAST = 0x602EEF53
SET_STUB = 0x600D8980

STUB_LIMIT = 0x600D8A00
STOCK_GET_COMPARE = bytes.fromhex("2d7017a6c014a6c111")
STOCK_SET_COMPARE = bytes.fromhex("2d7017a6c016a6c113")

EFFECT_VALIDATORS = [
    (0x604DA820, 0x0136), (0x604DA834, 0x0137), (0x604DA848, 0x0138),
    (0x604DA85C, 0x0139), (0x604DA870, 0x013A), (0x604DA884, 0x013B),
]
EFFECT_ROWS = [
    (0x611BB68C, 0x0136), (0x611BB740, 0x0137), (0x611BB7D0, 0x0138),
    (0x611BB860, 0x0139), (0x611BB8F0, 0x013A), (0x611BB9A4, 0x013B),
]

# `0x611c1f70` records are stride 12; `+4` is passed as builder seed 3.
# (GUI value, `record +4` address, stock u16). All seven stock words were
# re-read from official blob B before this build was authorized.
SCP_SELECTOR_FIELDS = [
    (7, 0x611C1FC8, 0x0045),
    (0, 0x611C1F74, 0x001C),
    (1, 0x611C1F80, 0x0032),
    (2, 0x611C1F8C, 0x0042),
    (5, 0x611C1FB0, 0x0043),
    (3, 0x611C20DC, 0x0046),
    (6, 0x611C1FBC, 0x0044),
]
SCP_SELECTOR_VALUE = 0x0008


# ---------------------------------------------------------------------------
# Minimal deterministic MN103 encoder for the handful of opcodes used here.
# ---------------------------------------------------------------------------

def _find_op(mnemonic, regs, imms):
    wanted = set(regs) | set(imms)
    cands = [o for o in mn103.OPS
             if o.mn == mnemonic and wanted <= {f[1] for f in o.fields}]
    unique = {}
    for o in cands:
        key = (o.size, o.fixmask, o.fixval, tuple(o.fields))
        unique[key] = o
    check(len(unique) == 1,
          "mn103 encoder: %s has %d unique candidate encodings"
          % (mnemonic, len(unique)))
    return next(iter(unique.values()))


def _branch_field(op):
    keys = [f[1] for f in op.fields
            if f[0] == "imm" and f[1] in ("d8", "d16", "d32")]
    check(len(keys) == 1, "mn103 encoder: branch field is ambiguous")
    return keys[0]


def _encode(op, regs, imms, pc):
    size = op.size
    word = op.fixval
    for kind, name, pos, width in op.fields:
        if kind == "reg":
            word |= (regs[name] & 3) << pos
    buf = bytearray(word.to_bytes(size, "big"))
    for kind, name, pos, width in op.fields:
        if kind == "imm":
            value = imms[name] & ((1 << width) - 1)
            buf[pos // 8:pos // 8 + width // 8] = value.to_bytes(width // 8, "little")
    decoded = mn103.decode(bytes(buf), 0, pc)
    check(decoded is not None and decoded[0] == size,
          "mn103 encoder: generated undecodable bytes for %s" % op.mn)
    return bytes(buf)


class Stub:
    def __init__(self, base):
        self.base = base
        self.items = []
        self.labels = {}

    def label(self, name):
        check(name not in self.labels, "duplicate stub label %s" % name)
        self.labels[name] = sum(item["size"] for item in self.items)
        return self

    def add(self, mnemonic, regs=None, imms=None, target=None):
        regs = dict(regs or {})
        imms = dict(imms or {})
        op = _find_op(mnemonic, regs, imms)
        bfield = _branch_field(op) if target is not None else None
        if bfield is not None and bfield not in imms:
            imms[bfield] = 0
        offset = sum(item["size"] for item in self.items)
        item = {"mn": mnemonic, "regs": regs, "imms": imms, "op": op,
                "branch": bfield, "target": target, "offset": offset,
                "size": op.size}
        self.items.append(item)
        return self

    def assemble(self, description):
        for item in self.items:
            pc = self.base + item["offset"]
            item["bytes"] = _encode(item["op"], item["regs"], item["imms"], pc)
        total = sum(len(item["bytes"]) for item in self.items)
        check(self.base + total <= STUB_LIMIT,
              "%s stub overflows its slot (%d bytes)" % (description, total))

        code = bytearray()
        for item in self.items:
            if item["target"] is None:
                code += item["bytes"]
                continue
            target = item["target"]
            if isinstance(target, str):
                check(target in self.labels, "unknown stub label %s" % target)
                target_addr = self.base + self.labels[target]
            else:
                target_addr = int(target)
            pc = self.base + item["offset"]
            disp = target_addr - pc
            width = 8 if item["branch"] == "d8" else (16 if item["branch"] == "d16" else 32)
            lo, hi = -(1 << (width - 1)), (1 << (width - 1)) - 1
            check(lo <= disp <= hi,
                  "%s stub branch displacement %#x out of %d-bit range" %
                  (description, disp, width))
            imms = dict(item["imms"])
            imms[item["branch"]] = disp
            encoded = _encode(item["op"], item["regs"], imms, pc)
            decoded = mn103.decode(encoded, 0, pc)
            check(decoded is not None and decoded[2].get("target") == target_addr,
                  "%s stub branch at %#x does not land at %#x" %
                  (description, pc, target_addr))
            item["bytes"] = encoded
            code += encoded

        # Final linear decode gate: every byte must belong to a known opcode.
        linear = bytearray()
        for item in self.items:
            decoded = mn103.decode(bytes(code), item["offset"], self.base + item["offset"])
            check(decoded is not None and decoded[0] == item["size"],
                  "%s stub linear decode failed at %#x" %
                  (description, self.base + item["offset"]))
            linear += item["bytes"]
        check(bytes(linear) == bytes(code), "%s stub linear decode mismatch" % description)
        return bytes(code)


def _make_stub(base, fast, nonfast, description):
    stub = Stub(base)
    stub.add("MOV imm16,Dn", {"Dn": 1}, {"imm16": 0x00D3})
    stub.add("CMP Dm,Dn", {"Dm": 1, "Dn": 2})
    stub.add("BNE (d8,PC)", target="done")
    stub.add("MOV imm16,Dn", {"Dn": 0}, {"imm16": 0x006F})
    stub.add("CALL label", imms={"d32": 0, "regs": 0xE0, "imm8": 0x14},
             target=GET_ORIGINAL_GETTER)
    stub.add("CMP imm8,Dn", {"Dn": 0}, {"imm8": 7})
    stub.add("BHI (d8,PC)", target="fallback")
    stub.add("ADD Dm,Dn", {"Dm": 0, "Dn": 0})
    stub.add("MOV Dm,An", {"Dm": 0, "An": 0})
    stub.add("ADD imm32,An", {"An": 0}, {"imm32": BANK})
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


def _hook_bytes(site, stub, stock):
    op = _find_op("JMP label", {}, {"d32": 0})
    disp = stub - site
    check(-(1 << 31) <= disp < (1 << 31), "hook displacement out of range")
    jump = _encode(op, {}, {"d32": disp}, site)
    decoded = mn103.decode(jump, 0, site)
    check(decoded is not None and decoded[2].get("target") == stub,
          "hook branch at %#x does not land at %#x" % (site, stub))
    return jump + b"\xcb" * (len(stock) - len(jump))


# ---------------------------------------------------------------------------
# Patch layers.
# ---------------------------------------------------------------------------

def patch_bank(m):
    area = off(BANK)
    check(set(m[area:area + 2 * len(BANK_VALUES)]) == {0xFF},
          "SID bank area is not free 0xff padding")
    data = struct.pack("<%dH" % len(BANK_VALUES), *BANK_VALUES)
    m[area:area + len(data)] = data
    print("  bank %#x: %s" % (BANK, [hex(x) for x in BANK_VALUES]))
    return m


def patch_hooks(m):
    for site, stock, description in ((GET_PATCH, STOCK_GET_COMPARE, "getter"),
                                     (SET_PATCH, STOCK_SET_COMPARE, "setter")):
        at = off(site)
        check(bytes(m[at:at + len(stock)]) == stock,
              "%s patch site does not match stock compare sequence" % description)

    get_code = _make_stub(GET_STUB, GET_FAST, GET_NONFAST, "getter")
    set_code = _make_stub(SET_STUB, SET_FAST, SET_NONFAST, "setter")
    for addr, code, description in ((GET_STUB, get_code, "getter"),
                                    (SET_STUB, set_code, "setter")):
        at = off(addr)
        check(set(m[at:at + len(code)]) == {0xFF},
              "%s stub area is not free 0xff padding" % description)
        m[at:at + len(code)] = code
        print("  %s stub %#x: %d bytes" % (description, addr, len(code)))

    get_hook = _hook_bytes(GET_PATCH, GET_STUB, STOCK_GET_COMPARE)
    set_hook = _hook_bytes(SET_PATCH, SET_STUB, STOCK_SET_COMPARE)
    m[off(GET_PATCH):off(GET_PATCH) + len(get_hook)] = get_hook
    m[off(SET_PATCH):off(SET_PATCH) + len(set_hook)] = set_hook

    for site, hook, fast, nonfast, description in (
            (GET_PATCH, get_hook, GET_FAST, GET_NONFAST, "getter"),
            (SET_PATCH, set_hook, SET_FAST, SET_NONFAST, "setter")):
        decoded = mn103.decode(hook, 0, site)
        check(decoded is not None and decoded[2].get("target") ==
              (GET_STUB if description == "getter" else SET_STUB),
              "%s hook branch target mismatch" % description)
        check(hook[5:] == b"\xcb" * 4, "%s hook padding is not NOP" % description)
        print("  %s hook %#x -> stub %#x, resumes fast %#x / nonfast %#x"
              % (description, site,
                 GET_STUB if description == "getter" else SET_STUB, fast, nonfast))
    return m


def patch_effect_validators(m):
    for addr, sid in EFFECT_VALIDATORS:
        at = off(addr)
        rec = bytes(m[at:at + 20])
        check(struct.unpack_from("<H", rec, 0)[0] == sid,
              "effect validator %#x has the wrong SID" % addr)
        check(rec[2:4] == b"\x80\x00" and rec[14:16] == b"\x40\x00"
              and rec[16:20] == b"\x00\x06\x00\x00",
              "effect validator %#x suffix differs from stock" % addr)
        struct.pack_into("<IIH", m, at + 4, 0x604BCB74, 0x604AE89C, 0x0180)
        print("  validator %#x (SID %#x): list/ALT/total -> cb74/e89c/180"
              % (addr, sid))
    return m


def patch_scp_selector_fields(gui):
    check(len(SCP_SELECTOR_FIELDS) == 7,
          "expected exactly seven SCP selector fields")
    check([g for g, _, _ in SCP_SELECTOR_FIELDS] == [7, 0, 1, 2, 5, 3, 6],
          "SCP selector GUI order differs from the documented seven slots")
    check(len({a for _, a, _ in SCP_SELECTOR_FIELDS}) == 7,
          "SCP selector addresses are not unique")

    # Stock table has no key-8 seed; after this patch exactly the seven
    # standard slots should have one.
    for i in range(32):
        field = 0x611C1F70 + 12 * i + 4
        got = struct.unpack_from("<H", gui, off_b(field))[0]
        check(got != SCP_SELECTOR_VALUE,
              "SCP selector field %#x already has key 8" % field)

    for gui_value, field, stock in SCP_SELECTOR_FIELDS:
        record = field - 4
        check((record - 0x611C1F70) % 12 == 0,
              "SCP selector field %#x is not 12-byte record +4" % field)
        key = struct.unpack_from("<H", gui, off_b(record))[0]
        check(key == gui_value,
              "SCP record %#x key is %#x, expected %#x"
              % (record, key, gui_value))
        got = struct.unpack_from("<H", gui, off_b(field))[0]
        check(got == stock,
              "SCP selector field %#x is %#x, expected stock %#x"
              % (field, got, stock))
        struct.pack_into("<H", gui, off_b(field), SCP_SELECTOR_VALUE)
        print("  SCP selector GUI %d record %#x +4: %#x -> %#x"
              % (gui_value, record, stock, SCP_SELECTOR_VALUE))

    expected_indices = {(field - 4 - 0x611C1F70) // 12
                        for _, field, _ in SCP_SELECTOR_FIELDS}
    check(expected_indices <= set(range(32)),
          "SCP selector field lies outside the 32-record table")
    patched_indices = []
    for i in range(32):
        field = 0x611C1F70 + 12 * i + 4
        if struct.unpack_from("<H", gui, off_b(field))[0] == SCP_SELECTOR_VALUE:
            patched_indices.append(i)
    check(len(patched_indices) == 7 and
          set(patched_indices) == expected_indices,
          "SCP selector key-8 postcheck found unexpected records %s"
          % [hex(i) for i in patched_indices])
    return gui


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) ==
          bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    for addr, sid in EFFECT_ROWS:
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
        gui[at + 28:at + 32] = struct.pack("<I", 0x611B3F94)
        gui[at + 32:at + 34] = b"\x06\x00"
        print("  descriptor row %#x (SID %#x): Custom title/list/name/count"
              % (addr, sid))

    gui = patch_scp_selector_fields(gui)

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
          "recompressed blob B does not decode to the edit")
    print("  blob B %#x -> %#x compressed bytes" % (csz, len(packed)))
    return bytes(main)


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
    check(0 < ver <= 0xFFFF, "version must be a 16-bit hex value")
    check(ver not in CONSUMED_VERSIONS,
          "version collides with an existing build; use a fresh value")

    patched = probe_a.patch_validator(b0["plain"])
    patched = bytearray(patched)
    patched = patch_bank(patched)
    patched = patch_hooks(patched)
    patched = patch_effect_validators(patched)
    patched = patch_blob_b(bytes(patched))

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
                                 bytes(patched) if i == 0 else b["plain"],
                                 bytes(tail))
    check(len(out) == len(fw), "firmware size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again),
          "output block checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
    check(rebuilt == out, "output round trip failed")
    for i, b in enumerate(again):
        check(b["plain"] == (bytes(patched) if i == 0 else blocks[i]["plain"]),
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
