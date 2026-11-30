#!/usr/bin/env python3
"""Build the selected E-M1 III mods with the Caduceus/PEN-F patch system.

Caduceus does not execute code from malloc'd RAM and never stores into the
loaded firmware image: its MN103 code is assembled into pre-registered free
space, hooks are short jmp/call stubs, and runtime state (if any) lives in
heap or proven .bss. This builder follows that rule exactly.

  python3 tools/build_pen_style_static.py STOCK.BIN OUT.BIN \
      --mods cmode_video,sharp_scale --version 1.914

The two supported code-only mods are assembled with mn10300-elf-as/ld/objcopy,
every replaced stock byte is verified, and the edit list is applied to the
official firmware. No half-press loader, no malloc, no trampolines, no pointer
cells and no runtime writes.
"""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import modcore  # noqa: E402
import olyfw  # noqa: E402

TOOLCHAIN = os.path.join(os.path.dirname(HERE), "..", "Firmware Modding",
                         "third_party", "mn103-binutils")
SUPPORTED = ("cmode_video", "sharp_scale")

# Each section name maps to the address and the mod edit it supplies.
SECTIONS = {
    "cmode_video": (0x600d6a80, "cmode_video"),
    "cmode_hook": (0x608d522f, "cmode_video"),
    "sharp_scale": (0x600d6a40, "sharp_scale"),
    "sharp_hook": (0x603dafee, "sharp_scale"),
    "sharp_prefix": (0x603daf60, "sharp_scale"),
}

HOOKS = {
    "cmode_hook": ("cmode_video", 7),       # jmp + nop + nop
    "sharp_hook": ("sharp_scale", 5),       # jmp
}

FF_CODE = ("cmode_video", "sharp_scale")


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def exe(name, explicit):
    value = explicit or shutil.which("mn10300-elf-" + name)
    if not value:
        value = os.path.join(TOOLCHAIN, "mn10300-elf-" + name)
    check(os.path.isfile(value), "missing mn10300-elf-%s: %s" % (name, value))
    return os.path.abspath(value)


def byte_lines(data):
    return ["  .byte " + ", ".join("0x%02x" % b for b in data[i:i + 16])
            for i in range(0, len(data), 16)]


def make_source(selected, mods):
    lines = ["/* Generated from builder/mods.json; assembled with mn10300-elf-gas. */"]
    used = []
    for name in SECTIONS:
        if SECTIONS[name][1] not in selected:
            continue
        used.append(name)
        addr, mod_id = SECTIONS[name]
        source = next(m for m in mods if m["id"] == mod_id)
        payload = next(bytes(new) for blk, a, new in source["edits"]
                       if blk == 0 and addr_num(a) == addr)
        lines.append('.section .%s,"ax"' % name)
        if name in HOOKS:
            target, size = HOOKS[name]
            check(size == len(payload), "%s size is not %d" % (name, size))
            lines.append("  jmp %s" % target)
            lines += ["  nop"] * (size - 5)
        else:
            if name in FF_CODE:
                lines.append(".global %s" % name)
                lines.append("%s:" % name)
            lines += byte_lines(payload)
    ld = ["SECTIONS {"]
    for name in used:
        ld.append(" .%s 0x%08x : { *(.%s) }" % (name, SECTIONS[name][0], name))
    ld.append("}")
    return "\n".join(lines) + "\n", "\n".join(ld) + "\n", used


def assemble(work, selected, mods, tools):
    src, ld, used = make_source(selected, mods)
    s, l, o = tools
    with open(os.path.join(work, "mods.s"), "w") as fh:
        fh.write(src)
    with open(os.path.join(work, "mods.ld"), "w") as fh:
        fh.write(ld)
    obj, elf = (os.path.join(work, x) for x in ("mods.o", "mods.elf"))
    subprocess.run([s, "-o", obj, os.path.join(work, "mods.s")], check=True)
    subprocess.run([l, "--no-relax", "-T", os.path.join(work, "mods.ld"),
                    "-o", elf, obj], check=True)
    sections = {}
    for name in used:
        out = os.path.join(work, name + ".bin")
        subprocess.run([o, "-O", "binary", "--only-section=." + name,
                        elf, out], check=True)
        with open(out, "rb") as fh:
            sections[name] = fh.read()
    return sections


def addr_num(a):
    return int(a, 16) if isinstance(a, str) else int(a)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(stock, selected, version, tools, verbose=False):
    modcore.verify_stock(stock)
    pack = modcore.load_pack(os.path.join(HERE, "..", "builder", "mods.json"))
    mods = {m["id"]: m for m in pack["mods"]}
    check(selected and selected <= set(SUPPORTED), "unsupported mods: %s" %
          sorted(selected - set(SUPPORTED)))
    chosen = [m for m in pack["mods"] if m["id"] in selected]
    for m in chosen:
        for need in m["requires"]:
            check(need in selected, "'%s' needs '%s'" % (m["id"], need))

    blocks = olyfw.unpack_blocks(stock)
    check(all(b["stored"] == b["calc"] for b in blocks), "input checksum failed")
    main = blocks[0]["plain"]
    img = bytearray(modcore.runtime_image(main))
    plains = [bytearray(b["plain"]) for b in blocks]

    for m in chosen:
        check(modcore.stock_digest(img, m["edits"], plains) == m["stock_sha256"],
              "%s does not match this firmware" % m["id"])

    with tempfile.TemporaryDirectory(prefix="em1iii-penstyle-") as work:
        sections = assemble(work, selected, chosen, tools)
    for name, (addr, mod) in SECTIONS.items():
        if name not in sections or mod not in selected:
            continue
        data = sections[name]
        expected = next(bytes(new) for blk, a, new in mods[mod]["edits"]
                        if blk == 0 and addr_num(a) == addr)
        check(data == expected, "%s assembled %s, expected %s" %
              (name, data.hex(), expected.hex()))
        if name in FF_CODE:
            check(set(img[addr - modcore.BASE:addr - modcore.BASE + len(data)]) == {0xff},
                  "%s is not free 0xff space" % name)
        if verbose:
            print("  %-13s %08x %3d B %s" % (name, addr, len(data), sha(data)[:12]))

    owner = {}
    for m in chosen:
        for blk, a, new in m["edits"]:
            addr = addr_num(a)
            name = next(n for n, (sa, sm) in SECTIONS.items()
                        if sm == m["id"] and sa == addr)
            new = sections[name]
            if blk == 0:
                check(modcore.BASE <= addr and addr + len(new) <= modcore.BASE + len(img),
                      "edit outside image")
                buf, o = img, addr - modcore.BASE
            else:
                check(0 < blk < len(plains) and 0 <= addr + len(new) <= len(plains[blk]),
                      "edit outside block")
                buf, o = plains[blk], addr
            for x in (o, o + len(new) - 1):
                check(owner.get((blk, x), m["id"]) == m["id"], "edits overlap")
            for x in range(o, o + len(new)):
                owner[(blk, x)] = m["id"]
            buf[o:o + len(new)] = new

    out_main = modcore.rebuild_main(main, img)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        plain = out_main if i == 0 else bytes(plains[i])
        if i == 0:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(stock), "firmware size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum failed")
    check(modcore.runtime_image(again[0]["plain"]) == bytes(img), "runtime image mismatch")
    check(bytes(again[0]["plain"][0x6081795c - modcore.BASE:
                                  0x6081795c - modcore.BASE + 5]) ==
          bytes(main[0x6081795c - modcore.BASE:0x6081795c - modcore.BASE + 5]),
          "HLS_EVENT hook was modified")
    return bytes(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock")
    p.add_argument("out")
    p.add_argument("--mods", default=",".join(SUPPORTED))
    p.add_argument("--version", default="1.914")
    p.add_argument("--as", dest="assembler")
    p.add_argument("--ld", dest="linker")
    p.add_argument("--objcopy")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)
    try:
        tools = (exe("as", a.assembler), exe("ld", a.linker), exe("objcopy", a.objcopy))
        data = build(open(a.stock, "rb").read(),
                     set(a.mods.split(",")), modcore.bcd_version(a.version),
                     tools, a.verbose)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out + ".part", "wb") as fh:
            fh.write(data)
        os.replace(a.out + ".part", a.out)
        print("wrote %s (%d bytes, version %s)" % (a.out, len(data), a.version))
        print("sha256 %s" % sha(data))
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        p.exit(1, "Build failed: %s\n" % error)


if __name__ == "__main__":
    sys.exit(main())
