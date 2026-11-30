#!/usr/bin/env python3
"""Inspect/edit the colour data in EM1MOD/LOOKS.BIN (not the SCP snapshots).

  python3 tools/edit_looks_bin.py LOOKS.BIN --list
  python3 tools/edit_looks_bin.py LOOKS.BIN --dump looks.json
  python3 tools/edit_looks_bin.py LOOKS.BIN --load looks.json
  python3 tools/edit_looks_bin.py LOOKS.BIN --set 3 velvia

Card v3 layout (1112 bytes):
  header 8 bytes, 12 x 60-byte colour records, 12 x 16-byte names,
  12 x 16-byte SCP snapshots.

Each colour record is 12 interleaved (int16 hue, int16 lightness) pairs
followed by 12 x int8 saturation. Hue/lightness are stored in engine record
order; saturation is stored in wheel-sector order. This tool converts to/from
the recipe order used by tools/looks_library.py:

  sector 0..11 = yellow, orange, orange-red, red, magenta, violet, blue,
                 blue-cyan, cyan, green-cyan, green, yellow-green
  hue/light steps = -7..+7, saturation = -5..+5

--set replaces one record with a named look and updates its name. --dump/--load
preserve names and SCP snapshots; only colour data changes unless you edit the
JSON name/scp fields too.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import patch_looks  # noqa: E402

N = 12
REC = 60
NAME = 16
SCP_REC = 16
HEADER = struct.pack("<IBBH", 0x4c314d45, 3, N, 0)
LOOK_OFF = 8
NAME_OFF = LOOK_OFF + N * REC
SCP_OFF = NAME_OFF + N * NAME
FILE_SIZE = SCP_OFF + N * SCP_REC

SECTOR = patch_looks.SECTOR
INV_SECTOR = {s: r for r, s in enumerate(SECTOR)}
HUE_STEP = {v: i - 7 for i, v in enumerate(patch_looks.HUE_LUT)}
LIGHT_STEP = {v: i - 7 for i, v in enumerate(patch_looks.LIGHT_LUT)}


def check(cond, msg):
    if not cond:
        sys.exit("error: " + msg)


def read_card(path):
    with open(path, "rb") as fh:
        data = fh.read()
    check(len(data) == FILE_SIZE, "%s is %d bytes, expected %d" %
          (path, len(data), FILE_SIZE))
    check(data[:8] == HEADER, "bad LOOKS.BIN header (magic/version/count)")
    return bytearray(data)


def write_card(path, data):
    check(len(data) == FILE_SIZE, "refusing to write wrong-size card")
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def record_off(i):
    return LOOK_OFF + i * REC


def unpack_record(data, i):
    o = record_off(i)
    pairs = struct.unpack_from("<24h", data, o)
    hue_rec = list(pairs[0::2])
    light_rec = list(pairs[1::2])
    sat_rec = list(struct.unpack_from("<12b", data, o + 48))
    return hue_rec, light_rec, sat_rec


def pack_record(data, i, hue_rec, light_rec, sat):
    check(len(hue_rec) == N and len(light_rec) == N and len(sat) == N,
          "look %d needs 12 hue, 12 lightness and 12 saturation values" % i)
    check(all(-0x8000 <= v <= 0x7fff for v in hue_rec + light_rec),
          "hue/lightness must fit in signed 16-bit")
    check(all(-128 <= v <= 127 for v in sat), "saturation must fit in signed 8-bit")
    o = record_off(i)
    pairs = [v for pair in zip(hue_rec, light_rec) for v in pair]
    struct.pack_into("<24h", data, o, *pairs)
    struct.pack_into("<12b", data, o + 48, *sat)


def to_recipe(hue_rec, light_rec, sat):
    """Native record-order hue/light -> recipe sector-order steps."""
    hue = []
    light = []
    for s in range(N):
        r = INV_SECTOR[s]
        hue.append(HUE_STEP.get(hue_rec[r], 0))
        light.append(LIGHT_STEP.get(light_rec[r], 0))
    return hue, light, list(sat)


def from_recipe(hue, light, sat):
    """Recipe sector-order steps -> native record-order hue/light + sat."""
    check(len(hue) == N and len(light) == N and len(sat) == N,
          "recipe arrays must have 12 entries")
    hue = [max(-7, min(7, int(v))) for v in hue]
    light = [max(-7, min(7, int(v))) for v in light]
    sat = [max(-5, min(5, int(v))) for v in sat]
    hue_native = [patch_looks.HUE_LUT[v + 7] for v in hue]
    light_native = [patch_looks.LIGHT_LUT[v + 7] for v in light]
    hue_rec = [hue_native[SECTOR[r]] for r in range(N)]
    light_rec = [light_native[SECTOR[r]] for r in range(N)]
    return hue_rec, light_rec, sat


def name_at(data, i):
    raw = data[NAME_OFF + i * NAME: NAME_OFF + (i + 1) * NAME]
    return raw.split(b"\0", 1)[0].decode("ascii", "replace")


def set_name(data, i, name):
    raw = str(name).encode("ascii", "replace")[:NAME - 1]
    field = bytearray(NAME)
    field[:len(raw)] = raw
    data[NAME_OFF + i * NAME: NAME_OFF + (i + 1) * NAME] = field


def scp_at(data, i):
    o = SCP_OFF + i * SCP_REC
    return list(struct.unpack_from("<8b", data, o))


def set_scp(data, i, values):
    check(len(values) == 8, "SCP snapshot needs 8 values")
    struct.pack_into("<8b", data, SCP_OFF + i * SCP_REC, *values)


def dump_card(data):
    looks = []
    for i in range(N):
        hue_rec, light_rec, sat = unpack_record(data, i)
        hue, light, sat = to_recipe(hue_rec, light_rec, sat)
        looks.append({"name": name_at(data, i), "hue": hue, "light": light,
                      "sat": sat, "scp": scp_at(data, i)})
    return {"version": 3, "count": N, "looks": looks}


def load_card(data, obj):
    check(obj.get("version") == 3 and obj.get("count") == N,
          "JSON must be version 3, count 12")
    looks = obj["looks"]
    check(len(looks) == N, "JSON needs 12 looks")
    for i, entry in enumerate(looks):
        hue_rec, light_rec, sat = from_recipe(entry["hue"], entry["light"], entry["sat"])
        pack_record(data, i, hue_rec, light_rec, sat)
        if "name" in entry:
            set_name(data, i, entry["name"])
        if "scp" in entry:
            set_scp(data, i, entry["scp"])


def list_card(data):
    print("idx  name             hue (sector order)                  light (sector order)")
    for i in range(N):
        hue_rec, light_rec, sat = unpack_record(data, i)
        hue, light, _ = to_recipe(hue_rec, light_rec, sat)
        print("%3d  %-15s  %-33s  %s" %
              (i, name_at(data, i),
               " ".join("%+d" % v for v in hue),
               " ".join("%+d" % v for v in light)))
        print("     sat: %s" % " ".join("%+d" % v for v in sat))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path = argv[0]
    data = read_card(path)
    action = argv[1]

    if action == "--list":
        list_card(data)
        return 0

    if action == "--dump":
        check(len(argv) == 3, "--dump needs an output JSON path")
        with open(argv[2], "w") as fh:
            json.dump(dump_card(data), fh, indent=2)
            fh.write("\n")
        print("wrote %s" % argv[2])
        return 0

    if action == "--load":
        check(len(argv) == 3, "--load needs an input JSON path")
        with open(argv[2]) as fh:
            obj = json.load(fh)
        load_card(data, obj)
        write_card(path, data)
        print("updated colour data in %s" % path)
        return 0

    if action == "--set":
        check(len(argv) in (4, 5), "--set INDEX LOOK_KEY [--keep-name]")
        i = int(argv[2], 0)
        check(0 <= i < N, "INDEX must be 0..11")
        key = argv[3]
        check(key in patch_looks.LOOKS, "unknown look %r" % key)
        look = patch_looks.LOOKS[key]
        hue_rec, light_rec, sat = patch_looks.look_values(look)
        pack_record(data, i, hue_rec, light_rec, sat)
        if "--keep-name" not in argv:
            set_name(data, i, look["name"])
        write_card(path, data)
        print("look %d = %s (%s)" % (i, key, "name kept" if "--keep-name" in argv else look["name"]))
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
