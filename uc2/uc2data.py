#!/usr/bin/env python3
"""Copies the game data Plugin.NaughtyDog serves for Uncharted 2 out of the user's own copy.

    uc2data.py <game dir: .../dev_hdd0/game/BCUS98123> <title naughtydog/ dir>
    uc2data.py content <disc .iso, or a folder holding PS3_GAME/> <title naughtydog/ dir> [installed game dir]

The first takes dc1/net.bin from the highest-numbered USRDIR/build/main/dlc-patch<N>.psarc that has one (the
update's newest copy; patch 7's for 1.09, which shipped no newer one) and writes it as net.bin, with
net.bin.json recording where it came from. The module is game data: the title directory keeps it
out of git.

`content` writes what the server seals and serves from <title>/<ContentDir>/ (title.json):
- each file a NetPatch.Downloads list asks for that the disc has: <Directory>/<name> is entry <name> of the
  disc's <Directory>.psarc (PS3_GAME/USRDIR/build/main/actor27.psarc);
- for a list with Diff, an identity diff of the disc pak the record names (the real diffs are lost);
- each ContentSources entry matching its regex;
- for a list with LocalNames, that file: the names the game has itself for the list's directory (the disc's
  <Directory>.psarc plus, with the installed game dir, its updates' dlc-patch*.psarc entries under
  <last part of Directory>/), so the server can tell which records nobody can supply; with LocalNamesFrom
  "level-ids", the level ids pak22.txt and the updates' pak22/*.txt define instead.
From an ISO each archive is streamed through `7z e -so` and only the needed blocks are kept.
"""
import hashlib, json, os, re, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '../mag')]    # ../mag has psarc.py
from psarc import Psarc

NAME = 'dc1/net.bin'


def main(game, out):
    sfo = open(os.path.join(game, 'PARAM.SFO'), 'rb').read()
    version = re.search(rb'APP_VER\0.*?(\d\d\.\d\d)', sfo, re.S)
    main_dir = os.path.join(game, 'USRDIR', 'build', 'main')
    archives = sorted((int(m.group(1)), f) for f in os.listdir(main_dir) if (m := re.fullmatch(r'dlc-patch(\d+)\.psarc', f)))
    for number, name in reversed(archives):
        archive = Psarc(open(os.path.join(main_dir, name), 'rb').read())
        if NAME in archive.names:
            data = archive.read(archive.names.index(NAME) + 1)
            os.makedirs(out, exist_ok=True)
            open(os.path.join(out, 'net.bin'), 'wb').write(data)
            info = {'source': f'USRDIR/build/main/{name}:{NAME}', 'size': len(data), 'md5': hashlib.md5(data).hexdigest(),
                    'installed_app_ver': None if version is None else version.group(1).decode()}
            open(os.path.join(out, 'net.bin.json'), 'w').write(json.dumps(info, indent=2) + '\n')
            print(f'{out}/net.bin <- {info["source"]} ({len(data)} bytes, md5 {info["md5"]})')
            return
    sys.exit(f'no {NAME} in any dlc-patch*.psarc under {main_dir}')


def title_json(out):
    """title.json without its whole-line // comments."""
    text = open(os.path.join(out, 'title.json')).read()
    return json.loads(re.sub(r'^\s*//.*$', '', text, flags=re.M))


def requested(out):
    """(list, record name, record address, Dc) for each requested record of each download list, read from net.bin."""
    from dc import Dc
    patch = title_json(out)['NetPatch']
    d = Dc(open(os.path.join(out, patch.get('BaseModule', 'net.bin')), 'rb').read())
    for lst in patch.get('Downloads', []):
        if not lst.get('Fetched', True):
            continue
        at = d.syms[int(lst['Symbol'], 16)]
        count, array = d.u32(at + int(lst.get('CountField', '0'), 16)), d.u32(at + int(lst.get('ArrayField', '0x4'), 16))
        for i in range(count):
            record = array + i * lst['Stride']
            if not lst.get('FlagField') or d.u32(record + int(lst['FlagField'], 16)):
                yield lst, d.cstr(d.u32(record + int(lst['NameField'], 16))) + lst['Extension'], record, d


class Stream:
    """Forward-only reads of a file, or of a file inside an ISO through 7z."""

    def __init__(self, disc, inner):
        if os.path.isdir(disc):
            self.f, self.p = open(os.path.join(disc, inner), 'rb'), None
        else:
            self.p = subprocess.Popen(['7z', 'e', '-so', disc, inner], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.f = self.p.stdout
        self.pos = 0

    def take(self, at, n):
        assert at >= self.pos, (at, self.pos)
        while self.pos < at:
            self.pos += len(self.f.read(min(1 << 20, at - self.pos)) or sys.exit('archive ended early'))
        b = self.f.read(n)
        self.pos += len(b)
        return b

    def close(self):
        if self.p:
            self.p.kill()
        self.f.close()


class Spans:
    """Bytes at known offsets, sliced like the whole file (what Psarc.read needs)."""

    def __init__(self, spans):
        self.spans = spans

    def __getitem__(self, s):
        for at, b in self.spans:
            if at <= s.start and s.stop <= at + len(b):
                return b[s.start - at:s.stop - at]
        raise IndexError(s)


def pull(disc, inner, choose):
    """Streams the PSARC <inner> of the disc; choose(names, sizes) -> entry names to read. Returns {name: bytes}, {name: size}."""
    from psarc import Psarc
    s = Stream(disc, inner)
    head = s.take(0, 32)
    toc_len = struct.unpack('>I', head[12:16])[0]
    head += s.take(32, toc_len - 32)
    # The manifest (entry 0) follows the TOC: read through its last block, then parse.
    ent_size, block = struct.unpack('>I', head[16:20])[0], struct.unpack('>I', head[24:28])[0]
    e0 = head[32:32 + ent_size]
    zi, size, at = struct.unpack('>I', e0[16:20])[0], int.from_bytes(e0[20:25], 'big'), int.from_bytes(e0[25:30], 'big')
    count = struct.unpack('>I', head[20:24])[0]
    width = {0x10000: 2, 0x1000000: 3}.get(block, 4)
    zsizes = head[32 + ent_size * count:toc_len]
    end = at + sum(int.from_bytes(zsizes[width * (zi + k):width * (zi + k + 1)], 'big') or block
                   for k in range(-(-size // block)))
    first = head + s.take(len(head), end - len(head))
    p = Psarc(first)
    sizes = {n: p.entries[i + 1][1] for i, n in enumerate(p.names)}
    wanted = {}
    for name in choose(p.names, sizes):
        i = p.names.index(name) + 1
        zi, size, at = p.entries[i]
        length = sum(p.zsizes[zi + k] or block for k in range(-(-size // block)))
        wanted[at] = (name, i, length)
    spans = [(0, first)]
    for at in sorted(wanted):
        if at >= len(first):
            spans.append((at, s.take(at, wanted[at][2])))
    s.close()
    p.b = Spans(spans)
    return {name: p.read(i) for name, i, _ in wanted.values()}, sizes


def write(out, directory, name, data, source):
    dest = os.path.join(out, title_json(out).get('ContentDir', 'content'), directory)
    os.makedirs(os.path.dirname(os.path.join(dest, name)), exist_ok=True)
    open(os.path.join(dest, name), 'wb').write(data)
    print(f'{dest}/{name} <- {source} ({len(data)} bytes, md5 {hashlib.md5(data).hexdigest()})')


def update_names(game, directory):
    """Entry names an installed update adds under <last part of directory>/ (dlc-patch*.psarc), without that prefix."""
    from psarc import Psarc
    if not game:
        return set()
    main_dir = os.path.join(game, 'USRDIR', 'build', 'main')
    prefix = directory.rstrip('/').split('/')[-1] + '/'
    names = set()
    for f in sorted(os.listdir(main_dir)):
        if re.fullmatch(r'dlc-patch\d+\.psarc', f):
            p = Psarc(open(os.path.join(main_dir, f), 'rb').read())
            names |= {n[len(prefix):] for n in p.names if n.startswith(prefix)}
    return names


def level_ids(disc, game):
    """The level ids the game defines: `level-id` lines of the disc's build/main/pak22.txt and the installed updates'
    pak22/*.txt (dlc-patch*.psarc) [C level-mgr: "%s/build/main/pak%d.txt", "%s/build/main/pak%d/%s.txt"]."""
    from psarc import Psarc
    s = Stream(disc, 'PS3_GAME/USRDIR/build/main/pak22.txt')
    text = s.take(0, 1 << 26)
    s.close()
    ids = set(re.findall(rb'^level-id\s+(\S+)', text, re.M))
    if game:
        main_dir = os.path.join(game, 'USRDIR', 'build', 'main')
        for f in sorted(os.listdir(main_dir)):
            if re.fullmatch(r'dlc-patch\d+\.psarc', f):
                p = Psarc(open(os.path.join(main_dir, f), 'rb').read())
                for i, n in enumerate(p.names):
                    if n.startswith('pak22/') and n.endswith('.txt'):
                        ids |= set(re.findall(rb'^level-id\s+(\S+)', p.read(i + 1), re.M))
    return sorted(i.decode() for i in ids)


def content(disc, out, game=None):
    jobs = {}   # disc archive -> [(directory, kind, name, extra)]
    for lst, name, record, d in requested(out):
        directory = lst['Directory'].strip('/')
        if lst.get('Diff'):
            base = d.cstr(d.u32(record + int(lst['Diff']['BaseField'], 16))) + lst['Diff']['BaseExtension']
            jobs.setdefault(directory, []).append(('diff', directory, name, base))
        else:
            jobs.setdefault(directory, []).append(('file', directory, name, name))
    for lst in title_json(out)['NetPatch'].get('Downloads', []):
        if lst.get('LocalNames') and lst.get('LocalNamesFrom', 'entries') == 'level-ids':
            ids = level_ids(disc, game)
            write(out, '', lst['LocalNames'], ('\n'.join(ids) + '\n').encode(), f'{len(ids)} level ids: build/main/pak22.txt'
                  + (' + updates' if game else ' (no game dir given: updates not included)'))
        elif lst.get('LocalNames'):
            directory = lst['Directory'].strip('/')
            jobs.setdefault(directory, []).append(('names', directory, lst['LocalNames'], None))
    for src in title_json(out).get('ContentSources', []):
        jobs.setdefault(src['Archive'][:-len('.psarc')], []).append(('match', src['Directory'].strip('/'), None, src['Entries']))
    for archive, items in jobs.items():
        inner = f'PS3_GAME/USRDIR/{archive}.psarc'

        def choose(names, sizes):
            out_names = []
            for kind, _, name, extra in items:
                if kind == 'file':
                    out_names += [extra] if extra in sizes else []
                elif kind == 'match':
                    out_names += [n for n in names if re.search(extra, n)]
            return out_names
        files, sizes = pull(disc, inner, choose)
        for kind, directory, name, extra in items:
            if kind == 'file':
                if extra in files:
                    write(out, directory, name, files[extra], f'{inner}:{extra}')
                else:
                    print(f'{directory}/{name}: not on the disc (the server handles it as WhenMissing says)')
            elif kind == 'names':
                local = sorted(set(sizes) | update_names(game, directory))
                write(out, '', name, ('\n'.join(local) + '\n').encode(), f'{len(local)} names: {inner} + updates'
                      + ('' if game else ' (no game dir given: updates not included)'))
            elif kind == 'diff':
                if extra not in sizes:
                    print(f'{directory}/{name}: the disc has no {extra} to diff against')
                    continue
                # {0, len, src offset}: copy the whole disc pak; {0, 0}: end [C 0x4aca08].
                write(out, directory, name, struct.pack('>5I', 0, sizes[extra], 0, 0, 0),
                      f'identity diff of {inner}:{extra} ({sizes[extra]} bytes)')
            else:
                for n in sorted(n for n in files if re.search(extra, n)):
                    write(out, directory, n, files[n], f'{inner}:{n}')


if __name__ == '__main__':
    if sys.argv[1] == 'content':
        content(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        main(sys.argv[1], sys.argv[2])
