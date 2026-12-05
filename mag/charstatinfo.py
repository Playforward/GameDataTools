#!/usr/bin/env python3
"""A build's character stats as the lobby keeps and serves them.

    charstatinfo.py <mag-char-stats.json> <character_stats.zpr> <out.json> [build label]

Joins the build's stat ids (charstats.py, from its mage_g.elf) with the
game's stat display table, scripts/character_stats.zpr (CharacterStatsInfoTable:
one entry per stat with Stat = "kCharStat...", its SVO name, UpdateType and
DisplayType). The SVO name is what the stats pages call the stat: the 2.12
career stats answer (0x72d9bc) looks each <stat name="..."> up in the loaded
table by that string (0x726448). The update type says how a game adds to a
career: kStatUpdateAdd sums, kStatUpdateMax keeps the best, kStatUpdateCustom
and kStatUpdateNone the server works out or doesn't keep.

Output: {"stats": {"EnemiesKilled": {"id": 14, "svo": "ENEMIES KILLED",
"update": "Add", "display": "Int"}, ...}}, in id order; a stat the table
doesn't list has only its id.
"""
import json, os, re, sys


def entries(text):
    """Each { ... } entry of the Stats list with its key = "value" pairs."""
    for block in re.finditer(r'\{([^{}]*)\}', text):
        fields = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', block.group(1)))
        if 'Stat' in fields:
            yield fields


def main():
    ids_path, zpr_path, out = sys.argv[1:4]
    label = sys.argv[4] if len(sys.argv) > 4 else os.path.basename(zpr_path)
    with open(ids_path) as f:
        ids = json.load(f)['stats']
    with open(zpr_path, encoding='latin-1') as f:
        text = f.read()
    stats = {name: {'id': value} for name, value in ids.items()}
    listed = 0
    for fields in entries(text):
        name = fields['Stat'].removeprefix('kCharStat')
        if name not in stats or name == 'None':
            continue
        info = stats[name]
        if 'SVO' in fields:
            info['svo'] = fields['SVO']
        if 'UpdateType' in fields:
            info['update'] = fields['UpdateType'].removeprefix('kStatUpdate')
        if 'DisplayType' in fields:
            info['display'] = fields['DisplayType'].removeprefix('kStatDisplay')
        listed += 1
    data = {'source': f'{label}: ids from mag-char-stats.json, SVO names and update types from character_stats.zpr, by mag/charstatinfo.py',
            'stats': dict(sorted(stats.items(), key=lambda kv: kv[1]['id']))}
    with open(out, 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')
    print(len(stats), 'stats,', listed, 'in the table,', sum('svo' in s for s in stats.values()), 'with an SVO name')


if __name__ == '__main__':
    main()
