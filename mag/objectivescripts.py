#!/usr/bin/env python3
"""Lists the interface of MAG's server objective scripts (Lua): functions, parameters, ZScript calls.

    objectivescripts.py <scripts dir> <mag-level-objects.json> [out.json]

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. Level script
objects (ScriptObjectProperties: ServerScript, ServerFunction, ServerParams)
run functions of objective_control/*.lua on the game server when an
objective changes state. The scripts are retail code and are not copied:
this records, per script, its functions with their parameter names and the
ZScript API (functions and constants) each uses, and which level script
objects call it, so the server can implement the ZScript functions (or load
the scripts from the user's disc and run them).
"""
import glob, json, os, re, sys

FUNC = re.compile(r'^\s*function\s+([A-Za-z_][\w.]*)\s*\(([^)]*)\)', re.M)
ZCALL = re.compile(r'ZScript\.([A-Za-z_]\w*)\s*\(')
ZCONST = re.compile(r'ZScript\.([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)')


def strip_comments(text):
    return re.sub(r'--\[\[.*?\]\]|--[^\n]*', '', text, flags=re.S)


def script(path):
    text = strip_comments(open(path, encoding='latin1').read())
    starts = [(m.start(), m.group(1), [p.strip() for p in m.group(2).split(',') if p.strip()])
              for m in FUNC.finditer(text)]
    funcs = []
    for i, (s, name, params) in enumerate(starts):
        body = text[s:starts[i + 1][0] if i + 1 < len(starts) else len(text)]
        funcs.append({'name': name, 'params': params, 'calls': sorted(set(ZCALL.findall(body))),
                      'constants': sorted(set(ZCONST.findall(body)))})
    return funcs


def extract(scripts, levels_json):
    files = sorted(glob.glob(os.path.join(scripts, 'objective_control', '**', '*.lua'), recursive=True) +
                   glob.glob(os.path.join(scripts, 'levels', '*.lua')))
    users = {}
    levels = json.load(open(levels_json))['levels']
    for lv, d in levels.items():
        for so in d['scriptObjects']:
            calls = [(so['script'], so['function'], len(so['params']))] + \
                    [(e['script'], e['function'], len(e['params'])) for e in so['entryPoints']]
            for s, f, n in calls:
                if s:
                    users.setdefault(s.replace('\\', '/').lower(), []).append({'level': lv, 'scriptObject': so['name'],
                                                                              'function': f, 'params': n})
    out, api = [], set()
    for f in files:
        rel = os.path.relpath(f, scripts).replace(os.sep, '/')
        funcs = script(f)
        for fn in funcs:
            api.update(fn['calls'])
        out.append({'file': rel, 'functions': funcs, 'calledBy': users.get(rel.lower(), [])})
    missing = sorted({k for k in users if k not in {o['file'].lower() for o in out}})
    return {
        'source': 'run/mag/ps3/scripts/objective_control/*.lua, levels/*.lua (game.psarc.sdat) and '
                  'Data/mag-level-objects.json, by mag/objectivescripts.py',
        'notes': ['The scripts themselves are not copied; this is their interface.',
                  'calledBy: level script objects (and their entry points) naming the file; params is how '
                  'many ServerParams they pass (objects by name hash, numbers).',
                  'scriptsReferencedButMissing: named by a level but not on the disc.'],
        'zscriptFunctions': sorted(api),
        'scripts': out,
        'scriptsReferencedButMissing': missing,
    }


def main():
    text = json.dumps(extract(sys.argv[1], sys.argv[2]), indent=1) + '\n'
    if len(sys.argv) > 3:
        open(sys.argv[3], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
