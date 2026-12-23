# Hollow Lane: Halloween suburb maze

A small autumn suburb, laid out as a maze for the top-down camera. It has
16 houses decorated for Halloween, jack-o'-lanterns with lights, fall trees,
closed streets and dead ends, and a graveyard in the middle that is the goal.

![top view](preview_top.png)

| Maze (debug view) | Street level |
|---|---|
| ![maze](preview_maze.png) | ![street](preview_street.png) |

In the maze view, magenta shows the invisible collision walls, green is the
player start, yellow is the goal (the crypt door), and red marks the
pumpkin-monster spawns. These previews were rendered from the same layout file
with three.js, not in Unreal, so the lighting is only approximate.

## Build the level

1. Open the project in the Unreal Editor.
2. Open the Output Log, set its input dropdown to **Cmd**, and run:
   ```
   py "E:/UnrealProject/ScareLabirint/SuburbBuild/build_suburb.py"
   ```
   The first run imports about 120 models, which takes a few minutes. Every log
   line starts with `[SuburbBuild]`.
3. Open `/Game/Suburb/Lvl_Suburb`. The script sets the level's GameMode override
   to `BP_TopDownGameMode`. If the click-to-move or the monsters don't move, run
   **Build > Build Paths** once and save.

You can run the script again at any time. It only deletes and re-creates the
actors tagged `SuburbGen` (outliner folders `Suburb/...`), so anything you add to
the level by hand is kept. It only writes into `/Game/Suburb`.

## Change the map

* `gen_layout.py` writes `suburb_layout.json`. Run it with plain Python 3, then
  run `build_suburb.py` again in the editor.
  * `python gen_layout.py --seed 7` rolls a different maze and different
    decorations.
  * `T` (tile size), `SCALE` (model sizes), `HOUSE_TEX` (roof colours) and the
    `decor_*` functions are at the top of the file.
* Brightness and mood are set by the constants at the top of `build_suburb.py`:
  `EXPOSURE_BIAS`, `MOON_LUX`, `SKY_LIGHT_INTENSITY`, `FOG_DENSITY`,
  `LIGHT_CANDELA_PER_UNIT` and `GROUND_COLOR`.

## What's where in the level

| Outliner folder | Contents |
|---|---|
| Suburb/Streets | road tiles, street lights, road-work barriers |
| Suburb/Houses | houses, fences, paths, driveways, planters |
| Suburb/Halloween | pumpkins, gravestones, ghosts, the graveyard |
| Suburb/Nature, Suburb/Cars | trees, mushrooms, parked and crashed cars |
| Suburb/Collision | invisible walls and tree-trunk cylinders (they block movement and cut the navmesh) |
| Suburb/Lighting | moon, sky, fog, post process (fixed exposure), all point lights |
| Suburb/Gameplay | PlayerStart, NavMeshBoundsVolume, 2 x BP_PumpkinMonster, `Goal_CryptDoor` TriggerBox (tag `SuburbGoal`) |

The goal trigger has no logic attached. Hook it up in a Blueprint, for example
"on overlap with the player, you win".

## Assets (all CC0)

All models are by Kenney (www.kenney.nl), CC0 1.0. The files are in
`_SourceAssets/Kenney`, and each pack keeps its `License.txt`.

* City Kit (Suburban)
* City Kit (Roads)
* Graveyard Kit
* Car Kit
* Nature Kit

The Nature Kit .glb files were changed in one way: `metallicFactor` is set to 0
in every material. The pack ships them fully metallic, which renders the trees
as dark metal.
