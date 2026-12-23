#!/usr/bin/env python3
"""Cross-references for Resistance 3's EBOOT.elf (1.02): who builds a data address.

    r3x.py str <substring>...   code that builds the address of a string containing <substring>
    r3x.py val <addr>...        code that builds <addr>

R3's SNC rarely goes through the TOC for strings (no pointer to them exists anywhere): it builds
32-bit addresses with `lis rX, hi` followed (often several instructions later, interleaved with
other lis) by `addic rY, rX, lo`, sometimes addi/ori or a load/store off(rX). R2's TOC loads
(r2x.Elf.refs) are checked too. $R3ELF picks the ELF (default ./EBOOT.elf).
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../r2'))
from r2x import Elf

ELF = os.environ.get('R3ELF', 'EBOOT.elf')
# addic, addic., addi, lwz, lbz, stw, lhz, ld; ori takes an unsigned low half
LO_OPS = (12, 13, 14, 32, 34, 36, 40, 58)


class R3(Elf):
    def __init__(self, path=ELF):
        super().__init__(path)
        T = self.T
        self.op = T >> 26
        self.ra = (T >> 16) & 31
        self.rd = (T >> 21) & 31
        self.imm = T & 0xffff
        self.simm = np.where(self.imm >= 0x8000, self.imm - 0x10000, self.imm)

    def build_refs(self, target, reach=64):
        lo = ((target & 0xffff) ^ 0x8000) - 0x8000
        hi = ((target - lo) >> 16) & 0xffff
        out = []
        for i in np.nonzero((self.op == 15) & (self.ra == 0) & (self.imm == hi))[0]:
            r = int(self.rd[i])
            for j in range(i + 1, min(i + reach, len(self.T))):
                o = int(self.op[j])
                if int(self.ra[j]) == r and ((o in LO_OPS and int(self.simm[j]) == lo) or
                                             (o == 24 and int(self.imm[j]) == target & 0xffff and hi == target >> 16)):
                    out.append(self.tva + 4 * j)
                    break
                if int(self.T[j]) == 0x4e800020 or (o == 18 and int(self.T[j]) & 1):   # blr / bl
                    break
        return out

    def all_refs(self, va):
        return sorted(set(self.refs(va, 0x8000) + self.build_refs(va)))


if __name__ == '__main__':
    e = R3()
    if sys.argv[1] == 'str':
        for sub in sys.argv[2:]:
            for va, s in e.find_str(sub):
                print(hex(va), repr(s), [hex(x) for x in e.all_refs(va)])
    else:
        for a in sys.argv[2:]:
            print(a, [hex(x) for x in e.all_refs(int(a, 16))])
