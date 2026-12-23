# Grand Theft Auto V (PS3)

A GTA V server
([Plugin.RockstarServer.Ros](https://github.com/Playforward/Plugin.RockstarServer.Ros))
needs one key from your own copy of the game.

1. In RPCS3, choose *Utilities > Decrypt PS3 Binaries* and open the installed
   game's `EBOOT.BIN`, for example `dev_hdd0/game/BLUS31156/USRDIR/EBOOT.BIN`.
   `EBOOT.elf` appears next to it.
2. Run `python3 gta5/gta5keys.py EBOOT.elf`. It prints the key.

The key is game data: use it on your own server and do not share it.
