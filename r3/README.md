# Resistance 3 (PS3)

A Resistance 3 server
([Plugin.Insomniac](https://github.com/Playforward/Plugin.Insomniac)) needs two keys
from your own copy of the game. Versions 1.02 and 1.05 are known.

1. In RPCS3, choose *Utilities > Decrypt PS3 Binaries* and open the installed
   update's `EBOOT.BIN`, for example `dev_hdd0/game/BCUS98176/USRDIR/EBOOT.BIN`. `EBOOT.elf` appears next to it.
2. Run `python3 r3/r3keys.py EBOOT.elf`. It prints the keys.

The keys are game data: use them on your own server and do not share them.

`r3x.py`, `r3port.py`, `mrcrypt.py` and `imports.py` are for reading the
executable: who uses an address, where a function went in 1.05, the packet
cipher, and the system calls.
