#!/usr/bin/env python3
"""Extracts MAG's server-side settings, matchmaking properties and level list.

    serversettings.py <run/mag/ps3 dir> [out.json]

<run/mag/ps3 dir> is the root of game.psarc.sdat's files (scripts/ and
settings/). Gathers what the retail game server and its lobby plugins were
configured with:

  settings/server.zpr          ServerProperties: kill box, falling and vehicle
                               collision damage, voting, proximity chat, team
                               kill limits, auto-disconnect, gravity
  settings/magrootsettings.lua MAGGameServer (team balance, staging delay),
                               MAGGameRules, MAGCharacterRecordCreationSettings,
                               MAGCharacterStats, MAGMUMPlugin / MAGMLSPlugin
                               (game creation and queue intervals), MAGTestServer,
                               MAGVehicle
  settings/mag_game_settings.lua MAGGameRules (server-side defaults: points,
                               spawn intervals, end-game delay, friendly fire,
                               reinforcement costs) and the test server's PMCs
  settings/clans.zpr           clan size / creation level
  scripts/mag_squad_matchmaking_properties.zpr  squad matchmaking thresholds
                               and command (leader) matchmaking weights
  scripts/character_gameplay.zpr  incapacitation and respawn timing
  scripts/mag_level_id_maps.zpr, localized_mapnames.zpr, training_missions.zpr
                               level ids, map names (English from
                               settings/translated_text.csv), each PMC's
                               training level
  scripts/level_boundary.zpr   out-of-bounds warning distance

Values are as written in the files, with quoted numbers and booleans
converted. The development-only parts of magrootsettings.lua (debug,
tweaker, quickstart) and the client's own (MAGClientNetConfig, MAGScertClient)
are left out. Per game type rules come from
gameproperties.zpr (gameproperties.py), which overrides MAGGameRules here.
"""
import csv, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, numbers  # noqa: E402
import magenums as E  # noqa: E402

ROOT_SECTIONS = ['MAGGameServer', 'MAGGameRules', 'MAGCharacterRecordCreationSettings', 'MAGCharacterStats',
                 'MAGMUMPlugin', 'MAGMLSPlugin', 'MAGTestServer', 'MAGDMEServer', 'MAGVehicle', 'MAGGameVoice']
GAMEPLAY_KEYS = ['fIncapacitatedDamageThreshold', 'fIncapacitatedTime', 'fRespawnTime', 'bRespawnWaitsForButtonPress']


def english(root):
    path = os.path.join(root, 'settings', 'translated_text.csv')
    rows = csv.reader(open(path, encoding='utf-8-sig'))
    header = next(rows)
    col = header.index('english')
    return {r[0]: r[col] for r in rows if len(r) > col}


def extract(root):
    s = lambda f: load(os.path.join(root, 'settings', f))
    c = lambda f: load(os.path.join(root, 'scripts', f))
    text = english(root)
    rootset = s('magrootsettings.lua')
    game = s('mag_game_settings.lua')
    names = {m['m_mapName']: m['m_localizedTag'] for m in ordered(c('localized_mapnames.zpr')['LocalizedMapNameTable']
                                                                     ['m_names'])}
    training = c('training_missions.zpr')['TrainingMissionPropertiesTable']
    gameplay = c('character_gameplay.zpr')['CharacterGameplaySettings']
    test = game.get('MAGGameTypeTestServer', {})
    return {
        'source': 'run/mag/ps3/settings/server.zpr, magrootsettings.lua, mag_game_settings.lua, clans.zpr, '
                  'scripts/mag_squad_matchmaking_properties.zpr, character_gameplay.zpr, mag_level_id_maps.zpr, '
                  'localized_mapnames.zpr, training_missions.zpr, level_boundary.zpr, settings/translated_text.csv '
                  '(game.psarc.sdat), by mag/serversettings.py',
        'notes': [
            'levelIds: the order of mag_level_id_maps.zpr [guess: the index is the level id the client and '
            'stats use]. It names levels without the _final suffix.',
            'gameRules (mag_game_settings.lua) are defaults; gameproperties.zpr has the per game type rules '
            '(Data/mag-game-types.json).',
            'Team 0 is the attacker, team 1 the defender (mag_game_settings.lua comment).',
        ],
        'server': numbers(s('server.zpr')['ServerProperties']),
        'root': {k: numbers(rootset[k]) for k in ROOT_SECTIONS if k in rootset},
        'gameRules': numbers(game['MAGGameRules']),
        'testServerFactions': {'attacking': E.FACTION.get(test.get('GameTypeAttackingFaction')),
                               'defending': E.FACTION.get(test.get('GameTypeDefendingFaction'))},
        'clans': numbers(s('clans.zpr')['ClanProperties']),
        'squadMatchmaking': numbers(c('mag_squad_matchmaking_properties.zpr')['MagSquadMatchmakingConfigSPropertyTable']),
        'characterGameplay': {k: numbers(gameplay[k]) for k in GAMEPLAY_KEYS if k in gameplay},
        'levelBoundary': {'warningDistance': numbers(c('level_boundary.zpr')['LevelBoundaryProperties']
                                                     ['warning_distance'])},
        'levelIds': [e['element'] for e in ordered(c('mag_level_id_maps.zpr')['MagLevelIDSPropertyTable']
                                                   ['m_reflectedVector'])],
        'maps': [{'level': lv, 'tag': tag, 'name': text.get(tag)} for lv, tag in names.items()],
        'trainingLevels': {str(E.FACTION[k[len('TrainingMission'):]]): v for k, v in training.items()
                           if k[len('TrainingMission'):] in E.FACTION},
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
