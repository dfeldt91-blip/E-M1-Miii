#!/usr/bin/env python3
"""Report and allocate verified E-M1 III firmware code space.

This is a static planning tool. It does not edit firmware.

  python3 tools/code_space.py --mods all
  python3 tools/code_space.py --mods second_longpress --allocate 4096 --name new_mod

See docs/CODE_SPACE_MAP.md for the verified ranges and the rules for using them.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PACK = os.path.join(ROOT, "builder", "mods.json")
MODS_FILE = os.path.join(ROOT, "build", "E1399999_mods.txt")

# --mods all in builder/em1iii_builder.py excludes these.
ALL_EXCLUDED = {"owner_title", "art_stage_editor", "second_longpress"}

REGIONS = [
    # name, start, end, priority, description
    ("PRE_BLOB_A",        0x607f1884, 0x607ff000, 1, "verified FF before blob A"),
    ("SAFE_BLOB_B_TAIL",  0x612dcd17, 0x612f1000, 2, "recommended blob-B FF tail window"),
    ("BASE0",             0x600d24f0, 0x600d8000, 3, "crowded base FF hole"),
    ("BASE1",             0x600d8010, 0x600e0000, 4, "base FF hole below vector table"),
    ("BLOB_B_TAIL",       0x612d47b8, 0x612f1000, 5, "full blob-B FF tail; older part may have stale refs"),
]

# Conservative claims from existing non-catalog build paths. Use --reservations
# to include them when planning a new permanent mod.
RESERVATIONS = [
    ("look-library engine",        0x600d5a00, 0x600d5d00),
    ("look-library fallback",      0x600d8010, 0x600d8800),
    ("seven-custom-slot work",     0x600d8800, 0x600d8a48),
    ("art-stage editor",           0x600d8a50, 0x600d8ff0),
    ("filename picker",            0x600d9000, 0x600d9800),
    ("art-gradation curves",       0x600dec00, 0x600df000),
]


def addr(value):
    return int(value, 0) if isinstance(value, str) else int(value)


def human(size):
    return "%d (0x%x)" % (size, size)


def load_pack(path=PACK):
    with open(path, "r") as fh:
        return json.load(fh)


def selected_ids(pack, text):
    known = {m["id"] for m in pack["mods"]}
    if text == "all":
        return known - ALL_EXCLUDED
    if text == "none":
        return set()
    if text == "current":
        if not os.path.isfile(MODS_FILE):
            raise ValueError("missing %s" % MODS_FILE)
        lines = open(MODS_FILE, "r").read().splitlines()
        names = set()
        in_mods = False
        for line in lines:
            if line.strip() == "Mods:":
                in_mods = True
                continue
            if not in_mods:
                continue
            item = line.strip()
            if item.startswith("sha256:"):
                break
            if not item.startswith("- "):
                continue
            title = item[2:].strip()
            matches = [m["id"] for m in pack["mods"]
                       if title.startswith(m["title"]) or m["title"].startswith(title)]
            if len(matches) != 1:
                raise ValueError("cannot map current mod line: %r" % title)
            names.add(matches[0])
        return names
    names = {x.strip() for x in text.split(",") if x.strip()}
    unknown = names - known
    if unknown:
        raise ValueError("unknown mods: %s" % ", ".join(sorted(unknown)))
    return names


def edit_intervals(pack, selected):
    out = []
    for mod in pack["mods"]:
        if mod["id"] not in selected:
            continue
        for block, address, data in mod.get("edits", []):
            if block != 0:
                continue
            start = addr(address)
            end = start + len(bytes.fromhex(data))
            out.append((start, end, mod["id"]))
    return out


def merge(intervals):
    if not intervals:
        return []
    ordered = sorted(intervals)
    out = [list(ordered[0])]
    for start, end in ordered[1:]:
        if start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return [tuple(x) for x in out]


def subtract(start, end, used):
    """Return free (lo, hi) gaps inside [start,end) after removing used intervals."""
    gaps = []
    cursor = start
    for lo, hi in merge(used):
        if hi <= cursor:
            continue
        if lo >= end:
            break
        if lo > cursor:
            gaps.append((cursor, min(lo, end)))
        cursor = max(cursor, hi)
        if cursor >= end:
            break
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


def report(pack, selected, reservations):
    edits = edit_intervals(pack, selected)
    print("Selected mods: %s" % (", ".join(sorted(selected)) or "none"))
    print("Block-0 edit bytes: %s" % human(sum(b - a for a, b, _ in edits)))
    for name, start, end, _priority, note in REGIONS:
        used = [(lo, hi) for lo, hi, _owner in edits if lo < end and hi > start]
        if reservations:
            used += [(lo, hi) for _owner, lo, hi in RESERVATIONS if lo < end and hi > start]
        used_bytes = sum(hi - lo for lo, hi in merge(used))
        gaps = subtract(start, end, used)
        free = sum(hi - lo for lo, hi in gaps)
        biggest = max((hi - lo for lo, hi in gaps), default=0)
        print("\n%s 0x%08x..0x%08x  %s" % (name, start, end, note))
        print("  used %s   free %s   largest %s" %
              (human(used_bytes), human(free), human(biggest)))
        for lo, hi in sorted(gaps, key=lambda x: x[1] - x[0], reverse=True)[:6]:
            owners = sorted({owner for a, b, owner in edits
                             if a < hi and b > lo})
            tag = (" <- " + ",".join(owners)) if reservations and owners else ""
            print("    0x%08x..0x%08x %s%s" % (lo, hi, human(hi - lo), tag))


def allocate(pack, selected, size, align, guard, region_name, reservations):
    if size <= 0:
        raise ValueError("size must be positive")
    if align <= 0 or align & (align - 1):
        raise ValueError("align must be a power of two")
    edits = edit_intervals(pack, selected)
    candidates = [r for r in REGIONS if region_name in (None, r[0])]
    if not candidates:
        raise ValueError("unknown region: %s" % region_name)
    for name, start, end, _priority, _note in sorted(candidates, key=lambda r: r[3]):
        lo0, hi0 = start + guard, end - guard
        if lo0 >= hi0:
            continue
        used = [(a, b) for a, b, _owner in edits if a < hi0 and b > lo0]
        if reservations:
            used += [(a, b) for _owner, a, b in RESERVATIONS if a < hi0 and b > lo0]
        for lo, hi in subtract(lo0, hi0, used):
            base = (lo + align - 1) & ~(align - 1)
            if base + size <= hi:
                return name, base, base + size
    raise ValueError("no verified range has %s free" % human(size))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", default=PACK, help="mod catalog JSON")
    parser.add_argument("--mods", default="all",
                        help="comma IDs, all, none, or current")
    parser.add_argument("--reservations", action="store_true",
                        help="include conservative compatibility reservations")
    parser.add_argument("--allocate", type=int, metavar="BYTES",
                        help="find a free block of BYTES")
    parser.add_argument("--name", default="new_mod", help="label for --allocate")
    parser.add_argument("--align", type=int, default=4)
    parser.add_argument("--guard", type=int, default=16,
                        help="FF guard bytes at each side of a new claim")
    parser.add_argument("--region", help="restrict --allocate to one region name")
    args = parser.parse_args(argv)
    try:
        pack = load_pack(args.pack)
        selected = selected_ids(pack, args.mods)
        if args.allocate is not None:
            name, start, end = allocate(pack, selected, args.allocate, args.align,
                                        args.guard, args.region, args.reservations)
            print("%s: %s 0x%08x..0x%08x (%d bytes, %d-aligned, guard %d)" %
                  (args.name, name, start, end, end - start, args.align, args.guard))
            return 0
        report(pack, selected, args.reservations)
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(1, "code_space: %s\n" % error)


if __name__ == "__main__":
    sys.exit(main())
