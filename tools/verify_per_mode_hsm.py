#!/usr/bin/env python3
"""Static, read-only verifier for tools/patch_per_mode_hsm.py.

    python3 tools/verify_per_mode_hsm.py [CANDIDATE.BIN]

Rebuilds the reviewed 0x3f01 candidate entirely in memory from the official 1.6
base, checks its deterministic SHA-256, block checksums, version labels, blob-B
round trip, remote blocks, exact hook bytes, LUT/tables/stub bytes, and every
runtime diff range. If CANDIDATE.BIN is supplied it must be byte-identical.

This tool never writes a firmware file, flashes a camera, or runs the camera.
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

EXPECTED_SHA256 = (
    "3de77659bec6bf9238cf2746afc38860518c90dfa14e9dac11b06f989d4a56f3")

# Addresses that must remain stock in the reviewed route.
SENTINELS = (
    (0x6005fa9c, 8, "shared property getter entry"),
    (0x6005fb1b, 6, "generic raw copy"),
    (0x60347dc8, 23, "rejected cached rendering filler"),
    (0x60d00969, 1, "cache-hit branch"),
)

REQUIRED_DIFFS = (
    p.GET_HOOK, p.SET_HOOK, p.RENDER_HOOK,
    hs.LUT_BANK, hs.PROFILE_MAP_AT, hs.PHYS_SIDS_AT,
    hs.STUB_AT, hs.SIGN_STUB_AT, p.SET_STUB_AT,
)


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def in_allowed(lo, hi):
    """Diff ranges are inclusive; ALLOWED_RANGES are half-open and may abut."""
    merged = []
    for alo, ahi in sorted(p.ALLOWED_RANGES):
        if merged and alo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], ahi)
        else:
            merged.append([alo, ahi])
    return any(alo <= lo and hi < ahi for alo, ahi in merged)


def contains(ranges, addr):
    return any(lo <= addr <= hi for lo, hi in ranges)


def main(argv):
    p.ensure_toolchain()
    fw = olyfw.read(modcore.STOCK_NAME)
    modcore.verify_stock(fw)
    out, meta = p.patch_firmware(fw, return_meta=True)
    digest = hashlib.sha256(out).hexdigest()
    if digest != EXPECTED_SHA256:
        fail("deterministic hash is %s, expected %s" % (digest, EXPECTED_SHA256))

    blocks = meta["stock"]
    head_ver = struct.unpack_from("<H", blocks[0]["head"], 16)[0]
    tail_ver = struct.unpack_from("<H", blocks[0]["tail"], 16)[0]
    if head_ver == p.VERSION or tail_ver == p.VERSION or head_ver != tail_ver:
        fail("official base already carries the candidate version label")
    rebuilt = olyfw.unpack_blocks(out)
    out_head = struct.unpack_from("<H", rebuilt[0]["head"], 16)[0]
    out_tail = struct.unpack_from("<H", rebuilt[0]["tail"], 16)[0]
    if out_head != p.VERSION or out_tail != p.VERSION:
        fail("output version head=%#x tail=%#x, expected %#x" %
             (out_head, out_tail, p.VERSION))

    for i in range(1, len(blocks)):
        if blocks[i]["plain"] != rebuilt[i]["plain"]:
            fail("non-main block %d changed" % i)

    stock_img = bytearray(modcore.runtime_image(blocks[0]["plain"]))
    patched_img = bytearray(modcore.runtime_image(rebuilt[0]["plain"]))
    if modcore.rebuild_main(rebuilt[0]["plain"], patched_img) != rebuilt[0]["plain"]:
        fail("blob-B/runtime repack is not byte-identical")

    ranges = p.diff_ranges(stock_img, patched_img)
    for lo, hi in ranges:
        if not in_allowed(lo, hi):
            fail("runtime diff %#x..%#x is outside the reviewed windows" % (lo, hi))
    for addr in REQUIRED_DIFFS:
        if not contains(ranges, addr):
            fail("required address %#x was not patched" % addr)

    for addr, size, label in SENTINELS:
        o = addr - modcore.BASE
        if patched_img[o:o + size] != stock_img[o:o + size]:
            fail("%s at %#x is not stock" % (label, addr))

    # Exact hook encodings.
    hooks = (
        (p.RENDER_HOOK, hs.hook_bytes(), "render"),
        (p.GET_HOOK, hs.get_hook_bytes(), "getter"),
        (p.SET_HOOK, p.hook_bytes(p.SET_HOOK, p.SET_STUB_AT, len(p.SET_STOCK)),
         "setter"),
    )
    for site, expected, label in hooks:
        o = site - modcore.BASE
        if patched_img[o:o + len(expected)] != expected:
            fail("%s hook bytes at %#x differ" % (label, site))

    # Exact static payloads.
    payloads = (
        (hs.LUT_BANK, hsm_curves.bank_bytes(), "LUT bank"),
        (hs.PROFILE_MAP_AT, hs.tables(), "profile/SID tables"),
        (hs.STUB_AT, meta["render"], "render stub"),
        (hs.SIGN_STUB_AT, meta["getter"], "sign getter stub"),
        (p.SET_STUB_AT, meta["setter"], "setter stub"),
    )
    for addr, expected, label in payloads:
        o = addr - modcore.BASE
        if patched_img[o:o + len(expected)] != expected:
            fail("%s bytes at %#x differ" % (label, addr))

    if argv:
        candidate = olyfw.read(argv[0])
        if candidate != out:
            fail("candidate %s differs from the deterministic rebuild" % argv[0])
        print("candidate byte-identical: %s" % argv[0])

    print("Per-mode H/S/M static verification: OK")
    print("  sha256: %s" % digest)
    print("  version: %#x" % p.VERSION)
    print("  runtime diffs: %d bytes in %d ranges, all inside reviewed windows" %
          (sum(hi - lo + 1 for lo, hi in ranges), len(ranges)))
    print("  stub sizes: render=%#x getter=%#x setter=%#x" %
          (len(meta["render"]), len(meta["getter"]), len(meta["setter"])))
    print("  LUT bank: %#x..%#x (%#x bytes)" %
          (hs.LUT_BANK, hs.LUT_BANK + len(meta["bank"]), len(meta["bank"])))
    for lo, hi in ((hs.LUT_BANK, hs.STUB_AT), (hs.STUB_AT, p.SET_STUB_END),
                   (p.GET_HOOK, p.GET_HOOK + len(p.GET_STOCK)),
                   (p.SET_HOOK, p.SET_HOOK + len(p.SET_STOCK)),
                   (p.RENDER_HOOK, p.RENDER_HOOK + len(p.RENDER_STOCK))):
        print("  window %#x..%#x" % (lo, hi))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
