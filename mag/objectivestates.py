#!/usr/bin/env python3
"""The client's objective states (kObjectiveState*), per build.

    objectivestates.py <mage_g.elf> <out.json> [build label]

NetObjectGameObjective's NetFieldStateActor (field 2) starts with the
objective's state as a u8; the setter (1.00 0xfc6ccc) stores it, the net
time it changed and the acting character's index. The names and values are
the client's Lua constants, read by enumvalues.py (1.00 registers each as a
Lua number, 2.12 most as a Lua integer). 2.12 adds Neutral (13).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402
from enumvalues import scan, consensus  # noqa: E402

PREFIX = 'kObjectiveState'


def main():
    elf = Elf(sys.argv[1])
    label = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(sys.argv[1])
    states = {}
    for name, sites in scan(elf, [re.compile(PREFIX + r'[A-Za-z]+')]).items():
        if not sites:
            continue                    # a name with no registration (kObjectiveStateNumStates)
        value, conflict = consensus(sites)
        if value is None or conflict:
            raise SystemExit(f'{name}: {sites}')
        states[name[len(PREFIX):]] = value
    data = {'source': f'{label}: kObjectiveState Lua constants, by mag/objectivestates.py',
            'states': dict(sorted(states.items(), key=lambda kv: kv[1]))}
    with open(sys.argv[2], 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
