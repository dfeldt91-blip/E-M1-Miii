#!/usr/bin/env python3
"""Make Picture Mode Saturation -2 completely desaturated (EXPERIMENTAL, E-M1 III 1.6).

  python3 tools/patch_sat_minus2.py IN.BIN OUT.BIN [--version 0x1680]

The ISP parameter builder (0x603da840) computes saturation output bytes
out+0=(55,SP), out+1=(56,SP) by selecting a saturation table pair based on
picture mode and request+1794 (signed Saturation, -2..+2), then interpolating.
The sharpness gain (out+2) is computed afterwards starting at 0x603daebd.

Stock: Saturation -2 uses a reduced-saturation table pair but is not fully
desaturated.
Patched: when request+1794 == -2, force out+0/out+1 to 0 before the sharpness
gain stage.  -1/0/+1/+2 are unchanged.  Sharpness gain is unchanged.

Hook: 0x603daebd (MOV (48,SP),a0; MOV (a0),d2; CMP 1,d2) -> JMP stub.
Stub lives in FF padding at 0x600d6a76 (adjacent above sharp_scale's stub).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
HOOK = 0x603DAEBD
HOOK_STOCK = bytes.fromhex("5c3078aa01")  # MOV (48,SP),a0; MOV (a0),d2; CMP 1,d2
HOOK_BACK = 0x603DAEC2
STUB_ADDR = 0x600D6A76

# Stub: if saturation(request+1794) == -2, out0=out1=0; then do replaced insns; jmp back.
STUB = bytes.fromhex(
    "5c0c"          # MOV (12,SP),a0
    "fa400207"      # MOVBU (1794,a0),d0
    "a0fe"          # CMP -2,d0
    "c907"          # BNE skip
    "00"            # CLR d0
    "f89237"        # MOVBU d0,(55,SP)
    "f89238"        # MOVBU d0,(56,SP)
    # skip:
    "5c30"          # MOV (48,SP),a0
    "78"            # MOV (a0),d2
    "aa01"          # CMP 1,d2
)
# Append JMP HOOK_BACK
_back_disp = HOOK_BACK - (STUB_ADDR + len(STUB) + 5)
STUB += b"\xdc" + struct.pack("<i", _back_disp)
STUB_LEN = len(STUB)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_at(m, base):
    o = lambda a: a - base  # noqa: E731
    check(bytes(m[o(HOOK):o(HOOK) + 5]) == HOOK_STOCK,
          "saturation hook at %#x differs" % HOOK)
    check(m[o(STUB_ADDR):o(STUB_ADDR) + STUB_LEN] == b"\xff" * STUB_LEN,
          "stub space at %#x not free" % STUB_ADDR)
    jmp = b"\xdc" + struct.pack("<i", STUB_ADDR - (HOOK + 5))
    m[o(STUB_ADDR):o(STUB_ADDR) + STUB_LEN] = STUB
    m[o(HOOK):o(HOOK) + 5] = jmp
    return STUB_LEN


def patch(main):
    m = bytearray(main)
    n = patch_at(m, BASE)
    print("  saturation -2 -> fully desaturated (stub %d B at %#x)" % (n, STUB_ADDR))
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
    print("wrote", dst)
    print("sha256", hashlib.sha256(open(dst, "rb").read()).hexdigest())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
