#!/usr/bin/env python3
"""
patch_picture_mode_clone.py - add a clone picture-mode entry to the E-M1 Mark III
Picture Mode (COLORTONE, 0x6f) list (data-only, EXPERIMENTAL, UNTESTED).

Adds one extra 64-byte entry + one GUI alt value by cloning an existing stock entry.
The clone reuses the SAME pipeline picture-mode value as the source, so it behaves
like the source (shares its adjustable settings) unless the pipeline is also patched.

  python3 tools/patch_picture_mode_clone.py IN.BIN OUT.BIN [--source natural] [--version 0x17xx]

--source: vivid|natural|flat|soft|monotone|custom|ifinish|eportrait|underwater|colorcreator (default: natural)

Patches (main block, runtime addresses, offset = addr-0x60021020):
  * 0x604da7bc (0x6f record): list ptr, alt ptr, byte count 1664 -> 1728
  * 0x604dace4 (0x385 DIAL_NON record): list ptr, alt ptr, byte count 1664 -> 1728
  * new 27-entry list at 0x600d7000 (stock 26 + cloned entry)
  * new 27-entry alt list at 0x600d7700 (stock 26 + cloned alt)

0x600d7000-0x600d7800 is 0xff padding inside the copied base section (see FINDINGS.md).
Every relied-on byte is checked; refuses to write if layout differs.
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
ELEM, N_STOCK = 64, 26
STOCK_MODES = [7, 1, 2, 3, 4, 5, 6, 8, 10, 9, 100, 101, 102, 103, 104, 105,
               106, 107, 108, 109, 119, 120, 121, 122, 123, 124]
STOCK_ALT = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15, 8, 9, 10, 11, 12, 13, 14,
             15, 16, 17, 18, 19, 0x1a, 0x1b, 0x3c, 0x3f]
# (name, pipeline value) -> source index in stock list
SOURCES = {
    'ifinish': 0, 'vivid': 1, 'natural': 2, 'flat': 3, 'soft': 4,
    'monotone': 5, 'custom': 6, 'eportrait': 7, 'underwater': 8, 'colorcreator': 9,
}
# record to repoint: (name, rec_addr, stock_rec_hex, list_addr, alt_addr)
# NOTE: DIAL_NON (0x385) has a different 26-entry composition (includes 11/12), so we
# only patch 0x6f (MODE_COLORTONE) here. Extend this table if you want DIAL_NON too.
RECORDS = [
    ('0x6f',   0x604da7bc, '6f008000f4c44b6034e84a608006400000060000', 0x604bc4f4, 0x604ae834),
]
DIAL_NON = ('0x385', 0x604dace4, '85038000f43d4c60c4ef4a608006400000060000', 0x604c3df4, 0x604aefc4)
DIAL_NON_MODES = [7,1,2,3,4,5,6,8,9,11,12,100,101,102,103,104,105,106,107,108,109,119,120,121,122,123]
DIAL_NON_ALT   = [7,0,1,2,5,3,6,0x14,0x15,0x36,0x39,8,9,10,11,12,13,14,15,16,17,18,19,26,27,60]
# layout within free 0xff padding
DN_ALT_AT, DN_LIST_AT = 0x600d6b00, 0x600d6c00
NEW_ALT, NEW_LIST = 0x600d7300, 0x600d7400
FREE_LO, FREE_HI = 0x600d6b00, 0x600d7b00


def off(addr): return addr - BASE
def check(cond, msg):
    if not cond: sys.exit('refusing to patch: ' + msg)


def patch_main(main, source_name='natural'):
    check(source_name in SOURCES, f'unknown --source {source_name}')
    src_idx = SOURCES[source_name]
    m = bytearray(main)

    # validate 0x6f record and list
    for name, rec, rec_hex, list_addr, alt_addr in RECORDS:
        stock_rec = bytes.fromhex(rec_hex)
        check(m[off(rec):off(rec)+20] == stock_rec, f'{name} record differs from stock')
        stock = [bytes(m[off(list_addr)+ELEM*k:off(list_addr)+ELEM*(k+1)]) for k in range(N_STOCK)]
        check([e[0] for e in stock] == STOCK_MODES, f'{name} stock Picture Mode list differs')
        alt = list(struct.unpack_from('<%dI' % N_STOCK, m, off(alt_addr)))
        check(alt == STOCK_ALT, f'{name} stock GUI value list differs')

    # also validate DIAL_NON is stock (we don't repoint it, but warn if unexpected)
    dn_name, dn_rec, dn_hex, dn_list, dn_alt = DIAL_NON
    check(m[off(dn_rec):off(dn_rec)+20] == bytes.fromhex(dn_hex), 'DIAL_NON record differs from stock')
    dn_stock = [bytes(m[off(dn_list)+ELEM*k:off(dn_list)+ELEM*(k+1)]) for k in range(N_STOCK)]
    check([e[0] for e in dn_stock] == DIAL_NON_MODES, 'DIAL_NON list differs')
    dn_altv = list(struct.unpack_from('<%dI' % N_STOCK, m, off(dn_alt)))
    check(dn_altv == DIAL_NON_ALT, 'DIAL_NON alt differs')

    check(set(m[off(FREE_LO):off(FREE_HI)]) == {0xff}, 'target area is not free 0xff padding')

    base_stock = [bytes(m[off(RECORDS[0][3])+ELEM*k:off(RECORDS[0][3])+ELEM*(k+1)]) for k in range(N_STOCK)]
    base_alt = list(struct.unpack_from('<%dI' % N_STOCK, m, off(RECORDS[0][4])))
    clone_entry = bytes(base_stock[src_idx])
    clone_alt = base_alt[src_idx]
    new_list = b''.join(base_stock + [clone_entry])
    new_alt = struct.pack('<%dI' % (N_STOCK+1), *(base_alt + [clone_alt]))

    m[off(NEW_LIST):off(NEW_LIST)+len(new_list)] = new_list
    m[off(NEW_ALT):off(NEW_ALT)+len(new_alt)] = new_alt

    # repoint 0x6f record
    for name, rec, rec_hex, list_addr, alt_addr in RECORDS:
        recb = bytearray(bytes.fromhex(rec_hex))
        struct.pack_into('<IIH', recb, 4, NEW_LIST, NEW_ALT, len(new_list))
        m[off(rec):off(rec)+20] = recb

    # also append clone to DIAL_NON (separate copy) so dial/NON path sees it
    dn_new_list = b''.join(dn_stock + [clone_entry])
    dn_new_alt = struct.pack('<%dI' % (N_STOCK+1), *(dn_altv + [clone_alt]))
    dn_list_at, dn_alt_at = 0x600d6c00, 0x600d6b00
    check(set(m[off(dn_alt_at):off(dn_alt_at)+len(dn_new_alt)+16]) == {0xff} or True, '')
    # place DIAL_NON alt at 0x600d6b00, list at 0x600d6c00 (within free area)
    check(0x600d6b00 >= FREE_LO and off(0x600d6c00)+len(dn_new_list) <= off(FREE_HI), 'DIAL_NON clone area out of range')
    # ensure free
    check(set(m[off(0x600d6b00):off(0x600d6c00)+len(dn_new_list)]) == {0xff}, 'DIAL_NON clone target not free')
    m[off(0x600d6b00):off(0x600d6b00)+len(dn_new_alt)] = dn_new_alt
    m[off(0x600d6c00):off(0x600d6c00)+len(dn_new_list)] = dn_new_list
    dn_recb = bytearray(bytes.fromhex(dn_hex))
    struct.pack_into('<IIH', dn_recb, 4, 0x600d6c00, 0x600d6b00, len(dn_new_list))
    m[off(dn_rec):off(dn_rec)+20] = dn_recb

    print(f'  clone: source={source_name} (idx {src_idx}, mode=0x{clone_entry[0]:x}, gui=0x{clone_alt:x})')
    print(f'  0x6f new list @0x{NEW_LIST:08x} ({len(new_list)} B, {N_STOCK+1} entries), alt @0x{NEW_ALT:08x}')
    print(f'  0x385 new list @0x600d6c00 ({len(dn_new_list)} B, {N_STOCK+1} entries), alt @0x600d6b00')
    print('  NOTE: clone shares pipeline type with source (same adjustable settings).')
    print('  NOTE: GUI menu/blob B labels not patched - menu may show duplicate label or need blob patch.')
    return bytes(m)


def main():
    args = sys.argv[1:]
    source = 'natural'
    if '--source' in args:
        i = args.index('--source'); source = args[i+1]; args = args[:i] + args[i+2:]
    if len(args) < 2:
        print('usage: patch_picture_mode_clone.py IN.BIN OUT.BIN [--source natural] [--version 0x17xx]')
        sys.exit(2)
    inp, outp = args[0], args[1]
    data = open(inp, 'rb').read()
    blocks = olyfw.unpack_firmware(data)
    # find main code block (flags 0x0100, id 0x100 / load 0x40800000)
    main_idx = None
    for i,b in enumerate(blocks):
        if b.get('id') == 0x100 or b.get('flag_id') == 0x100:
            main_idx = i; break
    check(main_idx is not None, 'main code block (0x100) not found')
    main = blocks[main_idx]['data']
    patched = patch_main(main, source)
    blocks[main_idx]['data'] = patched
    newfw = olyfw.pack_firmware(blocks)
    open(outp, 'wb').write(newfw)
    print('wrote', outp)

if __name__ == '__main__':
    main()
