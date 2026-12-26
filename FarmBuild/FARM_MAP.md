# Blackroot Farm: the haunted farm map

The second map for the game, next to Hollow Lane. This is the **map only**: no
game logic was added or changed, and `Lvl_Suburb` is not touched.

**Status:** layout, models, ground texture and build script are finished. The
script was tested against a stand-in for the Unreal editor, **not yet in Unreal
itself**. `Lvl_Farm` appears in the project after you run it once (below).

![the farm from above](previews/top_down.jpg)

## Build it in Unreal

1. Get this branch, then run `git lfs pull`.
2. Open the **ScareLabirint 5.8** project and save your open level.
3. Window > Output Log, switch the dropdown at the bottom to
   **Cmd**, and run (with the folder where your copy of the repository is):
   `py "E:/UnrealProject/FarmBuild/build_farm.py"`
4. It imports 99 models, then creates, fills and saves `/Game/Farm/Lvl_Farm`.
   Press Play.

If the Python command is unknown, turn on the plugin "Python Editor Script Plugin".

You can run it again at any time. It replaces only the actors it made (tag
`FarmGen`); anything you add by hand stays. To keep a generated actor that you
moved, remove its `FarmGen` tag.

These Python files are editor tools and sit outside the Unreal project. The level
they produce holds only meshes, lights and the game's existing Blueprints.

## The map

A ring road (108 m square inside the border fence) around a corn maze. Yards are open
and give you sight lines; the maze is tight and blind. The portal and the start are
at the same coordinates as in Hollow Lane.

| Place | Where | What is there |
|---|---|---|
| Hanging tree | centre | Portal, start, altar and painted circle under a huge dead tree |
| Corn maze | around it | 4 entrances (N, E, S, W), dead ends, a few loops, lit pumpkins |
| Farmhouse and guest house | north-west | Porch house, boarded-up guest house, well, wind pump, little graves |
| Dead orchard | north | Bare trees, crows, a coffin nobody buried |
| Barn yard and cattle pen | north-east | Two red barns, silo, coop. The herd stands still and stares at the tree |
| Windmill and wheat | east | Tower windmill, scythes left standing in the wheat |
| Family plot | south-east | Mortimer and his open grave, crypt |
| Slaughter shed | south | Ribcages in the open barn, cauldron, water tower, bear traps |
| Scarecrow field | south-west | Ploughed rows and 7 scarecrows |
| Pumpkin patch | west | The map kid among vines and jack-o'-lanterns |

The ring road is blocked in three places (north, east, west), so you have to cut
through a yard. The south road is the dark stretch where the lamps go out.

| | |
|---|---|
| ![portal](previews/portal.jpg) | ![hanging tree](previews/hanging_tree.jpg) |
| ![barn yard](previews/barn_yard.jpg) | ![farmhouse](previews/farmhouse.jpg) |
| ![slaughter shed](previews/slaughter_shed.jpg) | ![family plot](previews/family_plot.jpg) |

The pictures are previews from outside Unreal, with the game's camera angle
(the three wide ones are zoomed out). The blue capsule stands in for the player.
Light and fog will look different in the engine.

### Inspiration

* **Dead by Daylight, Coldwind Farm:** corn that blocks sight, a farmhouse and a silo
  as landmarks, and one sacrificial tree.
* **Fear & Hunger 2: Termina:** a rural festival gone wrong; the ritual circle and the
  grotesque decoration.

## Mechanics on this map

| Mechanic | Blueprint | Hollow Lane | Farm |
|---|---|---|---|
| Mortimer | `BP_Mortimer` | 1 | 1, family plot |
| Map kid | `BP_PumpkinKid` | 1 | 1, pumpkin patch |
| Trick or treat | `BP_TrickOrTreatDoor` | 14 | 10: farmhouse, guest house, 2 barns, silo, windmill, crypt, slaughter shed, smokehouse (2) |
| Posters | `BP_PosterSpot` | 14 | 14, on posts; 2 at the portal |
| Boxes | `BP_CandySpot` | 20 | 20, 3 of them in the maze |
| Crows | `BP_Crow` | 66 | 74: roofs, trees, fences, scarecrows |
| Keys | `BP_KeySpawnPoint` | 10 | 10, at least 20 m apart |
| Portal | `BP_Portal` | 1 | 1 |
| Window eyes | `BP_WindowEyes` | 50 | 22 |
| Fence faces | `BP_FenceSpot`, `BP_FenceFace` | 99, 2 | 82, 2: border fence and out of the corn |
| Dark street | `BP_StreetLamp`, `BP_DarkStreet` | 5, 1 | 5, 1 |
| Monsters | `BP_SmartMonster` | 2 | 2, north-east and south-west corners |

`gen_farm_layout.py` checks that each door, poster, box, key and character can be walked
to from the start, that no building hides it from the camera, and that keys are far apart.
It refuses to write the layout if a check fails.

### Look at these first in Unreal

* Doors: they sit on walls measured from the models. Check that they open freely.
* The map kid: his poster place is set to a post in the patch (x -3180, y -2020). If the
  Output Log says `PosterPlace` could not be set, he uses his built-in place, where there
  is a post too (x 1283, y 2143, inside the maze).
* Frame rate in the maze: the corn is the heaviest part.
* Bear traps are scenery; they do nothing.

### Later, when you add the game logic

* Picking a random map: `WBP_MainMenu` opens `Lvl_Suburb` directly.
* `BP_Portal` says "The portal is open! Run back to the graveyard!".
* The map kid's map (`WBP_SuburbMap`, `T_SuburbMap`) shows Hollow Lane.

## Changing the map

`gen_farm_layout.py` (one function per place) writes `farm_layout.json`;
`paint_ground.py` paints the ground from it; `build_farm.py` builds the level.
`python gen_farm_layout.py --seed 9` makes a different maze.

## Assets used

Every pack is **CC0 1.0**: free, also for commercial use, no credit required.

| Pack | In the project | Source models used |
|---|---|---|
| [Quaternius Buildings Pack](https://quaternius.com/packs/buildings.html) | new | House1, House2 |
| [Quaternius Farm Buildings (Sept 2018)](https://quaternius.com/packs/farmbuildings.html) | new | Barn, BigBarn, ChickenCoop, Fence, Fence2, OpenBarn, Silo_House, SmallBarn, TowerWindmill, WaterTower, Well, Windmill |
| [Quaternius Medieval Village Pack](https://quaternius.com/packs/medievalvillage.html) | new | Bags, Barrel, Cart, Cauldron, Crate, Hay |
| [Quaternius Modular Dungeon Pack](https://quaternius.com/packs/medievaldungeon.html) | new | Bones, Bones2 |
| [Quaternius Modular Weapons Pack](https://quaternius.com/packs/medievalweapons.html) | new | Scythe |
| [Quaternius Survival Pack](https://quaternius.com/packs/survival.html) | new | BearTrap_Open, Bonfire |
| [Quaternius Ultimate Animated Animal Pack](https://quaternius.com/packs/ultimateanimatedanimals.html) | new | Bull, Cow, Donkey, Horse |
| [Quaternius Ultimate Crops Pack](https://quaternius.com/packs/ultimatecrops.html) | new | Pumpkin_4 |
| [Quaternius Ultimate Nature Pack](https://quaternius.com/packs/ultimatenature.html) | new | BirchTree_Dead_1, BirchTree_Dead_2, Bush_1, CommonTree_Autumn_1, CommonTree_Autumn_2, CommonTree_Autumn_3, CommonTree_Dead_1, CommonTree_Dead_2, CommonTree_Dead_4, CommonTree_Dead_5, Corn_1, Corn_2, Grass_2, PineTree_1, PineTree_3, PineTree_5, Rock_1, Rock_3, TreeStump, Wheat, Willow_Dead_1, Willow_Dead_2, Willow_Dead_4 |
| [KayKit Halloween Bits](https://kaylousberg.itch.io/halloween-bits) | already in `_SourceAssets` | arch, bench, candle_melted, candle_triple, coffin, crypt, fence, grave_A, grave_A_destroyed, grave_B, gravemarker_A, gravemarker_B, gravestone, plaque_candles, post, post_lantern, post_skull, pumpkin_orange, pumpkin_orange_jackolantern, pumpkin_orange_small, pumpkin_yellow_jackolantern, ribcage, shrine_candles, skull, skull_candle |
| [Kenney Car Kit](https://kenney.nl/assets/car-kit) | already in `_SourceAssets` | tractor, truck-flat, wheel-tractor-back |
| [Kenney Graveyard Kit](https://kenney.nl/assets/graveyard-kit) | already in `_SourceAssets` | altar-wood, debris-wood, fire-basket, hay-bale, hay-bale-bundled, shovel-dirt |
| [Kenney Nature Kit](https://kenney.nl/assets/nature-kit) | already in `_SourceAssets` | crops_dirtDoubleRow, log_stack |

The new packs were downloaded from public GitHub mirrors:

* Farm Buildings: https://github.com/beep2bleep/FreeAssetsByKenneyNLandQuaternius
  (commit `dea756b`). The folder has no license file; the pack's own page says CC0.
  That mirror also holds Patreon-exclusive packs: do not use those.
* The other Quaternius packs: https://github.com/trebeljahr/quaternius-showcase
  (commit `e47a86c`). Its `LICENSES.md` lists each pack as CC0.

**Changed for this map:** the models were scaled to metres, turned to face one way,
recoloured (darker, drier, less saturated) and some were combined, then saved to
`_SourceAssets/Farm_Baked`. There was no free CC0 scarecrow, so the scarecrows are
built from posts, straw, and pumpkins or skulls.

**Made for this map:** `_SourceAssets/Farm_Generated/T_FarmGround.jpg`, painted by
`paint_ground.py`.

**Already in the game:** Mortimer, the map kid, doors, crows, boxes, posters, eyes, lamps,
portal and monsters are the existing Blueprints. No new sounds.

<details><summary>Every model file, its source and how often it is placed</summary>

| File in `Farm_Baked` | Made from | Placed |
|---|---|---|
| `altar_wood` | Kenney Graveyard Kit: altar-wood | 1 |
| `arch` | KayKit Halloween Bits: arch | 1 |
| `autumn_tree_1` | Quaternius Ultimate Nature Pack: CommonTree_Autumn_1 | 34 |
| `autumn_tree_2` | Quaternius Ultimate Nature Pack: CommonTree_Autumn_2 | 40 |
| `autumn_tree_3` | Quaternius Ultimate Nature Pack: CommonTree_Autumn_3 | 17 |
| `axis_probe_x` | Quaternius Medieval Village Pack: Crate | import helper, not placed |
| `axis_probe_z` | Quaternius Medieval Village Pack: Crate | import helper, not placed |
| `barn` | Quaternius Farm Buildings (Sept 2018): Barn | 1 |
| `barrel` | Quaternius Medieval Village Pack: Barrel | 8 |
| `bear_trap` | Quaternius Survival Pack: BearTrap_Open | 3 |
| `bench` | KayKit Halloween Bits: bench | 2 |
| `big_barn` | Quaternius Farm Buildings (Sept 2018): BigBarn | 1 |
| `bones` | Quaternius Modular Dungeon Pack: Bones | 2 |
| `bones_b` | Quaternius Modular Dungeon Pack: Bones2 | 2 |
| `bull` | Quaternius Ultimate Animated Animal Pack: Bull | 1 |
| `bush` | Quaternius Ultimate Nature Pack: Bush_1 | 7 |
| `campfire` | Quaternius Survival Pack: Bonfire | 1 |
| `candle` | KayKit Halloween Bits: candle_melted | 6 |
| `candles` | KayKit Halloween Bits: candle_triple | 8 |
| `cart` | Quaternius Medieval Village Pack: Cart | 4 |
| `cauldron` | Quaternius Medieval Village Pack: Cauldron | 1 |
| `coffin` | KayKit Halloween Bits: coffin | 2 |
| `coop` | Quaternius Farm Buildings (Sept 2018): ChickenCoop | 1 |
| `corn_broken` | Quaternius Ultimate Nature Pack: Corn_1, Corn_2 | 14 |
| `corn_post` | Quaternius Ultimate Nature Pack: Corn_1, Corn_2 | 91 |
| `corn_row_a` | Quaternius Ultimate Nature Pack: Corn_1, Corn_2 | 52 |
| `corn_row_b` | Quaternius Ultimate Nature Pack: Corn_1, Corn_2 | 58 |
| `corn_row_c` | Quaternius Ultimate Nature Pack: Corn_1, Corn_2 | 58 |
| `cow` | Quaternius Ultimate Animated Animal Pack: Cow | 5 |
| `cow_dead` | Quaternius Ultimate Animated Animal Pack: Cow | 4 |
| `crate` | Quaternius Medieval Village Pack: Crate | 5 |
| `cross_a` | KayKit Halloween Bits: gravemarker_A | 4 |
| `cross_b` | KayKit Halloween Bits: gravemarker_B | 3 |
| `crypt` | KayKit Halloween Bits: crypt | 1 |
| `dead_birch_1` | Quaternius Ultimate Nature Pack: BirchTree_Dead_1 | 1 |
| `dead_birch_2` | Quaternius Ultimate Nature Pack: BirchTree_Dead_2 | 38 |
| `dead_tree_1` | Quaternius Ultimate Nature Pack: CommonTree_Dead_1 | 48 |
| `dead_tree_2` | Quaternius Ultimate Nature Pack: CommonTree_Dead_2 | 41 |
| `dead_tree_4` | Quaternius Ultimate Nature Pack: CommonTree_Dead_4 | 6 |
| `dead_tree_5` | Quaternius Ultimate Nature Pack: CommonTree_Dead_5 | 5 |
| `dead_willow_1` | Quaternius Ultimate Nature Pack: Willow_Dead_1 | 4 |
| `dead_willow_2` | Quaternius Ultimate Nature Pack: Willow_Dead_2 | 42 |
| `dead_willow_4` | Quaternius Ultimate Nature Pack: Willow_Dead_4 | 1 |
| `debris_wood` | Kenney Graveyard Kit: debris-wood | 2 |
| `donkey` | Quaternius Ultimate Animated Animal Pack: Donkey | 1 |
| `farmhouse` | Quaternius Buildings Pack: House1 | 1 |
| `fire_basket` | Kenney Graveyard Kit: fire-basket | 2 |
| `furrow` | Kenney Nature Kit: crops_dirtDoubleRow | 67 |
| `grass_tuft` | Quaternius Ultimate Nature Pack: Grass_2 | 371 |
| `grave_a` | KayKit Halloween Bits: grave_A | 1 |
| `grave_b` | KayKit Halloween Bits: grave_B | 4 |
| `grave_open` | KayKit Halloween Bits: grave_A_destroyed | spare, picked by other seeds |
| `gravestone` | KayKit Halloween Bits: gravestone | 3 |
| `guest_house` | Quaternius Buildings Pack: House2 | 1 |
| `hanging_tree` | Quaternius Ultimate Nature Pack: CommonTree_Dead_1 | 1 |
| `hay_bale` | Kenney Graveyard Kit: hay-bale | 14 |
| `hay_bundle` | Kenney Graveyard Kit: hay-bale-bundled | 4 |
| `horse` | Quaternius Ultimate Animated Animal Pack: Horse | 1 |
| `iron_fence` | KayKit Halloween Bits: fence | 33 |
| `jack_big` | KayKit Halloween Bits: pumpkin_orange_jackolantern | 19 |
| `jack_small` | KayKit Halloween Bits: pumpkin_yellow_jackolantern | 22 |
| `log_stack` | Kenney Nature Kit: log_stack | 4 |
| `open_barn` | Quaternius Farm Buildings (Sept 2018): OpenBarn | 1 |
| `picket_fence` | Quaternius Farm Buildings (Sept 2018): Fence2 | 10 |
| `pickup` | Kenney Car Kit: truck-flat | 1 |
| `pine_1` | Quaternius Ultimate Nature Pack: PineTree_1 | 32 |
| `pine_3` | Quaternius Ultimate Nature Pack: PineTree_3 | 47 |
| `pine_5` | Quaternius Ultimate Nature Pack: PineTree_5 | 28 |
| `plaque` | KayKit Halloween Bits: plaque_candles | 1 |
| `post` | KayKit Halloween Bits: post | 16 |
| `post_lantern` | KayKit Halloween Bits: post_lantern | 23 |
| `post_skull` | KayKit Halloween Bits: post_skull | 6 |
| `pumpkin` | KayKit Halloween Bits: pumpkin_orange_small | 6 |
| `pumpkin_big` | KayKit Halloween Bits: pumpkin_orange | 7 |
| `pumpkin_vine` | Quaternius Ultimate Crops Pack: Pumpkin_4 | 14 |
| `rail_fence` | Quaternius Farm Buildings (Sept 2018): Fence | 79 |
| `ribcage` | KayKit Halloween Bits: ribcage | 4 |
| `rock_a` | Quaternius Ultimate Nature Pack: Rock_1 | spare, picked by other seeds |
| `rock_b` | Quaternius Ultimate Nature Pack: Rock_3 | 31 |
| `sacks` | Quaternius Medieval Village Pack: Bags | 2 |
| `scarecrow_gourd` | KayKit Halloween Bits: gravemarker_A, pumpkin_yellow_jackolantern; Quaternius Medieval Village Pack: Hay | 3 |
| `scarecrow_pumpkin` | KayKit Halloween Bits: gravemarker_A, pumpkin_orange_jackolantern; Quaternius Medieval Village Pack: Hay | 3 |
| `scarecrow_skull` | KayKit Halloween Bits: gravemarker_A, skull; Quaternius Medieval Village Pack: Hay; Quaternius Modular Weapons Pack: Scythe | 3 |
| `scythe` | Quaternius Modular Weapons Pack: Scythe | 2 |
| `shovel` | Kenney Graveyard Kit: shovel-dirt | 1 |
| `shrine` | KayKit Halloween Bits: shrine_candles | 2 |
| `silo_house` | Quaternius Farm Buildings (Sept 2018): Silo_House | 1 |
| `skull` | KayKit Halloween Bits: skull | 1 |
| `skull_candle` | KayKit Halloween Bits: skull_candle | 2 |
| `small_barn` | Quaternius Farm Buildings (Sept 2018): SmallBarn | 1 |
| `straw_sheaf` | Quaternius Medieval Village Pack: Hay | 4 |
| `stump` | Quaternius Ultimate Nature Pack: TreeStump | 2 |
| `tall_fence` | Quaternius Farm Buildings (Sept 2018): Fence2 | 72 |
| `tower_windmill` | Quaternius Farm Buildings (Sept 2018): TowerWindmill | 1 |
| `tractor` | Kenney Car Kit: tractor | 1 |
| `tractor_wheel` | Kenney Car Kit: wheel-tractor-back | 1 |
| `water_tower` | Quaternius Farm Buildings (Sept 2018): WaterTower | 1 |
| `well` | Quaternius Farm Buildings (Sept 2018): Well | 1 |
| `wheat_patch_a` | Quaternius Ultimate Nature Pack: Wheat | 19 |
| `wheat_patch_b` | Quaternius Ultimate Nature Pack: Wheat | 17 |
| `windpump` | Quaternius Farm Buildings (Sept 2018): Windmill | 1 |

</details>

## Reference pages

* https://deadbydaylight.wiki.gg/wiki/Coldwind_Farm
* https://deadbydaylight.wiki.gg/wiki/Thompson_House
* https://deadbydaylight.wiki.gg/wiki/Torment_Creek
* https://iota.msp.org/fear-and-hunger-termina-a-descent-into-existential-horror
