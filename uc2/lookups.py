"""DC symbol hashes an EBOOT looks up: the constant in r3 at each `bl <LookupSymbolValue>`, built in the 16
instructions before by lis/ori, li/oris/ori or lis/addi.   lookups.py <EBOOT.elf> <LookupSymbolValue address>
(1.09: 0x1518b4, 1.07: 0x1517fc). Prints {hash: [call sites]} as JSON. Diffing two builds' output finds
the symbols a newer build needs that an older module lacks."""
import struct, sys
import numpy as np
def lookups(path, target):
    d = open(path, 'rb').read()
    phoff = struct.unpack('>Q', d[0x20:0x28])[0]
    _, _, toff, tva, _, tsz, _, _ = struct.unpack('>IIQQQQQQ', d[phoff:phoff + 56])
    T = np.frombuffer(d[toff:toff + tsz - tsz % 4], dtype='>u4').astype(np.int64)
    op = T >> 26
    li = (T & 0x3fffffc); li = np.where(li & 0x2000000, li - 0x4000000, li)
    idx = np.arange(len(T))
    bl = np.nonzero((op == 18) & ((T & 3) == 1) & (tva + 4 * idx + li == target))[0]
    out = {}
    for i in bl:
        regs = {}
        for k in range(max(0, i - 16), i):
            w = int(T[k]); o = w >> 26; rd = (w >> 21) & 31; ra = (w >> 16) & 31; imm = w & 0xffff
            if o == 15 and ra == 0: regs[rd] = imm << 16
            elif o == 14 and ra == 0: regs[rd] = imm - 0x10000 if imm & 0x8000 else imm
            if o == 25:  # oris ra, rs, imm
                rs, rA = (w >> 21) & 31, (w >> 16) & 31
                if rs in regs and regs[rs] is not None: regs[rA] = (regs[rs] | imm << 16) & 0xffffffff
            elif o == 24:  # ori ra, rs, imm  (rs = bits 21-25, ra = bits 16-20)
                rs, rA = (w >> 21) & 31, (w >> 16) & 31
                if rs in regs and regs[rs] is not None: regs[rA] = regs[rs] | imm
            elif o == 14 and ra != 0 and ra in regs and regs[ra] is not None:  # addi rd, ra, simm
                s = imm - 0x10000 if imm & 0x8000 else imm
                regs[rd] = (regs[ra] + s) & 0xffffffff
            elif o not in (15, 24, 25, 14) and rd in regs and o not in (36, 37, 38, 39, 44, 45, 52, 53, 54, 55, 62, 18, 16, 19, 11, 10):
                regs.pop(rd, None)
        if regs.get(3):
            out.setdefault(regs[3], []).append(tva + 4 * int(i))
    return out
if __name__ == '__main__':
    import json
    r = lookups(sys.argv[1], int(sys.argv[2], 16))
    print(json.dumps({hex(k): [hex(a) for a in v] for k, v in r.items()}))
