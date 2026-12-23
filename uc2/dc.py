#!/usr/bin/env python3
"""Naughty Dog DC ("DC00") module reader for Uncharted 2 dc1/*.bin.

Layout [C 0x1563a8 link, 0x465fe8 load]: u32 'DC00', u32 1, u32 reloc_off, u32 0; root at 0x10 = {u32 ptr ->
table, u32 type hash}; table = {u32 ?, u32 count, (u32 symbol hash, u32 ptr) x count}. reloc_off -> u32 n, n x u32
file offsets of the words that hold file-offset pointers (the linker adds the load address).

    dc.py syms <file.bin>                    symbol hash -> value pointer
    dc.py dump <file.bin> <hash> [words]     words at a symbol's value, strings shown
"""
import struct, sys


class Dc:
    def __init__(self, data):
        self.d = data
        assert data[:4] == b'DC00', data[:4]
        self.reloc_off = self.u32(8)
        n = self.u32(self.reloc_off)
        self.relocs = [self.u32(self.reloc_off + 4 + 4 * i) for i in range(n)]
        self.ptrs = set(self.relocs)
        table = self.u32(0x10)
        self.type_hash = self.u32(0x14)
        count = self.u32(table + 4)
        self.syms = {self.u32(table + 8 + 8 * i): self.u32(table + 12 + 8 * i) for i in range(count)}

    def u32(self, o):
        return struct.unpack_from('>I', self.d, o)[0]

    def cstr(self, o):
        z = self.d.find(b'\0', o)
        t = self.d[o:z]
        return t.decode('latin1') if 0 < len(t) < 256 and all(32 <= c < 127 for c in t) else None

    def word(self, o):
        v = self.u32(o)
        if o in self.ptrs:
            s = self.cstr(v)
            return f'-> {v:#x}' + (f' {s!r}' if s else '')
        return f'{v:#010x}'


if __name__ == '__main__':
    dc = Dc(open(sys.argv[2], 'rb').read())
    if sys.argv[1] == 'syms':
        print(f'type {dc.type_hash:#x}, {len(dc.syms)} symbols, {len(dc.relocs)} relocations')
        for h, p in dc.syms.items():
            print(f'{h:#010x} {p:#x}')
    else:
        p = dc.syms[int(sys.argv[3], 16)]
        for k in range(int(sys.argv[4]) if len(sys.argv) > 4 else 16):
            print(f'+{4 * k:#05x} {dc.word(p + 4 * k)}')
