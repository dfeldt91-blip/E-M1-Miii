#!/usr/bin/env python3
"""build_heap_mods.py - firmware-only, table-driven heap module packer.

  python3 tools/build_heap_mods.py OLY_E_139_1600_0000_0000.BIN OUT.BIN \
      --mods cmode_video,sharp_scale [--version 0x1910] [--report]

Selected mods are split in two:

  * non-padding edits are baked into the firmware exactly as the normal builder
    does;
  * padding-resident code blobs are NOT written to their old 0xff addresses.
    They are packed into a small source blob in unused padding. On the first
    shutter half-press the proven HLS_EVENT stub mallocs RAM, copies the pack
    there, and publishes each module's heap address into unused RAM globals.
    Existing hook sites jump through trampolines that check a RAM READY flag.

Before READY is set each trampoline falls back to a tiny stub that replays only
the stock instructions the mod hook replaced, so a pre-init call is harmless.
No SD card, no file I/O, and no runtime writes into firmware code sections.

Supported mods are the verified code-only ones: cmode_video, sharp_scale.
Data-table mods (icons, curves) need pointer relocation and are not supported
yet.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import mn103  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_looks  # noqa: E402
import patch_malloc_test as pmt  # noqa: E402
from patch_look_library import Asm, _mov16, _movhu_store, _mov_imm32  # noqa: E402

BASE = modcore.BASE
PAD_LO, PAD_HI = 0x600d0000, 0x600e0000
SUPPORTED = {"cmode_video", "sharp_scale"}

# Fixed stubs and source pack, all inside the look-library-proven 0xff region.
HLS_STUB, SETUP = pmt.HLS_STUB, pmt.SETUP        # 0x600d5d00, 0x600d5e00
MALLOC, TRIED = pmt.MALLOC, pmt.TRIED
SD_HOOK, STOCK_CALL = pmt.SD_HOOK, pmt.STOCK_CALL
PACK_SRC = 0x600d5e80

# Runtime state lives in unused uncached RAM halfwords, never in firmware
# sections. The four-byte cells are 4-byte aligned; READY is published last.
READY = 0xa1e83100
SCP_SETTER, SCP_SETTER_STOCK = 0x602ca855, bytes.fromhex("4604828f01")

# One trampoline and one fallback per supported module. HOOKS is keyed by the
# module's original padding address (the address the mod's hook site used).
HOOKS = {
    0x600d6a80: {                              # cmode_video
        "mod": "cmode_video",
        "site": 0x608d522f,
        "tramp": 0x600d5f00,
        "cell": 0xa1e83104,
        "fallback": 0x600d5f40,
        "fallback_code": b"\xf1\xe2\x0c",      # MOV d0,a2; CLR d3
        "resume": 0x608d5236,
    },
    0x600d6a40: {                              # sharp_scale
        "mod": "sharp_scale",
        "site": 0x603dafee,
        "tramp": 0x600d5f20,
        "cell": 0xa1e83108,
        "fallback": 0x600d5f60,
        "fallback_code": b"\x5c\x2c\xf8\xb8\x37",  # MOV (44,SP),a0; MOVBU (55,SP),d0
        "resume": 0x603daff3,
    },
}

DEFAULT_VERSION = 0x1910


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def uncached(a):
    return 0xa0000000 | (a & 0x1fffffff)


def is_pad(a):
    return PAD_LO <= a < PAD_HI


def build_pack(modules):
    """Return (pack bytes, records) for the collected padding payloads."""
    pack = bytearray()
    records = []
    for mod_id, addr, payload in modules:
        hook = HOOKS.get(addr)
        check(hook is not None, "no trampoline defined for %#x" % addr)
        check(hook["mod"] == mod_id, "wrong trampoline for %s" % mod_id)
        while len(pack) % 4:
            pack.append(0xff)
        offset = len(pack)
        pack += payload
        cell = hook["cell"]
        records.append({
            "mod": mod_id,
            "addr": addr,
            "site": hook["site"],
            "tramp": hook["tramp"],
            "cell": cell,
            "fallback": hook["fallback"],
            "fallback_code": hook["fallback_code"],
            "resume": hook["resume"],
            "offset": offset,
            "size": len(payload),
        })
    return bytes(pack), records


def build_hls():
    """Half-press trampoline with the full [d2,d3,a2,a3] setup frame."""
    return pmt.build_hls(setup_mask=0xf0, setup_imm=24)


def trampoline(tramp, cell, fallback):
    """READY ? JMP (cell) : JMP fallback.

    The pointer cell is an uncached RAM global. Until the half-press setup has
    written it and published READY, control goes to the replay-only fallback.
    """
    a = Asm(tramp)
    a.emit(b"\xfc\xac" + struct.pack("<I", READY))  # MOVHU (READY),d0
    a.emit(b"\xfa\xc8\x5a\x5a")                     # CMP 0x5a5a,d0
    a.bne("fallback")                               # not ready -> stock prefix
    a.emit(_mov_imm32(0, cell))                     # MOV cell,a0
    a.emit(b"\xf0\x00")                             # MOV (a0),a0
    a.emit(b"\xf0\xf4")                             # JMP (a0)
    a.label("fallback")
    a.jmp(fallback)
    return a.result()


def fallback_stub(record):
    """Replay the stock prefix that the mod hook replaced, then resume."""
    a = Asm(record["fallback"])
    a.emit(record["fallback_code"])
    a.jmp(record["resume"])
    return a.result()


def build_setup(records, pack_size):
    """malloc, copy the pack, publish every heap pointer, return to HLS_EVENT."""
    a = Asm(SETUP)
    a.emit(_mov16(0, pack_size))
    a.call(MALLOC, 0, 4)                    # -> a0
    a.emit(b"\xb0\x00")                     # CMP 0,a0
    a.beq("skip")                           # malloc failed; leave fallbacks in place
    a.emit(b"\x93")                         # MOV a0,a3  heap base
    a.emit(_mov_imm32(0, PACK_SRC))         # a0 = source
    a.emit(b"\x9d")                         # MOV a3,a1  destination
    a.emit(_mov16(1, pack_size))            # d1 = byte count
    a.label("copy")
    a.emit(b"\xf0\x40")                     # MOVBU (a0),d0
    a.emit(b"\xf0\x51")                     # MOVBU d0,(a1)
    a.emit(b"\x41")                         # INC a0
    a.emit(b"\x45")                         # INC a1
    a.emit(b"\x29\xff")                     # ADD -1,d1
    a.bne("copy")
    for r in records:
        a.emit(b"\xf1\xdc")                 # MOV a3,d0
        a.emit(b"\xfc\xc0" + struct.pack("<I", r["offset"]))  # ADD offset,d0
        a.emit(_movhu_store(r["cell"]))     # low halfword (RAM global)
        a.emit(b"\xf8\xc4\x10")             # LSR 16,d0
        a.emit(_movhu_store(r["cell"] + 2))  # high halfword
    a.emit(_mov16(0, 0x5a5a))                # READY only after every pointer is written
    a.emit(_movhu_store(READY))
    a.emit(b"\xdf\xf0\x18")                 # RET [d2,d3,a2,a3],24
    a.label("skip")
    a.emit(b"\xdf\xf0\x18")                 # RET [d2,d3,a2,a3],24
    return a.result()


def decode_lines(buf, addr, size):
    lines = []
    i, pc = 0, addr
    while i < size:
        d = mn103.decode(buf, i, pc)
        if not d:
            lines.append("  %08x  ?? %s" % (pc, buf[i:i + 4].hex(" ")))
            i += 1
            pc += 1
            continue
        n, text, _ = d
        lines.append("  %08x  %s" % (pc, text))
        i += n
        pc += n
    return lines


def disassemble_report(img, setup, records):
    lines = []
    hls = build_hls()
    for name, addr, size in (("hls", HLS_STUB, len(hls)),
                             ("setup", SETUP, len(setup))):
        lines.append("%s @ %#x (%d bytes)" % (name, addr, size))
        lines += decode_lines(img[off(addr):off(addr) + size], addr, size)
        lines.append("")
    for r in records:
        tr = trampoline(r["tramp"], r["cell"], r["fallback"])
        lines.append("%s trampoline @ %#x (%d bytes), RAM cell %#x -> fallback %#x" %
                     (r["mod"], r["tramp"], len(tr), r["cell"], r["fallback"]))
        lines += decode_lines(tr, r["tramp"], len(tr))
        lines.append("  READY %#x = 0x5a5a after setup" % READY)
        fb = fallback_stub(r)
        lines.append("  fallback @ %#x (%d bytes)" % (r["fallback"], len(fb)))
        lines += decode_lines(fb, r["fallback"], len(fb))
        lines.append("")
        lines.append("%s: site %#x -> trampoline; heap+%#x (%d bytes)" %
                     (r["mod"], r["site"], r["offset"], r["size"]))
    return "\n".join(lines)


def build(stock, selected, version, report=False):
    modcore.verify_stock(stock)
    pack = modcore.load_pack(os.path.join(HERE, "..", "builder", "mods.json"))
    mods = {m["id"]: m for m in pack["mods"]}
    chosen = [m for m in pack["mods"] if m["id"] in selected]
    check(chosen, "no mods selected")
    for m in chosen:
        check(m["id"] in SUPPORTED, "%s is not a supported heap module" % m["id"])
        for need in m.get("requires", []):
            check(need in selected, "'%s' needs '%s'" % (m["title"], mods[need]["title"]))
        check(any(is_pad(int(a)) for _, a, _ in m["edits"]),
              "'%s' has no padding code to move" % m["title"])

    blocks = olyfw.unpack_blocks(stock)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    main = blocks[0]["plain"]
    img = bytearray(modcore.runtime_image(main))
    check(bytes(img[off(SCP_SETTER):off(SCP_SETTER) + len(SCP_SETTER_STOCK)]) == SCP_SETTER_STOCK,
          "stock SCP setter was modified")
    plains = [bytearray(b["plain"]) for b in blocks]
    owner = {}
    pad_edits = []

    for m in chosen:
        check(modcore.stock_digest(img, m["edits"], plains) == m["stock_sha256"],
              "'%s' does not match this firmware" % m["title"])
        for blk, addr, new in m["edits"]:
            addr = int(addr)
            new = bytes(new)
            if blk == 0:
                check(BASE <= addr and addr + len(new) <= BASE + len(img), "edit outside image")
                if is_pad(addr):
                    pad_edits.append((m["id"], addr, new))
                    continue                     # code goes to the heap pack instead
                buf, o = img, addr - BASE
            else:
                check(0 < blk < len(plains) and 0 <= addr + len(new) <= len(plains[blk]),
                      "edit outside block")
                buf, o = plains[blk], addr
            for x in (o, o + len(new) - 1):
                check(owner.get((blk, x), m["id"]) == m["id"], "'%s' and '%s' overlap" %
                      (owner.get((blk, x)), m["title"]))
            for x in range(o, o + len(new)):
                owner[(blk, x)] = m["id"]
            buf[o:o + len(new)] = new

    check(pad_edits, "selected mods have no padding code")
    pack_bytes, records = build_pack(pad_edits)
    setup = build_setup(records, len(pack_bytes))
    hls = build_hls()
    check(len(hls) < 0x80 and len(setup) < PACK_SRC - SETUP, "bootstrap stubs too large")
    check(PACK_SRC + len(pack_bytes) <= min(r["tramp"] for r in records),
          "module pack overlaps the trampoline area")

    ranges = [(HLS_STUB, HLS_STUB + len(hls), "HLS stub"),
              (SETUP, SETUP + len(setup), "setup stub"),
              (PACK_SRC, PACK_SRC + len(pack_bytes), "module pack")]
    for r in records:
        fb = fallback_stub(r)
        tr = trampoline(r["tramp"], r["cell"], r["fallback"])
        ranges += [(r["tramp"], r["tramp"] + len(tr), "trampoline for %s" % r["mod"]),
                   (r["fallback"], r["fallback"] + len(fb), "fallback for %s" % r["mod"])]
    ordered = sorted(ranges)
    for (lo, hi, what), (nlo, _, _) in zip(ordered, ordered[1:]):
        check(hi <= nlo, "%s overlaps the next region" % what)
    for lo, hi, what in ranges:
        check(set(img[off(lo):off(hi)]) == {0xff}, "%s %#x..%#x not free" % (what, lo, hi))

    img[off(HLS_STUB):off(HLS_STUB) + len(hls)] = hls
    img[off(SETUP):off(SETUP) + len(setup)] = setup
    img[off(PACK_SRC):off(PACK_SRC) + len(pack_bytes)] = pack_bytes
    for r in records:
        tr = trampoline(r["tramp"], r["cell"], r["fallback"])
        img[off(r["tramp"]):off(r["tramp"]) + len(tr)] = tr
        fb = fallback_stub(r)
        img[off(r["fallback"]):off(r["fallback"]) + len(fb)] = fb

    for r in records:
        site = r["site"]
        expected = b"\xdc" + struct.pack("<i", r["addr"] - site)
        check(bytes(img[off(site):off(site) + 5]) == expected,
              "hook site %#x does not jump to %#x" % (site, r["addr"]))
        img[off(site):off(site) + 5] = b"\xdc" + struct.pack("<i", r["tramp"] - site)

    check(bytes(img[off(SD_HOOK):off(SD_HOOK) + 5]) == STOCK_CALL, "HLS_EVENT call differs")
    img[off(SD_HOOK):off(SD_HOOK) + 5] = b"\xdc" + struct.pack("<i", HLS_STUB - SD_HOOK)

    if report:
        print(disassemble_report(img, setup, records))

    new_main = modcore.rebuild_main(main, img)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else bytes(b["plain"]), bytes(tail))
    check(len(out) == len(stock), "firmware size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    return bytes(out), records, len(pack_bytes)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else DEFAULT_VERSION
    selected = set(argv[argv.index("--mods") + 1].split(",")) if "--mods" in argv else set(SUPPORTED)
    check(selected <= SUPPORTED, "unsupported mods: %s" % sorted(selected - SUPPORTED))

    fw, records, pack_size = build(olyfw.read(src), selected, ver, report="--report" in argv)
    with open(dst, "wb") as fh:
        fh.write(fw)
    print("wrote %s  version %#06x  (%d bytes)" % (dst, ver, len(fw)))
    print("  heap pack %#x (%d bytes), %d module(s)" % (PACK_SRC, pack_size, len(records)))
    for r in records:
        print("  %-16s site %#x -> trampoline %#x -> heap+%#x (%d B)" %
              (r["mod"], r["site"], r["tramp"], r["offset"], r["size"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
