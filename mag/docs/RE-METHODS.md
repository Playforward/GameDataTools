# Reverse-engineering methods

How MAG's network protocol was recovered, written so the same
approach works for the next unknown game server. The tools are in
`mag/`; `mag/README.md` covers setup.

## The loop that works

1. **Run the real client against the server and read both logs.** Use the
   server log and RPCS3's `~/.cache/rpcs3/RPCS3.log`.
   - Log every unhandled message with its bytes; make the default case
     loud.
   - The client's error code (`A:B` = state : error) or its last message
     tells you which state it's stuck in.
2. **Find the code for that state or message.** Use a log string
   (`ppc.py str`), an RTTI name (`ppc.py vtables`), or a message type.
3. **Read what it waits for.** Look at the handler, the transaction it
   completes, and the reads in its demarshal (`ppc.py layout`).
4. **Implement the smallest answer, add a test for it, redeploy, run again.**
   Each round moved the client one step.

## Techniques

### Message type → class

Message constructors pass the type to a base constructor, e.g.
`li r4, TYPE; bl 0xe57ea0`. Scanning for that pattern lists the types.
The class names come from RTTI:
- the vtable's word at −4 points to the typeinfo
- the typeinfo's second word points to the mangled name (`N8zNetwork18NetJoinGameRequestE`)

That's how `0x12` was identified as JoinGameRequest, `0x2D` as
TrainingCompleted, and `0x221` was found to be LoadoutDeleteRequest. We
had been sending `0x221` as the LoadoutUpdate reply; the right type is
`0x220`.

The string table of `NetMessageType*` names is in enum order *within a
group* only; don't derive ids from it across groups. Nothing references
it in either build (the to-string function was stripped).

`mag/msgtypes.py` does the scan for a whole build. What a naive scan
gets wrong, and the fixes:
- **Base classes collect ids.** NetPluginClientMessage's vtable is stored
  by every MAPS message before the derived one. Start from the call to
  the NetMessage base constructor and keep the most-derived class (follow
  each typeinfo's base pointer, `__si_class_type_info` word 2) among the
  vtables loaded before the function returns or starts the next message.
- **Load order isn't store order.** A message built on the stack loads
  the derived vtable first; at the end of its scope the base vtable is
  stored back before the base destructor.
- **The scheduler hoists `li r4, TYPE` above `stdu`.** Don't stop the
  backward search at the prologue.
- **Subclasses without their own type** (MagNetMessage*Response) call the
  base message's constructor: inherit its id.

### Comparing two builds

To find what a patch changed in the wire format, run `ppc.py layout` on
every message class's marshal and demarshal (vtable slots 2 and 3, found
by RTTI name in each build) and compare the call sequences with offsets.
Equal sequences can be trusted; only the differing ones need decompiling.
Check the id table against a dispatcher's jump table in the new build:
the cases with handlers must be the server-to-client ids the scan gives.

A 2.x launcher function started with `cmpwi` before its `stdu`; `ppc.py
start` returns the previous function then. Look a few words above the
`stdu` for code that falls into it.

### Vtable layout for messages

The first four entries are destructor, destructor, marshal (write) and
demarshal (read). `ppc.py layout <demarshal>` lists the reads in order:
`R_envelope`, `R_u32`, and so on. Fields the code reads through helpers show
up as addresses; run `layout` on those too.

Some Zipper serializers are bidirectional (one function reads or writes
depending on the stream's mode, e.g. 0xedb998 for strings and 0x12de1c for
16-bit values). Read the matching marshal to confirm.

### Server-side code in the client

The client binary contains Zipper's server code: `zServer::MagGameServer`,
`zServer::NetServerImpl`, `NetTransportSocket`, and `MagMediusEmulation`
(the in-client stand-in for MAPS and the matchmaker, with a request
dispatcher at 0x91be1c). They show what the real server *sent back*: e.g. it
answers JoinGameRequest with a GameReservationRequest to the game server,
and its `RecvTrainingCompleted` only logs (so no reply is needed).

Their log strings name things too ("client claimed reservation;
clientIndex=%d sessionKey=%d").

### Dispatchers and switch tables

Dispatchers are `cmpwi` chains or `bctr` jump tables. The tables sit right
after the `bctr` as signed offsets from the table start; find the index
bias in the instructions before (e.g. `addi r4, type, -5`). Calls into
handlers often come through a conditional branch on a demarshal result
rather than the table.

### Virtual calls and function descriptors

A function only reached virtually has no direct `bl` callers. Search the
data segment for its address to find its OPD (descriptor), then search for
the OPD to find vtable slots, and walk back to the vtable's RTTI to learn
the owning class and slot.

### Decompiling with Ghidra, without auto-analysis

`mag/decomp.sh` (see `mag/README.md`). Full auto-analysis of the
30 MB game ELF isn't needed: disassembling one function with `r2` set to
its TOC and decompiling it is enough, and takes seconds. The C is noisy
(inlined logging, stubs) but turns a 1500-instruction function into
something readable in a few minutes. The replication format was worked out this way in one session.

What made it fast:
- **Find the condition, then its writer.** EnterGame's check named three
  offsets of one object. Searching for stores to those offsets found the
  array allocator, and searching for stores of the state's flag found the
  loader code that sets it, with the exact condition (`+0x196 == 2`).
- **Map an offset to a type by stride.** Object arrays sit 0x45c apart; the
  checked one was 7 × 0x45c past the first, so it's type 7.
- **Read the server and the client side together.** The in-client server's
  marshal function gave the order; the client's demarshal gave the
  conditions (seqno checks, activation).
- **Fields come from registration code, not from the class layout.** The
  factory shows member types and offsets; the field order on the wire is
  the order of the registration calls (allocate entry, set vtable, set
  member pointer).

### Things that wasted time

- **Guessing function starts.** A disassembler's guess can be the
  *previous* function. Scan back for `stdu r1,-N(r1)` (`ppc.py start`), and
  check whether there is a `mflr`/`lwz` or `mfcr` a word or two earlier.
- **Calling a destructor a callback.** 0x1c1390 looked like the claim
  sender; it was a destructor next to it.
- **Tools that refuse the architecture.** The REA MCP's Ghidra wrapper
  rejects PPC64 ELFs; driving Ghidra's `analyzeHeadless` directly works.
- **Assuming the client speaks first.** On the lobby components it does
  (Hello). On the game server it waits for PluginId and then ProtocolInfo.

## Dynamic analysis (RPCS3)

- **RPCS3.log.** HLE and syscall calls, socket connects (`sys_net_bnet_*`),
  file opens and errors. It shows which hostnames are resolved and which
  level archive loads.
- **TTY.log.** The game's own debug prints, when any survive in retail.
- **GDB stub** (`127.0.0.1:2345`, enabled in RPCS3's config). See
  the notes below before using it.
  - It pauses emulation on connect.
  - Plain `c` is not supported; continue with `vCont;c`.
  - **Disconnecting crashes the stub and freezes emulation**, so keep one
    connection open until done.
  - Software breakpoints (`Z0`) are accepted but **never fire under the
    LLVM PPU recompiler**.
  - In practice it's good only for reading memory and registers of a hung
    game.

## Reading the UI (Scaleform)

- MAG's UI is Scaleform: `.gfx` movies (uncompressed SWF with a `GFX`
  signature) packed in `main.psarc`'s `global_resources/ui*.zrb` bundles.
  Find movies by searching a bundle for `GFX` followed by a version byte.
- `mag/as2dis.py <bundle> <offset-hex> [regex]` disassembles a
  movie's ActionScript 2 (DoAction, DoInitAction, functions), resolving
  constant-pool strings. Retail strips `trace()`, but the trace strings are
  still in the bytecode and read like a log of what each function does.
- The UI talks to the game through `ExternalInterface.call("Cmd_...")`
  commands and `Cmd_Get`/`Cmd_Watch` of named values; each name is
  registered in the client with its getter (e.g. TeamRespawnTimer's at
  0x57bc20 → 0x556b7c), so a UI value leads straight to the game code.
- Game-to-UI events are sent by the CRC32 of their lowercase name: search
  the code for the `lis`/`ori` pair of that constant.

## NPDRM SELFs (game updates)

An update package's executables are NPDRM SELFs (app type 8). Their metadata
info has an extra AES-CBC layer (zero IV) keyed by the klicensee, itself
AES-ECB-decrypted with NP_KLIC_KEY. Free-licence SELFs use NP_KLIC_FREE. A
SELF the game launches itself may use the title's own klicensee, which the
launcher passes to sceNpDrmIsAvailable(2); try every 16-byte window of the
decrypted launcher as the klicensee and keep the one whose metadata padding
comes out zero (`mag/unself.py` takes the klicensee in its klic file).
