#!/usr/bin/env python3
"""
patch_color_profile_full.py - the combined Color Profile build for the E-M1 Mark III 1.6.

  python3 tools/patch_color_profile_full.py IN.BIN OUT.BIN --donor PENF.BIN
                                                [--onoff] [--no-entry] [--version 0x1600]
  python3 tools/patch_color_profile_full.py IN.BIN OUT.BIN --clean [--version 0x2400]

Applies the Color Profile stages in one fixed order to one image and writes the
container once (docs/PENF_EDITOR_PORT.md 4ad):

  1. patch_color_profile_defaults   preset -> active mirror sync
  2. patch_color_profile_wheel      C3D wheel kinds -20/-23
  3. patch_profile_modes            Picture Mode 54 (Color Profile 1) enabled;
                                    its ring roster is relocated by this tool
                                    to 0x612f0c50 (the standalone patch writes
                                    0x612dcd20, inside the editor lift)
  4. patch_profile_icons            PM picker / SCP / Live Control icon rows for
                                    the Color Profile entries; its relocated
                                    0x1b icon lists go to 0x612e6800 (standalone
                                    default 0x612dd080 is inside the editor lift)
  5. patch_profile_scp_cells        SCP tone-cell bindings (slot 18 Sharpness
                                    0x387, slot 20 Saturation 0x7a, slot 22
                                    Gradation 0x69) plus the group-0x12
                                    direct-function list, the relocated title
                                    map 0x612e4d00 and the slot-22 title stub
                                    0x612e4e00; the list goes to 0x612e3074,
                                    which has room for 251 records because the
                                    settings bridge moved to 0x612e4800 (this
                                    tool overrides the SCP tool's module
                                    inputs)
  6. shared services                bridge, shims, facade, OlyApi union
                                    (tools/patch_color_profile_common.py)
  7. patch_profile_host             lifted PEN-F host screen
  8. patch_color_profile_editor     lifted PEN-F editor + gated factory hook
  9. patch_profile_entry            dial-less SCP INFO entry
 10. patch_profile_pictures        creator icon ids -> stock pictures (block 1)
                                    and the PM-aware preview-key cave (blob B)

Each stage is a pure function on the image: it byte-checks only the sites it
owns against the input it expects and positively verifies earlier stages where
it depends on them.  The build is deterministic (same inputs, same bytes).

Blob-B tail conflicts: the Color Profile build owns most of blob B's free tail
(0x612d4800..0x612f1000).  These art mods claim overlapping ranges and cannot
coexist with it (4ad; builder/mods.json is not changed by this tool):

  patch_art_menu_add               0x612dcd20..
  patch_art_gradation_scp          0x612e0000..
  patch_art_base_filter            0x612e2000..0x612ec000
  patch_art_gradation_per_filter   0x612ec000..
  patch_art_gradation_editor       0x612ec000..

Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import olycompress  # noqa: E402
import patch_color_profile_common as common  # noqa: E402
import patch_color_profile_defaults as defaults  # noqa: E402
import patch_color_profile_wheel as wheel  # noqa: E402
import patch_profile_host as host  # noqa: E402
import patch_color_profile_editor as editor  # noqa: E402
import patch_profile_entry as entry  # noqa: E402
import patch_profile_icons as icons  # noqa: E402
import patch_profile_modes as modes  # noqa: E402
import patch_profile_pictures as pictures  # noqa: E402
import patch_profile_scp_cells as scp  # noqa: E402

CONFLICTS = ("patch_art_menu_add", "patch_art_gradation_scp", "patch_art_base_filter",
             "patch_art_gradation_per_filter", "patch_art_gradation_editor")

# The standalone PM-54 ring patch puts its 43-record roster at 0x612dcd20, which
# the editor lift occupies in the combined layout.  The ring roster is moved to
# the free tail after the host registry copy (0x612f0800 + 138*8 = 0x612f0c50);
# 43*20 = 0x35c bytes end before LIMIT 0x612f1000.  patch_profile_modes.py is
# not changed: this overrides its module-level placement and rebuilds the edit
# list that was computed from it at import time.
RING_TABLE = 0x612F0C50
RING_STOCK = 0x611CEDB8
RING_REFS = ((0x60DF75B2, "fcd3", 0), (0x60DF7705, "fcdd", 0), (0x60DF7729, "fcd2", 0),
             (0x60DF77E5, "fca5", 0), (0x60DF77F0, "fca5", 8))

# patch_profile_icons.py relocates the 57-row SCP 0x1b icon list pair (57 -> 60
# rows, 60*12*2 = 0x5a0 bytes) to NEW_FIRST; its standalone default
# 0x612dd080 is inside the editor lift.  0x612e6800 sits in the free 0xff gap
# between the entry stage's 0x6123b450 table copy (ends 0x612e664c) and the C3D
# post stub (0x612e7000): 0x612e6800..0x612e6da0, not claimed by any stage.
ICON_FIRST = 0x612E6800

# patch_profile_modes.py relocates two more blob-B tables out of the editor
# lift: the 41-entry PM name table (NAME_TABLE_NEW) and the 69-entry PM cell
# name array (CELL_TAB_NEW).  Its standalone defaults 0x612e2000 and 0x612e2800
# are both inside the editor lift (0x612d4800..0x612e2e90 code+data, scratch to
# 0x612e2ec8), so the combined build overrides them.  Current tail map (blob B,
# 0x612d47b8..0x612f1000 all 0xff in stock):
#
#   0x612d4800  editor lift + scratch, ends 0x612e2f08
#   0x612e3000  shims (..0x612e3074)
#   0x612e3074  SCP direct-function list, capacity 251 records (251*24 =
#               0x1788, ends 0x612e47fc); 229 used = 0x1578, ends 0x612e45ec
#   0x612e4800  settings bridge (0x2c2, ends 0x612e4ac2)
#   0x612e4c00  idx-22 Gradation tone table (5*8 = 0x28, ends 0x612e4c28)
#   0x612e4d00  SCP title map (17*8 = 0x88, ends 0x612e4d88)
#   0x612e4e00  slot-22 title stub (0x36, ends 0x612e4e36)
#   0x612e5000  OlyApi union (..0x612e55a1)
#   0x612e5600  host data (..0x612e5b84)  0x612e5b90 callback table (..0x612e5f28)
#   0x612e5f28  rect ops (..0x612e6000)   0x612e6000 facade (..0x612e6300)
#   0x612e6300  entry stub     0x612e4f00 builder trampoline
#   0x612e6400  0x6123b450 copy (49*12), ends 0x612e664c
#   ---- window A: 0x612e664c..0x612e6800 (0x1b4) ----
#   0x612e6800  SCP 0x1b icon lists (60*12*2), ends 0x612e6da0
#   ---- window B: 0x612e6da0..0x612e7000 (0x260) ----
#   0x612e7000  C3D post stub 0x612e7400 OlyApi stubs 0x612e7600 trampolines
#   0x612e7800  registry hook table (..0x612e7c50)  text shim 0x612e7c50..
#   0x612e8000  host lift (..0x612f05a1), scratch 0x612f05b0.., guarded DIV stubs
#                (host code holes: 0x612e7df0 lean bars, 0x612e9d20 ops builder,
#                0x612ea140 key dispatch, 0x612ea300 takeover TAKE/REST)
#   0x612f0c50  PM ring roster (RING_TABLE, 43*20)
#
# The PM name table is 43*8 = 0x158 B: window A holds it (0x612e6660..0x612e67b8,
# 0x20 clear of the 0x6123b450 copy and 0x48 before the icons).  The cell name
# array is 71*8 = 0x238 B: only window B fits it (0x612e6db0..0x612e6fe8, 0x10
# after the icons and 0x18 before the C3D stub).  patch_profile_modes.py is not
# changed; both module-level placements are overridden here.
NAME_TABLE = 0x612E6660
CELL_TABLE = 0x612E6DB0

# patch_profile_pictures.py puts its PM-aware preview-key cave at 0x612ee000
# (blob B tail) in the standalone build.  In the combined layout that address is
# inside the host lift (0x612e8000..0x612f05a1, 4bi/4bp2), so the cave is moved
# here: the free gap between the settings bridge (ends 0x612e4ac2) and the idx-22
# Gradation tone table (0x612e4c00) is 0x13e bytes of 0xff and claimed by no
# stage.  The cave is 0x3d bytes.  The draw site 0x60dc91e1 is stock code and is
# not touched by any other stage.  The module constant is overridden here (the
# pictures tool is not edited), like RING_TABLE/ICON_FIRST above.
PICTURES_CAVE = 0x612E4B00

# patch_profile_scp_cells.py copies the group-0x12 direct-function list, hands
# the Saturation record to the Color Profile editor entry and appends the
# Gradation record.
# The entry stage already relocated that list to 0x612ea500 (228 records,
# record 0 = the 0x13b2 PM route), so the SCP stage runs after it, extends the
# entry list and takes over the group-table entry.  The list stays at
# 0x612e3074: with the settings bridge moved from 0x612e4000 to 0x612e4800 the
# free run 0x612e3074..0x612e4800 holds 251 records (229 used: the 228 entry
# records plus 0x69), so the final 3-binding set fits with margin.  The bridge
# is only written and referenced by patch_color_profile_common.write_shared in
# the combined build (the editor's standalone bridge is skipped when shared is
# passed).
SCP_DF_LIST = 0x612E3074
BRIDGE = 0x612E4800
BRIDGE_STOCK = 0x612E4000
# The idx-22 Gradation tone table used to sit at 0x612e4a00, which the widened
# bridge now covers (0x612e4800..0x612e4ac2).  It moves past the bridge, still
# well clear of the OlyApi union at 0x612e5000.  The fill loop's table
# reference is a module constant of the SCP tool, so patch_scp repoints it too.
SCP_GRAD_TABLE = 0x612E4D90
STOCK_DF_LIST = scp.DF_LIST   # 0x61240310, before patch_scp overrides it
# Final SCP binding set (owner decision, docs 4cb): Sharpness / Saturation /
# Gradation.  The 0x386 profile selector, 0x3c7 mono selector and the
# 0x38a/0x3cb contrast cells are deliberately not bound.  patch_profile_scp_cells
# ships the same set as its standalone default; this tool sets its module
# inputs (it is not edited).  DF_ADD is the only appended record: 0x69 ->
# route 0x17 (Gradation editor).  The 0x7a record is not appended - the SCP
# tool rewrites the copied one to {0x7a,0x1b,0x13b2,0x93,0,0} when the 0x13b2
# editor entry record is in the list (it always is in the combined build).
SCP_BINDINGS = tuple((slot, pm, sid)
                      for pm in (0x36, 0x37, 0x38)
                      for slot, sid in ((18, 0x387), (20, 0x7A), (22, 0x69)))
SCP_DF_ADD = ((0x69, 0x17),)

# patch_color_profile_wheel.py is generic: it writes the -23 (Monochrome) and
# -20 (Color) kind rows and widens both scan bounds 6 -> 8.  The Color Profile
# port is color-only, so the combined build keeps only the -20 row: the six
# stock rows + -20 (7 rows) and both bounds go 6 -> 7.  The wheel tool itself is
# unchanged.
WHEEL_ROWS = wheel.ROWS[:6] + ((0xFFEC, 4),)
WHEEL_EDITS = wheel.EDITS[:2] + (
    (0x60ED6B6D, bytes.fromhex("a506"), bytes.fromhex("a507")),
    (0x60ED6C87, bytes.fromhex("aa06"), bytes.fromhex("aa07")),
)


def patch_wheel(main):
    wheel.ROWS, wheel.EDITS = WHEEL_ROWS, WHEEL_EDITS
    main = wheel.patch(main)
    print("  combined wheel: -23 mono kind row dropped, scan bounds 6 -> 7")
    return main


def move_bridge():
    """Move the settings bridge and the shims' literal bridge address.

    patch_color_profile_common owns SHIM_GET/SHIM_SET templates that load the
    bridge with MOV 0x612e4000,a3; write_shared reads both at call time.
    """
    old, new = struct.pack("<I", BRIDGE_STOCK), struct.pack("<I", BRIDGE)
    for name in ("SHIM_GET", "SHIM_SET"):
        t = getattr(common, name)
        if old in t:
            check(t.count(old) == 1, "%s has more than one bridge address" % name)
            setattr(common, name, t.replace(old, new))
        else:
            check(t.count(new) == 1, "%s has no bridge address" % name)
    common.BRIDGE_ADDR = BRIDGE


def patch_scp(main):
    g = olycompress.unpack(main, scp.BLOB_B_OFF)
    kind, ptr, count = struct.unpack_from("<IIH", g, scp.GROUP_ENTRY - scp.BLOB_B)
    check(kind == 0x12 and ptr in (STOCK_DF_LIST, entry.NEW_RECORDS),
          "group-0x12 list is neither stock nor the entry stage's")
    scp.DF_LIST, scp.DF_N = ptr, count
    scp.DF_NEW = SCP_DF_LIST
    # The SCP tool's interface is its module-level tables; override them for
    # the final binding set and the relocated Gradation table (the file is not
    # edited).  GRAD_REF_NEW names the table base in an ADD imm32,a0 and was
    # fixed at the standalone default, and SLOTS[22] was built from GRAD_NEW at
    # import, so all three follow SCP_GRAD_TABLE.
    check(scp.GRAD_REF_NEW[2:] == struct.pack("<I", scp.GRAD_NEW),
          "idx-22 table reference does not name the SCP tool's table")
    scp.BINDINGS = SCP_BINDINGS
    scp.DF_ADD = SCP_DF_ADD
    scp.GRAD_NEW = SCP_GRAD_TABLE
    scp.GRAD_REF_NEW = scp.GRAD_REF_NEW[:2] + struct.pack("<I", SCP_GRAD_TABLE)
    scp.SLOTS[22] = (SCP_GRAD_TABLE, scp.GRAD_N + 3)
    return scp.patch_main(main)


def patch_icons(main):
    icons.NEW_FIRST = ICON_FIRST
    return icons.patch_main(main)


def patch_pictures(main):
    pictures.CAVE = PICTURES_CAVE
    return pictures.patch_main(main)


def patch_modes(main):
    modes.RING_TABLE_NEW = RING_TABLE
    modes.NAME_TABLE_NEW = NAME_TABLE   # tail map above: window A
    modes.CELL_TAB_NEW = CELL_TABLE     # tail map above: window B
    modes.RING_EDITS = (
        [(a, pre + "29", pre + "%02x" % modes.RING_N_NEW)
         for a, pre in modes.RING_COUNT_SITES] +
        [(a, pre + struct.pack("<I", RING_STOCK + delta).hex(),
          pre + struct.pack("<I", RING_TABLE + delta).hex())
         for a, pre, delta in RING_REFS])
    return modes.patch_main(main)


# The PEN-F screen request builder is called once from the entry stub, after
# the stock dispatcher returned the request object and before it is installed:
# the stub's 6-byte install store (MOV a0,(0x61ea04d8)) becomes a JMP to a
# trampoline that builds the host screen's container (the container ctor asks
# class 0x13 for the widget), installs the request and jumps back.
BUILDER_TRAMP = 0x612E63C0
BUILDER_TRAMP_SCP = 0x612E4F00
INSTALL_STORE = bytes.fromhex("fc80d804ea61")


def wire_builder(main, shared):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - 0x60021020  # noqa: E731
    stub = common.ENTRY_STUB
    area = bytes(img[off(stub):off(stub) + 0x90])
    pos = area.find(INSTALL_STORE)
    check(pos >= 0 and area.find(INSTALL_STORE, pos + 1) < 0,
          "entry stub install store not found exactly once")
    site = stub + pos
    back = site + len(INSTALL_STORE)
    from patch_color_profile_editor import asm
    tramp = asm([
        "MOVM [d2,a2,a3],(SP)",
        "MOV a0,d2",
        "MOV 0,d0",
        "MOV 0,d1",
        "MOV 0x%x,a0" % shared["fake_parent"],
        "CALL 0x%x,[d2,d3],12" % shared["builder"],
        "MOV d2,a0",
        "MOV a0,(0x61ea04d8)",
        "MOV a0,(0x%x)" % shared["our_req"],
        "MOVM (SP),[d2,a2,a3]",
        "JMP 0x%x" % back,
    ], BUILDER_TRAMP)
    check(len(tramp) <= 0x40, "builder trampoline does not fit")
    check(set(img[off(BUILDER_TRAMP):off(BUILDER_TRAMP) + len(tramp)]) == {0xFF},
          "builder trampoline area is not free")
    img[off(BUILDER_TRAMP):off(BUILDER_TRAMP) + len(tramp)] = tramp
    jmp = asm(["JMP 0x%x" % BUILDER_TRAMP], site)
    check(len(jmp) <= len(INSTALL_STORE), "entry stub jump is too long")
    img[off(site):off(site) + len(jmp)] = jmp
    img[off(site) + len(jmp):off(site) + len(INSTALL_STORE)] = b"\x00" * (len(INSTALL_STORE) - len(jmp))
    print("  builder trampoline %#x -> %#x (parent %#x), stub site %#x"
          % (BUILDER_TRAMP, shared["builder"], shared["fake_parent"], site))
    # The SCP OK direct-function path installs the request at 0x60e7ea90 with
    # the same MOV a0,(0x61ea04d8); route that install through the builder too,
    # so a Slot-20 OK gets the host container/widget just like INFO entry.
    scp_site = 0x60E7EA90
    check(bytes(img[off(scp_site):off(scp_site) + len(INSTALL_STORE)]) == INSTALL_STORE,
          "SCP OK install store differs from stock")
    tramp_scp = asm([
        "MOVM [d2,a2,a3],(SP)",
        "MOV a0,d2",
        "MOV 0,d0",
        "MOV 0,d1",
        "MOV 0x%x,a0" % shared["fake_parent"],
        "CALL 0x%x,[d2,d3],12" % shared["builder"],
        "MOV d2,a0",
        "MOV a0,(0x61ea04d8)",
        "MOV a0,(0x%x)" % shared["our_req"],
        "MOVM (SP),[d2,a2,a3]",
        "JMP 0x60E7EA96",
    ], BUILDER_TRAMP_SCP)
    check(len(tramp_scp) <= 0x40, "SCP builder trampoline does not fit")
    check(set(img[off(BUILDER_TRAMP_SCP):off(BUILDER_TRAMP_SCP) + len(tramp_scp)]) == {0xFF},
          "SCP builder trampoline area %#x is not free" % BUILDER_TRAMP_SCP)
    img[off(BUILDER_TRAMP_SCP):off(BUILDER_TRAMP_SCP) + len(tramp_scp)] = tramp_scp
    jmp_scp = asm(["JMP 0x%x" % BUILDER_TRAMP_SCP], scp_site)
    check(len(jmp_scp) <= len(INSTALL_STORE), "SCP builder jump is too long")
    img[off(scp_site):off(scp_site) + len(jmp_scp)] = jmp_scp
    img[off(scp_site) + len(jmp_scp):off(scp_site) + len(INSTALL_STORE)] = b"\x00" * (len(INSTALL_STORE) - len(jmp_scp))
    print("  SCP OK builder trampoline %#x -> %#x, site %#x"
          % (BUILDER_TRAMP_SCP, shared["builder"], scp_site))
    return modcore.rebuild_main(main, bytes(img))


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def verify_name_tables(main):
    """Byte-exact re-read of the relocated PM name / cell-name tables.

    patch_profile_modes.verify() does not re-read the 4b PM name table, so both
    tables are reconstructed from the final blob B (the stock tables are still
    in place) and compared entry by entry, together with their descriptors.
    """
    g = olycompress.unpack(main, modes.BLOB_B_OFF)

    def read(addr, n):
        return g[addr - modes.BLOB_B:addr - modes.BLOB_B + n]

    def table(stock, n, tab, sids):
        want = b"".join([read(stock + 8 * k, 8) for k in range(n)]
                        + [struct.pack("<II", gui, sids[gui]) for gui in modes.NEW_GUI])
        check(read(tab, len(want)) == want, "table at %#x was overwritten" % tab)
        check(set(read(tab + len(want), 8)) == {0xFF}, "table tail at %#x is not 0xff" % tab)
        return len(want)

    ln = table(modes.NAME_TABLE, modes.NAME_N, NAME_TABLE, modes.NAME_SID)
    for ptr, cnt in modes.NAME_DESCS:
        check(struct.unpack_from("<I", g, ptr - modes.BLOB_B)[0] == NAME_TABLE,
              "PM name descriptor at %#x differs" % ptr)
        check(struct.unpack_from("<I", g, cnt - modes.BLOB_B)[0] == modes.NAME_N + len(modes.NEW_GUI),
              "PM name count at %#x differs" % cnt)
    lc = table(modes.CELL_TAB, modes.CELL_N, CELL_TABLE, modes.CELL_ICON_SID)
    for addr in modes.CELL_BASES:
        check(struct.unpack_from("<I", g, addr - modes.BLOB_B)[0] == CELL_TABLE,
              "PM cell name base at %#x differs" % addr)
    for addr in modes.CELL_COUNTS:
        check(g[addr - modes.BLOB_B] == modes.CELL_N + len(modes.NEW_GUI),
              "PM cell name count at %#x differs" % addr)
    print("  name tables verified: PM names %#x..%#x (%d), cell names %#x..%#x (%d)"
          % (NAME_TABLE, NAME_TABLE + ln, modes.NAME_N + len(modes.NEW_GUI),
             CELL_TABLE, CELL_TABLE + lc, modes.CELL_N + len(modes.NEW_GUI)))


def verify_scp(main):
    """Byte-exact re-read of the SCP-cell stage from the final blob B."""
    g = olycompress.unpack(main, scp.BLOB_B_OFF)

    def read(addr, n):
        return g[addr - scp.BLOB_B:addr - scp.BLOB_B + n]

    # 1. tone tables: slots 18/20 (stock tables) and the relocated idx-22 table
    for slot, pm, sid in scp.BINDINGS:
        tab, n = scp.SLOTS[slot]
        rows = [struct.unpack_from("<IHH", read(tab, 8 * n), 8 * k) for k in range(n)]
        check((pm, sid, 0) in rows, "SCP slot %d binding %#x -> %#x missing" % (slot, pm, sid))
    grad_extra = tuple((b[1], b[2], 0) for b in scp.BINDINGS if b[0] == 22)
    if grad_extra:
        check(read(scp.GRAD_REF, 6) == scp.GRAD_REF_NEW, "idx-22 table reference differs")
        check(read(scp.GRAD_BOUND, 2) == bytes((0xAA, scp.GRAD_N + len(grad_extra))),
              "idx-22 loop bound differs")
        check(SCP_GRAD_TABLE + 8 * (scp.GRAD_N + len(grad_extra)) <= common.OAPI_BASE,
              "Gradation table runs into the OlyApi union")

    # 2. direct-function list: entry list, Saturation handoff, appended 0x69
    kind, ptr, count = struct.unpack_from("<IIH", read(scp.GROUP_ENTRY, 10))
    check((kind, ptr) == (0x12, SCP_DF_LIST), "SCP direct-function group entry differs")
    recs0 = [struct.unpack_from("<6I", read(scp.DF_LIST, scp.DF_ENT * scp.DF_N),
                                 scp.DF_ENT * k) for k in range(scp.DF_N)]
    check(len({r[0] for r in recs0}) == scp.DF_N, "SCP entry list ids are not unique")
    sat = next((k for k, r in enumerate(recs0) if r[0] == scp.DF_SAT), None)
    check(sat is not None, "SCP Saturation record missing from the entry list")
    editor = next((r for r in recs0 if r[0] == scp.DF_EDITOR), None)
    want = list(recs0)
    check(editor is not None, "SCP editor entry record missing")
    check(tuple(editor) == scp.DF_EDITOR_STOCK, "SCP editor entry record differs")
    want[sat] = (scp.DF_SAT,) + tuple(editor[1:])
    check(tuple(want[sat]) == (scp.DF_SAT, 0x1B, scp.DF_EDITOR, 0x93, 0, 0),
          "Saturation record is not handed to the editor entry")
    for sid, route in scp.DF_ADD:
        k = next((i for i, r in enumerate(want) if r[0] == sid), None)
        if k is None:
            want.append((sid, 0x1B, sid, 0x42, route, 0))
        else:
            r = list(want[k]); r[4] = route; want[k] = tuple(r)
    check(count == len(want), "SCP direct-function count differs")
    blob = b"".join(struct.pack("<6I", *r) for r in want)
    check(read(SCP_DF_LIST, len(blob)) == blob, "SCP direct-function list differs")
    cap = (BRIDGE - SCP_DF_LIST) // scp.DF_ENT
    check(cap >= 233, "SCP list has room for less than 233 records")
    check(SCP_DF_LIST + len(blob) <= BRIDGE, "SCP list runs into the settings bridge")

    # 3. focused-cell titles: relocated slot-keyed map, count/reference sites,
    #    slot-20 branch and the slot-22 jump-table stub
    titles = scp._TITLE_NEW_RECS
    check(len(titles) == scp.TITLE_COUNT_NEW_TOTAL, "title record count differs")
    check((0x36, 0x248) in titles and (0x14, 0xE3) in titles,
          "title map lacks the 0x36 or 0x14 entry")
    tb = b"".join(struct.pack("<2I", *r) for r in titles)
    check(read(scp.TITLE_NEW, len(tb)) == tb, "title map differs")
    check(read(scp.TITLE_COUNT_SITE, 2) == scp.TITLE_COUNT_NEW, "title count site differs")
    check(read(scp.TITLE_REF_SITE, 6) == scp.TITLE_REF_NEW, "title reference differs")
    check(read(scp.SLOT20_ELSE, 3) == scp.SLOT20_ELSE_NEW, "slot-20 title branch differs")
    check(struct.unpack_from("<I", read(scp.SLOT22_JT, 4))[0] == scp.SLOT22_JT_NEW,
          "slot-22 jump-table entry differs")
    check(read(scp.STUB22_AT, len(scp.STUB22)) == scp.STUB22, "slot-22 stub differs")
    ranges = [("TITLE_NEW", scp.TITLE_NEW, len(tb)),
              ("STUB22", scp.STUB22_AT, len(scp.STUB22)),
              ("SLOT20_NEW", scp.SLOT20_NEW, 8 * scp.SLOT20_NEW_N)]
    if grad_extra:
        ranges.append(("GRAD_NEW", SCP_GRAD_TABLE, 8 * (scp.GRAD_N + len(grad_extra))))
    for i, (name, a, ln) in enumerate(ranges):
        check(scp.BLOB_B <= a and a + ln <= 0x612F1000,
              "SCP range %s runs outside blob B" % name)
        for name2, a2, ln2 in ranges[i + 1:]:
            check(a + ln <= a2 or a2 + ln2 <= a,
                  "SCP ranges overlap: %s %#x..%#x and %s %#x..%#x"
                  % (name, a, a + ln, name2, a2, a2 + ln2))
    check(read(scp.ACTIVE_SITE, 1) == b"\xdc"
          and read(scp.ACTIVE_STUB, 3) == bytes.fromhex("f8fee8"),
          "SCP active-gate hook differs")

    check(struct.unpack_from("<H", read(BRIDGE, 2))[0] == len(common.BRIDGE),
          "settings bridge is not at %#x" % BRIDGE)
    print("  SCP cells verified: %d bindings, list %#x (%d used, %d capacity) at %#x,"
          " title map %#x (%d), bridge %#x"
          % (len(scp.BINDINGS), scp.DF_LIST, count, cap, SCP_DF_LIST,
             scp.TITLE_NEW, len(titles), BRIDGE))


def verify_pictures(main):
    """Byte-exact re-read of the preview cave and draw site from the final blob B."""
    g = olycompress.unpack(main, pictures.BLOB_B_OFF)
    cave = pictures.build_cave()
    co = PICTURES_CAVE - pictures.BLOB_B
    so = pictures.SITE - pictures.BLOB_B
    check(g[co:co + len(cave)] == cave, "preview-key cave differs")
    check(g[so:so + 5] == b"\xdc" + pictures.disp32(PICTURES_CAVE, pictures.SITE),
          "preview draw site does not jump to the cave")
    print("  preview cave verified: %#x (%d bytes), draw site %#x -> cave"
          % (PICTURES_CAVE, len(cave), pictures.SITE))


def build_main(main, donor, onoff=False, with_entry=True, donor_fw=None,
                resource_block=None):
    """All Color Profile stages on one main block. Returns (main, shared)."""
    main = defaults.patch(main, onoff, True)
    main = patch_wheel(main)
    main = patch_modes(main)
    main = patch_icons(main)
    img = bytearray(modcore.runtime_image(main))
    move_bridge()
    shared = common.write_shared(img, donor, editor.asm)
    main = modcore.rebuild_main(main, bytes(img))
    main, host_info = host.patch_host(main, donor, shared=shared)
    shared.update(host_info)
    main = editor.patch_tri(main, donor, shared=shared)
    if with_entry:
        main = entry.patch(main, shared=shared)
        main = wire_builder(main, shared)
    main = patch_scp(main)
    # The pictures stage runs last so its byte checks (stock draw site, all-0xff
    # cave) run against the fully patched blob B: if any earlier stage had grown
    # into the relocated cave, the build fails here instead of shipping a cave
    # that is overwritten at runtime.  It is a pure blob-B edit, so the order is
    # otherwise irrelevant (both orders were built and are byte-identical).
    main = patch_pictures(main)
    # Re-read every modes-stage edit (ring roster, PM name table, PM cell name
    # array, validator, support table, canSettingValue, text list B) from the
    # finished image: a later stage that overwrote a relocation fails here
    # instead of shipping a silently broken table.
    modes.verify(main)
    verify_name_tables(main)
    verify_scp(main)
    verify_pictures(main)
    return main, shared


def clean_tone_cells(main):
    """v0x2401 clean tone-cell setup: keep slots 18..23 at stock/default 0x0c80
    and make all six focusable/highlightable in PM 0x36, matching slots 24/25."""
    from patch_color_profile_editor import asm
    m = bytearray(main)
    csz = struct.unpack_from("<I", m, scp.BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, scp.BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[scp.BLOB_B_OFF + 32:scp.BLOB_B_OFF + 32 + csz]),
          "clean: blob B does not recompress identically")

    def g(a):
        return a - scp.BLOB_B

    # 1. keep the six tone tables stock (verify no 0x36 entry)
    for slot, addr, n in ((18, 0x611D6500, 9), (19, 0x611D6578, 9),
                           (20, 0x611D65F0, 9), (21, 0x611D6668, 45),
                           (22, 0x611D6800, 4), (23, 0x611D6830, 9)):
        rows = [struct.unpack_from("<IHH", gui, g(addr) + 8 * k) for k in range(n)]
        check(all(r[0] != 0x36 for r in rows), "clean: tone slot %d already has PM 0x36" % slot)

    # 2. active-gate hook at 0x60e07f06: PM 0x36 returns d2=1 (state 6) via
    #    0x60e07f2a; every other PM runs the stock checks inline.
    active_site = 0x60E07F06
    active_stub = 0x612E4F00
    check(bytes(gui[g(active_site):g(active_site) + 5]) == bytes.fromhex("f80440adc9"),
          "clean: active-gate site differs from stock")
    active_code = asm([
        "ADD -24,SP",
        "MOV a0,(20,SP)",
        "MOV 0x6f,d0",
        "CALL 0x602cb8f4,[d2,d3,a2,a3],20",
        "MOV (20,SP),a0",
        "ADD 24,SP",
        "ADD -0x36,d0",
        "CMP 0,d0",
        "BEQ cp_active",
        "MOV (64,a0),d1",
        "CMP d3,d1",
        "BNE skip40",
        "CLR d2",
    "skip40:",
        "MOV (72,a0),d1",
        "CMP d3,d1",
        "BNE skip48",
        "CLR d2",
    "skip48:",
        "MOV (76,a0),d1",
        "CMP d3,d1",
        "BNE skip4c",
        "CLR d2",
    "skip4c:",
        "CALL 0x60e08e10,[d2,a2],20",
        "CMP 0,d0",
        "BEQ cp_active",
        "CLR d2",
    "cp_active:",
        "JMP 0x60e07f2a",
    ], active_stub)
    check(set(gui[g(active_stub):g(active_stub) + len(active_code)]) == {0xFF},
          "clean: active-gate stub area %#x is not free" % active_stub)
    gui[g(active_stub):g(active_stub) + len(active_code)] = active_code
    gui[g(active_site):g(active_site) + 5] = asm(["JMP 0x%x" % active_stub], active_site)

    # 3. widget id list 0x611d61e8: stock has 42 entries and omits 0x14/0x16
    #    (rows 21/23).  Relocate a 44-entry list and raise the scan bound
    #    42 -> 44 so rows 21/23 get highlight geometry too.
    # 0x611d61e8 stays 100% stock (42 entries); changing it shifts the
    # position_id -> widget_id index mapping.
    old_list = [struct.unpack_from("<I", gui, g(0x611D61E8) + 4 * k)[0] for k in range(42)]
    check(old_list == [1, 2, 3, 4, 5, 6, 8, 7] + list(range(9, 0x14)) + [0x15, 0x17] +
          list(range(0x18, 0x2D)),
          "clean: widget id list differs from stock")
    new_list_addr = 0x611D61E8

    # repack blob B
    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (0x612F1000 - modcore.BASE) - (scp.BLOB_B_OFF + 32), "clean: blob B does not fit")
    old_end = scp.BLOB_B_OFF + 32 + csz
    m[scp.BLOB_B_OFF + 32:scp.BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[scp.BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - scp.BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, scp.BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(bytes(m), scp.BLOB_B_OFF) == bytes(gui),
          "clean: recompressed blob B does not decode to the edit")
    print("  clean tone cells: stock 6 x 0x0c80 defaults; active gate %#x -> %#x; widget list %#x (42 stock)" %
          (active_site, active_stub, new_list_addr))
    return bytes(m)


def build_clean(main):
    """Clean Color Profile slate (v0x2500):
    - native Color Profile engine defaults: 0x386 -> 0x38d..0x398 sync and
      the 3 ONOFF settings forced on;
    - repurpose stock Picture Mode 7 (i-Enhance) as Color Profile (pipeline 11)
      in place, with its display name set to 0xABD ("Color Profile 1");
    - SCP tone tables 18..23, SCP code and the lifted PEN-F UI are left stock.
    Returns the patched main block.
    """
    main = defaults.patch(main, True, True)
    main = modes.patch_pm7(main)
    return main


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    clean = "--clean" in argv
    if len(args) < 2 or (not clean and "--donor" not in argv):
        print(__doc__)
        return 1
    src, dst = args[0], args[1]
    onoff = "--onoff" in argv
    with_entry = "--no-entry" not in argv
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    if clean:
        donor = None
    else:
        donor_fw = olyfw.read(argv[argv.index("--donor") + 1])
        dblocks = olyfw.unpack_blocks(donor_fw)
        check(all(b["stored"] == b["calc"] for b in dblocks), "donor has a bad block checksum")
        check(dblocks[0]["info"]["model"] == 0x1220 and dblocks[0]["info"]["version"] == 0x3101,
              "donor is not the PEN-F 3.1 firmware")
        donor = (dblocks[0]["plain"], dblocks[1]["plain"])

    check(len(blocks) > 1 and blocks[1]["info"]["type"] == "OE",
          "second block is not the E-M1 III resource block")
    if clean:
        new_main = build_clean(blocks[0]["plain"])
        new_res = blocks[1]["plain"]
        print("  clean Color Profile build: modes + defaults only; no host/editor/entry/SCP hooks")
    else:
        new_main, shared = build_main(blocks[0]["plain"], donor, onoff, with_entry)
        # The pictures stage also edits the resource block (creator icon stub
        # descriptors in block 1's bitmap record).  The full tool used to write
        # block 0 only; block 1 is rebuilt through the same build_block path so its
        # checksum is recomputed like the container's other blocks.
        new_res = pictures.patch_block1(blocks[1]["plain"])
        print("  resource block 1: creator icons rebound, sha256 %s"
              % hashlib.sha256(new_res).hexdigest()[:16])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        plain = new_main if i == 0 else new_res if i == 1 else b["plain"]
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    check(modcore.runtime_image(again[0]["plain"]) == modcore.runtime_image(new_main),
          "written image differs from the built image")
    check(again[1]["plain"] == new_res, "written block 1 differs from the built block")
    with open(dst, "wb") as fh:
        fh.write(out)
    if not clean:
        print("  shared services: facade getter %#x, shims %s, OlyApi %s" %
              (shared["facade_getter"],
               " ".join("%#x->%#x" % kv for kv in sorted(shared["shims"].items())),
               " ".join("%#x@%#x" % kv for kv in sorted(shared["oapi"].items()))))
        print("  declared conflicts (blob-B tail): " + " ".join(CONFLICTS))
    print("wrote %s  sha256 %s  (not camera-tested)" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
