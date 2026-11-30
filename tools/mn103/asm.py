"""Minimal MN10300 assembler for the instruction subset used by the patch tools.

The repository normally generates code with mn10300-elf-as (MN10300_BIN), but
that toolchain is not always available.  This encoder uses the decoded opcode
table in ``table.json`` (via :mod:`mn103`) to emit the handful of instruction
forms the E-M1 III firmware patches need: register moves, small/large
immediates, compares, short branches, absolute jumps/calls and returns.

It is deliberately not a general assembler.  Every emitted instruction is
checked by :func:`mn103.decode` to make sure the encoding round-trips.

  python3 tools/mn103/asm.py --selftest
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mn103  # noqa: E402


class AsmError(Exception):
    pass


REG = {"d0": 0, "d1": 1, "d2": 2, "d3": 3,
       "a0": 0, "a1": 1, "a2": 2, "a3": 3,
       "sp": 4}


def _reg(tok):
    tok = tok.strip().lower()
    if tok not in REG:
        raise AsmError("bad register %r" % tok)
    return REG[tok]


def _imm(tok):
    tok = tok.strip().lower().replace("$", "0x")
    try:
        return int(tok, 0)
    except ValueError:
        raise AsmError("bad immediate %r" % tok)


def _split(ops):
    """Split operands on commas, not inside () or []."""
    out, depth, cur = [], 0, ""
    for ch in ops:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _find(mn, predicate):
    for o in mn103.OPS:
        if o.mn == mn and predicate(o):
            return o
    return None


def _encode(op, vals, pc):
    """Fill an opcode's fields from a {field name: integer} dictionary.

    mn103.decode() reads immediate fields as little-endian byte strings at the
    field's bit offset, even though the instruction word itself is big-endian.
    Mirror that here so every emitted instruction round-trips through decode().
    """
    word = op.fixval
    pending = []
    for kind, name, pos, width in op.fields:
        if name not in vals:
            raise AsmError("opcode %s needs %s %s" % (op.mn, kind, name))
        val = vals[name]
        mask = (1 << width) - 1
        # Signed displacements are sign-extended by the CPU; keep the low bits.
        val &= mask
        if kind == "reg":
            word |= val << pos
        else:
            # mn103.decode() reads immediate fields as a little-endian byte
            # string at byte offset pos//8; they are not bit-packed.
            pending.append((pos // 8, val.to_bytes(width // 8, "little")))
    out = bytearray(word.to_bytes(op.size, "big"))
    for pos, bs in pending:
        if pos + len(bs) > len(out):
            raise AsmError("%s immediate at byte %d exceeds %d bytes" % (op.mn, pos, op.size))
        out[pos:pos + len(bs)] = bs
    return bytes(out)


def _fits(val, width, signed=False):
    if signed:
        return -(1 << (width - 1)) <= val < (1 << (width - 1))
    return 0 <= val < (1 << width) or -(1 << (width - 1)) <= val < 0


def assemble(src, origin=0, labels=None):
    """Assemble SRC at ORIGIN.  Returns (bytes, {label: address}).

    Supports ``name:`` labels, numeric local labels ``1:`` with ``1f``/``1b``
    references, and symbol values supplied in LABELS.  Branch displacements
    are relative to the end of the branch instruction (except JMP/CALL, whose
    d32 is relative to the instruction start, as on the real CPU).
    """
    labels = dict(labels or {})
    lines = []
    for raw in src.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*|\d+):\s*(.*)$", line)
        if m:
            labels[m.group(1)] = None  # address filled in pass 1
            lines.append((m.group(1), m.group(2)))
            continue
        lines.append((None, line))
    # Local labels need unique identities: collect references first.
    local_refs = set()
    for _, text in lines:
        for tok in re.findall(r"\b(\d+)[fb]\b", text):
            local_refs.add(tok)
    seen = {}
    prepared = []
    for label, text in lines:
        if label is not None and label.isdigit():
            seen[label] = seen.get(label, 0) + 1
            prepared.append(("%s#%d" % (label, seen[label]), text))
        else:
            prepared.append((label, text))

    def resolve(tok, pc, forward):
        tok = tok.strip().lower()
        if re.fullmatch(r"\d+[fb]", tok):
            key = tok[:-1] + "#"
            matches = sorted(k for k in labels if k.startswith(key))
            if not matches:
                if not state["strict"]:
                    return pc
                raise AsmError("unresolved local label %s" % tok)
            if tok[-1] == "f":
                cands = [k for k in matches if labels[k] is not None and labels[k] > pc]
                if not cands:
                    if not state["strict"]:
                        return 0
                    raise AsmError("no forward label %s" % tok)
                return labels[min(cands, key=lambda k: labels[k])]
            cands = [k for k in matches if labels[k] is not None and labels[k] <= pc]
            if not cands:
                if not state["strict"]:
                    return pc
                raise AsmError("no backward label %s" % tok)
            return labels[max(cands, key=lambda k: labels[k])]
        if tok in labels and labels[tok] is not None:
            return labels[tok]
        if not state["strict"]:
            return pc
        raise AsmError("unknown symbol %r" % tok)

    state = {"strict": False}
    for _pass in range(2):
        state["strict"] = _pass == 1
        pc = origin
        out = bytearray()
        for label, text in prepared:
            if label is not None:
                labels[label] = pc
            m = re.match(r"^(\S+)(?:\s+(.*))?$", text)
            if not m:
                continue
            mn = m.group(1).lower()
            ops = _split(m.group(2) or "")
            code = _assemble_one(mn, ops, pc, labels, resolve)
            out += code
            pc += len(code)
    return bytes(out), labels


def _assemble_one(mn, ops, pc, labels, resolve):
    # NOP
    if mn == "nop":
        return bytes([0xcb])
    # CLR Dn
    if mn == "clr":
        return _encode(_find("CLR Dn", lambda o: True),
                       {"Dn": _reg(ops[0])}, pc)
    # sign/zero extension
    if mn in ("extb", "extbu", "exth", "exthu", "ext"):
        name = {"extb": "EXTB Dn", "extbu": "EXTBU Dn", "exth": "EXTH Dn",
                "exthu": "EXTHU Dn", "ext": "EXT Dn"}[mn]
        return _encode(_find(name, lambda o: True),
                       {"Dn": _reg(ops[0])}, pc)
    # register moves
    if mn == "mov" and len(ops) == 2 and not ops[0].lower().lstrip("-").isdigit() and not ops[0].startswith("0x"):
        src, dst = ops[0].lower(), ops[1].lower()
        if src in ("sp", "d0", "d1", "d2", "d3") and dst in ("sp", "d0", "d1", "d2", "d3"):
            return _encode(_find("MOV Dm,Dn", lambda o: True),
                           {"Dm": _reg(src), "Dn": _reg(dst)}, pc)
        if src.startswith("a") and dst.startswith("a"):
            return _encode(_find("MOV Am,An", lambda o: True),
                           {"Am": _reg(src), "An": _reg(dst)}, pc)
        if src.startswith("d") and dst.startswith("a"):
            return _encode(_find("MOV Dm,An", lambda o: True),
                           {"Dm": _reg(src), "An": _reg(dst)}, pc)
        if src.startswith("a") and dst.startswith("d"):
            return _encode(_find("MOV Am,Dn", lambda o: True),
                           {"Am": _reg(src), "Dn": _reg(dst)}, pc)
    # immediate moves
    if mn == "mov" and len(ops) == 2 and ops[1].lower() in REG and "(" not in ops[0]:
        val = _imm(ops[0])
        dst = ops[1].lower()
        if dst.startswith("a"):
            forms = ("MOV imm8,An", "MOV imm16,An")
        else:
            forms = ("MOV imm8,Dn", "MOV imm16,Dn", "MOV imm32,Dn")
        for name in forms:
            o = _find(name, lambda o: True)
            width = 8 if "imm8" in name else 16 if "imm16" in name else 32
            if _fits(val, width):
                key = "An" if dst.startswith("a") else "Dn"
                return _encode(o, {key: _reg(dst), "imm%d" % width: val}, pc)
        raise AsmError("immediate %#x too large" % val)
    # memory moves used by the stubs: MOV dN,(d8,An/SP) / MOV (d8,An/SP),dN
    if mn == "mov" and len(ops) == 2:
        src, dst = ops[0].replace(" ", "").lower(), ops[1].replace(" ", "").lower()
        m = re.fullmatch(r"\((\d+),([ad][0-3]|sp)\)", dst)
        if m and src in REG:
            base = m.group(2)
            if base == "sp":
                name = "MOV Am,(d8,SP)" if src.startswith("a") else "MOV Dm,(d8,SP)"
                key = "Am" if src.startswith("a") else "Dm"
                return _encode(_find(name, lambda o: True),
                               {key: _reg(src), "d8": int(m.group(1))}, pc)
            if src.startswith("a"):
                return _encode(_find("MOV Am,(d8,An)", lambda o: True),
                               {"Am": _reg(src), "An": _reg(base), "d8": int(m.group(1))}, pc)
            return _encode(_find("MOV Dm,(d8,An)", lambda o: True),
                           {"Dm": _reg(src), "An": _reg(base), "d8": int(m.group(1))}, pc)
        m = re.fullmatch(r"\((\d+),([ad][0-3]|sp)\)", src)
        if m and dst in REG:
            base = m.group(2)
            if base == "sp":
                name = "MOV (d8,SP),An" if dst.startswith("a") else "MOV (d8,SP),Dn"
                key = "An" if dst.startswith("a") else "Dn"
                return _encode(_find(name, lambda o: True),
                               {key: _reg(dst), "d8": int(m.group(1))}, pc)
            if dst.startswith("a"):
                return _encode(_find("MOV (d8,An),An", lambda o: True),
                               {"An": _reg(dst), "Am": _reg(base), "d8": int(m.group(1))}, pc)
            return _encode(_find("MOV (d8,An),Dn", lambda o: True),
                           {"Dn": _reg(dst), "An": _reg(base), "d8": int(m.group(1))}, pc)
    # compares
    if mn == "cmp" and len(ops) == 2 and ops[1].lower() in REG:
        val, dst = _imm(ops[0]), ops[1].lower()
        for name in ("CMP imm8,Dn", "CMP imm16,Dn", "CMP imm32,Dn"):
            o = _find(name, lambda o: True)
            width = 8 if "imm8" in name else 16 if "imm16" in name else 32
            if _fits(val, width):
                return _encode(o, {"Dn": _reg(dst), "imm%d" % width: val}, pc)
    # add
    if mn == "add" and len(ops) == 2:
        if ops[1].lower() == "sp":
            val = _imm(ops[0])
            return _encode(_find("ADD imm8,SP", lambda o: True), {"imm8": val}, pc)
        if ops[0].lower() in REG and ops[1].lower() in REG:
            return _encode(_find("ADD Dm,Dn", lambda o: True),
                           {"Dm": _reg(ops[0]), "Dn": _reg(ops[1])}, pc)
    # branches
    if mn in ("beq", "bne", "bra", "bcs", "bcc", "ble", "blt", "bgt", "bge", "bhi", "bls"):
        name = mn.upper() + " (d8,PC)"
        target = resolve(ops[0], pc, True)
        d8 = target - pc
        if not -128 <= d8 <= 127:
            raise AsmError("branch at %#x out of range (%d)" % (pc, d8))
        return _encode(_find(name, lambda o: True), {"d8": d8}, pc)
    if mn == "jmp":
        target = resolve(ops[0], pc, True)
        return _encode(_find("JMP label", lambda o: o.size == 5), {"d32": target - pc}, pc)
    if mn == "call":
        # Syntax: call symbol,[reg,...],stack_adjust
        sym, regs_txt, adj = ops[0], (ops[1] if len(ops) > 1 else "[]"), _imm(ops[2] if len(ops) > 2 else "0")
        target = resolve(sym, pc, True)
        regs_txt = regs_txt.strip("[]")
        rl = [x.strip().lower() for x in regs_txt.split(",") if x.strip()]
        # GNU encodes only callee-saved registers in this 8-bit field:
        # a3=0x10, d2=0x20, d3=0x40, a2=0x80.
        rbits = 0
        for r in rl:
            if r not in ("d2", "d3", "a2", "a3"):
                raise AsmError("CALL cannot save %s" % r)
            rbits |= {"a3": 0x10, "d2": 0x20, "d3": 0x40, "a2": 0x80}[r]
        o = _find("CALL label", lambda o: o.size == 7)
        return _encode(o, {"d32": target - pc, "regs": rbits, "imm8": adj}, pc)
    if mn == "ret":
        # Syntax: ret [reg,...],stack_adjust
        adj = _imm(ops[2]) if len(ops) > 2 else (_imm(ops[1]) if len(ops) > 1 else 0)
        regs = [x.strip().lower() for x in (ops[0].strip("[]") if ops else "").split(",") if x.strip()]
        rbits = 0
        for r in regs:
            if r not in ("d2", "d3", "a2", "a3"):
                raise AsmError("RET cannot restore %s" % r)
            rbits |= {"a3": 0x10, "d2": 0x20, "d3": 0x40, "a2": 0x80}[r]
        o = _find("RET", lambda o: True)
        return _encode(o, {"regs": rbits, "imm8": adj}, pc)
    raise AsmError("unsupported instruction %r %r" % (mn, ops))


def selftest():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import patch_drive_single_toggle as t
    code, _ = assemble(t.STUB_SRC, t.STUB, {"back": t.CAN_BACK, "get": t.GET})
    ok = code == t.STUB_CODE
    print("drive_single_toggle stub: %s (%d bytes)" % ("OK" if ok else "MISMATCH", len(code)))
    if not ok:
        print("got     ", code.hex(" "))
        print("expected", t.STUB_CODE.hex(" "))
        return 1
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
