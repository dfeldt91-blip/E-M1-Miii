#!/usr/bin/env python3
"""Generate minimal per-mode H/S/M isolation builds for camera debugging.

    python3 tools/patch_hsm_isolation.py MODE IN.BIN OUT.BIN

MODE is one of:
  version   -- version-label change only, no runtime code changes
  setter    -- setter hook/stub and tables only
  getter    -- getter hook/stub and tables only
  getter_proven -- camera-proven remap-only getter; no sign/clamp, no private frame
  getter_orig   -- exact proven getter at 0x600d6200 with original tables; no 0x607f writes
  storage   -- both getter and setter hooks/stubs, no rendering change
  render    -- render hook, LUT bank, and tables only, no SID hooks
  full      -- all changes (same as tools/patch_per_mode_hsm.py)

This tool never flashes or tests on a camera.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import hsm_curves  # noqa: E402
import hsm_render_stub as hs  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_per_mode_hsm as p  # noqa: E402
import patch_per_profile_tone as old  # noqa: E402

MODES = ("version", "setter", "getter", "getter_proven", "getter_orig",
         "storage", "render", "full")
# 0x4001/0x4002/0x4004 were the first isolation set. 0x4004 bootlooped; moving
# the saved state above the nested call frame (0x4005) did not fix it. 0x4008
# used the proven flow but still rebooted: 0x607f3000+ is above the boot-loaded
# image and inside runtime RAM, so 0x4009 returns to the original 0x600d area.
VERSIONS = {"version": 0x4000, "storage": 0x4007, "render": 0x4006,
            "setter": 0x4003, "getter": 0x4005, "getter_proven": 0x4008,
            "getter_orig": 0x4009, "full": p.VERSION}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def off(addr):
    return addr - modcore.BASE


def patch_runtime(img, mode):
    check(mode in MODES, "unknown isolation mode %r" % mode)
    p.ensure_toolchain()
    render, getter, _, _ = hs.verify()
    bank = hsm_curves.bank_bytes()
    tables = hs.tables()
    setter = old.assemble(old.STUB_SRC, p.SET_STUB_AT, {
        "getorig": old.GET_PROFILE,
        "sids": hs.PHYS_SIDS_AT,
        "profmap": hs.PROFILE_MAP_AT,
        "fast": old.SET_FAST,
        "nonfast": old.SET_NONFAST,
    })
    check(len(setter) <= 0x100, "setter stub grew past its slot")
    proven_getter = old.assemble(old.STUB_SRC, hs.SIGN_STUB_AT, {
        "getorig": old.GET_PROFILE,
        "sids": hs.PHYS_SIDS_AT,
        "profmap": hs.PROFILE_MAP_AT,
        "fast": old.GET_FAST,
        "nonfast": old.GET_NONFAST,
    })
    check(len(proven_getter) <= 0x100, "proven getter stub grew past its slot")
    orig_getter = old.assemble(old.STUB_SRC, old.STUB_GET, {
        "getorig": old.GET_PROFILE,
        "sids": old.SID_TABLE,
        "profmap": old.PROFILE_MAP_ADDR,
        "fast": old.GET_FAST,
        "nonfast": old.GET_NONFAST,
    })
    check(len(orig_getter) <= old.STUB_SET - old.STUB_GET,
          "original getter stub overlaps setter slot")

    sid_modes = ("setter", "getter", "getter_proven", "getter_orig",
                 "storage", "full")
    if mode in sid_modes:
        if mode in ("getter", "getter_proven", "getter_orig", "storage", "full"):
            check(img[off(p.GET_HOOK):off(p.GET_HOOK) + len(p.GET_STOCK)] ==
                  p.GET_STOCK, "stock getter hook bytes differ")
        if mode in ("setter", "storage", "full"):
            check(img[off(p.SET_HOOK):off(p.SET_HOOK) + len(p.SET_STOCK)] ==
                  p.SET_STOCK, "stock setter hook bytes differ")
        if mode == "getter_orig":
            check(set(img[off(old.STUB_GET):off(old.PROFILE_MAP_ADDR + 0x10)]) ==
                  {0xff}, "original proven storage region is not free")
        else:
            check(set(img[off(hs.SIGN_STUB_AT):off(p.SET_STUB_END)]) == {0xff},
                  "SID stub region is not free")

    if mode == "render" or mode == "full":
        check(img[off(p.RENDER_HOOK):off(p.RENDER_HOOK) + len(p.RENDER_STOCK)] ==
              p.RENDER_STOCK, "stock render hook bytes differ")
        check(set(img[off(hs.LUT_BANK):off(hs.PROFILE_MAP_AT)]) == {0xff},
              "LUT/render region is not free")
        check(set(img[off(hs.STUB_AT):off(hs.PROFILE_MAP_AT)]) == {0xff},
              "render stub region is not free")

    if mode == "full":
        check(set(img[off(hs.PROFILE_MAP_AT):off(p.SET_STUB_END)]) == {0xff},
              "full table/stub region is not free")

    # Tables are required by both the storage remap stubs and the fixed renderer.
    if mode not in ("version", "getter_orig"):
        img[off(hs.PROFILE_MAP_AT):off(hs.PROFILE_MAP_AT) + len(tables)] = tables

    if mode == "getter_orig":
        sids = struct.pack("<%dH" % len(old.PHYSICAL_SIDS), *old.PHYSICAL_SIDS)
        profiles = struct.pack("<%dH" % len(old.PROFILE_MAP), *old.PROFILE_MAP)
        img[off(old.SID_TABLE):off(old.SID_TABLE) + len(sids)] = sids
        img[off(old.PROFILE_MAP_ADDR):off(old.PROFILE_MAP_ADDR) +
            len(profiles)] = profiles

    if mode == "getter_orig":
        img[off(old.STUB_GET):off(old.STUB_GET) + len(orig_getter)] = orig_getter
        img[off(p.GET_HOOK):off(p.GET_HOOK) + len(p.GET_STOCK)] = p.hook_bytes(
            p.GET_HOOK, old.STUB_GET, len(p.GET_STOCK))
    elif mode == "getter_proven":
        img[off(hs.SIGN_STUB_AT):off(hs.SIGN_STUB_AT) + len(proven_getter)] = \
            proven_getter
        img[off(p.GET_HOOK):off(p.GET_HOOK) + len(p.GET_STOCK)] = p.hook_bytes(
            p.GET_HOOK, hs.SIGN_STUB_AT, len(p.GET_STOCK))
    elif mode in ("getter", "storage", "full"):
        img[off(hs.SIGN_STUB_AT):off(hs.SIGN_STUB_AT) + len(getter)] = getter
        img[off(p.GET_HOOK):off(p.GET_HOOK) + len(p.GET_STOCK)] = p.hook_bytes(
            p.GET_HOOK, hs.SIGN_STUB_AT, len(p.GET_STOCK))

    if mode in ("setter", "storage", "full"):
        img[off(p.SET_STUB_AT):off(p.SET_STUB_AT) + len(setter)] = setter
        img[off(p.SET_HOOK):off(p.SET_HOOK) + len(p.SET_STOCK)] = p.hook_bytes(
            p.SET_HOOK, p.SET_STUB_AT, len(p.SET_STOCK))

    if mode == "render" or mode == "full":
        img[off(hs.LUT_BANK):off(hs.LUT_BANK) + len(bank)] = bank
        img[off(hs.STUB_AT):off(hs.STUB_AT) + len(render)] = render
        img[off(p.RENDER_HOOK):off(p.RENDER_HOOK) + len(p.RENDER_STOCK)] = \
            p.hook_bytes(p.RENDER_HOOK, hs.STUB_AT, len(p.RENDER_STOCK))
    return img


def patch_firmware(fw, mode):
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "bad input checksum")
    b0 = blocks[0]
    stock_img = bytearray(modcore.runtime_image(b0["plain"]))
    patched = patch_runtime(bytearray(stock_img), mode)
    out_main = modcore.rebuild_main(b0["plain"], patched)
    version = VERSIONS[mode]

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tl = bytearray(b["head"]), bytearray(b["tail"])
        plain = out_main if i == 0 else b["plain"]
        if i == 0:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tl, 16, version)
        out += olyfw.build_block(bytes(head), plain, bytes(tl))

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "bad output checksum")
    check(modcore.runtime_image(again[0]["plain"]) == patched,
          "runtime repack changed the image")
    return bytes(out)


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 1
    mode, src, dst = argv
    out = patch_firmware(olyfw.read(src), mode)
    with open(dst, "wb") as fh:
        fh.write(out)
    print("mode %s version %#x" % (mode, VERSIONS[mode]))
    print("wrote %s" % dst)
    print("sha256 %s" % hashlib.sha256(out).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
