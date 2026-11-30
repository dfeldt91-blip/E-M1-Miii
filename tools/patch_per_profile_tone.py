#!/usr/bin/env python3
"""patch_per_profile_tone.py - per-picture-profile H/S/M probe (E-M1 III 1.6).

  python3 tools/patch_per_profile_tone.py IN.BIN OUT.BIN [--version 0x3500] [--direct-only] [--cache-bypass] [--report]

This build virtualizes the three existing H/S/M setting IDs through 21 class-7
physical property SIDs, seven profiles x {low, high, mid}. Menu reads and
writes of Highlight/Shadow/Midtones are translated to the physical SID for the
active picture profile, so each profile keeps its own values. The three logical
SIDs remain unchanged:

  low   0x17e (property key 0x3719)
  high  0x17f (property key 0x3739)
  mid   0x2b2 (property key 0xefc9)

Active profile is read by calling the unpatched SID getter 0x602eeed1 with SID
0x6f from inside the SID-layer hook. The recursion guard is the SID test: SID
0x6f is not H/S/M, so it falls through to stock comparison. That getter returns
the GUI value {7,0,1,2,5,3,6}; a small map converts it to profile index 0..6.

Storage is Option B from docs/HIGHLIGHT_SHADOW_MIDTONES_PROBE.md. All 21 key
descriptors are stock; the selected keys are validated as signed 8-bit entries
with clean defaults, zero decoded immediate key xrefs, and low SID xref counts.
`0x3300` is now consumed by `tools/patch_seven_custom_slots_v3300.py`; this
probe uses the fresh label `0x3500`, which requires `--direct-only`. The
boot-looping cached-rendering patch at `0x60347dc8` is never allowed. The
earlier `--cache-bypass` experiment changes one byte at `0x60d00969` from BLE to
BRA and is rejected for `0x3500`. As of this revision no sign-only fix has been
PROVEN safe, so this builder only produces the storage baseline; it does not
fix negative H/S/M values.

`v2b00`..`v2e00` hooked the shared property-key entry 0x6005fa9c/0x6005fb4d
and bootlooped. `v2f00` instead hooks the proven SID-layer comparison sites
0x602eeed6/0x602eef39, matching the camera-safe 0x2a00 hook pattern. It never
modifies the shared key getter/setter entry, but it left nine direct property
key readers untouched, so H/S/M did not affect rendering. `0x3000` added a
narrow helper at 0x600d6500 for those nine sites, but user testing showed that
rendering still had no effect. `0x3100` fixes two bugs in that helper (profile
SID and 3*profile+tone index) and additionally replaces the cached rendering
filler at 0x60347dc8 with a helper that reads the active profile at capture
time; that filler patch bootlooped. `--direct-only` builds `0x3200` with only
the two helper fixes and leaves the rendering filler stock for isolation.
The user flashes; this tool only writes a firmware file.
"""
import collections
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))
import mn103  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_aspect  # noqa: E402

BASE_SHA256 = modcore.STOCK_SHA256
BASE = modcore.BASE

# Logical H/S/M property keys.
LOW_KEY, HIGH_KEY, MID_KEY = 0x3719, 0x3739, 0xefc9

# Selected physical keys, profile-major: profile 0..6 x {low, high, mid}.
# GUI order is {7,0,1,2,5,3,6}; see docs/HIGHLIGHT_SHADOW_MIDTONES_PROBE.md.
# Every key has converter 0, a clean count=1/default=0 descriptor, signed 8-bit
# backing, no decoded immediate key xref, and no v2f00 draft reuse. The SID
# immediate-xref count is a ranked risk measure, not a safety proof.
PHYSICAL_SIDS = (
    0x006e, 0x0732, 0x0736, 0x06f3, 0x06f5, 0x0714, 0x0433,
    0x0704, 0x0733, 0x0744, 0x0432, 0x059f, 0x05c5, 0x0575,
    0x025f, 0x06e7, 0x06a4, 0x0731, 0x033c, 0x0472, 0x057b,
)
PHYSICAL_KEYS = (
    0x8fc1, 0xb9a1, 0xb9f1, 0x9d29, 0x9d59, 0x67a9, 0xeba1,
    0x9f21, 0xb9b1, 0x5381, 0xeb91, 0x4be1, 0x19b1, 0x53d1,
    0xe991, 0x97d1, 0x81f1, 0xb991, 0x8b71, 0x5371, 0x5951,
)
MAX_SID_IMM_XREFS = 11               # satisfied by all 21 selected SIDs

# The 0x2f00 draft borrowed these live/unsafe SIDs and keys; do not reuse them.
DRAFT_SIDS = frozenset((
    0x001e, 0x0025, 0x0029, 0x002b, 0x002e, 0x0039, 0x0045,
    0x0057, 0x0058, 0x006a, 0x006c, 0x006d, 0x0074, 0x00a0,
    0x00a8, 0x0105, 0x0108, 0x0109, 0x010f, 0x0115, 0x011c,
))
DRAFT_KEYS = frozenset((
    0x8ef1, 0x8461, 0x8601, 0x8541, 0x8ca1, 0x87f2, 0x8ce1,
    0x8e61, 0x88f9, 0x8ec1, 0x8a71, 0x8f31, 0x9511, 0x9981,
    0x9a12, 0x92b2, 0x92e2, 0x92f1, 0x30a1, 0x2871, 0x4fc1,
))

PROP_TABLE = 0x604e4d90            # 4 bytes per SID: {u16 key, u16 converter}
DESC_LO, DESC_HI = 0x600a1b24, 0x600cb4dc  # external class-7 descriptor source
GET_PROFILE = 0x602eeed1           # original u16 get(SID); SID 0x6f is profile index
GET_PATCH = 0x602eeed6             # after EXTHU d2, before SID compare
GET_FAST = 0x602eeedf
GET_NONFAST = 0x602eeeee
SET_PATCH = 0x602eef39             # after EXTHU d2, before SID compare
SET_FAST = 0x602eef42
SET_NONFAST = 0x602eef53
GET_PROPERTY_KEY = 0x6005fa9c      # original u16 get(property key, index, out)
CACHE_BRANCH = 0x60d00969          # BLE 0x60d00980 -> BRA 0x60d00980
RENDER_FUNC = 0x60347dc8           # fills struct +29/+30/+31 from cached H/S/M
STOCK_RENDER_FUNC = bytes.fromhex(
    "829792cdf1ff0000f052cddeff0000f053cdcbff0000f1e8f050dfb010")

STUB_GET, STUB_SET = 0x600d6200, 0x600d6300
SID_TABLE = 0x600d6400
KEY_TABLE = 0x600d6440
PROFILE_MAP_ADDR = 0x600d6470
PROPGET_STUB = 0x600d6500
RENDER_OUTER = 0x600d6600
RENDER_READ = 0x600d6700
PROFILE_MAP = (1, 2, 3, 5, 6, 4, 6, 0)   # GUI 0..7 -> profile 0..6
FREE_LO, FREE_HI = 0x600d6200, 0x600d6a00
STOCK_GET_COMPARE = bytes.fromhex("2d7017a6c014a6c111")
STOCK_SET_COMPARE = bytes.fromhex("2d7017a6c016a6c113")

# Direct property-key reads that populate the image-capture/EXIF H/S/M object
# fields. They bypass the SID accessor, so v2f00 changed the menu value without
# changing rendering. Each site is a 7-byte CALL 0x6005fa9c,[d2,d3],12.
PROPGET_CALL_SITES = (
    0x602c31bb, 0x602c31d1, 0x602c31e4,
    0x6035aeab, 0x6035aec1, 0x6035aed4,
    0x6147cec3, 0x6147ced7, 0x6147cee8,
)

STUB_SRC = r'''
cmp 0x17e,d2
beq trans
cmp 0x17f,d2
beq trans
cmp 0x2b2,d2
beq trans
bra compare
trans:
mov 0,d3
cmp 0x17f,d2
beq tone_hi
cmp 0x2b2,d2
beq tone_mid
bra tone_done
tone_hi:
mov 1,d3
bra tone_done
tone_mid:
mov 2,d3
tone_done:
mov 0x6f,d0
call getorig,[d2,d3,a2],20
cmp 7,d0
bls gui_ok
clr d0
gui_ok:
mov d0,d2
add d2,d2
mov profmap,a0
movhu (d2,a0),d0
mov d0,d2
add d2,d2
add d0,d2
add d3,d2
mov sids,a0
add d2,d2
movhu (d2,a0),d2
compare:
mov 0x1770,d1
cmp d1,d2
blt nonfast_lbl
cmp d1,d2
bgt nonfast_lbl
jmp fast
nonfast_lbl:
jmp nonfast
'''

# The three object-field collectors read the logical H/S/M property keys
# directly through 0x6005fa9c, bypassing the SID-layer hook. This helper maps
# those keys to the active profile's physical key before calling the original
# getter. It is entered with d0=property key, d1=index, a0=out pointer; the
# patched call sites preserve d2/d3 exactly as the stock calls do.
PROPGET_SRC = r'''
mov d0,d3
mov d1,d2
mov a0,a2
mov 0x6f,d0
call getorig,[d2,d3,a2],20
cmp 7,d0
bls gui_ok
clr d0
gui_ok:
mov d0,d1
add d1,d1
mov profmap,a0
movhu (d1,a0),d1
clr d0
cmp 0x3719,d3
beq mapped
cmp 0x3739,d3
beq tone_hi
cmp 0xefc9,d3
beq tone_mid
mov d3,d0
mov d2,d1
mov a2,a0
jmp propget
tone_hi:
mov 1,d0
bra mapped
tone_mid:
mov 2,d0
mapped:
mov d1,a1
add d1,d1
add d1,a1
add d0,a1
mov a1,d1
mov physkeys,a0
add d1,d1
movhu (d1,a0),d0
mov d2,d1
mov a2,a0
jmp propget
'''

# Rendering uses cached property pointers, not the nine direct reads. The
# stock filler at 0x60347dc8 reads LOW/MID/HIGH from the global cached cells
# into struct offsets +29/+30/+31. This replacement reads the active profile
# at call time and returns the same signed byte for each tone. The outer code
# preserves d2/a2/a3 with the stock call mask; the inner reader preserves
# d2/d3/a2 with the getter's mask while d3 carries the tone index.
RENDER_OUTER_SRC = r'''
mov d0,d2
mov a1,a3
mov a0,a2
mov 0,d3
call readval,[d2,d3,a2,a3],20
mov d0,(a2)
mov 1,d3
call readval,[d2,d3,a2,a3],20
mov d2,a0
mov d0,(a0)
mov 2,d3
call readval,[d2,d3,a2,a3],20
mov d0,(a3)
ret [d2,a2,a3],16
'''

RENDER_READ_SRC = r'''
mov 0x6f,d0
call getorig,[d2,d3,a2],20
cmp 7,d0
bls gui_ok
clr d0
gui_ok:
mov d0,d1
add d1,d1
mov profmap,a0
movhu (d1,a0),d1
mov d1,a1
add d1,d1
add d1,a1
add d3,a1
mov a1,d1
mov sids,a0
add d1,d1
movhu (d1,a0),d0
call getorig,[d2,d3,a2],20
extb d0
ret [d2,d3,a2,a3],20
'''


def check(cond, msg):
    if not cond:
        raise SystemExit("ERROR: " + msg)


def off(addr):
    return addr - BASE


def assemble(src, at, syms):
    gnu = os.environ.get("MN10300_BIN")
    if not gnu:
        fallback = os.path.expanduser(
            "~/Documents/Firmware Modding/third_party/mn103-binutils")
        if os.path.exists(os.path.join(fallback, "mn10300-elf-as")):
            gnu = fallback
    check(gnu, "set MN10300_BIN to the mn10300-elf binutils directory")
    os.environ["MN10300_BIN"] = gnu
    return patch_aspect.assemble_syms(src, at, syms)


def descriptor_records(img):
    """Parse the class-7 descriptor stream as 8-byte {u16 key,u16 count,u32 default}."""
    records = {}
    p = DESC_LO
    while p + 8 <= DESC_HI:
        key, count = struct.unpack_from("<HH", img, off(p))
        default = struct.unpack_from("<I", img, off(p + 4))[0]
        if key and count < 0x1000:
            records.setdefault(key, []).append((p, count, default))
        p += 4
    return records


def immediate_refs(img):
    """Count decoded imm16/imm32 operands; raw byte scans produce false hits."""
    refs = collections.Counter()
    for i in range(len(img) - 6):
        if img[i] not in (0x2c, 0x2d, 0x2e, 0x2f, 0xfc):
            continue
        decoded = mn103.decode(img, i, BASE + i)
        if not decoded:
            continue
        for name, (value, _signed, width) in decoded[2].get("vals", {}).items():
            if name.startswith("imm") and width in (16, 32):
                refs[value] += 1
    return refs


def verify_key_xrefs(imm, sid, key):
    check(imm[key] == 0,
          "physical key %#x has %d decoded immediate xrefs" % (key, imm[key]))
    check(imm[sid] <= MAX_SID_IMM_XREFS,
          "physical SID %#x has %d decoded immediate xrefs" % (sid, imm[sid]))


def verify_property_entries(img):
    for sid in (0x17e, 0x17f, 0x2b2):
        key, default = struct.unpack_from("<HH", img, off(PROP_TABLE + 4 * sid))
        expected = {0x17e: LOW_KEY, 0x17f: HIGH_KEY, 0x2b2: MID_KEY}[sid]
        check(key == expected and default == 0,
              "stock HSM property entry for SID %#x differs" % sid)
    logical_sids = {0x17e, 0x17f, 0x2b2}
    logical_keys = {LOW_KEY, HIGH_KEY, MID_KEY}
    check(len(PHYSICAL_SIDS) == len(PHYSICAL_KEYS) == 21,
          "physical table must have exactly 21 entries")
    check(len(set(PHYSICAL_SIDS)) == 21, "physical SID table has duplicates")
    check(len(set(PHYSICAL_KEYS)) == 21, "physical key table has duplicates")
    check(not (set(PHYSICAL_SIDS) & logical_sids),
          "physical SIDs overlap the logical H/S/M SIDs")
    check(not (set(PHYSICAL_KEYS) & logical_keys),
          "physical keys overlap the logical H/S/M keys")
    check(not (set(PHYSICAL_SIDS) & DRAFT_SIDS),
          "physical SIDs reuse the unsafe 0x2f00 draft set")
    check(not (set(PHYSICAL_KEYS) & DRAFT_KEYS),
          "physical keys reuse the unsafe 0x2f00 draft set")

    records = descriptor_records(img)
    imm = immediate_refs(img)
    for sid, key in zip(PHYSICAL_SIDS, PHYSICAL_KEYS):
        got, converter = struct.unpack_from("<HH", img, off(PROP_TABLE + 4 * sid))
        check(got == key and converter == 0,
              "physical property entry SID %#x is not key %#x/0" % (sid, key))
        check(key & 0x100 and (key & 7) != 2,
              "physical key %#x for SID %#x is not signed 8-bit" % (key, sid))
        hits = [r for r in records.get(key, ()) if r[1] == 1 and r[2] == 0]
        check(hits, "no clean count=1/default=0 descriptor for key %#x" % key)
        verify_key_xrefs(imm, sid, key)


def patch_image(img, patch_cache=False, render_patch=True):
    verify_property_entries(img)

    o = off(FREE_LO)
    check(set(img[o:off(FREE_HI)]) == {0xff}, "code slot %#x..%#x is not free" % (FREE_LO, FREE_HI))

    common = {
        "getorig": GET_PROFILE,
        "sids": SID_TABLE,
        "profmap": PROFILE_MAP_ADDR,
    }
    get_code = assemble(STUB_SRC, STUB_GET,
                        dict(common, fast=GET_FAST, nonfast=GET_NONFAST))
    set_code = assemble(STUB_SRC, STUB_SET,
                        dict(common, fast=SET_FAST, nonfast=SET_NONFAST))
    check(len(get_code) <= 0x100 and len(set_code) <= 0x100,
          "stub grew past its 0x100-byte slot")
    check(STUB_GET + len(get_code) <= STUB_SET, "getter overlaps setter slot")
    check(STUB_SET + len(set_code) <= SID_TABLE, "setter overlaps SID table")
    img[off(STUB_GET):off(STUB_GET) + len(get_code)] = get_code
    img[off(STUB_SET):off(STUB_SET) + len(set_code)] = set_code

    table = struct.pack("<21H", *PHYSICAL_SIDS)
    img[off(SID_TABLE):off(SID_TABLE) + len(table)] = table
    keys = struct.pack("<21H", *PHYSICAL_KEYS)
    img[off(KEY_TABLE):off(KEY_TABLE) + len(keys)] = keys
    pmap = struct.pack("<8H", *PROFILE_MAP)
    img[off(PROFILE_MAP_ADDR):off(PROFILE_MAP_ADDR) + len(pmap)] = pmap

    propget_code = assemble(
        PROPGET_SRC, PROPGET_STUB,
        dict(common, propget=GET_PROPERTY_KEY, physkeys=KEY_TABLE))
    check(len(propget_code) <= 0x100, "property-key helper grew past its 0x100-byte slot")
    check(PROPGET_STUB + len(propget_code) <= FREE_HI,
          "property-key helper overlaps the free-area end")
    img[off(PROPGET_STUB):off(PROPGET_STUB) + len(propget_code)] = propget_code

    for site in PROPGET_CALL_SITES:
        stock_call = assemble("call propget,[d2,d3],12", site,
                              {"propget": GET_PROPERTY_KEY})
        check(len(stock_call) == 7, "stock property-key call is not 7 bytes")
        check(img[off(site):off(site) + 7] == stock_call,
              "property-key call site %#x differs from stock" % site)
        hooked_call = assemble("call propget_hsm,[d2,d3],12", site,
                               {"propget_hsm": PROPGET_STUB})
        check(len(hooked_call) == 7, "patched property-key call is not 7 bytes")
        img[off(site):off(site) + 7] = hooked_call

    if render_patch:
        check(PROPGET_STUB + len(propget_code) <= RENDER_OUTER,
              "property-key helper overlaps the rendering helper")
        render_syms = dict(common, readval=RENDER_READ)
        outer_code = assemble(RENDER_OUTER_SRC, RENDER_OUTER, render_syms)
        read_code = assemble(RENDER_READ_SRC, RENDER_READ, render_syms)
        check(len(outer_code) <= 0x100 and len(read_code) <= 0x100,
              "rendering helper grew past its 0x100-byte slot")
        check(RENDER_OUTER + len(outer_code) <= RENDER_READ,
              "rendering outer stub overlaps reader")
        check(RENDER_READ + len(read_code) <= FREE_HI,
              "rendering reader overlaps the free-area end")
        img[off(RENDER_OUTER):off(RENDER_OUTER) + len(outer_code)] = outer_code
        img[off(RENDER_READ):off(RENDER_READ) + len(read_code)] = read_code

        check(img[off(RENDER_FUNC):off(RENDER_FUNC) + len(STOCK_RENDER_FUNC)]
              == STOCK_RENDER_FUNC,
              "rendering filler at %#x differs from stock" % RENDER_FUNC)
        render_hook = assemble("jmp render_outer", RENDER_FUNC,
                               {"render_outer": RENDER_OUTER})
        check(len(render_hook) == 5, "rendering hook is not 5 bytes")
        img[off(RENDER_FUNC):off(RENDER_FUNC) + len(STOCK_RENDER_FUNC)] = (
            render_hook + b"\xcb" * (len(STOCK_RENDER_FUNC) - len(render_hook)))
    else:
        outer_code = read_code = b""

    for site, stock, stub, dest, description in (
            (GET_PATCH, STOCK_GET_COMPARE, STUB_GET, GET_PATCH + 5, "getter"),
            (SET_PATCH, STOCK_SET_COMPARE, STUB_SET, SET_PATCH + 5, "setter")):
        check(img[off(site):off(site) + len(stock)] == stock,
              "stock %s compare bytes differ" % description)
        hook = assemble("jmp %s" % ("get_stub" if description == "getter"
                                    else "set_stub"),
                        site, {"get_stub": STUB_GET, "set_stub": STUB_SET})
        check(len(hook) == 5, "%s hook is not 5 bytes" % description)
        check(dest == site + 5, "%s hook destination is wrong" % description)
        img[off(site):off(site) + len(stock)] = hook + b"\xcb" * (len(stock) - len(hook))

    if patch_cache:
        check(img[off(CACHE_BRANCH)] == 0xc3, "cache branch is not BLE")
        img[off(CACHE_BRANCH)] = 0xca                            # BRA to miss path
    print("  getter %#x -> %#x (%d B), setter %#x -> %#x (%d B), SIDs at %#x"
          % (STUB_GET, STUB_GET + len(get_code), len(get_code),
             STUB_SET, STUB_SET + len(set_code), len(set_code), SID_TABLE))
    print("  property-key helper %#x -> %#x (%d B), %d direct read sites patched, cache %s"
          % (PROPGET_STUB, PROPGET_STUB + len(propget_code), len(propget_code),
             len(PROPGET_CALL_SITES), "bypassed" if patch_cache else "stock"))
    if render_patch:
        print("  rendering filler %#x -> %#x/%#x (%d+%d B), cached H/S/M read at call time"
              % (RENDER_FUNC, RENDER_OUTER, RENDER_READ,
                 len(outer_code), len(read_code)))
    else:
        print("  rendering filler %#x left stock (--direct-only)" % RENDER_FUNC)
    return img


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == modcore.MODEL_ID,
          "first block is not the E-M1 III main code block")

    ver = 0x3500
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(ver == 0x3500,
          "--version must be 0x3500; 0x2500..0x3300 are consumed")

    patch_cache = "--cache-bypass" in argv
    render_patch = "--direct-only" not in argv
    check(not patch_cache,
          "--cache-bypass is rejected for 0x3500; it is not a reviewed sign fix")
    check(not render_patch,
          "0x3500 requires --direct-only; the cached rendering filler must stay stock")
    img = bytearray(modcore.runtime_image(b0["plain"]))
    patched = patch_image(img, patch_cache=patch_cache, render_patch=render_patch)
    out_main = modcore.rebuild_main(b0["plain"], patched)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tl = bytearray(b["head"]), bytearray(b["tail"])
        plain = out_main if i == 0 else b["plain"]
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tl, 16, ver)
        out += olyfw.build_block(bytes(head), plain, bytes(tl))
    check(len(out) == len(fw), "size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"]) for b in again)
    check(rebuilt == out, "output round trip failed")
    check(modcore.runtime_image(again[0]["plain"]) == patched,
          "blob-B round trip changed the patched runtime image")

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#x" % (dst, hashlib.sha256(out).hexdigest(), ver))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        ranges = []
        for i in diff:
            if ranges and i == ranges[-1][1] + 1:
                ranges[-1][1] = i
            else:
                ranges.append([i, i])
        print("  file bytes changed: %d in %d ranges" % (len(diff), len(ranges)))
        for lo, hi in ranges:
            print("    %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
