# Gotham City Impostors (PS3) tools

These tools read Gotham City Impostors (NPUB30252), a LithTech Jupiter EX
("Siren") game. Use update 1.06: the title update archive
`TitleUpdate/LayerTU01.Arch01` holds every multiplayer map and the newest
database. Where the same file is in both, it wins over the base `Layer0N`
archives.

`ltar.py`, `wld.py` and `gamedb.py` also read the PC version's files (the
Steam free-to-play release, appid 206210). The PC files have the same
layouts, but little-endian, and the PC archives compress with zlib instead
of raw deflate. The PC levels carry more collision detail than the PS3
ones, so export PS3 maps from the PS3 files.

For the bots' maps and profile, one command does it all:

```bash
python3 gci/build_maps.py ~/.config/rpcs3/dev_hdd0/game/NPUB30252/USRDIR --out gci-out
```

The rest of this page is the separate steps.

| Tool | Reads | Writes |
|---|---|---|
| `ltar.py` | `.Arch01` archives (LTAR v3) | the file list, or the extracted files |
| `wld.py` | a level's `.wld` (collision) and `.wldsrvr` (placed objects) | a BotBrain triangle soup and points file |
| `gamedb.py` | `database/Siren.gamedb` (version 7) | categories, records, or everything as JSON |
| `sandboxprofile.py` | `Siren.gamedb` | a BotBrain sandbox profile: bodies, guns, movement and respawn |
| `weapontable.py` | `Siren.gamedb` | BotAgent's `weapons.json`: weapon numbers, loadout slots and ammunition |
| `supplypoints.py` | the levels' `.wldsrvr` and `.gamedb` | BotAgent's `supply.json`: where the care stations stand |
| `bodytables.py` | the archives | BotAgent's `body.json`: player animations and weapon spread |
| `launchlinks.py` | `wld.py`'s output and BotAgent's `game.json` | launch pad links for the map, and BotAgent's `pads/*.json` |
| `edat.py`, `findklic.py` | the `USRDIR/*.edat` config files | decrypted files (none of the tools above need them) |

## Getting the files

When you install the game's package in RPCS3, the archives end up
unencrypted under `dev_hdd0/game/NPUB30252/USRDIR`:

```bash
U=~/.config/rpcs3/dev_hdd0/game/NPUB30252/USRDIR
python3 gci/ltar.py $U/TitleUpdate/LayerTU01.Arch01 work/tu '\.(wld|wldsrvr|gamedb)$'
```

Some levels' `.wldsrvr` files are only in a base archive (`Layer04`). If
`wld.py` can't open a level's `.wldsrvr`, extract it from there.

## A level for BotBrain

```bash
python3 gci/wld.py info work/tu/worlds/retail01/acechemical.wld
python3 gci/wld.py soup work/tu/worlds/retail01/acechemical.wld work/acechemical --mode TDM
dotnet run --project maptool/BotBrain.MapTool -c Release -- build work/acechemical.soup work/acechemical.points.json maps/
```

`--mode` chooses the spawn points for a mode: `TDM`, `PW` or `DD`. If a
team has no spawn points for that mode, every mode's start points are
used. Control points, flag bases and refill stations become interest
points.

## The game database

```bash
python3 gci/gamedb.py cats work/tu/database/Siren.gamedb
python3 gci/gamedb.py dump work/tu/database/Siren.gamedb 'Arsenal/Weapons' 'AssaultRifle' --elf work/EBOOT.elf
python3 gci/gamedb.py json work/tu/database/Siren.gamedb work/siren.json --elf work/EBOOT.elf
```

The database stores attributes as name hashes, not names. The tool tries
to match the hashes against:
- the database's own strings;
- every string in the decrypted EBOOT, if you pass `--elf`;
- extra name lists given with `--names <file>`.

With `--elf`, most attributes get their names. Any that don't stay as
`#<hash>`. `--elf` takes any binary and can be given more than once. The
PC version's `Engine.exe` and `Game/*.dll` name a few dozen more than the
PS3 EBOOT alone (on 1.06, 351 left unnamed instead of 408). To decrypt the EBOOT, use RPCS3's *Utilities > Decrypt PS3
Binaries* or `mag/unself.py`.

## Sandbox profile

```bash
python3 gci/sandboxprofile.py work/tu/database/Siren.gamedb work/gci-tdm.json --mode TeamDeathMatch
```

The profile reads from the database:
- the five body types' health and movement bonus;
- each primary gun's damage, headshot multiplier, pellets, magazine,
  burst size, damage falloff distances and aimed spread;
- run, sprint and crouch speeds;
- the mode's respawn time;
- health regeneration.

The rest is marked `[guess]` in the profile's `note`. Rate of fire and
reload time are set by animations, not the database.

`--elf` isn't needed here: the profile looks up the attributes it uses
from their names.
