#!/usr/bin/env python3
"""Static verifier for E1399999_LookLibrary_v1808.BIN and its card file.

  python3 tools/verify_look_library.py CANDIDATE.BIN [CARD_DIR]

Checks stock base, block checksums, version, every patched site, blob round
trips, and deterministic rebuild. Nothing here touches the camera.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modcore  # noqa: E402
import olycompress  # noqa: E402
import olyfw  # noqa: E402
import patch_look_library as lib  # noqa: E402
import patch_looks  # noqa: E402
import patch_picture_mode_button as pmb  # noqa: E402


def main(argv):
    if len(argv) < 1:
        print(__doc__)
        return 1
    path = argv[0]
    card_dir = argv[1] if len(argv) > 1 else None
    fw = olyfw.read(path)
    blocks = olyfw.unpack_blocks(fw)
    assert all(b["stored"] == b["calc"] for b in blocks), "bad block checksum"
    ver = struct.unpack_from("<H", blocks[0]["head"], 16)[0]
    assert ver == 0x1808, "version is %#06x, expected 0x1808" % ver
    assert struct.unpack_from("<H", blocks[0]["tail"], 16)[0] == ver, "tail version differs"
    m = blocks[0]["plain"]
    o = lib.off

    # Hooks.
    assert bytes(m[o(lib.SITE):o(lib.SITE) + 5]) == \
        b"\xdc" + struct.pack("<i", lib.ENGINE - lib.SITE), "colour builder hook differs"
    # v1808 must not hook the stock SCP setter: menu/half-press writes reboot.
    setter_site = 0x602ca855
    assert bytes(m[o(setter_site):o(setter_site) + 5]) == bytes.fromhex("4604828f01"), \
        "stock SCP setter was modified"
    assert bytes(m[o(lib.BUTTON):o(lib.BUTTON) + len(lib.RAM_BUTTON_STUB)]) == \
        lib.RAM_BUTTON_STUB, "button stub differs"
    assert bytes(m[o(lib.ENGINE + 0x60):o(lib.ENGINE + 0x75)]) == lib.RAM_GET, \
        "engine get-index block differs"
    assert struct.unpack_from("<I", m, o(lib.ENGINE + 0x60) + 2)[0] == lib.ACTIVE, \
        "engine active-index pointer differs"
    assert struct.unpack_from("<I", m, o(lib.ENGINE + 0xb4) + 2)[0] == lib.BUILTIN, \
        "fallback table pointer differs"
    assert m[o(lib.BUILTIN):o(lib.BUILTIN) + 720] == lib.look_data(lib.DEFAULT_LOOKS), \
        "fallback look table differs"
    assert m[o(lib.SNAP_TABLE):o(lib.SNAP_TABLE) + lib.N * lib.SCP_REC] == \
        lib.scp_data(lib.DEFAULT_LOOKS), "fallback SCP table differs"

    # v1808 helpers: snapshot pointer, camera apply, card write-back.
    for label, addr, code in (("snapshot pointer", lib.SNAP_PTR, lib.SNAP_PTR_CODE),
                              ("SCP apply", lib.APPLY, lib.APPLY_CODE),
                              ("SCP save", lib.SAVE, lib.SAVE_CODE)):
        assert bytes(m[o(addr):o(addr) + len(code)]) == code, "%s helper differs" % label
    assert bytes(m[o(lib.STRINGS):o(lib.STRINGS) + 20]) == b"C:\\EM1MOD\\LOOKS.BIN\0", \
        "file path differs"
    assert bytes(m[o(lib.STRINGS + 0x20):o(lib.STRINGS + 0x22)]) == b"w\0", "file mode differs"
    assert "??" not in lib.disassemble_report(m), "a patched stub does not disassemble cleanly"

    # Patched regions must not overlap.
    regions = ((lib.ENGINE, lib.GMAP + 16), (lib.LOADER, lib.LOADER_END),
               (lib.BUILTIN, lib.BUILTIN + 720),
               (lib.SNAP_TABLE, lib.SNAP_TABLE + lib.N * lib.SCP_REC),
               (lib.SNAP_PTR, lib.SNAP_PTR + len(lib.SNAP_PTR_CODE)),
               (lib.APPLY, lib.APPLY + len(lib.APPLY_CODE)),
               (lib.SAVE, lib.SAVE + len(lib.SAVE_CODE)),
               (lib.STRINGS, lib.STRINGS + 0x40),
               (lib.BUTTON, lib.BUTTON + len(lib.RAM_BUTTON_STUB)))
    for i, (lo0, hi0) in enumerate(regions):
        for lo1, hi1 in regions[i + 1:]:
            assert hi0 <= lo1 or hi1 <= lo0, "patched regions overlap: %#x..%#x / %#x..%#x" % (
                lo0, hi0, lo1, hi1)

    # Blob A HLS hook.
    acsz = struct.unpack_from("<I", m, patch_looks.BLOB_A_OFF + 16)[0]
    a = olycompress.unpack(bytes(m), patch_looks.BLOB_A_OFF)
    at = lib.SD_HOOK - patch_looks.BLOB_A
    assert bytes(a[at:at + 5]) == b"\xdc" + struct.pack("<i", lib.LOADER - lib.SD_HOOK), \
        "HLS loader hook differs"
    assert olycompress.unpack(bytes(m), patch_looks.BLOB_A_OFF) == bytes(a), "blob A round trip failed"

    # Loader code.
    loader = bytes(m[o(lib.LOADER):o(lib.LOADER_END)])
    expected = lib.build_loader()
    assert loader == expected, "SD loader differs from expected build"

    # Blob B button scaffolding round trip.
    csz = struct.unpack_from("<I", m, patch_looks.BLOB_B_OFF + 16)[0]
    gui = olycompress.unpack(bytes(m), patch_looks.BLOB_B_OFF)
    assert gui[pmb.FUNC_ROW - pmb.BLOB_B + 8] == pmb.ACTION, "button action differs"
    assert olycompress.pack(gui) == bytes(m[patch_looks.BLOB_B_OFF + 32:
                                           patch_looks.BLOB_B_OFF + 32 + csz]), \
        "blob B round trip failed"

    # Deterministic rebuild.
    stock = os.path.join(os.path.dirname(path), "OLY_E_139_1600_0000_0000.BIN")
    if not os.path.exists(stock):
        stock = os.path.join(HERE, "..", "OLY_E_139_1600_0000_0000.BIN")
    sfw = olyfw.read(stock)
    modcore.verify_stock(sfw)
    sblocks = olyfw.unpack_blocks(sfw)
    rebuilt = lib.patch_main(sblocks[0]["plain"], lib.DEFAULT_LOOKS)
    assert rebuilt == m, "firmware is not a deterministic rebuild"

    if card_dir:
        card = open(os.path.join(card_dir, "EM1MOD", "LOOKS.BIN"), "rb").read()
        assert card == lib.make_card(lib.DEFAULT_LOOKS), "card file differs"

    print("PASS  sha256 %s  version %#06x  %d looks" %
          (hashlib.sha256(fw).hexdigest(), ver, lib.N))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
