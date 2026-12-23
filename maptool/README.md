# The map tool

Turns a level's collision mesh into the map package (`.bbmap`) that the bots
walk on. `mag/build_maps.py` and `gci/build_maps.py` run it for you; it needs
the .NET 10 SDK.

The map format itself is `BotBrain.Maps`, a library of
[BotBrain](https://github.com/Playforward/BotBrain), because the brain reads
the maps while it plays. A `BotBrain` folder beside this repository is used if
there is one. Otherwise `maptool.py` downloads that library by itself.

To run the tool on its own, with a `BotBrain` folder beside this one:

```bash
dotnet run --project maptool/BotBrain.MapTool -c Release -- build <level>.soup <level>.points.json maps/
```
