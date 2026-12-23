#!/usr/bin/env python3
"""Prints Uncharted 2's net crypt keys from a decrypted EBOOT.elf, as the "Keys" block of
Configs/NaughtyDogConfig.json. Nothing is looked up by address: the keys are found the way the
game reaches them, so any build works. Decrypt the EBOOT first: RPCS3's *Utilities > Decrypt PS3 Binaries* does it,
and so does ../mag/unself.py.

    uc2keys.py <EBOOT.elf>

1. Blowfish's key setup copies the P-array initialiser (the digits of pi, 243f6a88 85a308d3 ...)
   out of the data; the function that reaches that data is the key setup [C 1.09 0x431b40].
2. Its one caller [0x468388] passes the key: a string variable read through the caller's module
   base (`lwz rB, d(r2)` then `lwz rX, off(rB)`), next to the cipher context variable.
3. The other string variable read by a function that also uses that context variable is the
   HMAC key [0x467fa8, the ticket check, reads both].

The keys are game data: keep them in the server config, never in a repository.
"""
import bisect, json, os, struct, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../r2'))
from r2x import Elf

PI = bytes.fromhex('243f6a8885a308d313198a2e03707344')


def opd_functions(e):
    d = e.b
    shoff = struct.unpack('>Q', d[0x28:0x30])[0]
    shnum = struct.unpack('>H', d[0x3c:0x3e])[0]
    funcs = set()
    for i in range(shnum):
        _, typ, _, addr, off, size = struct.unpack('>IIQQQQ', d[shoff + i * 64:shoff + i * 64 + 40])
        if typ == 1 and size > 0x1000 and size % 8 == 0:
            w = np.frombuffer(d[off:off + size], dtype='>u4')
            if np.mean((w[0::2] >= e.tva) & (w[0::2] < e.tva + e.tsz)) > 0.95:
                funcs.update(int(x) for x in w[0::2])
    return sorted(funcs)


def containing(funcs, pc):
    return funcs[bisect.bisect_right(funcs, pc) - 1]


def function_end(funcs, start):
    i = bisect.bisect_right(funcs, start)
    return funcs[i] if i < len(funcs) else start + 0x1000


def base_slots(e, start, end):
    """Data slots a function reads as module base + offset (straight-line scan; enough for these)."""
    base, slots = {}, []
    for pc in range(start, end, 4):
        w = e.u32(pc)
        op, rd, ra, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xffff
        simm = imm - 0x10000 if imm & 0x8000 else imm
        if op in (32, 58) and ra == 2:                          # lwz/ld rB, d(r2): a module base
            base[rd] = e.u32(e.toc + (simm & ~3 if op == 58 else simm))
        elif op == 32 and ra in base and base[ra] is not None:  # lwz rX, off(rB)
            slots.append(base[ra] + simm)
            if rd in base:
                del base[rd]
        elif rd in base and op not in (36, 37, 38, 39, 44, 45, 62):
            del base[rd]
    return slots


def string_at(e, va):
    o = e.v2o(va) if va else None
    if o is None:
        return None
    end = e.b.find(b'\0', o)
    s = e.b[o:end]
    return s.decode('latin1') if 8 <= len(s) <= 128 and all(33 <= c < 127 for c in s) else None


def string_var(e, slot):
    """slot -> variable -> string, as `**(base + off)` reads it."""
    var = e.u32(slot)
    return string_at(e, e.u32(var)) if var else None


def callers(e, funcs, target):
    T = e.T
    idx = np.nonzero(((T >> 26) == 18) & ((T & 3) == 1))[0]   # bl
    out = set()
    for i in idx:
        li = int(T[i]) & 0x3fffffc
        if li & 0x2000000:
            li -= 0x4000000
        pc = e.tva + 4 * int(i)
        if pc + li == target:
            out.add(containing(funcs, pc))
    return sorted(out)


def main(path):
    e = Elf(path)
    funcs = opd_functions(e)
    at = e.b.find(PI)
    if at < 0:
        sys.exit('no Blowfish P-array initialiser in this ELF')
    pinit = e.o2v(at)
    setkey = sorted({containing(funcs, pc) for slot in e.slots(pinit) for pc in e.refs(slot)})
    if len(setkey) != 1:
        sys.exit(f'expected one key setup function, found {[hex(f) for f in setkey]}')
    blowfish = hmac = None
    for caller in callers(e, funcs, setkey[0]):
        slots = base_slots(e, caller, function_end(funcs, caller))
        keys = [(s, string_var(e, s)) for s in slots if string_var(e, s)]
        contexts = [s for s in slots if not string_var(e, s)]
        if len(keys) != 1 or not contexts:
            continue
        blowfish = keys[0][1]
        for ctx in contexts:
            for user in sorted({containing(funcs, pc) for pc in e.refs(ctx)}):
                if user == caller:
                    continue
                others = {string_var(e, s) for s in base_slots(e, user, function_end(funcs, user))} - {None, blowfish}
                if len(others) == 1:
                    hmac = others.pop()
        print(f'# key setup {setkey[0]:#x}, called from {caller:#x}', file=sys.stderr)
    if not blowfish or not hmac:
        sys.exit(f'keys not found (Blowfish {blowfish!r}, HMAC {hmac!r})')
    print(json.dumps({'Keys': {'uc2-blowfish': blowfish, 'uc2-hmac': hmac}}, indent=2))


if __name__ == '__main__':
    main(sys.argv[1])
