#!/usr/bin/env python3
"""Lists the members of MAG's replicated markup structs (NetData*), per build.

    netstructs.py <mage_g.elf> <out.json> [build label] [struct ...]

A markup struct (e.g. NetDataCharacterInfo) registers one
zNetwork::Member<Struct, getter, setter, packer> per member; each Member
class has its own RTTI name, which spells the member's type
("...KFNS_10ranged_intILi0ELi2EEEvEMS1_..."). This finds every such vtable,
the code that loads it (the struct's builder, e.g. 1.00 0x43bc64), and lists
the members in the order the builder stores them, which is the wire order
(each member read by its Member's slot 5, no per-member bits). A Member class
used twice is listed twice: the builder is followed store by store
(registrations), so a vtable kept in a register and stored again counts.
Until 2026-11-02 each class was listed once, which hid 2.12's two extra u8s
in NetFieldStateActor (u8, u32, u16, u8, u8; 1.00 has the first three); the
server wrote 16 bits too few per objective, the client's read ran into the
next objective's index and both clients crashed on a bad object (live).

A struct with more than one builder (NetDataMAGDamageModel: the
character's, five members, and one next to the vehicle markups, four) gets
the first in "structs" and the others in "otherBuilders".

Types are written as u8/u16/u32/bool, ranged_int with its range and the bits
it takes (ceil(log2(max - min + 1)): <0,1> 1 bit, <0,1023> 10; 2.12 reads its
team ranged_int<0,2> with 2, 0xd18c48), or the mangled name for anything
else. A Member stored inside a loop would show once (loop counts aren't
read); none of the default structs has one.

Default structs: NetDataCharacterInfo, NetDataMAGDamageModel, NetFieldStateActor.
"""
import json, math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402

SIMPLE = {'h': 'u8', 't': 'u16', 'j': 'u32', 'b': 'bool', 'a': 's8', 'f': 'float'}


def member_type(rtti, struct):
    m = re.search(r'MemberINS_\d+' + struct + r'EMS1_KF(.*?)vEMS1_', rtti)
    if not m:
        return None
    t = m.group(1)
    r = re.fullmatch(r'NS_10ranged_intILi(-?\d+)ELi(-?\d+)EEE', t)
    if r:
        lo, hi = int(r.group(1)), int(r.group(2))
        return {'type': 'ranged_int', 'min': lo, 'max': hi, 'bits': max(1, math.ceil(math.log2(hi - lo + 1)))}
    if t in SIMPLE:
        return {'type': SIMPLE[t]}
    if 'basic_string' in t:
        return {'type': 'string'}
    e = re.fullmatch(r'N7zEntity\d+(\w+)E', t)
    if e:
        return {'type': 'enum', 'name': e.group(1)}
    n = re.search(r'NS_\d+(\w+?)E$', t)
    return {'type': 'struct', 'name': n.group(1)} if n else {'type': t}


def members(elf, struct):
    types = {}
    for m in re.finditer(rb'N8zNetwork6MemberINS_(\d+)' + struct.encode() + rb'E[^\x00]*', elf.b):
        rtti = m.group(0).decode('latin1')
        t = member_type(rtti, struct)
        if not t:
            continue
        name_addr = elf.o2v(m.start())
        # The RTTI name -> type info -> vtable: find vtables whose type info points at this name.
        for vt in vtables_naming(elf, name_addr):
            types[vt] = t
    builders = sorted({elf.start(site) for vt in types for site in elf.value_refs(vt)})
    built = [[{**types[vt], 'registeredAt': f'{site:#x}'} for site, vt in registrations(elf, fn, types)] for fn in builders]
    return [b for b in built if b]


VOLATILE = {0} | set(range(3, 13))


def registrations(elf, fn, vtables, limit=2000):
    """
    The Members a builder stores, in order: each new Member gets its vtable
    with "stw rS, 0(rD)", rS loaded from the TOC. Following the stores
    rather than the loads counts a Member class registered more than once
    with its vtable kept in a register (2.12's NetFieldStateActor loads its
    u8 Member's vtable into r28 once and stores it for three members).
    """
    toc = elf.toc_at(fn)
    regs, out = {}, []
    for a in range(fn, fn + 4 * limit, 4):
        x = elf.word(a)
        op, rt, ra, d = x >> 26, (x >> 21) & 31, (x >> 16) & 31, x & 0xffff
        d = d - 0x10000 if d >= 0x8000 else d
        if x == 0x4e800020:                                   # blr
            break
        if op == 32 and ra == 2:                              # lwz rT, d(r2)
            regs[rt] = elf.u32(toc + d)
        elif op == 31 and (x >> 1) & 0x3ff == 444 and rt == (x >> 11) & 31:   # mr rA, rS
            regs[ra] = regs.get(rt)
        elif op == 36 and d == 0 and regs.get(rt) in vtables:   # stw rS, 0(rD)
            out.append((a, regs[rt]))
        elif op == 18 and x & 1:                              # bl: the callee clobbers the volatile registers
            for r in VOLATILE:
                regs.pop(r, None)
        elif op in (14, 15, 32, 34, 40, 58):                  # addi, addis, lwz, lbz, lhz, ld write rT
            regs.pop(rt, None)
        elif op in (21, 24, 25, 28):                          # rlwinm, ori, oris, andi. write rA
            regs.pop(ra, None)
    return out


def vtables_naming(elf, name_addr):
    """Vtables whose RTTI (the word before slot 0 -> type info, whose second word is the name) is name_addr."""
    import numpy as np
    D = np.frombuffer(elf.b[elf.doff:elf.doff + elf.dsz - elf.dsz % 4], dtype='>u4').astype(np.int64)
    found = []
    for i in np.nonzero(D == name_addr)[0]:
        ti = elf.dva + (int(i) - 1) * 4          # type info: {vtable of type_info, name}
        for j in np.nonzero(D == ti)[0]:
            found.append(elf.dva + (int(j) + 1) * 4)  # vtable: {..., type info, slot 0, ...}
    return found


def main():
    elf = Elf(sys.argv[1])
    label = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(sys.argv[1])
    structs = sys.argv[4:] or ['NetDataCharacterInfo', 'NetDataMAGDamageModel', 'NetFieldStateActor']
    built = {s: members(elf, s) for s in structs}
    data = {'source': f'{label}, by mag/netstructs.py',
            'structs': {s: b[0] if b else [] for s, b in built.items()},
            'otherBuilders': {s: b[1:] for s, b in built.items() if len(b) > 1}}
    open(sys.argv[2], 'w').write(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    main()
