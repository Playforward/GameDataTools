#!/usr/bin/env python3
"""Dumps SCE-RT Medius message registrations: regtable.py <elf> <register_fn> [start end]

Each registration is a call to <register_fn> with r3 = message type, r4 = class
(0 dme/rt, 1 lobby, 4 lobby-ext), r5 = handler OPD (0 for requests), r7 = codec OPD.
r5/r7 come from TOC loads (lwz rN, d(r2)). The handler's size is the `li r3,imm` it
returns. Prints: type class handler size codec.
"""
import struct, sys


class Elf:
    def __init__(self, path):
        b = self.b = open(path, 'rb').read()
        phoff = struct.unpack('>Q', b[0x20:0x28])[0]
        n = struct.unpack('>H', b[0x38:0x3a])[0]
        self.segs = [struct.unpack('>IIQQQQQQ', b[phoff + i * 56:phoff + i * 56 + 56]) for i in range(n)]
        entry = struct.unpack('>Q', b[0x18:0x20])[0]
        self.toc = self.u32(entry + 4)

    def off(self, va):
        for t, f, o, v, p, fs, ms, al in self.segs:
            if t == 1 and v <= va < v + fs:
                return o + va - v
        return None

    def u32(self, va):
        o = self.off(va)
        return None if o is None else struct.unpack('>I', self.b[o:o + 4])[0]


def handler_size(e, fn):
    if not fn:
        return None
    for i in range(48):
        w = e.u32(fn + 4 * i)
        if w is None:
            return None
        if w >> 26 == 14 and (w >> 21) & 31 == 3 and (w >> 16) & 31 == 0:
            for j in range(1, 5):
                if e.u32(fn + 4 * (i + j)) == 0x4e800020:
                    return w & 0xffff
    return None


def main():
    e = Elf(sys.argv[1])
    reg = int(sys.argv[2], 16)
    code = [s for s in e.segs if s[0] == 1][0]
    start = int(sys.argv[3], 16) if len(sys.argv) > 3 else code[3]
    end = int(sys.argv[4], 16) if len(sys.argv) > 4 else code[3] + code[5]
    regs = {}
    for a in range(start, end, 4):
        w = e.u32(a)
        op = w >> 26
        rd, ra = (w >> 21) & 31, (w >> 16) & 31
        if op == 14 and ra == 0:
            regs[rd] = ('imm', w & 0xffff)
        elif op == 32 and ra == 2:
            d = w & 0xffff
            d = d - 0x10000 if d & 0x8000 else d
            regs[rd] = ('toc', e.u32(e.toc + d))
        elif op == 18 and w & 1:
            li = w & 0x3fffffc
            li = li - 0x4000000 if li & 0x2000000 else li
            if a + li == reg:
                typ, cls = regs.get(3, (0, -1))[1], regs.get(4, (0, None))[1]
                if typ is None:
                    typ = -1
                h = regs.get(5, ('imm', 0))
                c = regs.get(7, ('imm', 0))
                hfn = e.u32(h[1]) if h[0] == 'toc' and h[1] else 0
                cfn = e.u32(c[1]) if c[0] == 'toc' and c[1] else 0
                sz = handler_size(e, hfn)
                print(f'{a:#x} type {typ:#06x} class {cls} handler {hfn:#x} size {sz if sz is None else hex(sz)} codec {cfn:#x}')
            regs = {k: v for k, v in regs.items() if k not in range(3, 13)}
        elif op == 19 and (w >> 1) & 0x3ff == 16:
            regs = {}


if __name__ == '__main__':
    main()
