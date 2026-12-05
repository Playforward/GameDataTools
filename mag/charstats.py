#!/usr/bin/env python3
"""A build's character stat ids (CharacterStatType, kCharStat*), from its mage_g.elf.

    charstats.py <mage_g.elf> <out.json> [build label]

The ids are registered in the client's code (enumvalues.py finds them: a
zreflect enum registration, li r3/value next to the name). 2.12 renumbered
them (1.00 EnemiesKilled 10, Assists 11, Deaths 12; 2.12 14, 15, 16), so the
server takes each build's own table. Where registration sites disagree, the
value most sites agree on is kept (as magenums.py does).

NetMessageCharacterStats carries a character's stats as (u8 stat id, varint
value) pairs; the client's GameScoreboard::UpdateCharacterStats (1.00
0x78e64) puts the scoreboard ones in the character's row.
"""
import collections, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    elf, out = sys.argv[1], sys.argv[2]
    label = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(elf)
    text = subprocess.run([sys.executable, os.path.join(HERE, 'enumvalues.py'), elf, r'kCharStat\w+'],
                          capture_output=True, text=True, check=True).stdout
    votes = collections.defaultdict(collections.Counter)
    for line in text.splitlines():
        m = re.match(r'(kCharStat\w+) (-?\d+) (\w+) @', line)
        if m:
            votes[m.group(1)][int(m.group(2))] += 1
    stats = {name.removeprefix('kCharStat'): counts.most_common(1)[0][0] for name, counts in votes.items()}
    data = {'source': f'{label}, by mag/charstats.py',
            'stats': dict(sorted(stats.items(), key=lambda kv: kv[1]))}
    with open(out, 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')
    print(len(stats), 'stats')


if __name__ == '__main__':
    main()
