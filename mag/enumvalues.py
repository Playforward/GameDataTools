#!/usr/bin/env python3
"""Reads enum member values out of the client's registration code.

    enumvalues.py <mage_g.elf> <name-regex> [...]

For every C string in the ELF that matches a regex, finds the code that
loads it through the TOC and works out the value registered with it. Three
registration shapes occur in mage_g:

  call   li r3, <value> next to the name in r4, then a bl (zreflect enum
         member registration, e.g. kObjectiveSubType* at 0x41f3xx)
  pair   the name stored next to a value in an 8-byte {value, name} entry
         (inline sorted-vector inserts, e.g. SpawnPointCategory* at 0x40a80c)
  lua    a Lua constant: name in r4, a double from the TOC in f0
         (e.g. kSpawnPointType* at 0xc782c, registered as type 3 = number)

Prints "name value shape @address" per site, so a value can be quoted with
the address it was read from. With --python, prints one dict entry per name
(the value most sites agree on, its sites, and any CONFLICT), which is how
magenums.py was made. Names registered in several places print
once per site; check that they agree. Sites where no shape matches print
"?" and need reading by hand (ppc.py dis).
"""
import os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402


def simm(x):
    v = x & 0xffff
    return v - 0x10000 if v & 0x8000 else v


def decode(x):
    """(op, dest, base/src, immediate) for the few instructions the registration code uses."""
    op = x >> 26
    rd, ra, rb = (x >> 21) & 31, (x >> 16) & 31, (x >> 11) & 31
    if op == 14:
        return ('addi' if ra else 'li', rd, ra, simm(x))
    if op == 15:
        return ('addis' if ra else 'lis', rd, ra, simm(x))
    if op == 24:
        return ('ori', ra, rd, x & 0xffff)
    if op in (32, 33, 34, 35, 40, 41, 42, 43, 58):
        return ('load', rd, ra, simm(x))
    if op == 36:
        return ('stw', rd, ra, simm(x))
    if op in (48, 49, 50, 51):
        return ('lfs' if op < 50 else 'lfd', rd, ra, simm(x))
    if op == 54:
        return ('stfd', rd, ra, simm(x))
    if op == 18:
        return ('bl' if x & 1 else 'b', 0, 0, 0)
    if op == 31:
        xo = (x >> 1) & 0x3ff
        if xo == 444 and rd == rb:
            return ('mr', ra, rd, 0)          # or rA, rS, rS
        if xo in (444, 28, 60, 124, 316, 412, 476, 26, 954, 922, 986, 24, 536, 792, 824, 27, 539, 794):
            return ('gpr', ra, 0, 0)          # logical/shift ops write rA
        return ('gpr', rd, 0, 0)
    if op in (20, 21, 23, 26, 27, 28, 29, 30):
        return ('gpr', ra, 0, 0)
    if op in (59, 63):
        if op == 63 and ((x >> 1) & 0x3ff) == 72:
            return ('fmr', rd, rb, 0)
        return ('fpr', rd, 0, 0)
    if op in (7, 8, 10, 11, 12, 13):
        return ('gpr', rd, 0, 0)
    return ('other', 0, 0, 0)


def simulate(e, fn, stop):
    """Straight-line constant tracking from a function's start: the known GPR and FPR values
    before each instruction up to stop. Branches are ignored (registration code is linear)."""
    toc = e.toc_at(fn)
    g, f, states = {}, {}, {}
    for a in range(fn, stop + 4, 4):
        states[a] = (dict(g), dict(f))
        op, d, s, v = decode(e.word(a))
        if op == 'li':
            g[d] = v
        elif op == 'lis':
            g[d] = v << 16
        elif op == 'ori':
            g[d] = (g[s] | v) if g.get(s) is not None else None
        elif op == 'addi':
            g[d] = (g[s] + v) if g.get(s) is not None and s != 2 else None
        elif op == 'mr':
            g[d] = g.get(s)
        elif op in ('load', 'gpr', 'addis'):
            g[d] = None
        elif op in ('lfs', 'lfd') and s == 2:
            o = e.v2o(toc + v)
            raw = e.b[o:o + (4 if op == 'lfs' else 8)]
            f[d] = struct.unpack('>f' if op == 'lfs' else '>d', raw)[0]
        elif op in ('lfs', 'lfd', 'fpr'):
            f[d] = None
        elif op == 'fmr':
            f[d] = f.get(s)
        elif op == 'bl':
            for r in [0] + list(range(3, 13)):
                g.pop(r, None)
            for r in range(0, 14):
                f.pop(r, None)
    return states


def number(v):
    return int(v) if v is not None and v == int(v) else v


def value_at(e, site):
    """The value registered with the name loaded at site, and the shape it was found in."""
    op, reg, _, _ = decode(e.word(site))
    nxt = next((a for a in range(site, site + 80, 4) if decode(e.word(a))[0] in ('bl', 'b')
                or e.word(a) == 0x4e800020), site + 80)
    states = simulate(e, e.start(site), nxt)
    g, f = states[nxt]
    window = range(site, nxt, 4)
    # lua: name in r4, a double stored next to the type word by stfd before the call
    if reg == 4:
        for a in window:
            o, d, s, v = decode(e.word(a))
            if o == 'stfd':
                fv = states[a][1].get(d)
                if fv is not None:
                    return number(fv), 'lua'
        # call: li r3, value (zreflect enum member registration)
        if g.get(3) is not None and not any(decode(e.word(a))[0] == 'stfd' for a in window):
            return g[3], 'call'
        # int: a Lua integer constant, the value stored to the stack slot r5
        # points at (2.12 0x4dfda8: li r0, 0xd; stw r0, 0x70(r1); bl 0xb84444)
        for a in window:
            o, rs, rb, d = decode(e.word(a))
            if o == 'stw' and rb == 1 and states[a][0].get(rs) is not None:
                return states[a][0][rs], 'int'
    # pair: stw name, d(rB) with stw value, d-4(rB) close by
    for a in range(site + 4, nxt, 4):
        o, rs, rb, d = decode(e.word(a))
        if o == 'stw' and rs == reg:
            for b in range(site - 40, nxt, 4):
                o2, rs2, rb2, d2 = decode(e.word(b))
                if o2 == 'stw' and rb2 == rb and d2 == d - 4:
                    st = simulate(e, e.start(site), b)[b][0] if b < site else states[b][0]
                    if st.get(rs2) is not None:
                        return st[rs2], 'pair'
            break
    return None, '?'


def toc_loads(e):
    """Every lwz rX, d(r2) in the text, by the value it loads (one pass instead of one per string)."""
    import numpy as np
    T = e.T
    out = {}
    for k in np.nonzero(((T >> 26) == 32) & (((T >> 16) & 31) == 2))[0]:
        a = e.tva + 4 * int(k)
        v = e.u32(e.toc_at(a) + simm(int(T[k])))
        if v is not None:
            out.setdefault(v, []).append(a)
    return out


def scan(e, pats):
    """{name: [(value or None, shape, site), ...]} for every string matching one of pats."""
    loads = toc_loads(e)
    found = {}
    for m in re.finditer(rb'\0([A-Za-z_][A-Za-z0-9_]{2,80})(?=\0)', e.b):
        name = m.group(1).decode()
        if any(p.fullmatch(name) for p in pats):
            found.setdefault(name, []).append(e.o2v(m.start(1)))
    out = {}
    for name in sorted(found):
        out[name] = [value_at(e, s) + (s,) for s in sorted(a for v in found[name] if v for a in loads.get(v, []))]
    return out


def consensus(sites):
    """The value most sites agree on, and whether any site disagrees."""
    vals = [v for v, _, _ in sites if v is not None]
    if not vals:
        return None, False
    best = max(set(vals), key=vals.count)
    return best, len(set(vals)) > 1


def main():
    args = sys.argv[1:]
    py = '--python' in args
    args = [a for a in args if a != '--python']
    e = Elf(args[0])
    res = scan(e, [re.compile(p) for p in args[1:]])
    if not py:
        for name, sites in res.items():
            for v, shape, s in sites:
                print(f'{name} {v if v is not None else "?"} {shape} @{s:#x}')
        return
    # one dict line per name, sorted by value: the consensus and the sites it was read at
    rows = []
    for name, sites in res.items():
        v, conflict = consensus(sites)
        where = ', '.join(f'{s:#x}' for val, _, s in sites if val == v and v is not None)
        note = '  CONFLICT: ' + ', '.join(f'{val}@{s:#x}' for val, _, s in sites if val != v) if conflict else ''
        rows.append((v if v is not None else 1 << 30, name, f"    '{name}': {v},  # @{where}{note}" if v is not None
                     else f"    # '{name}': ?  (no registration shape matched)"))
    for _, _, line in sorted(rows):
        print(line)


if __name__ == '__main__':
    main()
