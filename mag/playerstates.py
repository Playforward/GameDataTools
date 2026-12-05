#!/usr/bin/env python3
"""The client's character states (kPlayerState*), per build.

    playerstates.py <mage_g.elf> <out.json> [build label]

NetCharacterStateData's state (character field 4, the 6 bits after the
first 2) is a kPlayerState: the server's SetCharacterState calls in 1.00 put
1 on a spawned character (SimCharacter::Respawn 0x7d374c), 7 on a dead or
downed one (the kill box, 0x7d965c; SimCharacter::Update enforces it while
the damage model is dead or incapacitated, "Enforing death state", 0x7d9848)
and 0xe on one mounting a vehicle seat ("CS_MOUNTED", 0x87f72c), which are
Basic, Dying and Mounted in the name table this reads.

The table is an array of string pointers in value order (1.00: 0x1b44a28;
2.12: 0x1601910). Some entries are not names (1.00 after Empty; 2.12 after
Prone and after Bored, holding the floats 19.0 and 28.0); they don't take a
value: the 2.12 PC's client sent 23 while sprinting and 11 while jumping
(2026-11-02), Sprint and Jumpfall when the non-names are skipped (counting
them would make 23 Roll). So both builds number the states alike.
"""
import json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402

PREFIX = 'kPlayerState'


def table(elf):
    o = elf.b.find(b'\0' + PREFIX.encode() + b'Init\0') + 1
    name = elf.o2v(o)
    D = np.frombuffer(elf.b[elf.doff:elf.doff + elf.dsz - elf.dsz % 4], dtype='>u4')
    sites = [elf.dva + int(i) * 4 for i in np.nonzero(D == name)[0]]
    if len(sites) != 1:
        raise SystemExit(f'expected one {PREFIX}Init table, found {[hex(s) for s in sites]}')
    out, a = [], sites[0]
    while True:
        p = elf.u32(a)
        s = elf.cstr(p) if p and elf.v2o(p) is not None else None
        if s is not None and s.startswith('k') and not s.startswith(PREFIX):
            break
        out.append(s if s and s.startswith(PREFIX) else None)
        a += 4
    return sites[0], out


def main():
    elf = Elf(sys.argv[1])
    label = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(sys.argv[1])
    at, names = table(elf)
    data = {'source': f'{label}: kPlayerState name table at {at:#x}, by mag/playerstates.py',
            'states': {n[len(PREFIX):]: i for i, n in enumerate(n for n in names if n)}}
    with open(sys.argv[2], 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
