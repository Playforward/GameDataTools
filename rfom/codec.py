#!/usr/bin/env python3
"""Walks SCE-RT message codecs into field lists: codec.py <elf> [<addr>=<primitive>...] <codec_addr>...

A codec is a straight run of calls to stream primitives, each preceded by the struct offset in r4
(`addi r4, rBase, off`, or rBase itself for offset 0) and a length in r5 (`li r5, n`) or a pad count
in r4 (`li r4, n`). Descriptor calls take r4 = stack {ptr, len}: the walker follows `stw` of the
pointer (`addi r9, rBase, off`) and length (`li r0, n`) into that slot. Prints offset, kind, length.
Unknown callees are printed by address so they can be named (bytes, pad, u8 ... u64, str) on the command line after reading them.
"""
import struct, sys



class Elf:
    def __init__(self, path):
        b = self.b = open(path, 'rb').read()
        phoff = struct.unpack('>Q', b[0x20:0x28])[0]
        self.off, self.va, self.fs = struct.unpack('>QQ8xQ', b[phoff + 8:phoff + 40])

    def w(self, a):
        o = self.off + a - self.va
        return struct.unpack('>I', self.b[o:o + 4])[0]


def walk(e, a, limit=400):
    """Yields (struct_offset, callee, r5, r4imm, descriptor_len) per call until blr."""
    base = None
    regs = {}       # reg -> ('off', n) struct offset | ('imm', n)
    stack = {}      # stack slot -> ('off', n) or ('imm', n)
    for i in range(limit):
        pc = a + 4 * i
        w = e.w(pc)
        op = w >> 26
        rd, ra, imm = (w >> 21) & 31, (w >> 16) & 31, w & 0xffff
        simm = imm - 0x10000 if imm & 0x8000 else imm
        if w == 0x4e800020:
            return
        if op == 32 and ra == 4 and imm == 0 and base is None:      # lwz rB, 0(r4): struct pointer
            base = rd
            regs[rd] = ('off', 0)
            continue
        if op == 14:                                                  # addi / li
            if ra == 0:
                regs[rd] = ('imm', simm)
            elif ra in regs and regs[ra][0] == 'off':
                regs[rd] = ('off', regs[ra][1] + simm)
            else:
                regs.pop(rd, None)
            continue
        if op == 31 and (w >> 1) & 0x3ff == 444 and ra != rd:         # mr ra, rs (or rA,rS,rS)
            rs = rd
            if rs in regs:
                regs[ra] = regs[rs]
            else:
                regs.pop(ra, None)
            continue
        if op == 30:                                                  # clrldi: keep value
            rs = rd
            if rs in regs:
                regs[ra] = regs[rs]
            continue
        if op == 36 and ra == 1:                                      # stw rS, d(r1)
            if rd in regs:
                stack[simm] = regs[rd]
            continue
        if op == 18 and w & 1:
            li = w & 0x3fffffc
            if li & 0x2000000:
                li -= 0x4000000
            t = pc + li
            r4 = regs.get(4)
            r5 = regs.get(5)
            desc = None
            if r4 and r4[0] == 'imm' and False:
                pass
            # descriptor: r4 points at a stack slot pair written just before
            slots = sorted(stack.items())
            if slots and (r4 is None or r4[0] != 'off'):
                ptr = [v for k, v in slots if v[0] == 'off']
                ln = [v for k, v in slots if v[0] == 'imm']
                if ptr and ln:
                    desc = (ptr[-1][1], ln[-1][1])
            yield (pc, t, r4, r5, desc)
            stack = {}
            for r in range(0, 13):
                if r != base:
                    regs.pop(r, None)
            continue


def describe(e, a, prims, depth=0, seen=None):
    out = []
    for pc, t, r4, r5, desc in walk(e, a):
        name = prims.get(t)
        if name == 'bytes':
            out.append((r4[1] if r4 and r4[0] == 'off' else None, 'bytes', r5[1] if r5 else None))
        elif name == 'pad':
            out.append((None, 'pad', r4[1] if r4 and r4[0] == 'imm' else None))
        elif name in ('u32', 'u16', 'u8', 'u64', 'str'):
            out.append((r4[1] if r4 and r4[0] == 'off' else None, name, r5[1] if (name == 'str' and r5) else None))
        elif desc:
            out.append((desc[0], f'struct@{t:#x}', desc[1]))
            if depth < 3:
                for o, k, l in describe(e, t, prims, depth + 1):
                    out.append(((desc[0] + o) if o is not None else None, '  ' * (depth + 1) + k, l))
        else:
            out.append((r4[1] if r4 and r4[0] == 'off' else None, f'call@{t:#x}', r5[1] if r5 else None))
    return out


def main():
    e = Elf(sys.argv[1])
    prims = {}
    args = sys.argv[2:]
    while args and '=' in args[0]:
        k, v = args.pop(0).split('=')
        prims[int(k, 16)] = v
    for a in args:
        a = int(a, 16)
        print(f'codec {a:#x}:')
        for off, kind, ln in describe(e, a, prims):
            print(f'   {("+%#x" % off) if off is not None else "":>7} {kind:18} {"" if ln is None else ln}')


if __name__ == '__main__':
    main()
