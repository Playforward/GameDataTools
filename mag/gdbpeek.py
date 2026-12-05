#!/usr/bin/env python3
"""Reads MAG's replication state from a running RPCS3 through its GDB stub.

    gdbpeek.py [host:port] [interval] [watch file] [--fields=3,8 --elf=mage_g.elf]

--fields dumps the listed object types' registered fields once at start
(wire order, member offset, entry class); see dump_fields.

Connecting pauses emulation. The script reads a snapshot, resumes with
vCont;c (RPCS3 ignores plain 'c'), waits, interrupts (0x03) and reads
again, for as long as it runs. It never closes the connection: that crashes
RPCS3's stub and freezes the game, and the stub takes only one client.
Run it in the background, redirected to a file, and kill it only when the
game is closed anyway.

The optional watch file is re-read on every pass, so what is read can
change without reconnecting. Each line is "name: expression", a Python
expression over u8(a), u16(a), u32(a), mem(a, n) (bytes), words(a, n)
(n big-endian u32s in one read) and the names defined above it, e.g.

    net: u32(0x1fafd90 + 4)
    state_id: u32(net + 0x20d8)

Addresses are for mage_g.self 1.00 (BCUS98110).
"""
import socket, struct, sys, time

IMPL_PTR = 0x1cf522c          # ClientNetObjectManager* (static, set by the getter at 0x1429e4)
GAMESTATE_ARRAY = 0x5014      # object type 7 array in the object manager (0x3190 + 7 * 0x45c)

STATE_VTABLES = {             # NetClientState* vtables (RTTI)
    0x1a4d7a8: 'EnterGame', 0x1a4d938: 'ClaimReservation', 0x1a4d978: 'ConnectToDME',
    0x1a4d728: 'InGame', 0x1a4d810: 'Lobby', 0x1a4d768: 'LeaveGame',
}


class Gdb:
    def __init__(self, addr):
        host, port = addr.split(':')
        self.s = socket.create_connection((host, int(port)))
        self.s.settimeout(10)
        self.buf = b''

    def _recv_packet(self):
        while True:
            start = self.buf.find(b'$')
            end = self.buf.find(b'#', start + 1) if start >= 0 else -1
            if start >= 0 and end >= 0 and len(self.buf) >= end + 3:
                data = self.buf[start + 1:end]
                self.buf = self.buf[end + 3:]
                self.s.sendall(b'+')
                return data.decode('latin1')
            self.buf += self.s.recv(65536)

    def cmd(self, text, reply=True):
        body = text.encode('latin1')
        packet = b'$' + body + b'#%02x' % (sum(body) & 0xff)
        self.s.sendall(packet)
        return self._recv_packet() if reply else None

    def read(self, addr, n):
        r = self.cmd(f'm{addr:x},{n:x}')
        if r.startswith('E') or not r:
            raise IOError(f'read {addr:#x}: {r}')
        return bytes.fromhex(r)

    def u32(self, addr):
        return struct.unpack('>I', self.read(addr, 4))[0]

    def u16(self, addr):
        return struct.unpack('>H', self.read(addr, 2))[0]


def snapshot(g):
    impl = g.u32(IMPL_PTR)
    out = [f'ObjectManager {impl:#x}']
    if not impl:
        return out
    arr = impl + GAMESTATE_ARRAY
    count, elems, live = g.u16(arr + 0x450), g.u32(arr + 0x454), g.u32(arr + 0x10)
    out.append(f'GameState array count={count} elements={elems:#x} live bits={live:#010x}')
    if elems:
        out.append(f'GameState[0] active(+0x21)={g.read(elems + 0x21, 1)[0]} owner(+0x54)={g.u16(elems + 0x54):#x} '
                   f'phase(+0x196)={g.u16(elems + 0x196)} u8(+0x115)={g.read(elems + 0x115, 1)[0]}')
    return out


def watch(g, path):
    env = {'u8': lambda a: g.read(a, 1)[0], 'u16': g.u16, 'u32': g.u32, 'mem': g.read,
           'words': lambda a, n: struct.unpack(f'>{n}I', g.read(a, 4 * n))}
    out = []
    try:
        lines = open(path).read().splitlines()
    except OSError:
        return out
    for line in lines:
        if ':' not in line or line.lstrip().startswith('#'):
            continue
        name, expr = (x.strip() for x in line.split(':', 1))
        try:
            env[name] = eval(expr, env)
            out.append(f'{name}={env[name]:#x}' if isinstance(env[name], int) else f'{name}={env[name]}')
        except Exception as e:
            out.append(f'{name}=<{e}>')
    return out


def dump_fields(g, types, elf_path=None):
    """Each type's slot-0 object: its registered fields in wire order.

    The client keeps one registry (an std::map at object+0x70 -> +0x1c)
    with a node per object: key at +0xc, up to 32 NetFieldEntry pointers
    from +0x10, nil flag at +0x91. Each entry is [vtable, member pointer].
    One read per node, so the whole tree costs a few thousand reads.
    """
    elf = None
    if elf_path:
        sys.path.insert(0, __import__('os').path.dirname(__file__))
        from ppc import Elf
        elf = Elf(elf_path)
    om = g.u32(IMPL_PTR)
    first = g.u32(om + 0x3190 + types[0] * 0x45c + 0x454)
    header = g.u32(g.u32(first + 0x70) + 0x1c)
    nodes, stack, seen = [], [g.u32(header + 4)], set()
    while stack:
        n = stack.pop()
        if n in seen or n == header:
            continue
        seen.add(n)
        raw = g.read(n, 0x94)
        if raw[0x91]:
            continue
        left, _, right, key = struct.unpack('>4I', raw[:16])
        entries = [x for x in struct.unpack('>32I', raw[0x10:0x90]) if x]
        nodes.append((key, entries))
        stack += [left, right]
    nodes.sort()
    out = []
    for t in types:
        arr = om + 0x3190 + t * 0x45c
        obj = g.u32(arr + 0x454)
        node = max((nd for nd in nodes if nd[0] <= obj), default=None)
        out.append(f'type {t} object {obj:#x} key {node[0] if node else 0:#x}:')
        for i, x in enumerate(node[1] if node else []):
            vt, member = g.u32(x), g.u32(x + 4)
            name = (elf.rtti(vt) if elf else None) or hex(vt)
            out.append(f'  {i:2} +{member - obj:#06x} {name}')
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opts = dict(a[2:].split('=', 1) for a in sys.argv[1:] if a.startswith('--'))
    g = Gdb(args[0] if args else '127.0.0.1:2345')
    interval = float(args[1]) if len(args) > 1 else 15
    watch_file = args[2] if len(args) > 2 else None
    g.cmd('?')
    if 'fields' in opts:
        try:
            for line in dump_fields(g, [int(t, 0) for t in opts['fields'].split(',')], opts.get('elf')):
                print(line)
        except Exception as e:
            print('field dump failed:', e)
        sys.stdout.flush()
    while True:
        # the snapshot reads 1.00 addresses; on another build it fails, and that mustn't stop the watch file
        lines = []
        if 'no-snapshot' not in opts:
            try:
                lines = snapshot(g)
            except Exception as e:  # keep the connection whatever happens
                lines = [f'snapshot failed: {e}']
        try:
            lines += watch(g, watch_file) if watch_file else []
        except Exception as e:
            lines.append(f'read failed: {e}')
        print(time.strftime('%H:%M:%S'), ' | '.join(lines))
        sys.stdout.flush()
        g.cmd('vCont;c', reply=False)
        time.sleep(interval)
        g.s.sendall(b'\x03')
        try:
            g._recv_packet()  # stop reply
        except socket.timeout:
            print(time.strftime('%H:%M:%S'), 'no stop reply')


if __name__ == '__main__':
    main()
