#!/usr/bin/env python3
"""
Probe the aspect-ratio tables of an E-M1 III firmware dump (block 0).

Prints, per aspect id: capture (w,h) size-class row, LV/AF ratio pair, ORF frame
jump-table entry, and marks which ids are offered by the validator list / menu.

Usage: probe_aspect.py <block0.bin> [--blobB]
  block0.bin is the unpacked main block (00_OE_40800000_f0100.bin).
"""
import struct
import sys

BASE = 0x60021020

W_TAB, H_TAB = 0x60549864, 0x60549a14   # u16[24] per aspect id 1..9 (48 B rows)
RATIO_U8 = 0x6025ab38                   # u8 (w,h) per id 0..10
FRAME_JT = 0x60549770                   # ORF AspectFrame jump table, index id-1
ASPECT_REC_LIST = 0x604dc954            # validator record for 0x10d
ASPECT_LIST = 0x604d93da                # allowed u8 list
STOCK_RATIO = [0, 0, 4, 3, 3, 2, 16, 9, 6, 6, 5, 4, 7, 6, 6, 5, 7, 5, 3, 4, 17, 9]


def off(a):
    return a - BASE


def main(path):
    b = open(path, 'rb').read()

    rec = b[off(ASPECT_REC_LIST):off(ASPECT_REC_LIST) + 20]
    sid = struct.unpack_from('<H', rec, 0)[0]
    n = struct.unpack_from('<H', rec, 14)[0]
    print(f'validator record 0x{ASPECT_REC_LIST:x}: sid=0x{sid:04x} count={n}')
    allowed = list(b[off(ASPECT_LIST):off(ASPECT_LIST) + n])
    print(f'  allowed list 0x{ASPECT_LIST:x} = {allowed}')

    ratio = list(b[off(RATIO_U8):off(RATIO_U8) + 22])
    print(f'ratio pair table 0x{RATIO_U8:x}: {ratio}')
    print(f'  (stock reference: {STOCK_RATIO})')
    jt = list(struct.unpack_from('<9I', b, off(FRAME_JT)))
    print('ORF frame jump table:', [hex(x) for x in jt])

    print()
    print(' id | capture WxH (full class) | ratio     | LV/AF ratio | frame case')
    for i in range(1, 10):
        w = struct.unpack_from('<H', b, off(W_TAB + 48 * (i - 1)))[0]
        h = struct.unpack_from('<H', b, off(H_TAB + 48 * (i - 1)))[0]
        rw, rh = ratio[2 * i], ratio[2 * i + 1]
        hidden = 'HIDDEN' if i not in allowed else 'shown '
        print(f' {i:2d} | {w:5d}x{h:<5d} {hidden} | {rw:3d}:{rh:<3d} | {rw}:{rh}       | {hex(jt[i-1])}')

    print()
    w1 = struct.unpack_from('<H', b, off(W_TAB))[0]
    w3 = struct.unpack_from('<H', b, off(W_TAB + 48 * 2))[0]
    print(f'max still width (4:3, 16:9) = ({w1}, {w3})')
    for name, num, den in [('2:1', 2, 1), ('65:24', 65, 24)]:
        w = max(w1, w3)
        print(f'  {name}: full width {w} -> height {int(w * den / num / 16 + 0.5) * 16}')


if __name__ == '__main__':
    main(sys.argv[1])
