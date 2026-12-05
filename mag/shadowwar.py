#!/usr/bin/env python3
"""A build's Shadow War contract bonuses.

    shadowwar.py <shadowwar_contract_bonuses.zpr> <out.json> <game type>... [--label text]

scripts/shadowwar_contract_bonuses.zpr (ShadowWarContractBonusTable) lists,
per game type that has contracts (GameTypeContractBonuses<n>, n = the
client's game type number: pass the build's game type names in that order,
as MagGameTypeTable has them), one ContractBonusModifierCollection<c> per
contract, c = the PMC it first belonged to (0 FactionTypeGreen = Valor,
1 FactionTypeBlack = Raven, 2 FactionTypeRed = SVER), each with its global
modifiers (Modifier = "kGlobalMod...", ModifierValue). The PMC holding a
contract gets them: Sabotage's kGlobalModXP 0.05 is the wiki's "+5% bonus
exp" per contract held.

Output: {"gameTypes": {"GameType64": [{"kGlobalModXP": 0.05}, ...3 contracts], ...}}.
"""
import json, re, sys


def blocks(text, name):
    """(index, body) of each `<name><n> = { ... }` block, braces matched."""
    for m in re.finditer(name + r'(\d+)\s*=\s*\{', text):
        depth, i = 1, m.end()
        while depth:
            depth += {'{': 1, '}': -1}.get(text[i], 0)
            i += 1
        yield int(m.group(1)), text[m.end():i - 1]


def main():
    args = sys.argv[1:]
    label = 'shadowwar_contract_bonuses.zpr'
    if '--label' in args:
        k = args.index('--label')
        label = args[k + 1]
        del args[k:k + 2]
    zpr, out, types = args[0], args[1], args[2:]
    with open(zpr, encoding='latin-1') as f:
        text = re.sub(r'--[^\n]*', '', f.read())   # Lua comments (the names in them are only notes)
    game_types = {}
    for n, body in blocks(text, 'GameTypeContractBonuses'):
        if n >= len(types):
            sys.exit(f'GameTypeContractBonuses{n}: no game type name given for client number {n}')
        contracts = []
        for c, collection in sorted(blocks(body, 'ContractBonusModifierCollection')):
            modifiers = dict((mod, float(value)) for mod, value in
                             re.findall(r'Modifier\s*=\s*"(\w+)"\s*,\s*ModifierValue\s*=\s*(-?[\d.]+)', collection))
            if c != len(contracts):
                sys.exit(f'{types[n]}: contract {c} out of order')
            contracts.append(modifiers)
        game_types[types[n]] = contracts
    data = {'source': f'{label}, by mag/shadowwar.py', 'gameTypes': game_types}
    with open(out, 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')
    print(len(game_types), 'game types:', ', '.join(f'{t} {len(c)} contracts' for t, c in game_types.items()))


if __name__ == '__main__':
    main()
