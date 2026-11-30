#!/usr/bin/env python3
"""ABANDONED / DO NOT USE: every camera-tested getter-hook variant rebooted.

Static patch tool for per-picture-mode H/S/M tone curves (E-M1 III 1.6).

    MN10300_BIN=.../mn10300-elf/bin python3 tools/patch_per_mode_hsm.py IN.BIN OUT.BIN

This tool writes a candidate firmware file, but it is not a flash tool. It applies
the complete reviewed design from docs/PER_MODE_HSM_CURVE_DESIGN.md:

* per-profile storage hook at 0x602eef39 (setter), using the proven physical SID
  table from patch_per_profile_tone.py;
* signed getter hook at 0x602eeed6, which replaces the old storage getter hook and
  sign-extends the three remapped H/S/M SIDs from the 16-bit SID cache;
* post-Gradation curve overlay at 0x603df610, composing three signed H/S/M LUTs
  over the base curve in the caller-owned 512-byte curve buffer;
* 45 axis LUTs in 0x607f3000..0x607f8a00, stubs/tables in 0x607f8a00..0x607f9100;
* firmware version label 0x3f01 (0x3e00 and 0x3f00 both camera-negative).

The rejected cached-rendering filler at 0x60347dc8, the shared property getter
entry 0x6005fa9c, global MOVBU/EXTBU sites, and boot-RAM/panorama free areas are
never touched.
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
import patch_per_profile_tone as old  # noqa: E402

VERSION = 0x3f01
BASE = modcore.BASE

# Additional allocation above the render/tables/sign-getter stubs.
SET_STUB_AT = 0x607f9000
SET_STUB_END = 0x607f9100
SET_HOOK = old.SET_PATCH
SET_STOCK = old.STOCK_SET_COMPARE

GET_HOOK = hs.GET_SITE
GET_STOCK = hs.GET_STOCK
RENDER_HOOK = hs.SITE
RENDER_STOCK = hs.SITE_STOCK

# Every runtime byte this tool may change must fall in one of these windows.
ALLOWED_RANGES = (
    (hs.LUT_BANK, hs.STUB_AT),
    (hs.STUB_AT, SET_STUB_END),
    (GET_HOOK, GET_HOOK + len(GET_STOCK)),
    (SET_HOOK, SET_HOOK + len(SET_STOCK)),
    (RENDER_HOOK, RENDER_HOOK + len(RENDER_STOCK)),
)


def ensure_toolchain():
    """Use the discovered local mn103 binutils unless MN10300_BIN is set."""
    if os.environ.get("MN10300_BIN"):
        return
    fallback = os.path.expanduser(
        "~/Documents/Firmware Modding/third_party/mn103-binutils")
    if os.path.exists(os.path.join(fallback, "mn10300-elf-as")):
        os.environ["MN10300_BIN"] = fallback


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def off(addr):
    return addr - BASE


def jmp_bytes(site, target):
    data = b"\xdc" + struct.pack("<i", target - site)
    check(len(data) == 5, "JMP is not 5 bytes")
    return data


def hook_bytes(site, target, stock_len):
    data = jmp_bytes(site, target) + b"\xcb" * (stock_len - 5)
    check(len(data) == stock_len, "hook length differs from stock window")
    return data


def patch_runtime(img, return_meta=False):
    """Apply the static patch to a mutable runtime image and return it."""
    check(isinstance(img, bytearray), "runtime image must be mutable")
    ensure_toolchain()

    # Lock the render/sign stubs before writing anything.
    render, getter, render_listing, getter_listing = hs.verify()
    bank = hsm_curves.bank_bytes()
    check(len(bank) == hs.LUT_STRIDE * 3, "LUT bank size changed")

    # Free-area assertions before writing.
    for lo, hi in ((hs.LUT_BANK, hs.STUB_AT), (hs.STUB_AT, SET_STUB_END)):
        check(set(img[off(lo):off(hi)]) == {0xff},
              "free region %#x..%#x is not all 0xff" % (lo, hi))

    # Stock hook windows before writing.
    for name, site, stock in (
            ("render", RENDER_HOOK, RENDER_STOCK),
            ("getter", GET_HOOK, GET_STOCK),
            ("setter", SET_HOOK, SET_STOCK)):
        check(img[off(site):off(site) + len(stock)] == stock,
              "stock %s hook bytes at %#x differ" % (name, site))

    # Setter: same proven remap stub as patch_per_profile_tone, relocated to the
    # new free area so it can coexist with the Panorama mod's 0x600d6200 claim.
    setter = old.assemble(old.STUB_SRC, SET_STUB_AT, {
        "getorig": old.GET_PROFILE,
        "sids": hs.PHYS_SIDS_AT,
        "profmap": hs.PROFILE_MAP_AT,
        "fast": old.SET_FAST,
        "nonfast": old.SET_NONFAST,
    })
    check(len(setter) <= 0x100, "setter stub grew past its 0x100-byte slot")
    check(SET_STUB_AT + len(setter) <= SET_STUB_END,
          "setter stub overlaps its slot end")
    setter_listing = hs.decode(setter, SET_STUB_AT)
    check(setter_listing[-1][2] == "JMP 0x%08x" % old.SET_NONFAST,
          "setter stub does not tail-call the stock nonfast path")

    # Data first, then stubs, then the three narrow hooks.
    img[off(hs.LUT_BANK):off(hs.LUT_BANK) + len(bank)] = bank
    tables = hs.tables()
    img[off(hs.PROFILE_MAP_AT):off(hs.PROFILE_MAP_AT) + len(tables)] = tables
    img[off(hs.STUB_AT):off(hs.STUB_AT) + len(render)] = render
    img[off(hs.SIGN_STUB_AT):off(hs.SIGN_STUB_AT) + len(getter)] = getter
    img[off(SET_STUB_AT):off(SET_STUB_AT) + len(setter)] = setter

    img[off(RENDER_HOOK):off(RENDER_HOOK) + len(RENDER_STOCK)] = hook_bytes(
        RENDER_HOOK, hs.STUB_AT, len(RENDER_STOCK))
    img[off(GET_HOOK):off(GET_HOOK) + len(GET_STOCK)] = hook_bytes(
        GET_HOOK, hs.SIGN_STUB_AT, len(GET_STOCK))
    img[off(SET_HOOK):off(SET_HOOK) + len(SET_STOCK)] = hook_bytes(
        SET_HOOK, SET_STUB_AT, len(SET_STOCK))

    if return_meta:
        return img, {
            "render": render,
            "getter": getter,
            "setter": setter,
            "render_listing": render_listing,
            "getter_listing": getter_listing,
            "setter_listing": setter_listing,
            "bank": bank,
            "tables": tables,
        }
    return img


def patch_firmware(fw, return_meta=False):
    """Patch a complete official 1.6 firmware image in memory."""
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == modcore.MODEL_ID,
          "first block is not the E-M1 III main code block")

    stock_img = bytearray(modcore.runtime_image(b0["plain"]))
    if return_meta:
        patched, meta = patch_runtime(stock_img, return_meta=True)
    else:
        patched = patch_runtime(stock_img)
    check(modcore.rebuild_main(b0["plain"], patched) != b0["plain"],
          "runtime patch produced no byte change")

    out_main = modcore.rebuild_main(b0["plain"], patched)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tl = bytearray(b["head"]), bytearray(b["tail"])
        plain = out_main if i == 0 else b["plain"]
        if i == 0:
            struct.pack_into("<H", head, 16, VERSION)
            struct.pack_into("<H", tl, 16, VERSION)
        out += olyfw.build_block(bytes(head), plain, bytes(tl))

    check(len(out) == len(fw), "firmware size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again),
          "output block checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
    check(rebuilt == out, "output block repack failed")
    check(modcore.runtime_image(again[0]["plain"]) == patched,
          "blob-B/runtime repack changed the patched image")

    if return_meta:
        meta["stock"] = blocks
        return bytes(out), meta
    return bytes(out)


def diff_ranges(stock_img, patched_img):
    diff = [i for i in range(len(stock_img)) if stock_img[i] != patched_img[i]]
    out = []
    for i in diff:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(BASE + lo, BASE + hi) for lo, hi in out]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    out, meta = patch_firmware(fw, return_meta=True)
    with open(dst, "wb") as fh:
        fh.write(out)
    blocks = meta["stock"]
    stock_img = bytearray(modcore.runtime_image(blocks[0]["plain"]))
    patched_img = bytearray(modcore.runtime_image(
        olyfw.unpack_blocks(out)[0]["plain"]))
    print("wrote %s" % dst)
    print("sha256 %s" % hashlib.sha256(out).hexdigest())
    print("version %#x" % VERSION)
    for lo, hi in diff_ranges(stock_img, patched_img):
        print("  runtime %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
