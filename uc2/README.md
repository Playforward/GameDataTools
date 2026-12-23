# Uncharted 2: Among Thieves (PS3)

Makes the files and keys an Uncharted 2 server
([Plugin.NaughtyDog](https://github.com/Playforward/Plugin.NaughtyDog)) needs from
your own copy: the US disc (BCUS98123) with update 1.09 installed in RPCS3.

1. In RPCS3, choose *Utilities > Decrypt PS3 Binaries* and open
   `dev_hdd0/game/BCUS98123/USRDIR/EBOOT.BIN`. `EBOOT.elf` appears next to it.
2. Run:

   ```bash
   pip install numpy cryptography
   GAME=~/.config/rpcs3/dev_hdd0/game/BCUS98123
   python3 uc2/make_files.py "$GAME" "/path/to/Uncharted 2.iso" --eboot "$GAME/USRDIR/EBOOT.elf"
   ```

You get `uc2-out/naughtydog/` (the files) and `uc2-out/keys.json` (the keys).
Both are game data: use them on your own server and do not share them.

An `.iso` needs `7z`. A folder that holds `PS3_GAME` works without it.

| Tool | Does |
|---|---|
| `make_files.py` | everything below, in order |
| `uc2data.py` | the multiplayer module from the update, and the disc files the game downloads |
| `uc2spawnpak.py` | the maps' online spawn points, which only Naughty Dog's server had; `spawns.json` says how for each map |
| `uc2keys.py` | the two keys, found in `EBOOT.elf` |
| `uc2check.py` | opens a file the server sends as the game would, to check it |
| `ndpak.py`, `dc.py`, `lookups.py` | read the game's level files, script modules, and the names its code asks for |
