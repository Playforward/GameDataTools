#!/usr/bin/env python3
"""Lists the replicated fields of MAG's net object classes, in wire order, per build.

    netfields.py <mage_g.elf> <out.json> [build label] [Class ...]

A net object's fields are registered by its class's vtable slot 5, base
class first (MagNetObjectCharacter's calls NetObjectCharacter's, which
calls NetObject's 0x18a51c for active and owner). Every registered field
goes on the wire in registration order as a "changed" bit and its value.
A field shows up in the code as the load of its NetFieldEntry vtable
(NetFieldEntry<T, ...>, with a NetFieldEntryNoMarkup<T> or
NetFieldEntryMarkup<T> twin next to it), either inline or inside a function
the registration calls: the base class's registration, NetObject's
(0x18a51c), or a helper (2.12 registers NetObjectCharacter's u16
"update_rate" through 0xd1d558). So this walks the class's slot-5 function
and the functions it calls, two levels down, in code order, and collapses
each entry/twin pair into one field.

Code order is registration order except inside NetObject's own function,
which loads its owner (u16) before its active (bool) vtable; on the wire
active is field 0 and owner field 1 [live, 1.00]. The fields after those
two are in wire order: 1.00 gives MagNetObjectCharacter 22 fields, 2.12 23
(a bool after ranged_int<0,127> at field 15, which pushes the inventory
fields up by one).

Default class: MagNetObjectCharacter.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402

ENTRY = re.compile(r'N8zNetwork\d+NetFieldEntry(NoMarkup|Markup)?I(.*)')


def slot5(elf, cls):
    """Slot 5 of the class's primary vtable (the one whose RTTI is exactly N8zNetwork<n><cls>E and slot 0 is code)."""
    for name, vt in elf.vtables(cls):
        entries = elf.entries(vt)
        if re.fullmatch(r'N8zNetwork\d+' + cls + 'E', name) and entries[0] != '-' and entries[5] != '-':
            return int(entries[5], 16)
    raise SystemExit(f'no vtable for {cls}')


def entry_type(rtti):
    m = ENTRY.match(rtti)
    if not m:
        return None
    t = re.sub(r'(R?NS_\d+(Server|Client)OwnerFunctor|RNS_8NetField).*', '', m.group(2))
    return m.group(1) or '', t


def entries_in(elf, fn, depth=2):
    """[(address, kind, type)] for NetFieldEntry vtable loads in fn and, depth levels down, in the functions it calls."""
    toc = elf.toc_at(fn)
    out, a = [], fn
    while True:
        w = elf.word(a)
        if a != fn and (w >> 16) == 0xf821:
            break
        op = w >> 26
        if op == 32 and (w >> 16) & 31 == 2:
            d = w & 0xffff
            d = d - 0x10000 if d >= 0x8000 else d
            v = elf.u32(toc + d)
            r = elf.rtti(v) if v else None
            t = entry_type(r) if r else None
            if t:
                out.append((a, t[0], t[1]))
        elif depth and op == 18 and w & 1:
            li = w & 0x3fffffc
            li = li - 0x4000000 if li & 0x2000000 else li
            target = elf.resolve(a + li)
            if elf.tva <= target < elf.tva + elf.tsz and target != fn:
                out += [(a, k, t) for _, k, t in entries_in(elf, target, depth - 1)]
        a += 4
        if a - fn > 0x8000:
            break
    return out


def collapse(entries):
    """One field per entry/twin pair (the NetFieldEntry<T> and its NoMarkup/Markup twin, adjacent, either order)."""
    fields, i = [], 0
    while i < len(entries):
        _, kind, t = entries[i]
        if i + 1 < len(entries) and entries[i + 1][2] == t and {kind, entries[i + 1][1]} >= {''} and kind != entries[i + 1][1]:
            markup = 'Markup' in (kind, entries[i + 1][1])
            fields.append({'type': t, 'markup': markup, 'registeredAt': f'{entries[i][0]:#x}'})
            i += 2
        else:
            fields.append({'type': t, 'markup': kind == 'Markup', 'registeredAt': f'{entries[i][0]:#x}', 'unpaired': True})
            i += 1
    return fields


def readable(t):
    simple = {'b': 'bool', 'h': 'u8', 't': 'u16', 'j': 'u32'}
    if t in simple:
        return simple[t]
    r = re.fullmatch(r'NS_10ranged_intILi(-?\d+)ELi(-?\d+)EEE', t)
    if r:
        return f'ranged_int<{r.group(1)},{r.group(2)}>'
    # A nested name: length-prefixed identifiers (N5SMath6VectorE -> Vector); keep the last.
    names, i = [], 0
    while i < len(t):
        m = re.match(r'(\d+)', t[i:])
        if m:
            n = int(m.group(1))
            i += len(m.group(1))
            names.append(t[i:i + n])
            i += n
        else:
            i += 1
    return names[-1] if names else t


def fields_of(elf, cls):
    out = collapse(entries_in(elf, slot5(elf, cls)))
    for i, f in enumerate(out):
        f['index'] = i
        f['type'] = readable(f['type'])
    return out


def main():
    elf = Elf(sys.argv[1])
    label = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(sys.argv[1])
    classes = {}
    for cls in sys.argv[4:] or ['MagNetObjectCharacter']:
        # A class new to a later build (NetObjectTurret is 2.12's) is left out of the others.
        if any(re.fullmatch(r'N8zNetwork\d+' + cls + 'E', name) for name, _ in elf.vtables(cls)):
            classes[cls] = fields_of(elf, cls)
        else:
            print(f'{cls}: not in this build', file=sys.stderr)
    data = {'source': f'{label}, by mag/netfields.py', 'classes': classes}
    open(sys.argv[2], 'w').write(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    main()
