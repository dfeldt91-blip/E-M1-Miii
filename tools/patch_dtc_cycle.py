#!/usr/bin/env python3
"""Digital Teleconverter button cycles 1x / 2x / 3x (EXPERIMENTAL, E-M1 Mark III 1.6).

  python3 tools/patch_dtc_cycle.py IN.BIN OUT.BIN [--version 0x1f02]

How DTC works (see docs/DTC_PROBE.md):
- 0x22 MODE_DIGITAL_ZOOM_ONOFF is the on/off switch, 0x21 MODE_DIGITAL_ZOOM the
  zoom in percent (100/200/300 = 1x/2x/3x). 0x21 has no validator clamp.
- The DTC button is button function 0x22; its press action is 0x1e
  DIGITAL_ZOOM. The press dispatcher (0x60cc4648) indexes the jump table
  0x60f37cdc with action-1, so action 0x1e uses cell 0x60f37d50 = 0x60cc480c.
- 0x60cc480c calls 0x60cc8282, which does the AF-pad work and then, at
  0x60cc82ce..0x60cc82e4, toggles the setting:
      d0 = get(0x22); d1 = (d0 != 1); set(0x22, d1)   ; CALL 0x60cb1a73
  and afterwards updates the DTC display (0x60cc5d26).
- The ratio sync handlers then force 0x21 to 200 (on) or 100 (off), and the
  crop builders (0x60313257, 0x60314e6f) compute the crop factor as ratio/100
  by integer division, so only whole factors are expressible.

This tool redirects the single set(0x22) call at 0x60cc82e4 (in GUI blob B) to a
stub in free main-block space (0x600df000). The stub replaces the toggle with:

  r = get(0x21)
  r = r < 150 ? 200 : r < 250 ? 300 : 100
  if get(0x22) != (r > 100): set(0x22, r > 100)   # only on a change
  set(0x21, r)                                   # final say

so each press advances 2x -> 3x -> 1x -> 2x. The 0x22 write happens only on the
transitions where the stock sync handler would compute the same ratio anyway
(1x->2x writes 1, 3x->1x writes 0), so a late-running sync cannot break 3x.
The rest of the stock handler (AF pad, display update) still runs.

NOT CAMERA-TESTED. 3x produces a 1/3-size centre crop; clamps, JPEG size, EXIF
and the 2x-shaped AF-area remap at 3x still need a camera test.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import mn103  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF = 0x60c6c000, 0xc4afe0
BLOB_END = 0x612f1000
HOOK = 0x60cc82e4              # CALL 0x60cb1a73 (set 0x22) inside the DTC handler
HOOK_STOCK = 0x60cb1a73
HOOK_TAIL = b"\xa0\x14"        # trailing bytes of that CALL encoding (kept)
STUB = 0x600df000              # free main-block padding (0xff, no other mod uses it)
GET, SET = 0x602eeec8, 0x602cb975


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def stub_bytes(at):
    """The cycle stub, each instruction decode-verified against the MN103 table."""
    code = bytearray()

    def add(expected, hx):
        b = bytes.fromhex(hx)
        d = mn103.decode(b, 0, at + len(code))
        check(d is not None and d[0] == len(b) and d[1] == expected,
              "stub encoding %r decodes as %r" % (expected, d and d[1]))
        code.extend(b)

    def call(expected, target, tail):
        a = at + len(code)
        add(expected, "dd" + struct.pack("<i", target - a).hex() + tail)

    add("ADD -4,SP", "f8fe fc")
    add("MOV d2,(0,SP)", "4a00")
    add("MOV 33,d0", "8021")                       # 0x21
    call("CALL 0x%08x" % GET, GET, "0004")
    add("MOV d0,d2", "82")
    add("MOV 0xc8,d1", "2dc800")                   # 200
    add("CMP d1,d2", "a6")
    add("BEQ 0x%08x" % (at + 0x20), "c80d")
    add("MOV 0x12c,d1", "2d2c01")                  # 300
    add("CMP d1,d2", "a6")
    add("BEQ 0x%08x" % (at + 0x25), "c80c")
    add("MOV 0xc8,d2", "2ec800")                   # default -> 200
    add("BRA 0x%08x" % (at + 0x28), "ca0a")
    add("MOV 0x12c,d2", "2e2c01")                  # was 200 -> 300
    add("BRA 0x%08x" % (at + 0x28), "ca05")
    add("MOV 0x64,d2", "2e6400")                   # was 300 -> 100
    add("MOV 34,d0", "8022")                       # 0x22
    call("CALL 0x%08x" % GET, GET, "0004")
    add("MOV 0x64,d1", "2d6400")                   # 100
    add("CMP d1,d2", "a6")
    add("BLE 0x%08x" % (at + 0x3b), "c306")
    add("MOV 1,d1", "8501")
    add("BRA 0x%08x" % (at + 0x3d), "ca04")
    add("MOV 0,d1", "8500")
    add("CMP d0,d1", "a1")
    add("BEQ 0x%08x" % (at + 0x49), "c80b")
    add("MOV 34,d0", "8022")
    call("CALL 0x%08x" % SET, SET, "e010")
    add("MOV 33,d0", "8021")
    add("MOV d2,d1", "89")
    call("CALL 0x%08x" % SET, SET, "e010")
    add("MOV (0,SP),d2", "5a00")
    add("ADD 4,SP", "f8fe 04")
    add("RET", "dfa014")                          # matches the CALL tail at the hook site
    return bytes(code)


def patch(main):
    m = bytearray(main)
    check(bytes(m[off(STUB):off(STUB) + 0x100]) == b"\xff" * 0x100, "stub area not free")
    stub = stub_bytes(STUB)

    hdr = BLOB_B_OFF
    check(bytes(m[hdr:hdr + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, hdr + 16)[0]
    raw = bytearray(olycompress.unpack(bytes(m), hdr))
    check(olycompress.pack(bytes(raw)) == bytes(m[hdr + 32:hdr + 32 + csz]),
          "blob B does not recompress identically")
    cell = HOOK - BLOB_B
    check(HOOK + struct.unpack_from("<i", raw, cell + 1)[0] == HOOK_STOCK
          and bytes(raw[cell + 5:cell + 7]) == HOOK_TAIL,
          "DTC handler call site is not the stock set(0x22)")

    m[off(STUB):off(STUB) + len(stub)] = stub
    struct.pack_into("<i", raw, cell + 1, STUB - HOOK)
    c = olycompress.pack(bytes(raw))
    limit = (BLOB_END - BASE) - (hdr + 32)
    check(len(c) <= limit, "blob B does not fit")
    m[hdr + 32:hdr + 32 + len(c)] = c
    m[hdr + 32 + len(c):hdr + 32 + csz] = b"\xff" * (csz - len(c))
    struct.pack_into("<I", m, hdr + 16, len(c))
    check(olycompress.unpack(bytes(m), hdr) == bytes(raw), "blob B does not decode to the edit")

    print("  DTC handler set(0x22) call %#x (%#x -> stub %#x)"
          % (HOOK, HOOK_STOCK, STUB))
    print("  stub %d bytes: cycle 0x21 100/200/300, keep 0x22 = (0x21 > 100)" % len(stub))
    print("  blob B compressed %#x -> %#x bytes" % (csz, len(c)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                  struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
