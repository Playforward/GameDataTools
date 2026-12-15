#!/usr/bin/env python3
"""Reads a LithTech Jupiter EX compiled game database (Gotham City Impostors: Siren.gamedb, version 7).

    gamedb.py cats    <file.gamedb> [regex]          categories and their record counts
    gamedb.py dump    <file.gamedb> <category regex> [record regex]
    gamedb.py json    <file.gamedb> <out.json>       everything, as JSON
    options: --names <file>   more attribute names to try, one per line (repeatable)
             --elf <EBOOT.elf> try every printable string in the decrypted EBOOT as a name (resolves most of them)

Use the title update's copy (TitleUpdate/LayerTU01.Arch01 database/Siren.gamedb, 1.06) over the base one.

Layout (big-endian on PS3, magic 'BDAG'; the PC file is the same, little-endian, magic 'GADB'), worked out from the file and the EBOOT's reader:
  header  'BDAG', u32 version 7, u32 ?, u32 ?, u32 string-table size, u32 category count, u32 record count,
          u32 value-word count, u32 attribute-definition count
  0x24    string table: NUL-terminated, 4-byte aligned; strings are referred to by offset
          attribute definitions, 8 bytes each: u32 name hash, u8 type, u8 value count, u16 first word
  then    u32 category count, then each category: u32 name (string offset), u32 record count, u32 name hash,
          then its records: u32 name, u32 word count, u32 attribute count, u32 first definition, u32 name hash,
          then that many 4-byte words. The record's attributes are definitions [first, first + count); each
          definition says where its values start among the words and how many there are.
Names are hashed with the EBOOT's case-folding hash (0x965384): h = h * 919 + fold[c], fold = the 256-byte
table at 0x166b788, which numbers the characters of FOLD_ORDER below from 1 (letters either case; everything else 0).
Attribute names are not stored. The database's own strings name some; the EBOOT's strings (--elf) name most
(3174 of 3581 on 1.06). An unresolved name shows as #<hash>, and code can still ask for any attribute by name:
values() returns a dict that falls back to the name's hash.
Every value is one word (definitions may share a word), except bools: a bool's index is a bit number in the record's
leading words, least significant bit first (checked: grenades have IsGrenade, rifles not; the katana has
InfiniteAmmo; no other value ever sits in those words, over all 13933 records with bools). Types (the low 6 bits of the
type byte; the EBOOT's GetFloat checks for 2): 1 bool, 2 float, 3 int [guess], 4 string, 5 a name's string id (kept as a number) [guess], 6 vector2, 7 vector3,
8 vector4 (vectors: the word is a string-table offset where the floats are stored; Arsenal/PrizeBoxes stores (45, 90)
as the "string" 'B4'), 9 record link (u32: category << 16 | record, 0xffffffff = none) [guess]. 0x40 and 0x80 are flags.
"""
import json
import re
import struct
import sys
from pathlib import Path

# The EBOOT's fold table (1.06, VA 0x166b788): these characters are 1, 2, 3, ... in this order, lower-case letters
# fold to upper case, and every other byte is 0 (checked byte for byte against the table).
FOLD_ORDER = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-+=\\|[]{};:\'"/?,.<>!@#$%^&*()`~'
FOLD = bytearray(256)
for _i, _c in enumerate(FOLD_ORDER, start=1):
    FOLD[ord(_c)] = FOLD[ord(_c.lower())] = _i
FOLD = bytes(FOLD)
# Every value is one word. Vectors are an offset into the string table, where their floats are stored.
VECTOR = {6: 2, 7: 3, 8: 4}


def name_hash(s):
    x = 0
    for c in s.encode('latin1'):
        v = FOLD[c]
        x = (x * 919 + (v - 256 if v > 127 else v)) & 0xFFFFFFFF
    return x


def strings_in(data, least=3):
    """Printable ASCII runs of at least `least` characters (what `strings -n 3` prints)."""
    return {m.group().decode('latin1') for m in re.finditer(rb'[\x20-\x7e]{%d,}' % least, data)}


def known_names(extra=()):
    names = {s.strip() for s in extra}
    return {name_hash(s): s for s in sorted(names) if 0 < len(s) < 100}


class Values(dict):
    """A record's attributes by name. An attribute whose name was not resolved is stored as #<hash>,
    and asking for it by its real name still finds it."""

    def _key(self, k):
        if dict.__contains__(self, k) or not isinstance(k, str):
            return k
        return f'#{name_hash(k):08x}'

    def __getitem__(self, k):
        return dict.__getitem__(self, self._key(k))

    def __contains__(self, k):
        return dict.__contains__(self, self._key(k))

    def get(self, k, default=None):
        return dict.get(self, self._key(k), default)


class GameDb:
    def __init__(self, path, names=()):
        """names: candidate attribute names (an EBOOT's strings, say); the database's own strings are always tried."""
        b = Path(path).read_bytes()
        self.e = {b'BDAG': '>', b'GADB': '<'}.get(b[:4])  # PS3 big-endian, PC little-endian
        assert self.e, f'{path}: not a game database'
        h = struct.unpack(self.e + '9I', b[:36])
        assert h[1] == 7, f'version {h[1]}'
        self.strings = b[0x24:0x24 + h[4]]
        o = 0x24 + h[4]
        self.defs = [struct.unpack(self.e + 'IBBH', b[o + 8 * i:o + 8 * i + 8]) for i in range(h[8])]
        o += 8 * h[8]
        count = struct.unpack(self.e + 'I', b[o:o + 4])[0]
        o += 4
        assert count == h[5], (count, h[5])
        self.names = known_names(set(names) | strings_in(self.strings))
        self.categories = []
        records = 0
        for _ in range(count):
            name, nrec, nhash = struct.unpack(self.e + 'III', b[o:o + 12])
            o += 12
            cat = {'name': self.string(name), 'records': []}
            if name_hash(cat['name']) != nhash:
                raise ValueError(f'category {cat["name"]!r}: hash mismatch')
            for _ in range(nrec):
                rname, nwords, nattr, first, rhash = struct.unpack(self.e + '5I', b[o:o + 20])
                o += 20
                words = b[o:o + 4 * nwords]
                o += 4 * nwords
                cat['records'].append({'name': self.string(rname), 'words': words, 'defs': self.defs[first:first + nattr]})
            records += nrec
            self.categories.append(cat)
        assert records == h[6], (records, h[6])
        self.end = o
        self.size = len(b)
        self.structs = {r['name']: r for c in self.categories if c['name'] == '_Structures' for r in c['records']}
        self.by_id = {}

    def string(self, off):
        return self.strings[off:self.strings.find(b'\0', off)].decode('latin1')

    def attr_name(self, h):
        return self.names.get(h, f'#{h:08x}')

    def values(self, rec):
        out = Values()
        for nh, typ, n, at in rec['defs']:
            t = typ & 0x3F
            vals = []
            for k in range(n):
                if t == 1:
                    # Bools are bits, LSB first, in the record's leading words; their index is a bit number.
                    i = at + k
                    word = struct.unpack(self.e + 'I', rec['words'][4 * (i // 32):4 * (i // 32) + 4])[0]
                    vals.append(bool((word >> (i % 32)) & 1))
                    continue
                raw = rec['words'][4 * (at + k):4 * (at + k + 1)]
                if t == 2:
                    vals.append(round(struct.unpack(self.e + 'f', raw)[0], 6))
                elif t in VECTOR:
                    off = struct.unpack(self.e + 'I', raw)[0]
                    vals.append([round(x, 6) for x in struct.unpack(f'{self.e}{VECTOR[t]}f', self.strings[off:off + 4 * VECTOR[t]])])
                elif t == 4:
                    vals.append(self.string(struct.unpack(self.e + 'I', raw)[0]))
                elif t == 9:
                    v = struct.unpack(self.e + 'I', raw)[0]
                    vals.append(self.link(v))
                else:
                    vals.append(struct.unpack(self.e + 'i', raw)[0])
            out[self.attr_name(nh)] = vals[0] if n == 1 else vals
        return out

    def expanded(self, rec, depth=3):
        """values(), with links into _Structures (the database's structs) replaced by the struct's own values."""
        def ex(v, d):
            if isinstance(v, list):
                return [ex(x, d) for x in v]
            if isinstance(v, str) and v.startswith('_Structures/') and d > 0:
                r = self.structs.get(v[len('_Structures/'):])
                return Values({k: ex(x, d - 1) for k, x in self.values(r).items()}) if r else v
            return v
        return Values({k: ex(v, depth) for k, v in self.values(rec).items()})

    def link(self, v):
        if v == 0xFFFFFFFF:
            return None
        c, r = v >> 16, v & 0xFFFF
        if c < len(self.categories) and r < len(self.categories[c]['records']):
            return f'{self.categories[c]["name"]}/{self.categories[c]["records"][r]["name"]}'
        return f'link:{v:#x}'

    def find(self, cat_re, rec_re='.*'):
        for c in self.categories:
            if re.search(cat_re, c['name'], re.I):
                for r in c['records']:
                    if re.search(rec_re, r['name'], re.I):
                        yield c['name'], r['name'], self.expanded(r)


def names_from_args(argv):
    """Takes --names <file> and --elf <file> out of argv; returns the candidate names they give."""
    names = set()
    for flag in ('--names', '--elf'):
        while flag in argv:
            i = argv.index(flag)
            data = Path(argv[i + 1]).read_bytes()
            names |= strings_in(data) if flag == '--elf' else set(data.decode('latin1').splitlines())
            del argv[i:i + 2]
    return names


def main():
    names = names_from_args(sys.argv)
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    db = GameDb(sys.argv[2], names)
    cmd = sys.argv[1]
    if cmd == 'cats':
        rx = sys.argv[3] if len(sys.argv) > 3 else '.*'
        for c in db.categories:
            if re.search(rx, c['name'], re.I):
                print(f'{len(c["records"]):5} {c["name"]}')
        print(f'parsed to {db.end:#x} of {db.size:#x}')
    elif cmd == 'dump':
        for c, r, v in db.find(sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else '.*'):
            print(f'== {c}/{r}')
            for k, x in v.items():
                print(f'   {k} = {x}')
    elif cmd == 'json':
        out = {c['name']: {r['name']: db.expanded(r) for r in c['records']} for c in db.categories if c['name'] != '_Structures'}
        Path(sys.argv[3]).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
