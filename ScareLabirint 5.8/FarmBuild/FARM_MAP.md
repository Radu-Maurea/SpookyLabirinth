# Blackroot Farm (working title): haunted farm map

**Status: research and design. Nothing is built or imported yet.** The asset
list below is the shortlist; it will be updated to exactly what the map uses.

## Concept

A dead family's farm at night, about the same size as Hollow Lane (112 m
playable square), so running distances and monster pacing stay similar. Hollow
Lane is a grid of streets. This map is a ring road around a corn maze, with open
yards on the outside and tight, blind corridors in the middle.

![layout sketch](layout_sketch.png)

The sketch shows zones and intent, not final positions.

| Zone | What is there |
|---|---|
| Farm gate (start) | Broken-down truck, open gate, one working lantern |
| Farmhouse | Grey porch house and guest house, picket fence, lit windows |
| Dead orchard | Rows of bare trees, crows on the branches |
| Big barn yard | Three red barns, silo, chicken coop, cattle pen, tractor |
| Pumpkin patch | Vines and jack-o'-lanterns around the map kid |
| Scarecrow field | Dug furrows and a line of scarecrows on crosses |
| Windmill and wheat | Tower windmill as a landmark, scythes left in the wheat |
| Slaughter shed | Open barn, bones, water tower, bear traps (scenery only) |
| Family plot | Small fenced graveyard and crypt, Mortimer's open grave |
| Corn maze | Several entrances, dead ends, at least one loop |
| Hanging tree (goal) | Ritual circle in the corn: huge dead tree, candles, skull posts, the portal |

### Inspiration

* **Dead by Daylight, Coldwind Farm:** corn that blocks sight, a farmhouse and a
  silo as landmarks, and a sacrificial tree that appears across the realm.
* **Fear & Hunger 2: Termina:** a rural festival gone wrong. Used for ritual
  circles, a corrupt chapel feel and grotesque decorations at the goal.

## Existing mechanics on this map

Counts for Hollow Lane were read from actor names in `Lvl_Suburb.umap`.

| Mechanic | Blueprint | Hollow Lane | Farm plan |
|---|---|---|---|
| Mortimer | `BP_Mortimer` | 1 | 1, in the family plot |
| Map kid | `BP_PumpkinKid` | 1 | 1, in the pumpkin patch |
| Trick or treat | `BP_TrickOrTreatDoor` | 14 | 10 to 12: farmhouse, barns, coop, silo house, windmill, crypt |
| Posters | `BP_PosterSpot` | 14 | 14: barn walls, fences, water tower, scarecrow posts |
| Candy boxes | `BP_CandySpot` | 20 | 20: beside hay, crates, carts and in maze dead ends |
| Crows | `BP_Crow` | 66 | 60 to 70: scarecrows, orchard, fences, barn roofs |
| Keys | `BP_KeySpawnPoint` | 10 | 10, spread far apart |
| Portal and goal | `BP_Portal`, `SuburbGoal` trigger | 1 | 1, at the hanging tree |
| Window eyes | `BP_WindowEyes` | 50 | 20 to 30, on house and barn windows |
| Fence faces | `BP_FenceSpot` | 99 | About 60, on fences |
| Lamps, dark street | `BP_StreetLamp`, `BP_DarkStreet` | 5, 1 | Reused along one stretch of the ring road |
| Monsters | `BP_SmartMonster` | 2 | 2, starting far from the player |

### Suburb-specific things to change later (game logic, not part of this work)

* `BP_Portal` contains the text "The portal is open! Run back to the graveyard!".
* The map kid's item (`BP_Item_SuburbMap`, `WBP_SuburbMap`, `T_SuburbMap`) shows
  Hollow Lane. The farm needs its own map picture.
* Choosing a random map at the start of the game.

## How it will be built

Same method as `SuburbBuild`:

1. `gen_farm_layout.py` writes `farm_layout.json` (models, walls, lights, spots).
2. The layout is previewed outside Unreal with three.js.
3. `build_farm.py`, run in the Unreal Editor, imports the models and creates
   `/Game/Farm/Lvl_Farm`. It will not touch `Lvl_Suburb`.

Corn needs instanced meshes: a stalk is about 570 to 730 triangles and the maze
needs thousands of them. Invisible walls inside the rows do the blocking.

## Assets

![shortlisted models](farm_assets.png)

Every pack is **CC0 1.0**: free for commercial use, no attribution required.

### New to the project (Quaternius)

| Pack | Models planned | Original source |
|---|---|---|
| Farm Buildings (Sept 2018) | BigBarn, Barn, SmallBarn, OpenBarn, Silo_House, ChickenCoop, TowerWindmill, Windmill, WaterTower, Well, Fence, Fence2 | https://quaternius.itch.io/lowpoly-farm-buildings |
| Buildings Pack | House1, House2 | https://quaternius.com/packs/buildings.html |
| Ultimate Nature Pack | Corn_1, Corn_2, Wheat, dead common, willow and birch trees | https://quaternius.com/packs/ultimatenature.html |
| Ultimate Crops Pack | Pumpkin_4 (with vines) | https://quaternius.com/packs/ultimatecrops.html |
| Ultimate Animated Animal Pack | Cow, Bull, Horse (as static scenery) | https://quaternius.com/packs/ultimateanimatedanimals.html |
| Medieval Village Pack | Cart, Hay, Cauldron, Bags, Barrel, Crate | https://quaternius.com/packs/medievalvillage.html |
| Modular Weapons Pack | Scythe | https://quaternius.com/packs/medievalweapons.html |
| Survival Pack | BearTrap_Open | https://quaternius.com/packs/survival.html |
| Modular Dungeon Pack | Bones | https://quaternius.com/packs/medievaldungeon.html |

The original sites are blocked in the cloud session, so the files came from
public GitHub mirrors:

* Farm Buildings: https://github.com/beep2bleep/FreeAssetsByKenneyNLandQuaternius
  (commit `dea756b`). The folder has no license file; the CC0 license is from
  search results for the itch.io page, not from opening the page itself. That
  mirror also holds Patreon-exclusive packs, which must not be used.
* All other packs: https://github.com/trebeljahr/quaternius-showcase
  (commit `e47a86c`). Its `LICENSES.md` lists each pack as CC0 with its source.

### Already in `_SourceAssets`

| Pack | Models planned |
|---|---|
| Kenney Car Kit | tractor, truck, loose wheels |
| Kenney Graveyard Kit | jack-o'-lanterns, hay bales, gravestones, iron fence, candles |
| KayKit Halloween Bits | dead trees, skull and lantern posts, shrine, crypt, arch gate, ribcage, coffins |

### Gaps

* **Scarecrow:** I found no free CC0 model. Plan: combine a wooden cross, a
  carved pumpkin head, sacks and hay from the packs above.
* **Sounds:** none researched yet. Existing audio can be reused.

## Sources

* https://deadbydaylight.wiki.gg/wiki/Coldwind_Farm
* https://deadbydaylight.wiki.gg/wiki/Thompson_House
* https://deadbydaylight.wiki.gg/wiki/Torment_Creek
* https://iota.msp.org/fear-and-hunger-termina-a-descent-into-existential-horror
