# Reverse-engineering tools

Small, dependency-light scripts for reading the retail MAG client
(`mage_g.self`, BCUS98110 1.00). They work on a decrypted ELF that you
produce locally from your own disc. **Never commit game binaries, decrypted
ELFs or keys** — `.gitignore` excludes them, and `mag/work/` is the
place to keep them.

Requirements: Python 3, `numpy`, `cryptography`, and `rizin` on the PATH
(`7z` to get files off the ISO).

## 1. Get the executables off the disc

```bash
mkdir -p mag/work && cd mag/work
7z e -y "/path/to/MAG (USA).iso" PS3_GAME/USRDIR/EBOOT.BIN PS3_GAME/USRDIR/bin/mage_g.self
```

`7z` reports "Headers Error" on this ISO; the files still extract fine.

- `EBOOT.BIN` is the launcher (MAPS connect, patch check, then it execs
  `bin/mage_g.self`).
- `mage_g.self` is the game.

## 2. Decrypt them (`unself.py`)

Disc SELFs are encrypted with the PS3 "appldr" keys. RPCS3 carries them as
hex strings, so they can be read out of the RPCS3 binary you already have
instead of being downloaded:

```bash
/path/to/rpcs3.AppImage --appimage-mount &      # prints the mount point
strings -n 32 <mount>/usr/bin/rpcs3 | grep -xE "[0-9A-F]{64}|[0-9A-F]{32}" > keystrings.txt
python3 ../unself.py mage_g.self mage_g.elf keystrings.txt
python3 ../unself.py EBOOT.BIN EBOOT.elf keystrings.txt
```

`unself.py` tries every (key, IV) pair and keeps the one whose metadata
decrypts sensibly. Both MAG binaries use key revision 1. The padding check
alone is not enough: in CBC a wrong IV only spoils the first block (the
metadata key), so the script also requires a sane metadata header.

## 3. Read the code (`ppc.py`)

`ppc.py` understands the PPC64 ELF's quirks: 32-bit pointers, code that
reaches data through a per-function TOC (`r2`), calls into other modules
through small "TOC switch" stubs, and C++ vtables with GCC RTTI.

```bash
P="python3 mag/ppc.py mag/work/mage_g.elf"
$P str "JoinGameResponse; piuid=%d"     # code that loads a log string
$P calls 0x1c1558                       # who calls a function
$P start 0x1c20b0                       # function containing an address
$P layout 0x1e85f8:200                  # bit-stream reads/writes of a (de)marshal function
$P vtables NetJoinGameRequest           # vtable(s) by RTTI name, with entries
$P rtti 0x1a4e010                       # class name of a vtable
$P dis 0x1c2c28 80                      # disassembly with TOC loads resolved to strings/RTTI
$P refs 0x1a5bab8                       # code that loads a value (a vtable, a global) through the TOC
```

`msgtypes.py` builds the message id table of a build from its executables
(protocol, build string, every zNetwork message class with its type, the
kernel ids checked against the game dispatcher):

```bash
python3 mag/msgtypes.py scan mage_g.elf EBOOT.elf > build.json      # ~40 s per ELF
python3 mag/msgtypes.py merge v100.json v212.json > ../Plugin.Medius/Plugin.Medius/Extensions/Mag/Data/mag-message-types.json
python3 mag/msgtypes.py diff v100.json v212.json                     # ids that moved
```

`havokupgrade.py` makes the 1.00 disc's pre-6.5 Havok packfiles loadable by
2.x, which dropped the old version updaters (docs/GAME-DATA.md, "Making the
1.00 disc's assets load in 2.12"); `psarc.py pack` puts the results into a copy of
2.x's tpps.psarc.sdat:

```bash
python3 mag/havokupgrade.py scan extracted/                             # Havok versions per packfile
python3 mag/havokupgrade.py check mage_g-1.00.elf bundle.zrb            # 1.00's updater entry per old class
python3 mag/havokupgrade.py fix mage_g-1.00.elf in.zrb out/run/mag/ps3/global_resources/in.zrb
python3 mag/psarc.py pack tpps.psarc.sdat tpps-havok.psarc.sdat out/    # add or replace files
```

`pkg.py` lists or extracts a retail PS3 package (game update, DLC). It needs
the PS3 package key in `PKG_KEY` (hex; not committed):

```bash
PKG_KEY=... python3 mag/pkg.py UP9000-BCUS98110_00-MAGPATCH00000001-A0210-V0100-PE.pkg
PKG_KEY=... python3 mag/pkg.py <file.pkg> out/ 'tpps|mage_g'
```

## 4. Decompile (`decomp.sh`, Ghidra)

For big functions, read Ghidra's C instead of assembly:

```bash
mag/decomp.sh 0x18570c 0x1f7070    # writes mag/work/decomp/0x18570c.c, ...
```

It runs Ghidra headless (12.1, JDK 21+; `GHIDRA` and `JAVA_HOME` point at
them) without auto-analysis, which on a 30 MB PPC64 binary would take a
very long time. The script `ghidra/Decomp.java` disassembles each requested
function on the spot with `r2` set to its TOC (taken from `ppc.py`), then
decompiles it. The first run imports the ELF (about a minute), later runs
take seconds.

Reading the output:
- Calls show up as `func_0x00e4d4f0(...)`: mostly TOC-switch stubs. Resolve
  them with `ppc.py` (the `READERS` table names the bit-stream readers and
  writers).
- TOC loads after a call sometimes come out as `*(puVar + -0x4664)` on a
  stale TOC copy; `ppc.py dis` shows what they really load.
- Logging (`func_0x0022f42c`, `func_0x00225434`, ...) takes up most of
  many functions; `grep -v` it away.

The techniques behind these are written up in `docs/RE-METHODS.md`.

## 5. Game data from the disc

`docs/GAME-DATA.md` catalogues every data file on the disc, the extractor
and `Data/*.json` table made from each, the command lines to regenerate
them, and what is still open. The shared pieces: `zpr.py` (property
files), `clv.py` (compiled levels and token hashes), `enumvalues.py` /
`magenums.py` (enum values from the client's registration code). The
table extractors are `levelobjects.py`, `items.py`,
`characterappearance.py`, `serversettings.py`, `vehicles.py`,
`abilities.py`, `awards.py`, `objectivescripts.py`, `charactertables.py`
(Plugin.Medius's skill/experience table), `charstatinfo.py` (Plugin.Medius's
stat SVO names and career update rules, from character_stats.zpr),
`shadowwar.py` (Plugin.Medius's contract bonuses, from
shadowwar_contract_bonuses.zpr), and the older ones below.

The data files are inside archives on the disc (`PS3_GAME/USRDIR/run/mag/ps3/`):

- `sdat.py <in.sdat> <out> <keyfile>` decrypts `game.psarc.sdat`. SDATs
  need no licence, only two fixed keys (SDAT_KEY and EDAT_KEY_0 from
  RPCS3's `Crypto/unedat.h`). Like the SELF keys, they are not in this repo:
  put them as hex strings, one per line, in a key file next to your other
  extracted files; every pair is tried and the one that decrypts to `PSAR`
  is used.
- `psarc.py <archive> [outdir [regex]]` lists or extracts a `.psarc`
  (the decrypted `game.psarc`, `levels/<level>.psarc`, `main.psarc`).

- `spawnpoints.py <level>.clv ...` prints each level's spawn point positions
  (the server's `Data/mag-spawn-points.json` is generated with it). Get the
  `.clv` out of `PS3_GAME/USRDIR/run/mag/ps3/levels/<level>.psarc` first.
- `collision.py stats|obj|npz|soup <level dir> ...` reads a level's world
  collision (`resource_blocks/physics.zrb` placed by the `.clv`). `soup`
  writes the triangles and spawn points that `BotBrain.MapTool build` turns
  into the bots' map package (`<level>-<hash>.bbmap`, which the game
  server loads from its `Bots.MapDirectory`). For 2.12, extract the level
  from the disc's `levels/<level>.psarc` and then the patch archive
  `patch_r000000_445230.psarc` over it.
- `foliage.py <level dir> <out.concealment.json> [--no-grass] [--include-trees]`
  exports ground-level static bushes/low palms (`headers.zrb` + `.clv` shaders)
  and standing `DecoratorResource` tall-grass clumps (`globaldata.zrb` +
  `loadblock_*.zrb`) aggregated into 4 m × 4 m cells for `BotBrain.MapTool build --concealment`
  (`foliage.py stats <level dir>` prints counts without writing).
- `build_maps.py --disc <disc USRDIR> --hdd <installed USRDIR> --botbrain <BotBrain checkout>
  --data <tables dir> --out <dir> [--sandbox SECONDS] [--no-build] [level ...]` does all of
  the above for every MAG level in one go: it extracts each level from the
  disc, the installed game and the patches (newest wins), exports the soup
  with the objective structures, cuts it to the sides' play areas
  (`boundaries.py`), exports non-solid ground foliage (`foliage.py`), builds the
  map package with BotBrain's map tool (`--max-drop 5.5`, MAG's no-fall-damage height),
  and writes each level's objectives and vehicles files and a picture to check. `--data` is the
  folder of tables from section 5 (`mag-level-objects.json`,
  `mag-spawn-points.json`, `mag-objectives.json`, `v212/...`). With
  `--sandbox 180` it also plays and records a sandbox match on each.
- `boundaries.py <level dir> <level-objects.json> <out.json>` writes one
  level's play areas (each side's boundary spline from the `.clv`);
  `boundaries.py --all <levels dir> <level-objects.json> <mag-boundaries.json>`
  writes the server's table for every level.
- `gameproperties.py <gameproperties.zpr> [out.json]` turns the server's
  game creation table (game types, rules, levels and their owning PMC,
  staging delay) into the server's `Data/mag-game-types.json`. The file is
  `run/mag/ps3/settings/gameproperties.zpr` in `game.psarc.sdat` (decrypt
  the SDAT, then unpack the psarc).
- `as2dis.py <bundle.zrb> <offset-hex> [regex]` disassembles a Scaleform
  movie's ActionScript 2 (see docs/RE-METHODS.md, Reading the UI).
- `gdbpeek.py` reads a running client's state through RPCS3's GDB stub
  (RPCS3's GDB stub: see docs/RE-METHODS.md); use it to check decoders, not as a data source.
