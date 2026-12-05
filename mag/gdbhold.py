#!/usr/bin/env python3
"""Holds RPCS3's GDB stub for a whole boot and answers requests on demand.

    gdbhold.py <request dir> [host:port]

RPCS3's stub takes one client, and closing that connection leaves it
stuck (the game freezes and no new client gets an answer). So this connects
once, lets the game run, and never disconnects. To look inside the game,
write commands to <dir>/request; the holder interrupts the game, runs them,
writes the result to <dir>/response (atomically, via a rename), deletes the
request and resumes. One command per line:

    threads                 every PPU thread: pc, lr, r1, r3 and its call chain
    stack <thread id>       one thread's registers and call chain
    mem <addr> <n>          n bytes as hex
    words <addr> <n>        n big-endian u32s
    reg <thread id> <n>     register n of a thread ('p' packet; 64 = pc, 67 = lr)
    raw <packet>            any GDB packet without spaces, its reply as text

A malformed packet (e.g. "m d0052380,10", with a space) gets no reply and
leaves the stub hung with the game paused, so raw refuses spaces, and after
the first timeout the rest of a request is skipped and the game resumed.

Thread ids are as qfThreadInfo lists them (PPU threads 0x1000000 up).
Registers are read one by one with 'p' packets: RPCS3's 'g' answer has
'x' (unavailable) for some threads. A frame's saved LR is at its back
chain + 16 (64-bit ABI), read as a u32 (32-bit addresses).
"""
import os, socket, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gdbpeek import Gdb  # noqa: E402

PC, LR = 64, 67


def reg(g, n):
    r = g.cmd(f'p{n:x}')
    try:
        return int(r, 16) & 0xffffffff
    except ValueError:
        return None


def chain(g, sp, depth=24):
    out = []
    for _ in range(depth):
        try:
            nxt = g.u32(sp + 4)  # the back chain is 64-bit; addresses fit its low half
            if nxt <= sp or nxt - sp > 0x100000:
                break
            out.append(g.u32(nxt + 16 + 4))
            sp = nxt
        except IOError:
            break
    return out


def threads(g):
    ids, r = [], g.cmd('qfThreadInfo')
    while r and r.startswith('m'):
        ids += r[1:].split(',')
        r = g.cmd('qsThreadInfo')
    return ids


def stack(g, tid):
    g.cmd('Hg' + tid)
    pc, lr, sp, r3 = reg(g, PC), reg(g, LR), reg(g, 1), reg(g, 3)
    calls = chain(g, sp) if sp else []
    hx = lambda v: '?' if v is None else hex(v)
    return f'{tid} pc {hx(pc)} lr {hx(lr)} r1 {hx(sp)} r3 {hx(r3)} chain {" ".join(hex(c) for c in calls)}'


def run(g, line):
    word, *args = line.split()
    if word == 'threads':
        return [stack(g, t) for t in threads(g)]
    if word == 'stack':
        return [stack(g, args[0])]
    if word == 'mem':
        return [g.read(int(args[0], 0), int(args[1], 0)).hex()]
    if word == 'words':
        data = g.read(int(args[0], 0), 4 * int(args[1], 0))
        return [' '.join(data[i:i + 4].hex() for i in range(0, len(data), 4))]
    if word == 'reg':
        g.cmd('Hg' + args[0])
        return [hex(reg(g, int(args[1], 0)) or 0)]
    if word == 'raw':
        packet = line.split(None, 1)[1] if len(args) else ''
        if not packet or ' ' in packet:
            return ['refused: a raw packet must be one word']
        return [g.cmd(packet)]
    return [f'unknown command {word}']


def main():
    folder = sys.argv[1]
    os.makedirs(folder, exist_ok=True)
    g = Gdb(sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1:2345')
    g.s.settimeout(30)
    print(time.strftime('%H:%M:%S'), 'connected:', g.cmd('?'), flush=True)
    g.cmd('vCont;c', reply=False)
    request = os.path.join(folder, 'request')
    while True:
        time.sleep(0.5)
        if not os.path.exists(request):
            continue
        lines = [l.strip() for l in open(request) if l.strip()]
        os.remove(request)
        g.s.sendall(b'\x03')
        try:
            g._recv_packet()  # stop reply
        except socket.timeout:
            print(time.strftime('%H:%M:%S'), 'no stop reply', flush=True)
        out = []
        for i, line in enumerate(lines):
            out.append('> ' + line)
            try:
                out += run(g, line)
            except socket.timeout:
                out.append('failed: timed out; skipping the rest so the game resumes')
                out += ['> ' + rest + ' (skipped)' for rest in lines[i + 1:]]
                break
            except Exception as e:  # keep the connection whatever happens
                out.append(f'failed: {e}')
        g.cmd('vCont;c', reply=False)
        with open(request + '.tmp', 'w') as f:
            f.write('\n'.join(out) + '\n')
        os.replace(request + '.tmp', os.path.join(folder, 'response'))
        print(time.strftime('%H:%M:%S'), f'answered {len(lines)} commands', flush=True)


if __name__ == '__main__':
    main()
