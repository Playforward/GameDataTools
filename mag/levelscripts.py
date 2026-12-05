#!/usr/bin/env python3
"""The level script objects the game server runs, from the extracted level objects.

    levelscripts.py <mag-level-objects.json> <mag-level-scripts.json>

A level script object (ScriptObjectProperties) names a function of one of
the game's server Lua scripts (scripts/objective_control/*.lua on the disc)
and the parameters to call it with: level objects by name hash, and numbers.
It either calls that function directly or, through entry points, calls
one or more functions after a delay. Objectives name the script object to
run when they enter a state (objectivetable.py's "scripts").

    { "<level>": { "#name": { "script": "objective_control/gametype_64.lua",
                              "function": "ObjectiveControl",
                              "params": [ { "object": "#hash" | null, "number": n } ],
                              "entryPoints": [ { "script": ..., "function": ...,
                                                 "timeDelayMs": ms, "params": [...] } ] } } }

The scripts themselves are retail code and aren't copied: the server loads
them from the user's own extract (the GameScripts setting).
"""
import json, sys


def call(o):
    return {'script': o.get('script') or None, 'function': o.get('function') or None,
            'params': o.get('params', []),
            'entryPoints': [{'script': e['script'], 'function': e['function'],
                             'timeDelayMs': e.get('timeDelayMs', 0), 'params': e.get('params', [])}
                            for e in o.get('entryPoints', [])]}


def main():
    levels = json.load(open(sys.argv[1]))['levels']
    out = {name: {o['name']: call(o) for o in level.get('scriptObjects', [])}
           for name, level in sorted(levels.items())}
    with open(sys.argv[2], 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
