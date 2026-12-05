"""Parser for MAG's .zpr / .lua property files (Lua table syntax).

    from zpr import parse, number, ordered, numbers, load
    data = parse(open(path, encoding='latin1').read())

Handles the subset the game's data files use: top-level Name = value
entries (optionally comma-separated), tables with Name = value or list
items, strings, numbers, booleans and bare identifiers, and -- comments.
"""
import json, re

TOKEN = re.compile(r'\s+|--[^\n]*|"(?:[^"\\]|\\.)*"|[A-Za-z_][A-Za-z0-9_]*|-?\d+(?:\.\d+)?|[{}=,]')


def tokens(text):
    for m in TOKEN.finditer(text):
        t = m.group(0)
        if t.isspace() or t.startswith('--'):
            continue
        yield t
    yield None


def parse(text):
    """The zpr subset used here: Name = value, values being tables, strings, numbers and booleans."""
    it = tokens(text)
    tok = [next(it)]

    def peek():
        return tok[0]

    def take():
        t = tok[0]
        tok[0] = next(it)
        return t

    def value():
        t = take()
        if t == '{':
            table, items = {}, []
            while peek() != '}':
                if peek() == '{':
                    items.append(value())
                else:
                    first = take()
                    if peek() == '=':
                        take()
                        table[first] = value()
                    else:
                        items.append(atom(first))
                if peek() == ',':
                    take()
            take()
            return table if table else items
        return atom(t)

    def atom(t):
        if t.startswith('"'):
            return json.loads(t)
        if t in ('true', 'false'):
            return t == 'true'
        if re.fullmatch(r'-?\d+', t):
            return int(t)
        if re.fullmatch(r'-?\d+\.\d+', t):
            return float(t)
        return t

    out = {}
    while peek() is not None:
        if peek() == ',':
            take()
            continue
        name = take()
        assert take() == '=', name
        out[name] = value()
    return out


def number(v):
    """The table quotes some numbers ("64") and not others, and some carry
    spaces or no leading digit (vehicle/*.zpr's Placement_Y_Offset "1.075 ",
    ".75 ")."""
    if isinstance(v, str) and re.fullmatch(r'\s*-?(?:\d+(?:\.\d*)?|\.\d+)\s*', v):
        v = v.strip()
        return float(v) if '.' in v else int(v)
    return v


def ordered(v):
    """A table's entries in order: a Lua list as is, or Name0 = {...}, Name1 = ... by the number."""
    if isinstance(v, list):
        return v
    return [v[k] for k in sorted(v, key=lambda k: int(re.sub(r'\D', '', k) or 0))]


def numbers(v):
    """number() all the way down, and the quoted booleans ("true" / "false") as booleans."""
    if isinstance(v, dict):
        return {k: numbers(x) for k, x in v.items()}
    if isinstance(v, list):
        return [numbers(x) for x in v]
    if v in ('true', 'false'):
        return v == 'true'
    return number(v)


def load(path):
    return parse(open(path, encoding='latin1').read())
