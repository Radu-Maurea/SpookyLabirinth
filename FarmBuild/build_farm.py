"""
build_farm.py
Builds /Game/Farm/Lvl_Farm, "Blackroot Farm", from farm_layout.json (made by
gen_farm_layout.py). An editor tool only: it places models and the Blueprints the
game already has. It adds no game logic and nothing in the game depends on it.

  1. Imports the models from _SourceAssets/Farm_Baked, each into its own folder
     /Game/Farm/Models/<model>/ as SM_<model>. Models already imported are skipped.
  2. Imports the painted ground texture and makes M_FarmGround.
  3. Creates (or opens) the level and (re)places every actor the script owns. They
     carry the tag "FarmGen" and live in the "Farm/..." outliner folders. Actors you
     add yourself are left alone, so you can edit by hand and still re-run it.
     Generated actors you moved by hand ARE put back: remove their FarmGen tag first
     to keep your change.
  4. Sets the level's GameMode override to BP_TopDownGameMode and saves.

Only writes into /Game/Farm. Hollow Lane (/Game/Suburb) is not touched.

Run inside the open 5.8 editor: Output Log, switch the dropdown to "Cmd", then
    py "E:/UnrealProject/FarmBuild/build_farm.py"
(use the folder where your copy of the repository is). Lines start with [FarmBuild].
"""
import json
import math
import os
import unreal

# ----------------------------------------------------------------------------- settings
try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = "E:/UnrealProject/FarmBuild"
LAYOUT_FILE = os.path.join(HERE, "farm_layout.json")
ASSETS = os.path.normpath(os.path.join(HERE, "..", "_SourceAssets")).replace("\\", "/")
MODEL_SOURCE = f"{ASSETS}/Farm_Baked"
GROUND_SOURCE = f"{ASSETS}/Farm_Generated/T_FarmGround.jpg"

LEVEL_PATH = "/Game/Farm/Lvl_Farm"
MODELS_DEST = "/Game/Farm/Models"
MATERIALS_DEST = "/Game/Farm/Materials"
GAME_MODE = "/Game/TopDown/Blueprints/BP_TopDownGameMode"
GEN_TAG = "FarmGen"

BLUEPRINTS = {
    "BP_Portal": "/Game/Portal/BP_Portal",
    "BP_PosterSpot": "/Game/Posters/BP_PosterSpot",
    "BP_CandySpot": "/Game/Candy/BP_CandySpot",
    "BP_KeySpawnPoint": "/Game/Keys/BP_KeySpawnPoint",
    "BP_Crow": "/Game/Crows/BP_Crow",
    "BP_Mortimer": "/Game/Mortimer/BP_Mortimer",
    "BP_PumpkinKid": "/Game/PumpkinKid/BP_PumpkinKid",
    "BP_TrickOrTreatDoor": "/Game/TrickOrTreat/BP_TrickOrTreatDoor",
    "BP_WindowEyes": "/Game/Watchers/BP_WindowEyes",
    "BP_FenceSpot": "/Game/Watchers/BP_FenceSpot",
    "BP_FenceFace": "/Game/Watchers/BP_FenceFace",
    "BP_StreetLamp": "/Game/SetPieces/BP_StreetLamp",
    "BP_DarkStreet": "/Game/SetPieces/BP_DarkStreet",
    "BP_SmartMonster": "/Game/MonsterAI/BP_SmartMonster",
}
ACTOR_FOLDERS = {
    "BP_TrickOrTreatDoor": "TrickOrTreat", "BP_WindowEyes": "Watchers", "BP_FenceSpot": "Watchers", "BP_FenceFace": "Watchers",
    "BP_Crow": "Crows", "BP_PosterSpot": "Posters", "BP_CandySpot": "Candy", "BP_KeySpawnPoint": "Keys",
    "BP_StreetLamp": "DarkRoad", "BP_DarkStreet": "DarkRoad",
}

# Probe models used to detect how Interchange maps glTF axes to Unreal axes.
PROBE_X = "axis_probe_x"       # bounds centre offset only along glTF -X
PROBE_Z = "axis_probe_z"       # bounds centre offset only along glTF -Z

# Night look; tweak and re-run (only the generated actors are replaced).
EXPOSURE_BIAS = 0.0            # manual exposure compensation (EV). Higher = brighter.
MOON_LUX = 0.6
MOON_COLOR = unreal.LinearColor(0.58, 0.64, 0.95, 1.0)
SKY_LIGHT_INTENSITY = 1.5
FOG_DENSITY = 0.045            # a little thicker than Hollow Lane
FOG_COLOR = unreal.LinearColor(0.09, 0.08, 0.12, 1.0)
LIGHT_CANDELA_PER_UNIT = 0.3   # layout light "intensity" x this = candela

GLTF_ASSETS_PIPELINE = "/Interchange/Pipelines/DefaultGLTFAssetsPipeline"
GLTF_MATERIAL_PIPELINE = "/Interchange/Pipelines/DefaultGLTFPipeline"

TAG = "[FarmBuild]"
EAL = unreal.EditorAssetLibrary


def log(msg):
    unreal.log(f"{TAG} {msg}")


def warn(msg):
    unreal.log_warning(f"{TAG} {msg}")


def error(msg):
    unreal.log_error(f"{TAG} {msg}")


def try_set(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as exc:
        warn(f"could not set {type(obj).__name__}.{name}: {exc}")
        return False


def mesh_path(model):
    return f"{MODELS_DEST}/{model}/SM_{model}"


# ----------------------------------------------------------------------------- import
def check_source(path):
    """The source files are in Git LFS; without 'git lfs pull' they are small text files."""
    if not os.path.isfile(path):
        raise RuntimeError(f"Source file not found: {path}")
    with open(path, "rb") as f:
        if f.read(20).startswith(b"version https://git"):
            raise RuntimeError(f"{path} was not downloaded from Git LFS. Run 'git lfs pull' in the repository, then try again.")


def static_mesh_stack():
    """Default glTF pipelines, set to: static meshes only, one mesh per file."""
    pipelines = [unreal.load_asset(p) for p in (GLTF_ASSETS_PIPELINE, GLTF_MATERIAL_PIPELINE)]
    if any(p is None for p in pipelines):
        raise RuntimeError("Could not load the default Interchange glTF pipelines")
    assets = pipelines[0]
    mesh = assets.get_editor_property("mesh_pipeline")
    anim = assets.get_editor_property("animation_pipeline")
    wanted = [(mesh, "import_static_meshes", True), (mesh, "import_skeletal_meshes", False),
              (anim, "import_animations", False)]
    behavior = getattr(unreal, "InterchangeCombineStaticMeshesBehavior", None)
    if behavior is not None:
        wanted.append((mesh, "combine_static_meshes_behavior", behavior.ALL))
    else:
        wanted.append((mesh, "combine_static_meshes", True))
    common = None
    try:
        common = assets.get_editor_property("common_meshes_properties")
    except Exception:
        pass
    if common is not None:
        wanted.append((common, "force_all_mesh_as_type", unreal.InterchangeForceMeshType.IFMT_STATIC_MESH))
    original = []
    for obj, name, value in wanted:
        try:
            original.append((obj, name, obj.get_editor_property(name)))
            obj.set_editor_property(name, value)
        except Exception as exc:
            warn(f"pipeline setting {name} not applied: {exc}")
    stack = unreal.InterchangePipelineStackOverride()
    for p in pipelines:
        stack.add_pipeline(p)

    def restore():
        for obj, name, value in original:
            obj.set_editor_property(name, value)
    return stack, restore


def import_models(needed):
    """Imports the missing models; returns {model: StaticMesh}."""
    todo = [m for m in sorted(needed) if not EAL.does_asset_exist(mesh_path(m))]
    for m in todo:
        check_source(f"{MODEL_SOURCE}/{m}.glb")
    log(f"{len(needed)} models used, {len(todo)} to import.")
    if todo:
        stack, restore = static_mesh_stack()
        try:
            with unreal.ScopedSlowTask(len(todo), "Importing farm models...") as task:
                task.make_dialog(True)
                for model in todo:
                    if task.should_cancel():
                        raise RuntimeError("Cancelled")
                    task.enter_progress_frame(1, model)
                    import_one(model, stack)
        finally:
            restore()
        EAL.save_directory(MODELS_DEST, only_if_is_dirty=True, recursive=True)
    meshes = {m: unreal.load_asset(mesh_path(m)) if EAL.does_asset_exist(mesh_path(m)) else None for m in needed}
    missing = [m for m, mesh in meshes.items() if mesh is None]
    if missing:
        raise RuntimeError(f"These models did not import: {', '.join(sorted(missing))}")
    return meshes


def import_one(model, stack):
    dest = f"{MODELS_DEST}/{model}"       # own folder: materials of different models never clash
    if EAL.does_directory_exist(dest):    # leftovers of an earlier failed import of this model
        EAL.delete_directory(dest)
    task = unreal.AssetImportTask()
    for k, v in (("filename", f"{MODEL_SOURCE}/{model}.glb"), ("destination_path", dest), ("automated", True),
                 ("save", False), ("replace_existing", True), ("options", stack)):
        task.set_editor_property(k, v)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths") or [])
    found = [p for p in paths if isinstance(unreal.load_asset(p), unreal.StaticMesh)]
    if len(found) != 1:
        error(f"{model}: expected 1 static mesh, got {len(found)} ({paths})")
        return
    src, dst = found[0].split(".")[0], mesh_path(model)
    if src != dst and not EAL.rename_asset(src, dst):
        error(f"{model}: could not rename {src} -> {dst}")


def setup_collision(meshes, box_models):
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    for model, mesh in meshes.items():
        want = 1 if model in box_models else 0
        if sms.get_simple_collision_count(mesh) == want:
            continue
        sms.remove_collisions(mesh)
        if want:
            sms.add_simple_collisions(mesh, unreal.ScriptingCollisionShapeType.BOX)
        EAL.save_loaded_asset(mesh)


def nearest_filter_textures():
    for path in EAL.list_assets(MODELS_DEST, recursive=True):
        asset = unreal.load_asset(path)
        if isinstance(asset, unreal.Texture2D) and asset.get_editor_property("filter") != unreal.TextureFilter.TF_NEAREST:
            asset.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)   # colour-swatch atlases
            EAL.save_loaded_asset(asset)


def ground_material(ground_size):
    """The painted ground, projected straight down from world position (north = up)."""
    tex_path = f"{MATERIALS_DEST}/T_FarmGround"
    check_source(GROUND_SOURCE)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    task = unreal.AssetImportTask()           # always re-import, so a repainted ground shows up
    for k, v in (("filename", GROUND_SOURCE), ("destination_path", MATERIALS_DEST), ("destination_name", "T_FarmGround"),
                 ("automated", True), ("save", True), ("replace_existing", True)):
        task.set_editor_property(k, v)
    tools.import_asset_tasks([task])
    tex = unreal.load_asset(tex_path)
    if tex is None:
        raise RuntimeError("The ground texture did not import")
    path = f"{MATERIALS_DEST}/M_FarmGround"
    if EAL.does_asset_exist(path):
        return unreal.load_asset(path)
    mel = unreal.MaterialEditingLibrary
    mat = tools.create_asset("M_FarmGround", MATERIALS_DEST, unreal.Material, unreal.MaterialFactoryNew())
    node = lambda cls, x, y: mel.create_material_expression(mat, cls, x, y)

    def link(a, b, pin):
        if not mel.connect_material_expressions(a, "", b, pin):
            warn(f"M_FarmGround: could not connect a node to '{pin}'; connect it by hand in the material")
    pos = node(unreal.MaterialExpressionWorldPosition, -1100, 0)
    xy = node(unreal.MaterialExpressionComponentMask, -900, 0)
    for channel, on in (("r", True), ("g", True), ("b", False), ("a", False)):
        xy.set_editor_property(channel, on)
    size = node(unreal.MaterialExpressionDivide, -700, 0)
    size.set_editor_property("const_b", ground_size * 100.0)
    centre = node(unreal.MaterialExpressionAdd, -500, 0)
    centre.set_editor_property("const_b", 0.5)
    sample = node(unreal.MaterialExpressionTextureSample, -300, 0)
    sample.set_editor_property("texture", tex)
    rough = node(unreal.MaterialExpressionConstant, -300, 300)
    rough.set_editor_property("r", 0.95)
    link(pos, xy, "")
    link(xy, size, "A")
    link(size, centre, "A")
    link(centre, sample, "UVs")
    mel.connect_material_property(sample, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    return mat


# ----------------------------------------------------------------------------- axes
class Axes:
    """glTF (metres, Y up, ground X/Z) -> Unreal (cm, Z up), detected from probe meshes."""

    def __init__(self, mesh_x, mesh_z):
        self.ax = self._axis(mesh_x, -1.0)
        self.az = self._axis(mesh_z, -1.0)
        text = (f"glTF +X -> UE {'XY'[self.ax[0]]}{'+' if self.ax[1] > 0 else '-'}, "
                f"glTF +Z -> UE {'XY'[self.az[0]]}{'+' if self.az[1] > 0 else '-'}")
        # The gameplay yaws, the ground texture and the camera all rely on this mapping.
        if (self.ax, self.az) != ((0, 1.0), (1, 1.0)):
            raise RuntimeError(f"Unexpected import axes ({text}); expected X+ and Y+ like in Hollow Lane")
        log(text)

    @staticmethod
    def _axis(mesh, gltf_sign):
        box = mesh.get_bounding_box()
        c = [(box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2]
        k = 0 if abs(c[0]) > abs(c[1]) else 1
        return k, (1.0 if c[k] > 0 else -1.0) * gltf_sign


def location(x, z, y=0.0):
    return unreal.Vector(x * 100.0, z * 100.0, y * 100.0)


# ----------------------------------------------------------------------------- level
class Placer:
    def __init__(self):
        self.actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        self.count = 0

    def tag(self, actor, folder, label=None):
        actor.set_editor_property("tags", [unreal.Name(GEN_TAG)])
        actor.set_folder_path(f"Farm/{folder}")
        if label:
            actor.set_actor_label(label)
        self.count += 1
        return actor

    def mesh(self, mesh, it):
        s = it["s"] if isinstance(it["s"], list) else [it["s"]] * 3
        actor = self.actors.spawn_actor_from_object(mesh, location(it["x"], it["z"], it["y"]), unreal.Rotator(0.0, 0.0, -it["rot"]))
        actor.set_actor_scale3d(unreal.Vector(s[0], s[2], s[1]))
        comp = actor.static_mesh_component
        comp.set_mobility(unreal.ComponentMobility.STATIC)
        if it["col"] != "box":
            comp.set_collision_profile_name("NoCollision")
            comp.set_editor_property("can_ever_affect_navigation", False)
        return self.tag(actor, it["folder"])

    def invisible(self, shape, x, z, sx, sz, h):
        actor = self.actors.spawn_actor_from_object(unreal.load_asset(f"/Engine/BasicShapes/{shape}"), location(x, z, h / 2),
                                                    unreal.Rotator(0.0, 0.0, 0.0))
        actor.set_actor_scale3d(unreal.Vector(sx, sz, h))
        comp = actor.static_mesh_component
        comp.set_editor_property("visible", False)
        comp.set_editor_property("cast_shadow", False)
        comp.set_collision_profile_name("BlockAll")
        return self.tag(actor, "Collision")

    def spawn(self, cls, x, z, y=0.0, yaw=0.0, folder="Gameplay", label=None):
        actor = self.actors.spawn_actor_from_class(cls, location(x, z, y), unreal.Rotator(0.0, 0.0, yaw))
        if actor is None:
            raise RuntimeError(f"Could not place {label or cls}")
        return self.tag(actor, folder, label)


def open_or_create_level():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL_PATH):
        if not les.load_level(LEVEL_PATH):
            raise RuntimeError(f"Could not open {LEVEL_PATH}")
        log(f"Opened {LEVEL_PATH}")
    else:
        try:
            ok = les.new_level(LEVEL_PATH, False)
        except TypeError:
            ok = les.new_level(LEVEL_PATH)
        if not ok:
            raise RuntimeError(f"Could not create {LEVEL_PATH}. Save or close the open level first.")
        log(f"Created {LEVEL_PATH}")
    # everything after this deletes and places actors: make sure it is the farm that is open
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if world.get_name() != LEVEL_PATH.rsplit("/", 1)[1]:
        raise RuntimeError(f"The open level is {world.get_name()}, not the farm. Nothing was placed.")
    return les, world


def clear_generated():
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    old = [a for a in sub.get_all_level_actors() if unreal.Name(GEN_TAG) in list(a.get_editor_property("tags"))]
    if old:
        sub.destroy_actors(old)
        log(f"Removed {len(old)} previously generated actors")


def lights_and_atmosphere(P, layout):
    moon = P.spawn(unreal.DirectionalLight, 0, 0, 30, folder="Lighting", label="Moon")
    moon.set_actor_rotation(unreal.Rotator(0.0, -38.0, 35.0), False)      # same moon as Hollow Lane
    mc = moon.light_component
    mc.set_mobility(unreal.ComponentMobility.MOVABLE)
    mc.set_intensity(MOON_LUX)
    mc.set_light_color(MOON_COLOR)
    try_set(mc, "atmosphere_sun_light", True)
    P.spawn(unreal.SkyAtmosphere, 0, 0, 0, folder="Lighting")
    sc = P.spawn(unreal.SkyLight, 0, 0, 20, folder="Lighting").light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    try_set(sc, "real_time_capture", True)
    sc.set_intensity(SKY_LIGHT_INTENSITY)
    fog = P.spawn(unreal.ExponentialHeightFog, 0, 0, 0, folder="Lighting")
    fc = fog.component if hasattr(fog, "component") else fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    try_set(fc, "fog_density", FOG_DENSITY)
    try_set(fc, "fog_inscattering_luminance", FOG_COLOR)
    try_set(fc, "fog_height_falloff", 0.6)
    pp = P.spawn(unreal.PostProcessVolume, 0, 0, 0, folder="Lighting")
    pp.set_editor_property("unbound", True)
    st = pp.get_editor_property("settings")
    for name, value in (("override_auto_exposure_method", True),
                        ("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL),
                        ("override_auto_exposure_apply_physical_camera_exposure", True),
                        ("auto_exposure_apply_physical_camera_exposure", False),
                        ("override_auto_exposure_bias", True), ("auto_exposure_bias", EXPOSURE_BIAS),
                        ("override_vignette_intensity", True), ("vignette_intensity", 0.75),
                        ("override_color_saturation", True), ("color_saturation", unreal.Vector4(0.9, 0.85, 0.92, 1.0))):
        try:
            st.set_editor_property(name, value)
        except Exception as exc:
            warn(f"post process {name}: {exc}")
    pp.set_editor_property("settings", st)
    for l in layout["lights"]:
        c = P.spawn(unreal.PointLight, l["x"], l["z"], l["y"], folder=f"Lighting/{l['kind']}").point_light_component
        c.set_mobility(unreal.ComponentMobility.MOVABLE)
        try_set(c, "intensity_units", unreal.LightUnits.CANDELAS)
        c.set_intensity(l["intensity"] * LIGHT_CANDELA_PER_UNIT)
        c.set_light_color(unreal.LinearColor(l["color"][0], l["color"][1], l["color"][2], 1.0))
        c.set_attenuation_radius(l["radius"])
        c.set_editor_property("cast_shadows", l["kind"] in ("fire", "ritual"))
        try_set(c, "source_radius", 8.0)


def navigation(P, size):
    nav = P.spawn(unreal.NavMeshBoundsVolume, 0, 0, 2.0)
    nav.set_actor_scale3d(unreal.Vector(size * 100 / 200, size * 100 / 200, 1000 / 200))
    _, extent = nav.get_actor_bounds(False)
    if extent.x < size * 100 / 4:
        warn("NavMeshBoundsVolume has no usable brush; scale it to cover the map "
             f"({size:.0f} m square), then Build > Build Paths.")
    # Dynamic: the navmesh is generated at Play even if Build > Build Paths was never run.
    existing = [a for a in P.actors.get_all_level_actors() if isinstance(a, unreal.RecastNavMesh)]
    data = existing[0] if existing else P.spawn(unreal.RecastNavMesh, 0, 0, 0, label="RecastNavMesh-Default")
    gen = getattr(unreal, "RuntimeGenerationType", None)
    if gen is not None:
        try_set(data, "runtime_generation", gen.DYNAMIC)


def load_blueprints(layout):
    classes = {}
    for bp in sorted({a["bp"] for a in layout["actors"]}):
        path = BLUEPRINTS[bp]
        classes[bp] = EAL.load_blueprint_class(path) if EAL.does_asset_exist(path) else None
        if classes[bp] is None:
            raise RuntimeError(f"{path} not found; is this the 5.8 project?")
    return classes


def gameplay(P, layout, classes):
    s = layout["player_start"]
    P.spawn(unreal.PlayerStart, s["x"], s["z"], s["y"], s["yaw"], label="PlayerStart")
    placed = {}
    for a in layout["actors"]:
        actor = P.spawn(classes[a["bp"]], a["x"], a["z"], a["y"], a["yaw"],
                        folder="Gameplay/" + ACTOR_FOLDERS.get(a["bp"], "Characters"), label=a["label"])
        if a["s"] != 1.0:
            actor.set_actor_scale3d(unreal.Vector(a["s"], a["s"], a["s"]))
        placed[a["label"]] = actor
    for a in layout["actors"]:                 # after all exist: settings may point at other actors
        for name, value in a["props"].items():
            if name == "Lamps":
                value = [placed[v] for v in value]
            elif isinstance(value, list):
                value = unreal.Vector(*value)
            try_set(placed[a["label"]], name, value)


def build(layout):
    needed = {it["model"] for it in layout["items"]} | {PROBE_X, PROBE_Z}
    classes = load_blueprints(layout)
    meshes = import_models(needed)
    setup_collision(meshes, {it["model"] for it in layout["items"] if it["col"] == "box"})
    nearest_filter_textures()
    Axes(meshes[PROBE_X], meshes[PROBE_Z])
    ground = ground_material(layout["ground_size"])

    les, world = open_or_create_level()
    clear_generated()
    P = Placer()
    size = layout["ground_size"]
    g = P.actors.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Cube"), location(0, 0, -0.25), unreal.Rotator(0.0, 0.0, 0.0))
    g.set_actor_scale3d(unreal.Vector(size, size, 0.5))
    g.static_mesh_component.set_material(0, ground)
    P.tag(g, "Ground", "Ground")

    with unreal.ScopedSlowTask(len(layout["items"]), "Placing Blackroot Farm...") as task:
        task.make_dialog(True)
        for it in layout["items"]:
            if task.should_cancel():
                raise RuntimeError("Cancelled")
            task.enter_progress_frame(1)
            P.mesh(meshes[it["model"]], it)
    for w in layout["walls"]:
        P.invisible("Cube", w["x"], w["z"], w["w"], w["d"], w["h"])
    for c in layout["colliders"]:
        P.invisible("Cylinder", c["x"], c["z"], c["r"] * 2, c["r"] * 2, c["h"])
    lights_and_atmosphere(P, layout)
    gameplay(P, layout, classes)
    navigation(P, layout["size"])
    gm = EAL.load_blueprint_class(GAME_MODE) if EAL.does_asset_exist(GAME_MODE) else None
    if gm:
        world.get_world_settings().set_editor_property("default_game_mode", gm)
    else:
        warn(f"{GAME_MODE} not found; GameMode override not set")
    log(f"Placed {P.count} actors.")
    try:
        unreal.SystemLibrary.execute_console_command(world, "RebuildNavigation")
    except Exception as exc:
        warn(f"navigation rebuild not started ({exc}); use Build > Build Paths")
    if les.save_current_level():
        log(f"Saved {LEVEL_PATH}. Done.")
    else:
        error(f"{LEVEL_PATH} was built but could not be saved; save it with Ctrl+S.")


def main():
    if not os.path.isfile(LAYOUT_FILE):
        error(f"Layout not found: {LAYOUT_FILE} (run gen_farm_layout.py)")
        return
    with open(LAYOUT_FILE) as f:
        layout = json.load(f)
    log(f"Layout '{layout['name']}' seed {layout['seed']}: {len(layout['items'])} models")
    try:
        build(layout)
    except Exception as exc:
        error(f"Failed: {exc}")
        raise


main()
