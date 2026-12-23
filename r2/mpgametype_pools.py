#!/usr/bin/env python3
"""Builds Resistance 2's matchmaking pools for Plugin.Medius from the game's own mpgametype.csv.

    mpgametype_pools.py <mpgametype.csv> [--min-players N] [--base <disc mpgametype.csv>]

Prints {"Default": pool, "Pools": [...]} for title.json's "Matchmaking" section: one pool per game type
section of the CSV, plus one "any game type" pool per superset (the request's key 0000, which is what
ranked sends [live]). Every pool lists its variants: one per Region row of its game type (name, loc id,
map class, region id, max players) that has a loc id, i.e. that the game's own menu can show
(the loc-less rows are dev zone / play-path starts). Each new game picks a variant at random; the
"any" pool weighs its variants so each game type is equally likely [guess]. PSRewired's ranked games
vary type, region, size and map for the same request, and every one seen is a Region row of the CSV
[live, MediusProxy logs 2026-10-29/30].

--base drops the variants on maps the given (disc) CSV does not name: the map-pack levels the 1.60
patch adds rows for (ART_CLASS_LEVEL_TWIN_FALLS_MULTIPLAYER, ART_CLASS_LEVEL_LUMBER_YARD_MULTIPLAYER,
the "(LOC)" rows: the Aftermath Map Pack of 2009-03-26, with Outpost, Aftermath and Pit Stop) are on
neither the disc nor in the patch's packed/levels, so a player without the
DLC could not load them [disc + patch listing 2026-10-30].

The match result's options blob follows what PSRewired's R2 server sends
[live R2 1.60, MediusProxy log 2026-10-29]:

    00 00 | match id u32 BE | "Global\\n,GameType,<T>\\n<Section>\\n,Region,<id>\\n,MaxPlayers,<n>\\n,Map,<class>\\n" 00

Game type keys are 1-based in the order of Global's GameType choices (the party attribute at
[4..5], u16 BE; 0 = any) [guess, matches the existing pools].
"""
import csv, json, sys


def rows(path):
    with open(path, newline='', encoding='latin1') as f:
        return [r + [''] * (8 - len(r)) for r in csv.reader(f)]


def sections(table):
    """Top-level sections: a row whose first cell is set starts one."""
    out, name, body = [], None, []
    for r in table:
        if r[0].strip():
            if name:
                out.append((name, body))
            name, body = r[0].strip(), []
        elif name:
            body.append(r)
    if name:
        out.append((name, body))
    return out


def options(body):
    """Options of a section: ',Option' rows, then ',,Key,Value...' rows."""
    out, name = {}, None
    for r in body:
        if r[1].strip():
            name = r[1].strip()
            out[name] = []
        elif name:
            out[name].append(r[2:])
    return out


def choices(option_rows):
    """Default row, then every choice row (Choices and the continuation rows after it)."""
    default, listed, inside = None, [], False
    for r in option_rows:
        key = r[0].strip()
        if key == 'Default':
            default = [c.strip() for c in r[1:]]
        elif key == 'Choices':
            inside = True
            listed.append([c.strip() for c in r[1:]])
        elif inside and not key and r[1].strip():
            listed.append([c.strip() for c in r[1:]])
        elif key:
            inside = False
    return default, listed


def regions(body):
    """The menu's Region rows of a game type section, without repeats."""
    default, listed = choices(options(body)['Region'])
    out, seen = [], set()
    for r in listed or [default]:
        label, loc, map_class, region_id, max_players = (r + [''] * 5)[:5]
        if not loc or not region_id or not max_players.isdigit():
            continue
        key = (map_class, region_id, max_players)
        if key not in seen:
            seen.add(key)
            out.append({'Label': label, 'Map': map_class, 'Region': region_id, 'MaxPlayers': int(max_players)})
    return out


LINES = ['Global', ',GameType,{GameType}', '{Section}', ',Region,{Region}', ',MaxPlayers,{MaxPlayers}', ',Map,{Map}', '']
OPTIONS = [
    {'Hex': '0000'},
    {'Field': 'MatchId', 'Encoding': 'u32be'},
    {'Lines': LINES, 'LineEnding': '\n', 'NulTerminated': True},
]


def main():
    args = sys.argv[1:]
    min_players = 1
    if '--min-players' in args:
        i = args.index('--min-players')
        min_players = int(args[i + 1])
        del args[i:i + 2]
    base_maps = None
    if '--base' in args:
        i = args.index('--base')
        base_maps = {c for r in rows(args[i + 1]) for c in r if c.startswith('ART_CLASS_LEVEL_')}
        del args[i:i + 2]
    table = rows(args[0])
    secs = sections(table)
    glob = options(dict(secs)['Global'])
    _, type_choices = choices(glob['GameType'])
    type_names = [c[0] for c in type_choices]

    types = []
    for name, body in secs:
        if name == 'Global' or 'Region' not in options(body):
            continue
        # A section is a game type; its GameType value is the Global choice it names
        # (section "Coop" = choice "Cooperative").
        game_type = next((t for t in type_names if t == name or t.startswith(name)), name)
        key = type_names.index(game_type) + 1 if game_type in type_names else 0
        types.append({
            'GameType': game_type, 'Section': name, 'Key': key,
            'Superset': 1 if game_type == 'Cooperative' else 2,
            'Teams': 1 if game_type in ('Cooperative', 'DeathMatch') else 2,
            'Regions': [r for r in regions(body) if base_maps is None or r['Map'] in base_maps],
        })

    def variant(t, r, weight=1.0):
        v = {'MaxPlayers': r['MaxPlayers'], 'Teams': t['Teams'],
             'Values': {'GameType': t['GameType'], 'Section': t['Section'], 'Label': r['Label'],
                        'Region': r['Region'], 'Map': r['Map']}}
        if weight != 1.0:
            v['Weight'] = round(weight, 6)
        return v

    def pool(superset, key, name, members):
        variants = [variant(t, r, 1.0 / len(t['Regions']) if len(members) > 1 else 1.0)
                    for t in members for r in t['Regions']]
        p = {'Superset': superset, 'Key': key, 'Name': name, 'MinPlayers': min_players,
             'MaxPlayers': max(v['MaxPlayers'] for v in variants), 'Teams': members[0]['Teams'],
             'HostType': 5, 'GameOptionsParts': OPTIONS, 'Variants': variants}
        return p

    pools = [pool(t['Superset'], f"{t['Key']:04X}", t['GameType'], [t]) for t in types]
    for superset, name in ((2, 'Competitive'), (1, 'Cooperative')):
        members = [t for t in types if t['Superset'] == superset]
        pools.append(pool(superset, '0000', name, members))
    default = next(p for p in pools if p['Superset'] == 2 and p['Key'] == '0000')
    default = {k: v for k, v in default.items() if k not in ('Key', 'Superset')}
    print(dump({'Default': default, 'Pools': pools}))


def dump(value, indent=0):
    """JSON with one pool field per line and one variant or blob part per line."""
    pad = '  ' * indent
    if isinstance(value, dict) and indent < 3:
        items = [f'{pad}  {json.dumps(k)}: {dump(v, indent + 1)}' for k, v in value.items()]
        return '{\n' + ',\n'.join(items) + f'\n{pad}}}'
    if isinstance(value, list) and value and isinstance(value[0], dict):
        items = [f'{pad}  {dump(v, 3) if indent < 2 else json.dumps(v)}' for v in value]
        return '[\n' + ',\n'.join(items) + f'\n{pad}]'
    return json.dumps(value)

if __name__ == '__main__':
    main()
