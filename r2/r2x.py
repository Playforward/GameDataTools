#!/usr/bin/env python3
"""Cross-references for Resistance 2's EBOOT.elf (PPC64, 32-bit pointers, one TOC).

    r2x.py str <substring>...   code that loads a string containing <substring>
    r2x.py val <addr>...        code that loads <addr> (or reaches it as base + offset) through the TOC

The ELF is the argument ending in .elf, else $R2ELF, else ./EBOOT.elf. Elf is used by the r3/ and uc2/ tools too.

Every function shares one TOC (r2 = 0xded008 on the US disc, read from the entry point's
descriptor; the .toc section is 0xde5008-0xdec1a8). SNC addresses most data in two steps:
`lwz rB, d(r2)` loads the base of a per-function constant pool (pointing 0x8000 past its
start), then `lwz rX, off(rB)` / `addi rX, rB, off` reaches the slot; rB is often a
non-volatile register kept across calls. Strings are usually one level further: the pool slot
holds the string's address, so `str` also looks for slots that point at the string.
"""
import os, re, struct, sys
import numpy as np

# D-form ops whose rA is a base register: addi, lwz, lbz, stw, ld (DS-form)
BASE_OPS = (14, 32, 34, 36, 58)
# ops that never write rD (stores, compares, branches)
NO_WRITE = (36, 37, 38, 39, 44, 45, 52, 53, 54, 55, 62, 10, 11, 16, 18, 19)


class Elf:
    """Loads the ELF segments and the TOC base."""

    def __init__(self, path):
        b = self.b = open(path, 'rb').read()
        phoff = struct.unpack('>Q', b[0x20:0x28])[0]
        n = struct.unpack('>H', b[0x38:0x3a])[0]
        self.segs = [struct.unpack('>IIQQQQQQ', b[phoff + i * 56:phoff + i * 56 + 56]) for i in range(n)]
        _, _, self.toff, self.tva, _, self.tsz, _, _ = self.segs[0]
        entry = struct.unpack('>Q', b[0x18:0x20])[0]
        self.toc = self.u32(entry + 4)
        self.T = np.frombuffer(b[self.toff:self.toff + self.tsz - self.tsz % 4], dtype='>u4').astype(np.int64)
        T = self.T
        toc_loads = np.nonzero(((T >> 26) == 32) & (((T >> 16) & 0x1f) == 2))[0]
        disp = T[toc_loads] & 0xffff
        disp = np.where(disp >= 0x8000, disp - 0x10000, disp)
        self.toc_load_idx = toc_loads
        self.toc_load_ea = self.toc + disp

    def v2o(self, v):
        for t, fl, off, va, pa, fs, ms, al in self.segs:
            if t == 1 and va <= v < va + fs:
                return off + v - va

    def o2v(self, o):
        for t, fl, off, va, pa, fs, ms, al in self.segs:
            if t == 1 and off <= o < off + fs:
                return va + o - off

    def u32(self, v):
        o = self.v2o(v)
        return struct.unpack('>I', self.b[o:o + 4])[0] if o is not None else None

    def refs(self, target, window=0x8000, reach=1500):
        """Instruction addresses whose TOC load, or a base+offset access after it, yields target."""
        T, out = self.T, []
        for a in range(self.toc - 0x8000, self.toc + 0x8000, 4):
            v = self.u32(a)
            if v is None or abs(target - v) > window:
                continue
            for i in self.toc_load_idx[self.toc_load_ea == a]:
                i = int(i)
                if v == target:
                    out.append(self.tva + 4 * i)
                    continue
                rb = (int(T[i]) >> 21) & 0x1f
                for k in range(1, reach):
                    if i + k >= len(T):
                        break
                    w = int(T[i + k])
                    op = w >> 26
                    if op in BASE_OPS and ((w >> 16) & 0x1f) == rb:
                        off = w & 0xffff
                        off = off - 0x10000 if off & 0x8000 else off
                        if op == 58:
                            off &= ~3
                        if v + off == target:
                            out.append(self.tva + 4 * (i + k))
                    if w == 0x4e800020 or (op == 18 and w & 1 and rb < 14):   # blr; bl clobbers volatile rB
                        break
                    if ((w >> 21) & 0x1f) == rb and op not in NO_WRITE:
                        break
        return sorted(set(out))

    def find_str(self, sub):
        for m in re.finditer(re.escape(sub.encode()), self.b):
            s = self.b.rfind(b'\0', 0, m.start()) + 1
            yield self.o2v(s), self.b[s:self.b.find(b'\0', s)].decode('latin1')

    def slots(self, va):
        """Data words that hold va (constant-pool slots, tables)."""
        return [x for x in (self.o2v(m.start()) for m in re.finditer(re.escape(struct.pack('>I', va)), self.b))
                if x is not None and x % 4 == 0 and not (self.tva <= x < self.tva + self.tsz - 0x80000)]


if __name__ == '__main__':
    args = sys.argv[2:]
    path = next((a for a in args if a.endswith('.elf')), os.environ.get('R2ELF', 'EBOOT.elf'))
    args = [a for a in args if not a.endswith('.elf')]
    e = Elf(path)
    if sys.argv[1] == 'str':
        for sub in args:
            for va, s in e.find_str(sub):
                print(hex(va), repr(s), 'direct', [hex(x) for x in e.refs(va, 0x400)])
                for sl in e.slots(va):
                    print('   slot', hex(sl), [hex(x) for x in e.refs(sl, 0x8000)])
    else:
        for a in args:
            print(a, [hex(x) for x in e.refs(int(a, 16))])
