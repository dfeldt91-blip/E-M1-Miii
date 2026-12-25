#!/usr/bin/env python3
"""White frame for picture modes, switched by the SCP colour-space item (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_frame_profile.py IN.BIN OUT.BIN [--version 0x1722] [--no-labels]

Companion of tools/patch_frame_white.py (--no-white --layer0-white), which turns the Frame art
effect's masks into a clean white border. This patch makes the Frame modules run for ordinary
picture modes (Natural, Vivid, ...), not only Art Filters, with the switch in the SCP:

- Switch: the SCP colour-space item becomes "Frame Effect" Off / On (blob B labels). The composer
  reads the colour-space value that the capture snapshot builders store at job+26086 - it makes no
  call into the settings layer (the settings getter call in the chain builder froze the camera at
  boot; reported 2026-12-19, sRGB user, so the switch was off).
- Composer: the dispatcher 0x603816c5 calls the picture-mode chain builder 0x60395eb9 (thunk to
  0x60398689). The call at 0x60381717 is redirected to a stub that calls the original builder,
  then, when the switch is on:
    * forces byte[job+0x15c0] = 1   (frame style/enable: R+533, the ISP consumer guard);
    * appends the three Frame modules 0x6038b70d / 0x6038baff / 0x6038bbb3 after the picture
      chain slots (base job+0x2ae8, stride 12, count u16[job+0x2c32]), zero-filled and
      null-terminated, and adds 3 to the count.
  This is the frame-only injection recommended in docs/FRAME_EFFECT_PICTURE_MODES.md. The old
  approach (routing picture jobs into the Art chain builder) crashed (test 1.727).
- Colour space: the switch is the real Color Space value, so a photo taken with the switch on is
  Adobe RGB (the frame itself is white). Decoupling that needs a patch at the value's consumer.

Not done here: the Art Effect property path (0xf5d1) is untouched, so Art Filters keep their own
Art Effect selection.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_B_END = 0x60c6c000, 0xc4afe0, 0x612f1000
GET, SID = 0x602ca6a5, 0x3c          # settings getter - NOT called from the composer (boot freeze)
CS_FIELD = 26086                    # colour-space value the capture snapshot builder stores in the job
TITLE_OLD, TITLE_NEW, HELP = 0x58, 0x2ff, 0x1cf
VAL_OLD = {0x6aa: 0x5ae, 0x673: 0xc6}   # -> the Off / On strings every On/Off menu uses

CALL_SITE, CALL_STOCK = 0x60381717, bytes.fromhex("dda24701000004")
ORIG = 0x60395eb9                    # picture-mode chain builder (thunk to 0x60398689)
FR0, FR1, FR2 = 0x6038b70d, 0x6038baff, 0x6038bbb3   # Frame request / descriptor / submit
STUB = 0x600de000
COMPOSE_SRC = """add -16,sp
mov d0,(4,sp)
mov d1,(8,sp)
mov a0,(12,sp)
call orig,[],4
mov d0,(0,sp)
cmp 0,d0
bne 9f
mov (12,sp),a0
movhu (26086,a0),d0
cmp 0,d0
beq 9f
mov 1,d1
movbu d1,(0x15c0,a0)
mov 0x2c32,a1
add a0,a1
mov 0x2ae8,d1
add a0,d1
movhu (a1),d0
udfu01 12,d0
add d0,d1
mov d1,a0
clr d0
mov d0,(4,a0)
mov d0,(8,a0)
mov d0,(16,a0)
mov d0,(20,a0)
mov d0,(28,a0)
mov d0,(32,a0)
mov d0,(36,a0)
mov FR0,d0
mov d0,(a0)
mov FR1,d0
mov d0,(12,a0)
mov FR2,d0
mov d0,(24,a0)
movhu (a1),d0
add 3,d0
movhu d0,(a1)
9:
mov (0,sp),d0
add 16,sp
ret [],4
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


LOG = print          # the mod builder points this at its own log


def code_edits(m, passthrough=False):
    """Composer and call site, on the main block or the runtime image.

    passthrough: diagnostic stub that only calls the original builder and returns - it appends
    nothing and reads nothing, so a freeze with it means the call-site redirect itself, not the
    frame logic.
    """
    import patch_aspect
    o = lambda a: a - BASE  # noqa: E731
    check(set(m[o(STUB):o(STUB) + 0x80]) == {0xff}, "stub area not free")
    src = "call orig,[],4\nret [],4\n" if passthrough else COMPOSE_SRC
    code = patch_aspect.assemble_syms(src, STUB, {"orig": ORIG, "FR0": FR0, "FR1": FR1, "FR2": FR2})
    check(len(code) <= 0x80, "composer too long")
    m[o(STUB):o(STUB) + len(code)] = code
    check(bytes(m[o(CALL_SITE):o(CALL_SITE) + 7]) == CALL_STOCK, "picture builder call differs")
    call = patch_aspect.assemble_syms("call compose,[],4", CALL_SITE, {"compose": STUB})
    check(len(call) == 7, "call length")
    m[o(CALL_SITE):o(CALL_SITE) + 7] = call
    LOG("  composer %#x (%d B): %s; call %#x -> %#x"
        % (STUB, len(code), "pass-through diagnostic" if passthrough else
           "picture chain + 3 Frame modules when the switch is on", CALL_SITE, STUB))


def label_edits(gui):
    """The expanded blob B: the colour-space item's title and value lists become Frame Effect Off/On."""
    nval = 0
    for i in range(0, len(gui) - 24, 4):
        a = struct.unpack_from("<iHHI", gui, i)
        b = struct.unpack_from("<iHHI", gui, i + 12)
        if (a[0], a[1], a[2], b[0], b[1], b[2]) == (0, 4, 0x6aa, 1, 4, 0x673):
            # only the colour-space item's lists (not Edit Filename's): referenced right after the
            # item's help label {4, 0x1cf, cond}, as its second list, or by the SCP text record
            ptr = struct.pack("<I", BLOB_B + i)
            j = gui.find(ptr)
            ok = False
            while j >= 0:
                before = struct.unpack_from("<HH", gui, j - 8)
                if before == (4, HELP) or struct.unpack_from("<HH", gui, j - 16) == (4, HELP) or \
                        struct.unpack_from("<I", gui, j + 4)[0] == 2:
                    ok = True
                j = gui.find(ptr, j + 1)
            if ok:
                struct.pack_into("<H", gui, i + 6, VAL_OLD[0x6aa])
                struct.pack_into("<H", gui, i + 12 + 6, VAL_OLD[0x673])
                nval += 1
    ntitle = 0
    pat = struct.pack("<HH", 4, TITLE_OLD)
    i = gui.find(pat)
    while i >= 0:
        if i % 4 == 0 and struct.unpack_from("<HH", gui, i + 8) == (4, HELP):
            struct.pack_into("<H", gui, i + 2, TITLE_NEW)
            ntitle += 1
        i = gui.find(pat, i + 1)
    check(nval >= 3 and ntitle >= 1, "labels: %d value lists, %d titles" % (nval, ntitle))
    LOG("  labels: %d value lists Off/On, %d titles 'Frame Effect'" % (nval, ntitle))
    return nval, ntitle


def patch(main, labels=True, passthrough=False):
    m = bytearray(main)
    code_edits(m, passthrough)
    if not labels:      # lab testing: blob B edits collide with the lab's stand-in hooks
        LOG("  labels: skipped (--no-labels)")
        return bytes(m)

    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    label_edits(gui)
    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (BLOB_B_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"], labels="--no-labels" not in argv,
                     passthrough="--diag-passthrough" in argv)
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
