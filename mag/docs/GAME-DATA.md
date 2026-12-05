# Game data from the disc

What the retail MAG disc (BCUS98110 1.00) holds that a game server can
use, where it is, which extractor in `mag/` turns it into a table in
`Plugin.MagGameServer/Data/`, and what is still open. Per `AGENTS.md`, no
table is typed in by hand: each `Data/*.json` names its source file and
the tool that made it, and the retail files themselves are never committed.

Evidence tags as elsewhere: `[C]` read from the client code (with the
address), `[guess]`.

## 1. Where the files are

| Archive (in `PS3_GAME/USRDIR/run/mag/ps3/`) | Holds | How to open |
|---|---|---|
| `game.psarc.sdat` | `scripts/*.zpr`, `scripts/*.lua`, `scripts/{abilities,vehicle,objective_control,game_objective_descriptions,camera,levels,enums,material_effects}/`, `settings/*` | `sdat.py` (SDAT, NPD v2: no licence needed, but SDAT_KEY / EDAT_KEY_0 from RPCS3's `Crypto/unedat.h` in a key file kept outside the repo), then `psarc.py` |
| `levels/<level>.psarc` | `levels/<level>/<level>.clv` (and, for the three suppression maps, `resource_blocks/*.zrb`) | `psarc.py` |
| `main.psarc` | Scaleform UI bundles (`global_resources/ui*.zrb`) | `psarc.py`; `as2dis.py` |

```bash
7z e -y "/path/to/MAG (USA).iso" PS3_GAME/USRDIR/run/mag/ps3/game.psarc.sdat PS3_GAME/USRDIR/run/mag/ps3/levels/mag_raven_sup_final.psarc
python3 mag/sdat.py game.psarc.sdat game.psarc /path/to/sdatkeys.txt
python3 mag/psarc.py game.psarc gamedata/files                       # scripts/, settings/, ...
python3 mag/psarc.py mag_raven_sup_final.psarc gamedata/lv '\.clv$'  # one level
```

`sdatkeys.txt` holds the keys as 32-character hex strings, one per line,
in any order: `sdat.py` tries every pair and keeps the one whose first
block decrypts to `PSAR`.

The commands below assume the extracted tree is `<work>/gamedata/files/run/mag/ps3`
(scripts and settings) and `<work>/gamedata/lv/run/mag/ps3/levels`
(the 15 levels); `<work>` is wherever you keep your own extracted files.

## 2. Formats and shared tools

- **`.zpr` / `.lua` property files**: Lua table syntax, read by `zpr.py`
  (`parse`, `load`, `ordered` for `Name0 = {…}, Name1 = …` lists, `numbers`
  for quoted numbers/booleans). The objective scripts in
  `objective_control/` are real Lua code, not tables.
- **`.clv` compiled levels**: zreflect-serialised property objects,
  decoded by `clv.py` (format in its docstring). Every placed object is an
  `InstanceProperties` record (Name token, Mesh, Translate/Rotate/Scale)
  pointing by object id at its class property object
  (`SpawnPointProperties`, `Objective*Properties`, …). Class hashes are
  crc32 of the lowercased class name. Instances share a property object
  when the designer reused it (supply points, ladders, audio).
- **Tokens**: `util::Token` values are crc32 of the lowercased string,
  `\` read as `/` [C 0x23c46c]. Level object names were stripped from the
  shipped files, so every link between level objects is a hash
  (`"#xxxxxxxx"` in the tables; equal hashes are the same object). Tokens
  naming things defined on the disc (vehicle types, localisation tags,
  `VehicleType_NONE`) are resolved by `clv.Tokens`.
- **`resource_blocks/physics.zrb` level collision**: an index, then one
  Havok 6.5.0-r1 packfile per shape (`hkpMoppBvTreeShape` over an
  `hkpStorageExtendedMeshShape`), read by `collision.py` (format in its
  docstring). Shapes are in model space; the `.clv` places each with a 4x4
  row-major matrix that follows the resource's name hash. The terrain is
  the one resource the `.clv` never names and is already in world space.
  `collision.py soup` writes the whole level as triangles for the bots'
  map tool (`BotBrain.MapTool`), with the level's spawn and supply points.
  Open: what part kinds 9 / 0x1D / 0x0B mean (only the first part, kind 9,
  is used), and the level's play boundary, which isn't decoded (the map
  tool cuts at 130 m around the line between the two teams' spawns).
- **Enums**: `enumvalues.py <mage_g.elf> <regex>` reads a value for each
  enum member name from the code that registers it (zreflect member calls,
  inline `{value, name}` pairs, Lua constants). `magenums.py` is its
  output (`--python`), one dict per enum, each entry with the addresses it
  was read at; the extractors use it, never string order.

## 3. Generated tables

All in `Plugin.MagGameServer/Data/`. The tables that differ between client
builds are kept per build, side by side, and loaded by `GameData.For(version)`
(`MagClientVersion.DataFolder`):

- `Data/v100/`: retail 1.00, from game.psarc.sdat.
- `Data/v212/`: patch 2.12, from the patch's tpps.psarc.sdat (a plain PSARC)
  laid over 1.00's game.psarc (the merged tree; game.psarc.sdat itself is
  still 1.00's).

Per-build: `mag-game-types.json`, `mag-character-classes.json`,
`mag-items.json`, `mag-ammo.json` here, and Plugin.Medius's
`Extensions/Mag/Data/<build>/mag-character-tables.json`, `mag-char-stat-info.json`
and `mag-shadow-war.json`. Commands:

```bash
python3 mag/charstatinfo.py Plugin.MagGameServer/Data/v212/mag-char-stats.json <2.12 tree>/scripts/character_stats.zpr ../Plugin.Medius/Plugin.Medius/Extensions/Mag/Data/v212/mag-char-stat-info.json
python3 mag/shadowwar.py <2.12 tree>/scripts/shadowwar_contract_bonuses.zpr ../Plugin.Medius/Plugin.Medius/Extensions/Mag/Data/v212/mag-shadow-war.json GameType64 GameType_96_Sabotage GameType128 GameTypeInterdiction GameType256 GameTypeFactionExercise GameTypeTraining
python3 mag/shadowwar.py <1.00 tree>/scripts/shadowwar_contract_bonuses.zpr ../Plugin.Medius/Plugin.Medius/Extensions/Mag/Data/v100/mag-shadow-war.json GameType64 GameType128 GameType256 GameTypeFactionExercise GameTypeTraining
```

(the game type names are the build's client numbering, `MagGameTypeTable`). The level-derived
tables (spawn points, level objects) are shared: the patch did not change
the 1.00 levels (its new Escalation/Interdiction maps were never on the
disc). The other tables below are generated from 1.00 and not embedded yet.

What changed in 2.12 (seen in the regenerated tables): 160 skills in a
tree (parent, prerequisite, levelPrerequisite, skillLevel; no tiers), max
level 70, respec points 1000/3000/5000; gameproperties.zpr rules per level,
every mode MapSelection Random, staging 25 s, Escalation and Interdiction
added; items keep their ids, new ones fill gaps (light_ammo_pack = 8);
vehicle factions 4/5/6 and the Supply Depot armory fields.

`Plugin.Medius/Extensions/Mag/Data/mag-message-types.json` (message ids of
both builds) is generated from the executables, not the data: see
`mag/msgtypes.py`.

| Data file | Extractor | Source | Serves | Embedded |
|---|---|---|---|---|
| `mag-spawn-points.json` | `spawntable.py` (from `mag-level-objects.json`) | `<level>.clv` via `levelobjects.py` | spawn points by client spawn index: position, yaw, team, active, type, category (`SpawnPoints.cs`); `spawnpoints.py` still gives positions alone | yes |
| `v100/`, `v212/mag-game-types.json` | `gameproperties.py` | `settings/gameproperties.zpr` | game types, rules, levels, staging delay (`GameTypes.cs`) | yes |
| `mag-character-classes.json` | `characterclasses.py` | `scripts/character_class.zpr`, `item_list.zpr` | class health, default loadouts (`CharacterClasses.cs`) | yes |
| `mag-level-objects.json` (2 MB) | `levelobjects.py` | all 15 `.clv`, names from `game.psarc.sdat` (+ ELF strings, optional) | game info, platoons/squads with spawn lists, all spawn points (incl. vehicle, bunker, HALO/LALO, helo, APC, forward), objectives, objective triggers, squad objective lists, supply points, server script objects, trigger volumes | no |
| `mag-items.json` | `items.py` | `item_list.zpr`, `weapons.lua`, `attachments.lua`, `simple_items.lua`, `active_items.lua`, `passive_items.lua`, `armor_items.lua`, `uniform_items.lua`, `armory.zpr`, `entitled_gear.zpr`, `character_class.zpr` | item id ↔ name, type, PMC, armory slot, ItemSlots, weapon attachments/ammo/magazines, armory costs, entitlement items | yes (`Battle/Items.cs`) |
| `mag-character-appearance.json` | `characterappearance.py` | `character_heads.zpr`, `armor_items.lua`, `uniform_items.lua`, `simple_items.lua`, `streamed_character_class.zpr` | head list (headID), armor, uniforms and apparel per PMC with the armor they fit | no |
| `mag-server-settings.json` | `serversettings.py` | `settings/server.zpr`, `magrootsettings.lua`, `mag_game_settings.lua`, `clans.zpr`, `scripts/mag_squad_matchmaking_properties.zpr`, `character_gameplay.zpr`, `mag_level_id_maps.zpr`, `localized_mapnames.zpr`, `training_missions.zpr`, `level_boundary.zpr`, `translated_text.csv` | server properties (kill box, falling damage, voting, proximity chat, team-kill limits), team balance, default game rules, record creation defaults, squad/command matchmaking, incapacitation/respawn timing, level ids, map names, training levels | no |
| `v100/`, `v212/mag-vehicles.json` (2.12 changed hit points and seats) | `vehicles.py` | `vehicles.zpr`, `vehicle/*.zpr` | vehicle types per PMC, seats, turrets and their weapons, hit points, repair; bunkers (DefensiveEmplacement) | no |
| `mag-abilities.json` | `abilities.py` | `abilities/*.zpr`, `character_leadership_abilities.zpr` | command abilities per game type and side, ability cooldowns/damage, strategic assets, leadership levels and buffs | no |
| `mag-awards.json` | `awards.py` | `character_stats.zpr`, `character_awards.zpr`, `trophies.zpr`, `shadowwar_contract_bonuses.zpr` | stat list, medals, ribbons, trophies, Shadow War contract bonuses | no |
| `v100/`, `v212/mag-player-states.json` | `playerstates.py` | mage_g.elf's kPlayerState name table | character states by value (Basic 1, Dying 7, Mounted 14, Sprint 23; the same in both builds) (`Battle/PlayerStates.cs`) | yes |
| `v100/`, `v212/mag-net-structs.json` | `netstructs.py` | mage_g.elf's markup struct builders, store by store (each Member's RTTI spells its type) | NetDataCharacterInfo, NetDataMAGDamageModel, NetFieldStateActor members in wire order (2.12's state struct has two more u8s than 1.00's) (`Protocol/NetStructs.cs`, `ObjectiveObject.cs`) | yes |
| `mag-level-scripts.json` | `levelscripts.py` | `mag-level-objects.json` (each level's ScriptObjectProperties) | each level's script objects by name: the Lua script and function they call, with level objects (by name hash) and numbers as parameters, at once or through delayed entry points (`Battle/LevelScripts.cs`, run by `Battle/ObjectiveScripting.cs`); objectives name them per state in `mag-objectives.json`'s `scripts` | yes |
| `v100/`, `v212/mag-objective-states.json` | `objectivestates.py` | mage_g.elf's kObjectiveState Lua constants (via `enumvalues.py`, which reads 1.00's Lua numbers and 2.12's Lua integers) | objective states by value (Inactive 0, Deactivated 1, Activating 2, Activated 3, Deactivating 4, Completed 7, Locked 9; 2.12 adds Neutral 13) (`Battle/Objectives.cs`) | yes |
| `mag-objectives.json` | `objectivetable.py` | `mag-level-objects.json` | each level's objectives in net index order: class, category and sub type (number and name), the sequence each state plays and the blast, owner team, active, initial state, display name, and their timers by step (activate / complete / deactivate / repair: SecureAndHold's TimeToActivate/Complete/DeactivateMs, DemolitionStructural's TimeToArm/Detonate/DefuseMs) (`Battle/Objectives.cs`) | yes |
| `mag-squad-spawns.json` | `squadspawns.py` | `mag-level-objects.json` (platoon objects) | each level's platoons by team and number, every squad's objective list (`squadObjectives`, by net index), and every squad's spawn points (index, category Insertion/Alternate/Forward, open at start) (`Battle/SquadSpawns.cs`) | yes |
| `mag-boundaries.json` | `boundaries.py --all` | every `<level>.clv` (GameInfo AttackerBoundary, DefenderBoundary, ThirdTeamBoundary) and `mag-level-objects.json` | each side's play area as a polygon (x = MAG X, y = MAG Z): bots stay inside their own (`Battle/Boundaries.cs`); `build_maps.py` cuts each level's map to them | yes |
| `mag-ammo.json` | `ammo.py` | `scripts/projectileammo.lua`, `hitscanammo.lua` | projectile (grenade, rocket) and hitscan ammo: launch velocity, fuse, damage radii, damage per target kind | yes (`Battle/Ammo.cs`) |
| `v100/`, `v212/mag-battle-rules.json` | `battlerules.py` | `scripts/experience.zpr` (ExperienceTable.Awards), `active_items.lua` (`<item>_heal_*`), `character_gameplay.zpr` (fIncapacitatedTime 30 s, fIncapacitatedDamageThreshold 100) | battle experience per event (EnemyKilled 5, EnemyKillAssist 3, ExperienceToHealOtherRatio 0.15, ...), heal percent and duration per healing item (medkit 100 % over 8 s, first aid pack 50 % over 3 s); 2.12 differs (repair XP, vehicle/turret assists, medkit reach) | yes (`Battle/BattleRules.cs`) |
| `mag-objective-scripts.json` | `objectivescripts.py` | `objective_control/**/*.lua`, `levels/*.lua`, `mag-level-objects.json` | the Lua objective scripts' functions, parameters, the ZScript API they use, and which level script objects call them | no |

Plugin.Medius embeds `Extensions/Mag/Data/<build>/mag-character-tables.json`
(skills with their per-PMC kCharMod modifiers, experience, item lists) for the lobby; the game server sums a soldier's modifiers from it. Its generator is
`charactertables.py` here; the per-build commands are below.

The per-build tables (both builds; the third argument of gameproperties.py
and charactertables.py only labels the source):

```bash
W=/path/to/work   # your extracted files and decrypted ELFs
D=Plugin.MagGameServer/Data; MD=../Plugin.Medius/Plugin.Medius/Extensions/Mag/Data
for v in v100 v212; do
  if [ $v = v100 ]; then S=$W/work/gamedata/files/run/mag/ps3; A=game.psarc.sdat; N=1.00; E=$W/elf/mage_g.elf
  else S=$W/v212/gamedata/merged/run/mag/ps3; A=tpps.psarc.sdat; N=2.12; E=$W/v212/elf/mage_g.elf; fi
  python3 mag/gameproperties.py $S/settings/gameproperties.zpr $D/$v/mag-game-types.json $A
  python3 mag/characterclasses.py $S/scripts/character_class.zpr $S/scripts/item_list.zpr $D/$v/mag-character-classes.json
  python3 mag/items.py $S/scripts $D/$v/mag-items.json
  python3 mag/ammo.py $S/scripts $D/$v/mag-ammo.json
  python3 mag/battlerules.py $S/scripts $D/$v/mag-battle-rules.json $A
  python3 mag/playerstates.py $E $D/$v/mag-player-states.json $N
  python3 mag/objectivestates.py $E $D/$v/mag-objective-states.json "mage_g.elf $N"
  python3 mag/netstructs.py $E $D/$v/mag-net-structs.json "mage_g.elf $N (BCUS98110, <build>)"
  python3 mag/netfields.py $E $D/$v/mag-net-fields.json "mage_g.elf $N (BCUS98110, <build>)" MagNetObjectCharacter NetObjectGameObjective NetObjectGroundVehicle NetObjectHeloVehicle NetObjectDefensiveEmplacement NetObjectTurret
  python3 mag/vehicles.py $S/scripts $D/$v/mag-vehicles.json
  python3 mag/weaponspread.py $S/scripts/weapons.lua $D/$v/mag-items.json $D/$v/mag-weapon-spread.json $S/scripts/attachments.lua
  python3 mag/charactertables.py $S/scripts $MD/$v/mag-character-tables.json $N
done
# the objective table (shared by both builds, from the level objects)
python3 mag/objectivetable.py $D/../mag-level-objects.json $D/../mag-objectives.json
python3 mag/squadspawns.py $D/../mag-level-objects.json $D/../mag-squad-spawns.json
python3 mag/levelscripts.py $D/../mag-level-objects.json $D/../mag-level-scripts.json
# each side's play-area boundary, from every level's .clv (<levels> holds <level>/<level>.clv)
python3 mag/boundaries.py --all <levels> $D/../mag-level-objects.json $D/../mag-boundaries.json
# message ids, from the decrypted executables (see mag/README.md)
python3 mag/msgtypes.py scan $W/elf/mage_g.elf $W/elf/EBOOT.elf > /tmp/mt-100.json
python3 mag/msgtypes.py scan $W/v212/elf/mage_g.elf $W/v212/elf/EBOOT.elf > /tmp/mt-212.json
python3 mag/msgtypes.py merge /tmp/mt-100.json /tmp/mt-212.json > $MD/mag-message-types.json
python3 mag/msgtypes.py diff /tmp/mt-100.json /tmp/mt-212.json   # what moved
```

The 2.12 merged tree: extract tpps.psarc.sdat with `psarc.py` (no SDAT
layer) over a copy of 1.00's extracted game.psarc.

### Making the 1.00 disc's assets load in 2.12

2.x can't read Havok packfiles older than 6.5.0-r1, and the 1.00 disc's
main.psarc has five (in `global_ability_properties.zrb`,
`global_ability_properties_factiontypeblack.zrb`, `..._factiontypegreen.zrb`
(two) and `character_animations.zrb`); six levels' `globaldata.zrb` have
more (one in alaska_subpen is Havok 5.5.0). Retail 2.x replaced them through
its DLS download, which isn't archived; none of the update packages has them. To rebuild them and the TPPS overlay:

```bash
W=/path/to/work;   # your extracted files and ELFs; G=<main.psarc extracted>/run/mag/ps3/global_resources
O=$W/v212/havok-fixed/run/mag/ps3/global_resources; mkdir -p $O
for f in character_animations global_ability_properties global_ability_properties_factiontypeblack global_ability_properties_factiontypegreen; do
  python3 mag/havokupgrade.py fix $W/elf/mage_g.elf $G/$f.zrb $O/$f.zrb
done
# the level bundles: each level's resource_blocks/globaldata.zrb (alaska_subpen, canal, kennicott,
# panama_military_base, unalaska, valour_sup) into $W/v212/havok-fixed/run/mag/ps3/levels/<level>/resource_blocks/,
# with fix ... --skip (alaska_subpen's Havok-5.5.0 packfile isn't convertible yet)
python3 mag/psarc.py pack $W/v212/tpps.psarc.sdat.orig-2.12 $W/v212/tpps-havok.psarc.sdat $W/v212/havok-fixed
cp $W/v212/tpps-havok.psarc.sdat ~/.config/rpcs3/dev_hdd0/game/BCUS98110/USRDIR/tpps.psarc.sdat
```

Regenerate everything (set the paths to your own extracted copies):

```bash
W=/path/to/work/gamedata   # your extracted files
# the 2.12 tree and ELF: the DLC levels' names are there, and the 1.00 levels come out the same
S=/path/to/work/v212/gamedata/merged/run/mag/ps3; L=$W/lv/run/mag/ps3/levels; D=Plugin.MagGameServer/Data
ELF=/path/to/work/v212/elf/mage_g.elf
python3 mag/levelobjects.py $L $S $ELF $D/mag-level-objects.json
python3 mag/characterappearance.py $S/scripts $D/mag-character-appearance.json
python3 mag/serversettings.py $S $D/mag-server-settings.json
python3 mag/abilities.py $S/scripts $D/mag-abilities.json
python3 mag/awards.py $S/scripts $D/mag-awards.json
python3 mag/objectivescripts.py $S/scripts $D/mag-level-objects.json $D/mag-objective-scripts.json
```

### Embedding and loaders still to write

None of these is wired in. Each would be an `EmbeddedResource` with
`LogicalName="Plugin.MagGameServer.Data.<file>"`, like the three above,
and a loader in the style of `GameTypes.cs` / `SpawnPoints.cs`
(`GetManifestResourceStream`, System.Text.Json, a working-directory
override file where useful):

| Data file | Loader to write | Notes |
|---|---|---|
| `mag-level-objects.json` | `LevelObjects` (per level: `GameInfo`, `Platoon[]`, `SpawnPoint[]`, `Objective[]`, `ObjectiveTrigger[]`, `SquadObjectiveList[]`, `SupplyPoint[]`, `ScriptObject[]`, `TriggerVolume[]`) | Supersedes `mag-spawn-points.json` (same positions, same indexes, plus type/team/category/vehicle/platoon). 2 MB: consider a per-level lazy load, or splitting per level. Objective `properties` keep the client's property names. |
| `mag-items.json` | `ItemTable` (id → item; name → id; armory per PMC) | Loadout validation (slot, PMC, owned bit), weapon magazine/ammo counts, armory budget (cost vs Plugin.Medius's level `loadoutBudget`). |
| `v100/`, `v212/mag-vehicles.json` | wired: `VehicleTable` (`Battle/Vehicles.cs`) | Ground vehicles at spawn points are made. Helicopters and bunkers aren't: their net classes have no position field. |
| `mag-server-settings.json` | `ServerSettings` | Team balance, voting, kill limits, proximity chat, kill box, incapacitation time, matchmaking weights. |
| `mag-abilities.json` | `Abilities` | Which command abilities each side gets per game type; cooldowns. |
| `mag-character-appearance.json` | `Appearance` | Validating headID and appearance items; mostly a lobby (Plugin.Medius) concern. |
| `mag-awards.json` | `Awards` | End of game stats, ribbons/medals (the record's stats), trophies are client-side. |
| `mag-objective-scripts.json` | none (reference) | A checklist of ZScript functions to implement. |

## 4. Catalogue of every data source

Paths relative to `run/mag/ps3/` in `game.psarc.sdat` unless noted.
"Extracted" names the tool and Data file; "–" means not extracted (with
why).

### Characters, classes, appearance

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `scripts/character_class.zpr` | CharacterClassTable: per PMC × class, Health, default kits (InventoryList) | spawn health, default loadouts | `characterclasses.py` → `mag-character-classes.json`; kit slots also in `mag-items.json` |
| `scripts/streamed_character_class.zpr` | 52 streamed class ids (Green_Light…) → first-person arm models | uniform → class link | ids in `mag-character-appearance.json` |
| `scripts/character_heads.zpr` | 15 heads: model index, skin tone | headID range | `characterappearance.py` |
| `scripts/character_model_data.zpr` | per armor model: gear holding/stowing offsets | – (client rendering) | – |
| `scripts/character.zpr` | CharacterSettings: movement rates, accelerations, rotation | movement sanity checks [maybe] | – (can be added to serversettings.py if needed) |
| `scripts/character_gameplay.zpr` | 79 gameplay tunables: incapacitation threshold/time, respawn time, `bRespawnWaitsForButtonPress`, throw powers… | incapacitation / respawn timing | 4 keys in `mag-server-settings.json` |
| `scripts/character_headlook.zpr`, `character_animations*.zpr`, `magcharacterragdoll.lua`, `ragdoll_info.lua`, `collision_info.lua` | animation, head look, ragdoll, character collision | – (client) | – |
| `scripts/damagemodel.lua` | ArmorTypeInfoList: damage scaling per armor type | damage model (armor types 1–6 of armor items) | – (open question 6) |
| voices | no table on the disc | voiceID range | – (open question 3) |

### Skills, experience, stats, awards

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `scripts/character_skills.zpr` | MagCharacterSkillTable: 98 skills, tiers, costs, unlocked items per PMC | lobby skill purchase; skill-dependent loadouts | `charactertables.py` → Plugin.Medius `mag-character-tables.json` |
| `scripts/experience.zpr` | levels 0–60: XP, skill points, loadout budget, rank; respec costs | XP at end of game | same |
| `scripts/character_stats.zpr` | 134 stat rows (stat enum, SVO name, update and display type) | end-of-game stats; the career's update rules; the SVO stats pages' stat names | `awards.py` → `mag-awards.json`; `charstatinfo.py` → Plugin.Medius `Extensions/Mag/Data/<build>/mag-char-stat-info.json` |
| `scripts/character_awards.zpr` | 70 medals, 55 ribbons (stat ≥ value) | awarding at end of game | `awards.py` |
| `scripts/trophies.zpr` | 37 trophies as tests | – (client awards trophies) | `awards.py` (reference) |
| `scripts/shadowwar_contract_bonuses.zpr`, `shadowwar_contract_bonus_descriptions.zpr` | per game type contract bonus modifiers (XP, cooldowns, leadership aura) | Shadow War bonuses (the ShadowWarBonus XP rate) | `awards.py` (descriptions not); `shadowwar.py` → Plugin.Medius `Extensions/Mag/Data/<build>/mag-shadow-war.json` |
| `scripts/weapon_stats.zpr` | per PMC weapon ids tracked in stats | per-weapon stats | – (small; add to awards.py when stats are implemented) |
| `scripts/character_leadership_abilities.zpr` | leadership levels (squad/platoon/OIC) and their modifiers | leadership buffs | `abilities.py` |

### Items and equipment

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `scripts/item_list.zpr` | 4 FactionItemLists (All, Green, Black, Red) of item ids and types | item ids | `items.py` |
| `scripts/equipment.zpr` | names the equipment tables below | – | (index only) |
| `scripts/weapons.lua` | 94 weapons: category, attach type, armory slot, ammo, magazines, fire modes, attachment lists, ranges | loadout validation, ammo | `items.py` (gameplay subset) |
| `scripts/attachments.lua` | 105 attachments: type, weapon, reticule modifiers | loadout validation | `items.py` |
| `scripts/simple_items.lua` | 108 apparel/parachute/default items, valid armor | appearance validation | `items.py`, `characterappearance.py` |
| `scripts/active_items.lua`, `passive_items.lua` | medkit, repair kit, first aid, scrambler, ammo packs; motion tracker, acoustic locator, jammer, detector (with their tunables) | gear behaviour (heal %, repair amount, cooldowns) | types/uses in `items.py`; tunables – |
| `scripts/armor_items.lua` | 18 armors (armor type per PMC) | damage model | `items.py`, `characterappearance.py` |
| `scripts/uniform_items.lua` | 170 uniforms (armor dependency) | appearance validation | `items.py`, `characterappearance.py` |
| `scripts/hitscanammo.lua`, `projectileammo.lua` | ammo damage, falloff, penetration, explosion radii | server-side damage (if the server checks hits) | – (open question 6) |
| `scripts/tracers.lua` | tracer looks | – | – |
| `scripts/armory.zpr` | per PMC × class: armory order, level, cost of every item | loadout budget | `items.py` (`armory`) |
| `scripts/entitled_gear.zpr` | pre-order / voucher products → item ids, per region | granting entitlement items | `items.py` (`entitledGear`) |
| `scripts/streamed_weapons.zpr`, `streamed_attachments.zpr`, `streamed_gear.zpr` | streaming resource lists | – | – |

### Game types, levels, objectives, spawns

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `settings/gameproperties.zpr` | game types, player limits, rules, levels and owning PMC, staging delay, queue switches | game creation | `gameproperties.py` → `mag-game-types.json` |
| `settings/mag_game_settings.lua` | MAGGameRules defaults (points, spawn intervals/delays, end-game delay, friendly fire, reinforcement costs); test server PMCs | defaults under gameproperties | `serversettings.py` |
| `levels/<level>.clv` (15) | everything placed in a level; gameplay classes below | world objects | `levelobjects.py` → `mag-level-objects.json`; `spawnpoints.py` (positions only) |
| `scripts/mag_level_id_maps.zpr` | 9 level names in order | level id [guess] | `serversettings.py` |
| `scripts/localized_mapnames.zpr` | level → name tag | lobby map names | `serversettings.py` (with English) |
| `scripts/training_missions.zpr` | each PMC's training level | training game | `serversettings.py` |
| `scripts/objective_control/**/*.lua`, `scripts/levels/gametype_256.lua` | server objective logic (chaining, forward spawns, tactical assets, timers, training) called by level script objects | objective state machine | interface in `mag-objective-scripts.json` (code not copied) |
| `scripts/game_objective_descriptions/*.zpr` | staging-screen objective text per game type, platoon, squad | – (client shows it) | – |
| `scripts/training_descriptions.zpr`, `training_tips.zpr`, `ui_training.zpr` | training text | – | – |
| `scripts/game_state_properties.zpr` | end-of-game music per PMC | – | – |
| `scripts/level_boundary.zpr` | out-of-bounds warning distance | boundary kill | `serversettings.py` |
| `scripts/enums/spawnableitemtype.lua` | three test enum strings | – | – |

Level gameplay classes (`.clv`, all 15 levels; instances can share one
property object, so there are fewer property objects than instances):

| Class | Instances (all levels) | Holds | In `mag-level-objects.json` |
|---|---|---|---|
| `GameInfoObjectProperties` | 1 per level | GameType, attacker/defender boundary, per-team OnScoreEvents | `gameInfo` |
| `PlatoonProperties` (+ `SquadProperties` ×4) | 54 (2/4/8 per level) | team, platoon id, each squad's spawn point names, objective links, strike/surveillance command objectives | `platoons` |
| `SpawnPointProperties` (+ `SpawnCameraData`) | 671 | SPType, UserClass (player/vehicle), Category (insertion/alternate/forward), VehicleType, team, active, radius, platoon, supply rates, aircraft path, flight times | `spawnPoints` |
| `ObjectiveDemolitionStructuralProperties` | 334 | bunkers, gates, AA, artillery, mortars, sensors, motor pools… arm/defuse/repair times, damage, scores, FSP, state scripts | `objectives` |
| `ObjectiveSecureAndHoldProperties` | 188 | control points, burn-off towers: activate/complete times, scores, crouch | `objectives` |
| `ObjectiveArrivalProperties` | 40 | escort vehicle arrival: vehicle spawn point, inert time | `objectives` |
| `ObjectiveTriggerProperties` | 490 | trigger type, trigger volume, objective, repair value, damage threshold | `objectiveTriggers` |
| `SquadObjectiveListPropTable` (+ `SquadObjectiveProperties`) | 174 | per platoon squad: take/hold objective orders, FRAGOs | `squadObjectiveLists` |
| `SupplyPointObjectProperties` | 118 | refresh rate, tick rate (box size from the instance scale) | `supplyPoints` |
| `ScriptObjectProperties` (+ `ScriptObjectParamProperties`, `ScriptObjectEntryPointProperties`) | 201 | server Lua script, function, parameters, timed entry points | `scriptObjects` |
| `TriggerVolumeBoxProperties` | 502 | trigger boxes (objective areas) | `triggerVolumes` |
| `OnScoreEventProperties` | 37 (inside game info) | score → sequence | inside `gameInfo` |
| `LadderObjectProperties`, `AnimatedObjectProperties`, `AudioEmitterProperties`, `AudioRegionProperties`, `SequenceTriggerProperties`, `TokenSubstitute` | | ladders, animation, audio, cinematics | – (client) |

Spawn points by kind (all levels): basic insertion 224, alternate 192,
forward 18 + HALO/LALO DZ 48, APC 36 (+1 vehicle), helo 18, bunkers
(FieldHospital + DefensiveEmplacement) 72, motor pool vehicle spawns 51,
escort vehicle spawns 12.

Defensive emplacements are not placed as such: a bunker is a
`DefensiveEmplacement` vehicle (`vehicle/<pmc>_defensive_emplacement.zpr`,
`IsSpawningVehicle`, 12 seats, turret) created at a FieldHospital spawn
point whose VehicleType is DefensiveEmplacement; the bunker objective is
the DemolitionStructural objective with SubType DefensiveEmplacement (3).
Vehicles likewise come from spawn points with UserClass Vehicle and a
vehicle type.

### Vehicles and abilities

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `scripts/vehicles.zpr` | vehicle types × PMC → model, class, properties file | vehicle spawning | `vehicles.py` → `mag-vehicles.json` |
| `scripts/vehicle/*.zpr` (65) | ground/helo/fixed-wing/emplacement properties: dynamics, damage, seats, turrets | seats, turrets, hit points, repair | `vehicles.py` (gameplay subset) |
| `scripts/vehicle_collision_info.lua`, `vehicle_damagemodel.lua` | vehicle collision; armor damage scaling | damage model | – (open question 6) |
| `scripts/abilities/global_ability_properties.zpr` | global cooldowns; abilities per game type and side; table list | command abilities | `abilities.py` → `mag-abilities.json` |
| `scripts/abilities/*.zpr` (15 ability tables) | per ability cooldown, delay, damage, radii, per PMC | command abilities | `abilities.py` |

### Server, lobby, matchmaking

| File | Contents | Server use | Extracted |
|---|---|---|---|
| `settings/server.zpr` | ServerProperties (SimCharacter, SimVehicle, GameServer) | server rules | `serversettings.py` |
| `settings/magrootsettings.lua` | MAGGameServer (team balance, staging delay), MAGGameRules, record creation defaults, MAGCharacterStats, MUM/MLS plugin intervals, test server ports, vehicles switch; dev settings | server, matchmaking | `serversettings.py` (server sections) |
| `scripts/mag_squad_matchmaking_properties.zpr` | language partition, level thresholds, late joiner refresh, leader weights | squad and command matchmaking | `serversettings.py` |
| `settings/clans.zpr` | max clan size, creation level | lobby | `serversettings.py` |
| `settings/maglocalsettings.lua` | the retail MAPS address | lobby (Plugin.Medius) | – (already known) |
| `settings/patching.zpr` | patch download settings | – | – |
| `scripts/net_result_messages.zpr` | network result code → message | error codes the client shows | – (worth a table when error results are sent) |
| `scripts/age_restriction_table.zpr`, `launcher_properties.zpr` | age limits per region, launcher strings | lobby | – |
| `settings/stringtable.zpr`, `settings/translated_text.csv` | localisation tags and text (17 languages) | resolving names | used by `levelobjects.py`, `serversettings.py` |
| `settings/languages.zpr` | languages | matchmaking language partition | – |

### Client-only (no server use)

`scripts/camera/**`, `ui*.zpr`, `ui_font_nametags.lua`, `hud_properties.zpr`,
`input_config.zpr`, `audioinfo_props.zpr`, `audio_music_event_props.zpr`,
`particle_effects.zpr`, `materialproperties.zpr`, `material_effects/`,
`swap_materials.zpr`, `tokenoverride.zpr` (token hash collision fixes),
`data_scripts.zpr`, `startup_scripts.zpr`, `keystone.zpr`, `ast.zpr`,
`loadsave_properties.zpr`, `magetest.lua`, `settings/global*settings.zpr`,
`screenfiltersettings.zpr`, the levels' `resource_blocks/*.zrb`, and
`main.psarc`'s UI (read with `as2dis.py` when the UI's behaviour matters).

## 5. Open questions

1. ~~Archive tools not committed.~~ Done: `sdat.py`, `psarc.py` and
   `charactertables.py` are in `mag/`. Plugin.Medius's docs or
   `MagSkillTable.cs` should still name `charactertables.py` as the
   generator of its `mag-character-tables.json`.
2. **Objective and object slot numbering.** Spawn point indexes are the
   instance order (live-checked). How the client numbers objectives in
   NetObjectGameObjective (128 slots), supply points, and which objects
   get NetObjectDefensiveEmplacement (16) / vehicle slots, is not read;
   `objectIndex` (instance order) is kept so it can be matched later.
3. **Voices.** No voice table on the disc; the voiceID range is in the
   client or its UI (`CharacterCreationVoiceID`, 0xb2d88). Likewise
   headID → `character_heads.zpr` index is [guess].
4. **Localised name tags.** `util::LocalizedString` NameTags (objectives,
   spawn points, platoons: 32 distinct) do not hash to any tag on the
   disc with crc32 or common string hashes, so they stay `#hash`.
   Objective `DisplayName` tokens do resolve (`OBJ_PRI_*`, `tag_*`).
   One spawn VehicleType (`#ed07900a`, 4 motor-pool spawns) is not a
   vehicles.zpr type.
5. **ArmorySlot → ItemSlot.** The armory slot of each item is the
   client's (0x4b9e38) [C]; turning it into ItemSlot values is by name
   [guess], though it agrees with every default kit in character_class.zpr.
6. **Damage model.** `damagemodel.lua`, `vehicle_damagemodel.lua`,
   `hitscanammo.lua`, `projectileammo.lua` are not extracted: whether the
   server computes damage or trusts the client's NetDataMAGDamageModel is
   not settled.
7. **Missing scripts.** Suppression and training levels call
   `objective_control/gametype_exercise.lua` and `gametype_training.lua`,
   which are not on the disc.
8. **kCharStat conflicts.** Five stat names are registered with two
   values in different tables (magenums.py CONFLICT); the majority value
   is used. The table at 0x8f93xx disagrees each time and may be a
   different (display) enum.
9. **Level ids.** Whether `mag_level_id_maps.zpr`'s order is the level id
   the client sends or stores is [guess].
10. **Contract bonuses.** Which game type and contract level each
    `GameTypeContractBonuses` / collection index is, is [guess].

## The game's Lua scripts at run time

The server runs the disc's own server scripts (`scripts/objective_control/*.lua`) with MoonSharp (a Lua interpreter in C#, MIT, NuGet `MoonSharp` 2.0.0).
- The scripts aren't shipped. The server reads them from the folder named by the MAG title's `GameScripts` setting, which is relative to the title's resource directory and defaults to `Titles/MAG/scripts`.
- Copy `run/mag/ps3/scripts/objective_control` (and `levels`) there from your own extract.
- `MoonSharp.Interpreter.dll` goes in the server's `Dependencies/` folder. Use the netstandard1.6 build from the NuGet cache: a class library's build doesn't copy package DLLs.
- When an objective enters a state, the level's script object for that state runs (`ObjectiveScripting`).
- ZScript functions that aren't implemented yet are logged and ignored, so a script never stops on one.
