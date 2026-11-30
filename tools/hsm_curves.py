"""Static H/S/M axis LUT generator and verifier.

This module does not modify firmware directly; tools/patch_per_mode_hsm.py imports it to
generate the payload. It defines the three-axis overlay LUTs from
docs/PER_MODE_HSM_CURVE_DESIGN.md:

  3 axes x 15 signed values x 256 u16 entries = 0x5a00 bytes

Each LUT maps a 10-bit input, quantized as `value >> 2`, to a 10-bit output. The renderer
composes shadow, highlight and midtone LUTs over the base curve chosen by Gradation.

`0/0/0` is exactly the identity LUT, so it leaves the Gradation curve unchanged.
"""
import struct

MIN_VALUE = -7
MAX_VALUE = 7
N_VALUES = MAX_VALUE - MIN_VALUE + 1
LUT_SIZE = 256
MAX_OUTPUT = 1023
AMP_PER_STEP = 16              # maximum adjustment at +/-7 is 112/1023

AXES = ("shadow", "highlight", "midtone")


def _weight(axis, x):
    """Localized, endpoint-preserving influence weight on x in [0, 1]."""
    if not 0 <= x <= 1:
        raise ValueError("x outside 0..1")
    if axis == "shadow":
        return x * (1 - x) ** 3
    if axis == "highlight":
        return x ** 3 * (1 - x)
    if axis == "midtone":
        return x ** 2 * (1 - x) ** 2
    raise ValueError("unknown axis %r" % axis)


def _normalized_weight(axis, i):
    xs = [k / (LUT_SIZE - 1) for k in range(LUT_SIZE)]
    peak = max(_weight(axis, x) for x in xs)
    return _weight(axis, i / (LUT_SIZE - 1)) / peak


def identity_lut():
    """Full-range 8-bit-index to 10-bit identity; index 255 maps to 1023."""
    return [int(round(i * MAX_OUTPUT / (LUT_SIZE - 1))) for i in range(LUT_SIZE)]


def make_lut(axis, value):
    """Return the 256-entry u16 LUT for one axis and one signed H/S/M value."""
    if axis not in AXES:
        raise ValueError("unknown axis %r" % axis)
    if not MIN_VALUE <= value <= MAX_VALUE:
        raise ValueError("value outside -7..+7")
    identity = identity_lut()
    out = []
    for i in range(LUT_SIZE):
        y = identity[i]
        if value:
            y += value * AMP_PER_STEP * _normalized_weight(axis, i)
            y = max(0, min(MAX_OUTPUT, int(round(y))))
        out.append(y)
    return out


def make_bank():
    """Return {axis: [15 LUTs indexed by value+7]} for firmware data generation."""
    return {
        axis: [make_lut(axis, v) for v in range(MIN_VALUE, MAX_VALUE + 1)]
        for axis in AXES
    }


def bank_bytes(bank=None):
    """Serialize the LUT bank as 3 x 15 x 256 little-endian u16 words."""
    bank = make_bank() if bank is None else bank
    return struct.pack("<%dH" % (len(AXES) * N_VALUES * LUT_SIZE),
                       *(y for axis in AXES for lut in bank[axis] for y in lut))


def compose(base, shadow, highlight, midtone):
    """Apply the three LUTs to a 256-entry 10-bit base curve."""
    if len(base) != LUT_SIZE:
        raise ValueError("base curve must have 256 points")
    out = []
    for y in base:
        if not 0 <= y <= MAX_OUTPUT:
            raise ValueError("base curve point outside 0..1023")
        for lut in (shadow, highlight, midtone):
            y = lut[y >> 2]
        out.append(y)
    return out


def check_curve(curve, label, base_endpoints=None, endpoint_tolerance=0,
                require_lut_endpoints=True):
    def fail(msg):
        raise AssertionError("%s: %s" % (label, msg))

    if len(curve) != LUT_SIZE:
        fail("expected 256 points")
    if any(not isinstance(y, int) or not 0 <= y <= MAX_OUTPUT for y in curve):
        fail("point outside 0..1023")
    if any(curve[i] > curve[i + 1] for i in range(LUT_SIZE - 1)):
        fail("not monotone")
    if base_endpoints is not None:
        if any(abs(curve[i] - base_endpoints[i]) > endpoint_tolerance for i in (0, -1)):
            fail("endpoints changed: %r -> %r" % (base_endpoints, (curve[0], curve[-1])))
    elif require_lut_endpoints and (curve[0], curve[-1]) != (0, MAX_OUTPUT):
        fail("LUT endpoints are %r" % ((curve[0], curve[-1]),))


def verify_bank():
    """Verify all 45 LUTs against the axis-shape rules."""
    bank = make_bank()
    for axis in AXES:
        for v in range(MIN_VALUE, MAX_VALUE + 1):
            lut = bank[axis][v - MIN_VALUE]
            check_curve(lut, "%s %+d" % (axis, v))
            if v == 0 and lut != identity_lut():
                raise AssertionError("%s 0 is not identity" % axis)
        # Each axis must actually move in the intended tonal region.
        lo, hi = bank[axis][0], bank[axis][N_VALUES - 1]
        peak = max(range(LUT_SIZE), key=lambda i: hi[i] - lo[i])
        if axis == "shadow" and not 0 < peak < LUT_SIZE // 3:
            raise AssertionError("shadow peak %d is not in low tones" % peak)
        if axis == "midtone" and not LUT_SIZE // 4 <= peak <= 3 * LUT_SIZE // 4:
            raise AssertionError("midtone peak %d is not centered" % peak)
        if axis == "highlight" and not 2 * LUT_SIZE // 3 < peak < LUT_SIZE - 1:
            raise AssertionError("highlight peak %d is not in high tones" % peak)
    return bank


def sample_base_curves():
    """Representative monotone Gradation-style base curves for static verification."""
    identity = identity_lut()
    low = [max(0, min(MAX_OUTPUT, int(round(i * 1.6 + 64)))) for i in range(LUT_SIZE)]
    high = [max(0, min(MAX_OUTPUT, int(round(i * 6 - 1152)))) for i in range(LUT_SIZE)]
    flat = [512] * LUT_SIZE
    step = [0] * 128 + [1023] * 128
    return {
        "identity": identity,
        "low-contrast": low,
        "high-contrast": high,
        "flat": flat,
        "step": step,
    }


def verify_all(base_curves=None):
    """Verify all 15^3 H/S/M combinations over every supplied base curve."""
    bank = verify_bank()
    bases = sample_base_curves() if base_curves is None else base_curves
    count = 0
    for base_name, base in bases.items():
        check_curve(base, "base %s" % base_name, base_endpoints=(base[0], base[-1]))
        for si in range(N_VALUES):
            for hi in range(N_VALUES):
                for mi in range(N_VALUES):
                    out = compose(base, bank["shadow"][si], bank["highlight"][hi],
                                  bank["midtone"][mi])
                    label = "%s %+d/%+d/%+d" % (base_name, si - 7, hi - 7, mi - 7)
                    check_curve(out, label, require_lut_endpoints=False)
                    count += 1
    return bank, count


def main():
    bank, count = verify_all()
    data = bank_bytes(bank)
    print("H/S/M LUT verification: OK")
    print("  LUTs: %d, combinations: %d" % (len(AXES) * N_VALUES, count))
    print("  serialized size: %#x bytes" % len(data))
    print("  shadow/highlight/midtone peaks: " + ", ".join(
        "%s=%d" % (axis, max(range(LUT_SIZE), key=lambda i:
                            bank[axis][-1][i] - bank[axis][0][i]))
        for axis in AXES))


if __name__ == "__main__":
    main()
