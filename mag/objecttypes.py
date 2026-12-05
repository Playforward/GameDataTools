#!/usr/bin/env python3
"""Extracts a MAG build's replicated object types and its update header's type mask width.

    objecttypes.py <mage_g.elf> [out.json [build label for "source"]]

Object types: MagNetClient registers each replicated class with its type
number, slot count and the CRC32 of its lowercased class name (1.00: slot 37,
0x7e92c; the registration calls take r4 = type, r5 = slots, r6 -> the CRC).
The registration function is found by the CRC of "netobjectgamestate"
loaded with lis/ori; every registration in it is read in order. Class names
come from the ELF's own strings (mangled RTTI identifiers and plain names),
matched by CRC32; a CRC with no RTTI match is written with name null.

Type mask: NetUpdateMessageHeader's demarshal reads the mask as a bitset
whose width is the loop count of its bit walk (li r0, N; li r8, 0; li r7, 1;
mtctr r0; 1.00 0x1fdf94 in 0x1fde68: 20). The same idiom reads other
bitsets (2.12's JoinGameConfirm reads 32 bits with it), so the width is the
smallest such count that holds every registered type. 1.00 gives 20, 2.12 23.
"""
import json, os, re, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402

ANCHOR = zlib.crc32(b'netobjectgamestate')


def rtti_names(elf):
    """CRC32 of each lowercased name the ELF spells as an Itanium-mangled
    identifier (<length><name>, as in RTTI strings), and of each plain
    identifier string, so classes outside zNetwork are named too."""
    names = {}
    for m in re.finditer(rb'(\d{1,2})([A-Za-z_]\w+)', elf.b):
        n = int(m.group(1))
        if 4 <= n <= len(m.group(2)):
            name = m.group(2)[:n].decode()
            names.setdefault(zlib.crc32(name.lower().encode()), name)
    for m in re.finditer(rb'(?<![\w])([A-Z][A-Za-z0-9_]{5,63})\x00', elf.b):
        name = m.group(1).decode()
        names.setdefault(zlib.crc32(name.lower().encode()), name)
    return names


def crc_loads(elf):
    """(address, register, value) for each lis rX, hi; ori rY, rX, lo pair."""
    T = elf.T
    out = []
    for i in range(len(T) - 3):
        w = int(T[i])
        if w >> 26 != 15 or (w >> 16) & 31 != 0:
            continue
        rd = (w >> 21) & 31
        for j in range(1, 4):
            w2 = int(T[i + j])
            if w2 >> 26 == 24 and (w2 >> 21) & 31 == rd:
                out.append((elf.tva + i * 4, (w2 >> 16) & 31, ((w & 0xffff) << 16) | (w2 & 0xffff)))
                break
    return out


def registrations(elf, start, end):
    """Each bl in [start, end) with the li r4 / li r5 and lis/ori r0 values set before it."""
    regs, li, out = {}, {}, []
    a = start
    while a < end:
        w = elf.word(a)
        op, rd = w >> 26, (w >> 21) & 31
        if op == 15 and (w >> 16) & 31 == 0:
            regs[('hi', rd)] = w & 0xffff
        elif op == 24 and ('hi', rd) in regs:
            regs[(w >> 16) & 31] = (regs[('hi', rd)] << 16) | (w & 0xffff)
        elif op == 14 and (w >> 16) & 31 == 0:
            imm = w & 0xffff
            li[rd] = imm - 0x10000 if imm >= 0x8000 else imm
        elif op == 18 and w & 1:
            if 4 in li and 5 in li and 0 in regs:
                out.append((li[4], li[5], regs[0]))
            regs, li = {}, {}
        a += 4
    return out


def mask_widths(elf):
    T = [int(x) for x in elf.T]
    return sorted({T[i] & 0xffff for i in range(len(T) - 4)
                   if T[i] >> 16 == 0x3800 and T[i + 1] == 0x39000000
                   and T[i + 2] == 0x38e00001 and T[i + 3] == 0x7c0903a6})


def extract(path):
    elf = Elf(path)
    names = rtti_names(elf)
    anchors = [a for a, _, v in crc_loads(elf) if v == ANCHOR]
    if not anchors:
        raise SystemExit('no registration of netobjectgamestate found')
    tables = []
    for anchor in anchors:
        start = elf.start(anchor)
        end = anchor
        while end - anchor < 0x1000 and (elf.word(end) >> 16) != 0xf821:
            end += 4
        tables.append(registrations(elf, start, end))
    # Both the client and the build's own server register the same table; keep the first, check the rest.
    table = tables[0]
    for other in tables[1:]:
        if sorted(other) != sorted(table):
            print(f'warning: registration tables differ: {sorted(other)} vs {sorted(table)}', file=sys.stderr)
    types = sorted({(t, n, c) for t, n, c in table})
    top = max(t for t, _, _ in types)
    widths = [w for w in mask_widths(elf) if w > top]
    if not widths:
        raise SystemExit('no type mask width found')
    return {
        'typeMaskBits': widths[0],
        'types': [{'id': t, 'name': names.get(c), 'crc': f'{c:#010x}', 'slots': n} for t, n, c in types],
    }


def main():
    data = extract(sys.argv[1])
    data = {'source': f'{sys.argv[3] if len(sys.argv) > 3 else os.path.basename(sys.argv[1])}, by mag/objecttypes.py', **data}
    text = json.dumps(data, indent=2) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
