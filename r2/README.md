# Resistance 2 (PS3)

`mpgametype_pools.py` makes the matchmaking pools of a Resistance 2 server
([Plugin.Medius](https://github.com/Playforward/Plugin.Medius)) from the game's own
`data/configs/mpgametype.csv`:

```bash
python3 r2/mpgametype_pools.py mpgametype.csv --base disc-mpgametype.csv
```

Take the CSV of update 1.60. `--base` is the disc's own CSV: it leaves out maps
that a player without the map packs does not have.

`r2x.py` finds the code that uses a string or an address in a decrypted
executable. The `r3/` and `uc2/` tools use it too.
