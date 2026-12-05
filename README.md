# GameDataTools

Scripts that read game data out of PS3 games, so that servers and bots can
use the games' own numbers instead of made-up ones. They read the levels,
the game databases and scripts, and the executables of your own copy of a
game. They export them as JSON tables and as map and profile files for
[BotBrain](https://github.com/Playforward/BotBrain).

| Folder | Game | What comes out |
|---|---|---|
| [`mag/`](mag/README.md) | MAG (BCUS98110, 1.00 and 2.12) | level collision, spawn points and play areas for BotBrain maps; sandbox profiles and objective files; the item, class, skill, vehicle, rule and message-id tables used by [Plugin.MagGameServer](https://github.com/Playforward/Plugin.MagGameServer) and [Plugin.Medius](https://github.com/Playforward/Plugin.Medius) |
| [`gci/`](gci/README.md) | Gotham City Impostors (NPUB30252, 1.06) | level collision and spawn points for BotBrain maps; the whole game database as JSON; a BotBrain sandbox profile |

Every file format is written up in the docstring of the tool that reads it.
`mag/docs/GAME-DATA.md` lists every MAG data file and the table made from
it. `mag/docs/RE-METHODS.md` describes how the formats and protocols were
worked out.

## What is not in this repo

- **No game files.** That includes executables, archives, levels,
  databases and anything extracted from them. You run the tools on your
  own copy of the game.
- **No keys.** The tools that decrypt (`mag/unself.py`, `mag/sdat.py`,
  `mag/pkg.py`, `gci/edat.py`, `gci/findklic.py`) take the keys from a
  file or an environment variable. RPCS3 carries all of them; each tool
  says which one it needs and where to find it.
- **No generated tables.** The JSON outputs are rebuilt from your own
  files with the commands in each folder's README.

The `.gitignore` keeps these out. Put your own files in a `work/` folder,
which is ignored.

## Requirements

- Python 3.10 or newer.
- `numpy` for the level exporters.
- `cryptography` for the decryptors.

```bash
pip install numpy cryptography
```

Optional tools:
- `rizin` for `mag/ppc.py`'s disassembly.
- Ghidra 12 with JDK 21 for `mag/decomp.sh`.
- `7z` to read files off a disc image.

## From a game to bots

1. Get the level files out of the game:
   - MAG: `mag/psarc.py` reads the level archives.
   - GCI: `gci/ltar.py` reads the `.Arch01` archives that RPCS3 installs
     under `dev_hdd0/game/NPUB30252/USRDIR`.
2. Export a level as a triangle soup with its spawn points:
   - MAG: `mag/collision.py soup`
   - GCI: `gci/wld.py soup`
3. Build the bots' map package with BotBrain:

   ```bash
   dotnet run --project BotBrain.MapTool -c Release -- build <level>.soup <level>.points.json maps/
   ```

4. Optionally, write a sandbox profile, so that simulated matches play at
   the game's own pace:
   - MAG: `mag/sandboxprofile.py`
   - GCI: `gci/sandboxprofile.py`

   Use it with BotBrain's sandbox:

   ```bash
   dotnet run --project BotBrain.Sandbox -c Release -- --map-file <map>.bbmap --profile <profile>.json
   ```

For MAG, `mag/build_maps.py` runs steps 1 to 3 for every level at once,
with the objectives, vehicles and play areas the MAG body uses (see
`mag/README.md`).

BotBrain's `docs/ADDING-A-GAME.md` covers adding another game the same
way.

## Conventions

- Numbers that were read from the game's files are marked `[data]`.
- Numbers that were inferred or assumed are marked `[guess]`, both in
  docstrings and in the `note` of each sandbox profile.
- A tool reads only what it is given on the command line. Nothing is
  hard-coded to a particular machine.

## License

MIT, see [LICENSE](LICENSE). The games and their data belong to their
publishers. This repo contains only tools.
