"""
build_suburb.py
Builds /Game/Suburb/Lvl_Suburb, "Hollow Lane": a small Halloween suburb laid
out as a maze, for the top-down camera. It reads suburb_layout.json (made by
gen_layout.py, next to this file) and:

  1. Imports the Kenney CC0 models the layout uses (glb) from
     _SourceAssets/Kenney/<Kit> into /Game/Suburb/Kenney/<Kit>, one static mesh
     per model, named SM_<model>. Models already imported are skipped.
     Meshes placed with collision get one simple box collision; the rest none.
     The suburban house textures "variation-b" (brick/orange roofs) and
     "variation-c" (slate roofs) become material instances used on the houses.
  2. Creates the level (or opens it, if it exists) and (re)places every actor
     the script owns: all of them carry the tag "SuburbGen" and live in the
     "Suburb/..." outliner folders. Actors you add yourself are left alone, so
     you can edit the map by hand and still re-run the script.
     Places: models, invisible collision walls (block-midline fences, closed
     streets, map border) and tree-trunk cylinders, point lights in the
     jack-o'-lanterns / lanterns / street lights, a moonlit night (moon,
     sky atmosphere, sky light, fog, fixed exposure), a ground slab, a
     NavMeshBoundsVolume, a PlayerStart, two BP_PumpkinMonster, and a
     TriggerBox tagged "SuburbGoal" at the graveyard crypt door.
  3. Sets the level's GameMode override to BP_TopDownGameMode and saves.

Only writes into /Game/Suburb. Nothing else in the project is modified.

Run inside the open editor (recommended): Output Log, dropdown "Cmd":
    py "E:/UnrealProject/ScareLabirint/SuburbBuild/build_suburb.py"
Every line this script logs starts with [SuburbBuild].
"""
import json
import math
import os
import unreal

# ----------------------------------------------------------------------------- settings
try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    HERE = "E:/UnrealProject/ScareLabirint/SuburbBuild"
LAYOUT_FILE = os.path.join(HERE, "suburb_layout.json")
SOURCE_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "_SourceAssets", "Kenney")).replace("\\", "/")

KIT_SOURCE = {   # kit -> folder with the .glb files (relative to SOURCE_ROOT)
    "suburban": "City_Kit_Suburban/GLB format",
    "roads": "City_Kit_Roads/GLB format",
    "graveyard": "Graveyard_Kit/GLB format",
    "car": "Car_Kit/GLB format",
    "nature": "Nature_Kit/GLTF format",
}
KIT_DEST = {
    "suburban": "/Game/Suburb/Kenney/Suburban",
    "roads": "/Game/Suburb/Kenney/Roads",
    "graveyard": "/Game/Suburb/Kenney/Graveyard",
    "car": "/Game/Suburb/Kenney/Cars",
    "nature": "/Game/Suburb/Kenney/Nature",
}
VARIATION_TEXTURES = "City_Kit_Suburban/Textures"   # variation-b.png, variation-c.png
LEVEL_PATH = "/Game/Suburb/Lvl_Suburb"
MATERIALS_DEST = "/Game/Suburb/Materials"
GAME_MODE = "/Game/TopDown/Blueprints/BP_TopDownGameMode"
MONSTER_BP = "/Game/Characters/PumpkinMonster/Pumpkin_Monster_03/BP_PumpkinMonster"
GEN_TAG = "SuburbGen"

# Probe models used to detect how Interchange maps glTF axes to Unreal axes.
PROBE_X = ("roads", "sign-highway")     # bounds centre offset only along glTF -X
PROBE_Z = ("graveyard", "iron-fence")   # bounds centre offset only along glTF -Z

# Night look; tweak and re-run (only the generated actors are replaced).
EXPOSURE_BIAS = 0.0            # manual exposure compensation (EV). Higher = brighter.
MOON_LUX = 0.6                 # directional "moon" light
MOON_COLOR = unreal.LinearColor(0.55, 0.62, 1.0, 1.0)
SKY_LIGHT_INTENSITY = 1.5
FOG_DENSITY = 0.035
FOG_COLOR = unreal.LinearColor(0.10, 0.07, 0.16, 1.0)
LIGHT_CANDELA_PER_UNIT = 0.3   # layout light "intensity" x this = candela
GROUND_COLOR = unreal.LinearColor(0.075, 0.085, 0.03, 1.0)   # autumn lawn (linear)

GLTF_ASSETS_PIPELINE = "/Interchange/Pipelines/DefaultGLTFAssetsPipeline"
GLTF_MATERIAL_PIPELINE = "/Interchange/Pipelines/DefaultGLTFPipeline"

TAG = "[SuburbBuild]"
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
    except Exception as exc:   # property missing in this engine version
        warn(f"could not set {type(obj).__name__}.{name}: {exc}")
        return False


def mesh_name(model):
    return "SM_" + model.replace("-", "_")


def mesh_path(kit, model):
    return f"{KIT_DEST[kit]}/{mesh_name(model)}"


# ----------------------------------------------------------------------------- import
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
    # UE 5.8+ replaced the bool combine_static_meshes with an enum; multi-part
    # models (cars, ghosts, coffins...) must be merged into one mesh.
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
    """needed: {(kit, model)}. Imports the missing ones; returns {(kit, model): StaticMesh}."""
    todo = [(k, m) for (k, m) in sorted(needed) if not EAL.does_asset_exist(mesh_path(k, m))]
    missing_src = [f"{SOURCE_ROOT}/{KIT_SOURCE[k]}/{m}.glb" for k, m in todo
                   if not os.path.isfile(f"{SOURCE_ROOT}/{KIT_SOURCE[k]}/{m}.glb")]
    if missing_src:
        for f in missing_src:
            error(f"Source file not found: {f}")
        raise RuntimeError("Missing source models; see the errors above.")
    log(f"{len(needed)} models used, {len(todo)} to import.")
    if todo:
        stack, restore = static_mesh_stack()
        try:
            with unreal.ScopedSlowTask(len(todo), "Importing Kenney models...") as task:
                task.make_dialog(True)
                for kit, model in todo:
                    if task.should_cancel():
                        raise RuntimeError("Cancelled")
                    task.enter_progress_frame(1, f"{kit}/{model}")
                    import_one(kit, model, stack)
        finally:
            restore()
        for dest in KIT_DEST.values():
            if EAL.does_directory_exist(dest):
                EAL.save_directory(dest, only_if_is_dirty=True, recursive=True)
    meshes = {}
    for kit, model in needed:
        m = unreal.load_asset(mesh_path(kit, model))
        if m is None:
            error(f"Missing mesh {mesh_path(kit, model)}")
        meshes[(kit, model)] = m
    return meshes


def import_one(kit, model, stack):
    # Leftover loose parts from an earlier failed import of this model.
    leftover = f"{KIT_DEST[kit]}/{model}"
    if EAL.does_directory_exist(leftover):
        EAL.delete_directory(leftover)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", f"{SOURCE_ROOT}/{KIT_SOURCE[kit]}/{model}.glb")
    task.set_editor_property("destination_path", KIT_DEST[kit])
    task.set_editor_property("automated", True)
    task.set_editor_property("save", False)
    # Only ever replaces assets in our own /Game/Suburb/Kenney/<Kit> folder: the
    # kit's shared "colormap" material/texture are re-created identically.
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("options", stack)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths") or [])
    meshes = [p for p in paths if isinstance(unreal.load_asset(p), unreal.StaticMesh)]
    if len(meshes) != 1:
        error(f"{kit}/{model}: expected 1 static mesh, got {len(meshes)} ({paths})")
        return
    src = meshes[0].split(".")[0]
    dst = mesh_path(kit, model)
    if src != dst and not EAL.rename_asset(src, dst):
        error(f"{kit}/{model}: could not rename {src} -> {dst}")


def setup_collision(meshes, box_models):
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    for key, mesh in meshes.items():
        if mesh is None:
            continue
        want_box = key in box_models
        has = sms.get_simple_collision_count(mesh)
        if want_box and has == 1:
            continue
        if not want_box and has == 0:
            continue
        sms.remove_collisions(mesh)
        if want_box:
            sms.add_simple_collisions(mesh, unreal.ScriptingCollisionShapeType.BOX)
        EAL.save_loaded_asset(mesh)


def nearest_filter_textures():
    for dest in KIT_DEST.values():
        if not EAL.does_directory_exist(dest):
            continue
        for path in EAL.list_assets(dest, recursive=True):
            asset = unreal.load_asset(path)
            if isinstance(asset, unreal.Texture2D) and asset.get_editor_property("filter") != unreal.TextureFilter.TF_NEAREST:
                asset.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)   # Kenney colour-swatch atlases
                EAL.save_loaded_asset(asset)


def house_variation_materials(meshes):
    """{'b': {base_material: variant_MI}, 'c': ...}: copies of the suburban kit's
    material(s) with the colormap texture swapped for variation-b / -c."""
    out = {}
    tex_dest = f"{KIT_DEST['suburban']}/Variations"
    houses = [m for (k, name), m in meshes.items() if k == "suburban" and name.startswith("building-type") and m]
    bases = []
    for mesh in houses:
        for i in range(len(mesh.get_editor_property("static_materials"))):
            mat = mesh.get_material(i)
            if mat is not None and mat not in bases:
                bases.append(mat)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    for var in ("b", "c"):
        tex_path = f"{tex_dest}/T_Suburban_Variation_{var.upper()}"
        if not EAL.does_asset_exist(tex_path):
            src = f"{SOURCE_ROOT}/{VARIATION_TEXTURES}/variation-{var}.png"
            task = unreal.AssetImportTask()
            for k, v in (("filename", src), ("destination_path", tex_dest), ("destination_name", f"T_Suburban_Variation_{var.upper()}"),
                         ("automated", True), ("save", True), ("replace_existing", True)):
                task.set_editor_property(k, v)
            tools.import_asset_tasks([task])
        tex = unreal.load_asset(tex_path)
        if tex is None:
            warn(f"variation texture {var} not imported; houses keep the default look")
            continue
        if tex.get_editor_property("filter") != unreal.TextureFilter.TF_NEAREST:
            tex.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
            EAL.save_loaded_asset(tex)
        out[var] = {}
        for n, base in enumerate(bases):
            # the texture parameter that currently holds a texture = the colormap
            params = [p for p in mel.get_texture_parameter_names(base)
                      if isinstance(base, unreal.MaterialInstance)
                      and mel.get_material_instance_texture_parameter_value(base, p) is not None]
            if not params:
                warn(f"{base.get_name()}: no texture parameter found; variation {var} skipped for it")
                continue
            mi_name = f"MI_Suburban_Variation_{var.upper()}_{n}"
            mi_path = f"{tex_dest}/{mi_name}"
            mi = unreal.load_asset(mi_path) if EAL.does_asset_exist(mi_path) else \
                tools.create_asset(mi_name, tex_dest, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(mi, base)
            for p in params:
                mel.set_material_instance_texture_parameter_value(mi, p, tex)
            mel.update_material_instance(mi)
            EAL.save_loaded_asset(mi)
            out[var][base.get_path_name()] = mi
    return out


def ground_material():
    path = f"{MATERIALS_DEST}/M_SuburbGround"
    if EAL.does_asset_exist(path):
        return unreal.load_asset(path)
    mel = unreal.MaterialEditingLibrary
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_SuburbGround", MATERIALS_DEST, unreal.Material, unreal.MaterialFactoryNew())
    color = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, 0)
    color.set_editor_property("constant", GROUND_COLOR)
    mel.connect_material_property(color, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 200)
    rough.set_editor_property("r", 0.95)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    return mat


# ----------------------------------------------------------------------------- axes
class Axes:
    """glTF (metres, Y up, ground X/Z) -> Unreal (cm, Z up), detected from probe meshes."""

    def __init__(self, mesh_x, mesh_z):
        self.ax = self._axis(mesh_x, -1.0)   # glTF +X -> (UE axis index, sign)
        self.az = self._axis(mesh_z, -1.0)   # glTF +Z -> (UE axis index, sign)
        if self.ax[0] == self.az[0]:
            raise RuntimeError(f"Axis detection failed: glTF X and Z both map to UE axis {self.ax[0]}")
        log(f"glTF +X -> UE {'XY'[self.ax[0]]}{'+' if self.ax[1] > 0 else '-'}, "
            f"glTF +Z -> UE {'XY'[self.az[0]]}{'+' if self.az[1] > 0 else '-'}")

    @staticmethod
    def _axis(mesh, gltf_sign):
        box = mesh.get_bounding_box()
        c = [(box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2]
        k = 0 if abs(c[0]) > abs(c[1]) else 1
        return k, (1.0 if c[k] > 0 else -1.0) * gltf_sign

    def vec2(self, x, z):
        out = [0.0, 0.0]
        out[self.ax[0]] += self.ax[1] * x
        out[self.az[0]] += self.az[1] * z
        return out

    def location(self, x, z, y=0.0):
        u = self.vec2(x, z)
        return unreal.Vector(u[0] * 100.0, u[1] * 100.0, y * 100.0)

    def yaw(self, rot_deg):
        a = math.radians(rot_deg)
        ex = self.vec2(1.0, 0.0)
        rx = self.vec2(math.cos(a), -math.sin(a))      # glTF rotation about +Y applied to +X
        return math.degrees(math.atan2(rx[1], rx[0]) - math.atan2(ex[1], ex[0]))

    def scale(self, s):
        if not isinstance(s, (list, tuple)):
            return unreal.Vector(s, s, s)
        v = [1.0, 1.0, 1.0]
        v[self.ax[0]] = s[0]
        v[self.az[0]] = s[2]
        v[2] = s[1]
        return unreal.Vector(*v)


# ----------------------------------------------------------------------------- level
FOLDERS = {"suburban": "Suburb/Houses", "roads": "Suburb/Streets", "graveyard": "Suburb/Halloween",
           "car": "Suburb/Cars", "nature": "Suburb/Nature"}


class Placer:
    def __init__(self, axes):
        self.axes = axes
        self.actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        self.count = 0

    def tag(self, actor, folder):
        actor.set_editor_property("tags", [unreal.Name(GEN_TAG)])
        actor.set_folder_path(folder)
        self.count += 1
        return actor

    def mesh(self, mesh, x, z, rot=0.0, s=1.0, y=0.0, folder="Suburb", collide=True, label=None):
        loc = self.axes.location(x, z, y)
        actor = self.actors.spawn_actor_from_object(mesh, loc, unreal.Rotator(0.0, 0.0, self.axes.yaw(rot)))
        if actor is None:
            return None
        actor.set_actor_scale3d(self.axes.scale(s))
        comp = actor.static_mesh_component
        comp.set_mobility(unreal.ComponentMobility.STATIC)
        if not collide:
            comp.set_collision_profile_name("NoCollision")
            comp.set_editor_property("can_ever_affect_navigation", False)
        if label:
            actor.set_actor_label(label)
        return self.tag(actor, folder)

    def invisible(self, shape, x, z, size_m, height_m, folder):
        """Invisible blocker (still collides and cuts the navmesh). shape: Cube/Cylinder."""
        mesh = unreal.load_asset(f"/Engine/BasicShapes/{shape}")
        loc = self.axes.location(x, z, height_m / 2)
        actor = self.actors.spawn_actor_from_object(mesh, loc, unreal.Rotator(0, 0, 0))
        sx, sz = size_m
        u = self.axes.vec2(1, 0)
        ux = abs(u[0]) > 0.5      # glTF X runs along UE X
        actor.set_actor_scale3d(unreal.Vector((sx if ux else sz), (sz if ux else sx), height_m))
        comp = actor.static_mesh_component
        comp.set_editor_property("visible", False)
        comp.set_editor_property("cast_shadow", False)
        comp.set_collision_profile_name("BlockAll")
        return self.tag(actor, folder)

    def spawn_class(self, cls, x, z, y=0.0, rot=0.0, folder="Suburb"):
        actor = self.actors.spawn_actor_from_class(cls, self.axes.location(x, z, y),
                                                   unreal.Rotator(0.0, 0.0, self.axes.yaw(rot)))
        return self.tag(actor, folder) if actor else None


def open_or_create_level():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL_PATH):
        if not les.load_level(LEVEL_PATH):
            raise RuntimeError(f"Could not open {LEVEL_PATH}")
        log(f"Opened {LEVEL_PATH}")
    else:
        try:
            ok = les.new_level(LEVEL_PATH, False)      # UE 5.4+: (path, is_partitioned_world)
        except TypeError:
            ok = les.new_level(LEVEL_PATH)
        if not ok:
            raise RuntimeError(f"Could not create {LEVEL_PATH}")
        log(f"Created {LEVEL_PATH}")
    return les


def clear_generated():
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    old = [a for a in sub.get_all_level_actors() if unreal.Name(GEN_TAG) in list(a.get_editor_property("tags"))]
    if old:
        sub.destroy_actors(old)
        log(f"Removed {len(old)} previously generated actors")


def lights_and_atmosphere(P, layout):
    # moon
    moon = P.spawn_class(unreal.DirectionalLight, 0, 0, 30, folder="Suburb/Lighting")
    moon.set_actor_rotation(unreal.Rotator(0.0, -38.0, 35.0), False)
    mc = moon.light_component
    mc.set_mobility(unreal.ComponentMobility.MOVABLE)
    mc.set_intensity(MOON_LUX)
    mc.set_light_color(MOON_COLOR)
    try_set(mc, "atmosphere_sun_light", True)
    moon.set_actor_label("Moon")
    sky = P.spawn_class(unreal.SkyAtmosphere, 0, 0, 0, folder="Suburb/Lighting")
    skylight = P.spawn_class(unreal.SkyLight, 0, 0, 20, folder="Suburb/Lighting")
    sc = skylight.light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    try_set(sc, "real_time_capture", True)
    sc.set_intensity(SKY_LIGHT_INTENSITY)
    fog = P.spawn_class(unreal.ExponentialHeightFog, 0, 0, 0, folder="Suburb/Lighting")
    fc = fog.component if hasattr(fog, "component") else fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    try_set(fc, "fog_density", FOG_DENSITY)
    try_set(fc, "fog_inscattering_luminance", FOG_COLOR)
    try_set(fc, "fog_inscattering_color", FOG_COLOR)
    try_set(fc, "fog_height_falloff", 0.6)
    # fixed exposure so the night stays dark (no auto eye adaptation)
    pp = P.spawn_class(unreal.PostProcessVolume, 0, 0, 0, folder="Suburb/Lighting")
    pp.set_editor_property("unbound", True)
    st = pp.get_editor_property("settings")
    for name, value in (("override_auto_exposure_method", True),
                        ("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL),
                        ("override_auto_exposure_apply_physical_camera_exposure", True),
                        ("auto_exposure_apply_physical_camera_exposure", False),
                        ("override_auto_exposure_bias", True), ("auto_exposure_bias", EXPOSURE_BIAS),
                        ("override_vignette_intensity", True), ("vignette_intensity", 0.7),
                        ("override_color_saturation", True), ("color_saturation", unreal.Vector4(0.9, 0.85, 1.0, 1.0))):
        try:
            st.set_editor_property(name, value)
        except Exception as exc:
            warn(f"post process {name}: {exc}")
    pp.set_editor_property("settings", st)

    for l in layout["lights"]:
        a = P.spawn_class(unreal.PointLight, l["x"], l["z"], l["y"], folder=f"Suburb/Lighting/{l['kind']}")
        c = a.point_light_component
        c.set_mobility(unreal.ComponentMobility.MOVABLE)
        try_set(c, "intensity_units", unreal.LightUnits.CANDELAS)
        c.set_intensity(l["intensity"] * LIGHT_CANDELA_PER_UNIT)
        c.set_light_color(unreal.LinearColor(l["color"][0], l["color"][1], l["color"][2], 1.0))
        c.set_attenuation_radius(l["radius"])
        c.set_editor_property("cast_shadows", l["kind"] in ("street", "fire"))
        try_set(c, "source_radius", 8.0)


def navmesh_data(P):
    """Make sure the level has a RecastNavMesh, set to build itself when play starts.

    Saving the level right after "RebuildNavigation" can leave it with no navmesh
    data at all (AI MoveTo then does nothing). With Dynamic runtime generation the
    navmesh is generated at Play even if Build > Build Paths was never run.
    """
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    existing = [a for a in sub.get_all_level_actors() if isinstance(a, unreal.RecastNavMesh)]
    if existing:
        nav = existing[0]
        log(f"Using existing {nav.get_actor_label()}")
    else:
        nav = P.spawn_class(unreal.RecastNavMesh, 0, 0, 0, folder="Suburb/Gameplay")
        if nav is None:
            warn("could not create a RecastNavMesh; use Build > Build Paths")
            return
        nav.set_actor_label("RecastNavMesh-Default")
        log("Created RecastNavMesh-Default")
    gen = getattr(unreal, "RuntimeGenerationType", None)
    if gen is not None:
        try_set(nav, "runtime_generation", gen.DYNAMIC)


def gameplay(P, layout, axes):
    sp = layout["spots"]
    size = layout["bounds"]["size"]
    ps = sp["player_start"]
    P.spawn_class(unreal.PlayerStart, ps["x"], ps["z"], 1.0, ps.get("rot", 0), folder="Suburb/Gameplay")
    nav = P.spawn_class(unreal.NavMeshBoundsVolume, 0, 0, 2.0, folder="Suburb/Gameplay")
    # the default volume brush is 200 uu; cover the map + 10 m height
    nav.set_actor_scale3d(unreal.Vector(size * 100 / 200, size * 100 / 200, 1000 / 200))
    origin, extent = nav.get_actor_bounds(False)
    if extent.x < size * 100 / 4:
        warn("NavMeshBoundsVolume has no usable brush; scale 'NavMeshBoundsVolume' in Suburb/Gameplay "
             f"to cover the map ({size:.0f} m square), then Build > Build Paths.")
    navmesh_data(P)
    goal = sp["goal"]
    trig = P.spawn_class(unreal.TriggerBox, goal["x"], goal["z"], 1.5, folder="Suburb/Gameplay")
    trig.set_actor_scale3d(unreal.Vector(5.0, 5.0, 3.0))   # TriggerBox is 64 uu; ~3.2 m x 3.2 m x 1.9 m
    trig.set_editor_property("tags", [unreal.Name(GEN_TAG), unreal.Name("SuburbGoal")])
    trig.set_actor_label("Goal_CryptDoor")
    monster = EAL.load_blueprint_class(MONSTER_BP) if EAL.does_asset_exist(MONSTER_BP) else None
    if monster is None:
        warn(f"{MONSTER_BP} not found; no monsters placed")
    else:
        for n, m in enumerate(sp["monsters"]):
            a = P.spawn_class(monster, m["x"], m["z"], 1.2, 0, folder="Suburb/Gameplay")
            if a:
                a.set_actor_label(f"PumpkinMonster_{n + 1}")
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    gm = EAL.load_blueprint_class(GAME_MODE) if EAL.does_asset_exist(GAME_MODE) else None
    if gm:
        world.get_world_settings().set_editor_property("default_game_mode", gm)
        log(f"GameMode override: {GAME_MODE}")
    else:
        warn(f"{GAME_MODE} not found; GameMode override not set")


def build(layout):
    needed = {(it["kit"], it["model"]) for it in layout["items"]} | {PROBE_X, PROBE_Z}
    box_models = {(it["kit"], it["model"]) for it in layout["items"] if it["col"] == "box"}
    meshes = import_models(needed)
    if any(m is None for m in meshes.values()):
        raise RuntimeError("Some models are missing; see the errors above.")
    setup_collision(meshes, box_models)
    nearest_filter_textures()
    variations = house_variation_materials(meshes)
    axes = Axes(meshes[PROBE_X], meshes[PROBE_Z])
    ground = ground_material()

    les = open_or_create_level()
    clear_generated()
    P = Placer(axes)
    size = layout["bounds"]["size"] + 40.0

    g = P.mesh(unreal.load_asset("/Engine/BasicShapes/Cube"), 0, 0, 0, s=1.0, y=-0.25, folder="Suburb", label="Ground")
    g.set_actor_scale3d(unreal.Vector(size, size, 0.5))
    g.static_mesh_component.set_material(0, ground)

    items = layout["items"]
    with unreal.ScopedSlowTask(len(items), "Placing Hollow Lane...") as task:
        task.make_dialog(True)
        for it in items:
            if task.should_cancel():
                raise RuntimeError("Cancelled")
            task.enter_progress_frame(1)
            mesh = meshes[(it["kit"], it["model"])]
            a = P.mesh(mesh, it["x"], it["z"], it["rot"], it["s"], it.get("y", 0.0),
                       folder=FOLDERS[it["kit"]], collide=it["col"] == "box")
            var = it.get("tex")
            if a and var in variations:
                comp = a.static_mesh_component
                for i in range(len(mesh.get_editor_property("static_materials"))):
                    mi = variations[var].get(mesh.get_material(i).get_path_name()) if mesh.get_material(i) else None
                    if mi:
                        comp.set_material(i, mi)
    for w in layout["walls"]:
        P.invisible("Cube", w["x"], w["z"], (w["w"], w["d"]), w["h"], "Suburb/Collision")
    for c in layout["colliders"]:
        P.invisible("Cylinder", c["x"], c["z"], (c["r"] * 2, c["r"] * 2), c["h"], "Suburb/Collision")
    lights_and_atmosphere(P, layout)
    gameplay(P, layout, axes)
    log(f"Placed {P.count} actors.")

    try:
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        unreal.SystemLibrary.execute_console_command(world, "RebuildNavigation")
    except Exception as exc:
        warn(f"navigation rebuild not started ({exc}); use Build > Build Paths")
    les.save_current_level()
    log(f"Saved {LEVEL_PATH}. Done: {layout['house_count']} houses, {len(layout['lights'])} lights.")


def main():
    if not os.path.isfile(LAYOUT_FILE):
        error(f"Layout not found: {LAYOUT_FILE} (run gen_layout.py)")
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
