"""
gen_farm_layout.py
Generates farm_layout.json: "Blackroot Farm", a haunted farm around a corn maze.
build_farm.py (Unreal) and the preview renderer both read that file.

Plain Python 3, no dependencies:
    python gen_farm_layout.py            -> writes farm_layout.json next to this file
    python gen_farm_layout.py --seed 9   -> a different corn maze and scatter

Coordinates: metres, X = east, Z = south, Y up. Unreal gets X=x, Y=z, Z=y (x100).
Model "rot" is degrees counter-clockwise seen from above; a model's front (+Z)
faces south at 0, east at 90, north at 180, west at 270.
Gameplay actors use "yaw", the Unreal yaw: -90 = north, 180 = west, -135 = the camera.

The game camera sits north-west of the player (pitch -50, yaw 45, 14 m away), so
doors, posters and characters must face north, west or the camera, and must not
stand right behind (south-east of) something tall. The checks at the end of this
file enforce that, and that every gameplay spot can be walked to.
"""
import argparse
import json
import math
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.normpath(os.path.join(HERE, "..", "_SourceAssets", "Farm_Baked"))

RING = 49.0        # centre line of the ring road
ROAD_W = 5.0
YARD = 46.0        # yard fences along the inside of the ring road
BORDER = 54.0      # tall fence around the map
CELL = 5.0         # corn maze cell
N = 9              # maze cells per side
MAZE = CELL * N / 2.0
CRYPT_STEP = 0.245 # height of the crypt floor; low enough to walk onto
NORTH, WEST, CAMERA = -90.0, 180.0, -135.0


# ------------------------------------------------------------------ model geometry
class Model:
    """Triangles of a baked .glb, for measuring walls and perches."""
    cache = {}

    def __new__(cls, name):
        if name not in cls.cache:
            m = super().__new__(cls)
            m.load(name)
            cls.cache[name] = m
        return cls.cache[name]

    def load(self, name):
        data = open(os.path.join(MODELS, name + ".glb"), "rb").read()
        if data[:4] != b"glTF":
            sys.exit(f"{name}.glb is not a model file. Run 'git lfs pull' first.")
        n = struct.unpack_from("<I", data, 12)[0]
        js, base = json.loads(data[20:20 + n]), 28 + n

        def read(i):
            acc, comp = js["accessors"][i], {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
            view, k = js["bufferViews"][acc["bufferView"]], 3 if acc["type"] == "VEC3" else 1
            off = base + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
            v = struct.unpack_from(f"<{acc['count'] * k}{comp[acc['componentType']]}", data, off)
            return [v[j:j + 3] for j in range(0, len(v), 3)] if k == 3 else list(v)
        self.tris, self.pos = [], []
        for p in js["meshes"][0]["primitives"]:
            v = read(p["attributes"]["POSITION"])
            idx = read(p["indices"]) if "indices" in p else range(len(v))
            idx = list(idx)
            self.pos += v
            self.tris += [(v[idx[j]], v[idx[j + 1]], v[idx[j + 2]]) for j in range(0, len(idx), 3)]
        self.min = [min(c) for c in zip(*self.pos)]
        self.max = [max(c) for c in zip(*self.pos)]

    def ray(self, o, d):
        """Distance to the first hit, or None."""
        best = None
        for a, b, c in self.tris:
            e1 = [b[i] - a[i] for i in range(3)]
            e2 = [c[i] - a[i] for i in range(3)]
            p = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
            det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2]
            if abs(det) < 1e-12:
                continue
            t = [o[i] - a[i] for i in range(3)]
            u = (t[0] * p[0] + t[1] * p[1] + t[2] * p[2]) / det
            if u < 0 or u > 1:
                continue
            q = (t[1] * e1[2] - t[2] * e1[1], t[2] * e1[0] - t[0] * e1[2], t[0] * e1[1] - t[1] * e1[0])
            v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) / det
            if v < 0 or u + v > 1:
                continue
            s = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det
            if s > 1e-4 and (best is None or s < best):
                best = s
        return best


def rotate(rot, lx, lz):
    a = math.radians(rot)
    return lx * math.cos(a) + lz * math.sin(a), -lx * math.sin(a) + lz * math.cos(a)


# ------------------------------------------------------------------ layout
class Layout:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.items, self.walls, self.colliders, self.lights = [], [], [], []
        self.actors, self.buildings, self.tall = [], [], []
        self.count = {}

    def add(self, model, x, z, rot=0.0, s=1.0, y=0.0, col="none", folder="Props"):
        self.items.append({"model": model, "x": round(x, 3), "z": round(z, 3), "y": round(y, 3),
                           "rot": round(rot % 360, 2), "s": s, "col": col, "folder": folder})

    def wall(self, x, z, w, d, h=3.0):
        self.walls.append({"x": round(x, 3), "z": round(z, 3), "w": round(w, 3), "d": round(d, 3), "h": h})

    def trunk(self, x, z, r=0.4, h=3.0):
        self.colliders.append({"x": round(x, 3), "z": round(z, 3), "r": r, "h": h})

    def light(self, x, y, z, kind, k=1.0):
        c, i, r = {"pumpkin": ([1.0, 0.42, 0.08], 28, 500), "lantern": ([1.0, 0.62, 0.28], 45, 900),
                   "candle": ([1.0, 0.6, 0.25], 18, 380), "fire": ([1.0, 0.45, 0.12], 70, 1000),
                   "ritual": ([1.0, 0.12, 0.05], 34, 1000), "ghost": ([0.45, 1.0, 0.5], 45, 900),
                   "window": ([1.0, 0.7, 0.35], 25, 600)}[kind]
        self.lights.append({"x": round(x, 3), "y": round(y, 3), "z": round(z, 3), "color": c,
                            "intensity": round(i * k, 1), "radius": r, "kind": kind})

    def actor(self, bp, x, z, y=0.0, yaw=0.0, s=1.0, label=None, **props):
        self.count[bp] = self.count.get(bp, 0) + 1
        self.actors.append({"bp": bp, "x": round(x, 3), "z": round(z, 3), "y": round(y, 3), "yaw": yaw, "s": round(s, 2),
                            "label": label or f"{bp[3:]}_{self.count[bp]:02d}", "props": props})

    # -- helpers -----------------------------------------------------------------
    def jack(self, x, z, rot=None, small=False, y=0.0, lit=True):
        rot = self.rng.uniform(190, 260) if rot is None else rot       # face the camera
        self.add("jack_small" if small else "jack_big", x, z, rot, y=y, folder="Halloween")
        if lit:
            self.light(x - 0.3, y + 0.55, z - 0.3, "pumpkin", 0.7 if small else 1.0)

    def lantern_post(self, x, z, rot=225.0):
        self.add("post_lantern", x, z, rot, folder="Halloween")
        self.trunk(x, z, 0.2)
        lx, lz = rotate(rot, 0, 0.75)
        self.light(x + lx, 1.9, z + lz, "lantern")

    def building(self, model, x, z, rot, wall_h=1.0, boxes=None):
        """Place a building with walls measured from the mesh (without the roof overhang),
        or with the given blocking boxes [(x, z, w, d)] in model space (rot 0 or 180)."""
        m = Model(model)
        self.add(model, x, z, rot, folder="Buildings")
        b = {"model": model, "m": m, "x": x, "z": z, "rot": rot}
        self.buildings.append(b)
        self.tall.append((m, x, z, rot, 1.0))
        if boxes:
            for bx, bz, w, dep in boxes:
                ox, oz = rotate(rot, bx, bz)
                self.wall(x + ox, z + oz, w, dep, 4.0)
            return b
        d = {}
        for side, (dx, dz) in {"+x": (1, 0), "-x": (-1, 0), "+z": (0, 1), "-z": (0, -1)}.items():
            hits = []
            for off in (-1.5, -0.7, 0.0, 0.7, 1.5):
                o = (dx * 30 + abs(dz) * off, wall_h, dz * 30 + abs(dx) * off)
                t = m.ray(o, (-dx, 0, -dz))
                if t is not None:
                    hits.append(30 - t)
            d[side] = max(hits) if hits else 0.5
        cx, cz = (d["+x"] - d["-x"]) / 2, (d["+z"] - d["-z"]) / 2
        w, dep = d["+x"] + d["-x"], d["+z"] + d["-z"]
        ox, oz = rotate(rot, cx, cz)
        if rot % 180:
            w, dep = dep, w
        self.wall(x + ox, z + oz, w, dep, 4.0)
        return b

    def on_wall(self, b, facing, along, h, gap=0.0):
        """World point on a building's wall. facing: NORTH/WEST; along: metres along the
        wall (east for north walls, south for west walls), from the building's origin."""
        dx, dz = (0, -1) if facing == NORTH else (-1, 0)
        ox, oz = (along, 0) if facing == NORTH else (0, along)
        # world -> model space
        inv = -b["rot"]
        sx, sz = rotate(inv, ox + dx * 30, oz + dz * 30)
        rx, rz = rotate(inv, -dx, -dz)
        t = b["m"].ray((sx, h, sz), (rx, 0, rz))
        if t is None:
            raise RuntimeError(f"no wall on {b['model']} at {along}, height {h}")
        r = 30 - t + gap
        return b["x"] + ox + dx * r, b["z"] + oz + dz * r

    def door(self, b, facing, along, label):
        # flush with the outermost of a few heights, so trim never pokes through the frame
        pts = [self.on_wall(b, facing, along + a, h) for h in (0.15, 1.0, 1.9) for a in (-0.45, 0.0, 0.45)]
        x = min(p[0] for p in pts) if facing == WEST else b["x"] + along
        z = min(p[1] for p in pts) if facing == NORTH else b["z"] + along
        self.actor("BP_TrickOrTreatDoor", x, z, yaw=facing, label=f"TrickOrTreatDoor_{label}",
                   **({"HingeSide": -1.0} if facing == WEST else {}))

    def eyes(self, b, facing, along, h):
        try:
            x, z = self.on_wall(b, facing, along, h + 0.45, 0.04)      # window frame, not the opening
        except RuntimeError:
            x, z = self.on_wall(b, facing, along, h, 0.04)
        self.actor("BP_WindowEyes", x, z, y=h, yaw=facing, **({"CloseDistance": 140.0} if h > 3 else {}))

    def perch(self, b_or_item, lx, lz, tag):
        """Crow on top of a model at model-space (lx, lz)."""
        m, x, z, rot, s = b_or_item
        t = m.ray((lx, 40.0, lz), (0, -1, 0))
        if t is None:
            return
        ox, oz = rotate(rot, lx * s, lz * s)
        self.crow(x + ox, z + oz, (40.0 - t) * s, tag)

    def crow(self, x, z, y, tag):
        i = self.count.get("BP_Crow", 0) + 1
        self.actor("BP_Crow", x, z, y=y, s=self.rng.uniform(1.28, 1.48), label=f"Crow_{i:02d}_{tag}")

    def tree(self, model, x, z, s=1.0, crow=False, r=0.4):
        rot = self.rng.uniform(0, 360)
        self.add(model, x, z, rot, s=round(s, 2), folder="Nature")
        self.trunk(x, z, r)
        if crow:
            m = Model(model)
            tips = sorted(m.pos, key=lambda p: -p[1])
            t = tips[self.rng.randrange(0, 12)]
            ox, oz = rotate(rot, t[0] * s, t[2] * s)
            self.crow(x + ox, z + oz, t[1] * s, "tree")

    def fence(self, x0, z0, x1, z1, model="rail_fence", gaps=(), post_gap=4.0, solid=True, folder="Fences"):
        """Fence along X or Z. gaps: positions along the run (world coordinate) left open."""
        horizontal = abs(z1 - z0) < 1e-6
        a0, a1 = (x0, x1) if horizontal else (z0, z1)
        a0, a1 = min(a0, a1), max(a0, a1)
        cuts, cur = [], a0
        for g in sorted(gaps):
            cuts.append((cur, g - post_gap / 2))
            cur = g + post_gap / 2
        cuts.append((cur, a1))
        m = Model(model)
        unit = m.max[0] - m.min[0]
        for s0, s1 in cuts:
            length = s1 - s0
            if length < 0.6:
                continue
            n = max(1, round(length / unit))
            for k in range(n):
                t = s0 + (k + 0.5) * length / n
                x, z = (t, z0) if horizontal else (x0, t)
                self.add(model, x, z, (0 if horizontal else 90) + self.rng.choice([0, 180]),
                         s=[round(length / n / unit, 3), 1.0, 1.0], folder=folder)
                if self.rng.random() < 0.09 and len([a for a in self.actors if a["label"].endswith("_fence")]) < 22:
                    self.crow(x, z, m.max[1] - 0.02, "fence")
            if solid:
                c = (s0 + s1) / 2
                self.wall(*((c, z0, length, 0.4) if horizontal else (x0, c, 0.4, length)))

    def scatter(self, model, n, x0, z0, x1, z1, s=(0.8, 1.2), clear=0.0, folder="Nature"):
        for _ in range(n):
            x, z = self.rng.uniform(x0, x1), self.rng.uniform(z0, z1)
            if not self.blocked(x, z, clear):
                self.add(model, x, z, self.rng.uniform(0, 360), s=round(self.rng.uniform(*s), 2), folder=folder)

    def blocked(self, x, z, r):
        for w in self.walls:
            if abs(x - w["x"]) < w["w"] / 2 + r and abs(z - w["z"]) < w["d"] / 2 + r:
                return True
        return any(math.hypot(x - c["x"], z - c["z"]) < c["r"] + r for c in self.colliders)


# ------------------------------------------------------------------ corn maze
CLEAR = {(i, j) for i in (3, 4, 5) for j in (2, 3, 4, 5)}      # the ritual clearing
CLEAR_DOORS = [((4, 1), (4, 2)), ((4, 5), (4, 6))]             # north and south
ENTRANCES = {"W": (0, 4), "N": (6, 0), "E": (8, 2), "S": (2, 8)}


def cell(i, j):
    return -MAZE + CELL * (i + 0.5), -MAZE + CELL * (j + 0.5)


def maze(L):
    cells = [(i, j) for i in range(N) for j in range(N) if (i, j) not in CLEAR]
    near = lambda c: [(c[0] + a, c[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
                      if 0 <= c[0] + a < N and 0 <= c[1] + b < N and (c[0] + a, c[1] + b) not in CLEAR]
    opened, seen, stack = set(), {(0, 4)}, [(0, 4)]
    while stack:                                   # depth-first: long winding corridors
        c = stack[-1]
        todo = [n for n in near(c) if n not in seen]
        if not todo:
            stack.pop()
            continue
        n = L.rng.choice(todo)
        opened.add(frozenset((c, n)))
        seen.add(n)
        stack.append(n)
    # loops, so the monster can never trap the player for good
    shut = sorted((tuple(sorted((c, n))) for c in cells for n in near(c) if c < n and frozenset((c, n)) not in opened))
    L.rng.shuffle(shut)
    for e in shut[:5]:
        opened.add(frozenset(e))
    for e in CLEAR_DOORS:
        opened.add(frozenset(e))
    # walls on every closed cell edge
    edges = []
    for i in range(N):
        for j in range(N):
            x, z = cell(i, j)
            for di, dj, ex, ez, rot in ((1, 0, x + CELL / 2, z, 90), (0, 1, x, z + CELL / 2, 0)):
                n = (i + di, j + dj)
                if n[0] < N and n[1] < N:
                    if (i, j) in CLEAR and n in CLEAR or frozenset(((i, j), n)) in opened:
                        continue
                elif (n[0] == N and ENTRANCES["E"] == (i, j)) or (n[1] == N and ENTRANCES["S"] == (i, j)):
                    continue
                edges.append((ex, ez, rot))
    for k in range(N):
        x, z = cell(0, k)
        if ENTRANCES["W"] != (0, k):
            edges.append((-MAZE, z, 90))
        x, z = cell(k, 0)
        if ENTRANCES["N"] != (k, 0):
            edges.append((x, -MAZE, 0))
    corners = set()
    for (x, z, rot) in edges:
        for off in (-CELL / 4, CELL / 4):
            px, pz = (x, z + off) if rot else (x + off, z)
            L.add(f"corn_row_{L.rng.choice('abc')}", px, pz, rot + L.rng.choice([0, 180]), folder="Corn")
        L.wall(x, z, *((0.9, CELL + 0.9) if rot else (CELL + 0.9, 0.9)))
        for off in (-CELL / 2, CELL / 2):
            corners.add((round(x, 2), round(z + off, 2)) if rot else (round(x + off, 2), round(z, 2)))
    for x, z in sorted(corners):
        L.add("corn_post", x, z, L.rng.uniform(0, 360), folder="Corn")
    L.maze_edges, L.maze_open = edges, opened
    # a few lit pumpkins tucked against the corn, far apart
    lit = []
    for c in L.rng.sample(cells, len(cells)):
        if len(lit) < 11 and all(math.dist(c, o) > 2.1 for o in lit) and c not in ENTRANCES.values():
            lit.append(c)
            x, z = cell(*c)
            L.jack(x + 1.55, z + 1.55, small=True)
    # trampled stalks in the dead ends and a few corridors
    for c in L.rng.sample(cells, 14):
        x, z = cell(*c)
        L.add("corn_broken", x + L.rng.uniform(-1, 1), z + L.rng.uniform(-1, 1), L.rng.uniform(0, 360), folder="Corn")
    return cells


def dead_ends(L, cells):
    deg = {c: 0 for c in cells}
    for e in L.maze_open:
        for c in e:
            if c in deg:
                deg[c] += 1
    for c in ENTRANCES.values():
        deg[c] += 1
    return [c for c in cells if deg[c] == 1]


# ------------------------------------------------------------------ zones
def clearing(L):
    """The hanging tree and the portal (same portal and start position as Hollow Lane)."""
    L.actor("BP_Portal", 0, -6, y=0.2, label="Portal")
    L.start = {"x": 0.0, "z": -10.0, "y": 1.0, "yaw": NORTH}
    L.add("hanging_tree", 0, 3.4, 200, folder="Ritual")
    L.trunk(0, 3.4, 0.9, 4.0)
    for sx in (-1, 1):
        L.add("post_skull", sx * 6.0, -10.9, 180 + sx * 30, folder="Ritual")
        L.trunk(sx * 6.0, -10.9, 0.2)
        L.add("fire_basket", sx * 3.9, -7.0, 0, folder="Ritual", col="box")
        L.light(sx * 3.9, 1.1, -7.0, "fire")
        L.add("shrine", sx * 5.6, 0.2, 180, folder="Ritual", col="box")
        L.light(sx * 5.6, 1.7, 0.0, "candle")
        L.add("post", sx * 6.0, -9.0, 180, folder="Ritual")
        L.trunk(sx * 6.0, -9.0, 0.2)
        L.actor("BP_PosterSpot", sx * 6.0 - 0.17, -9.17, y=1.65, yaw=CAMERA, NearGraveyard=True)
        L.crow(sx * 6.0, -9.0, Model("post").max[1], "post")
    for k in range(13):                            # candle ring around the tree
        a = 2 * math.pi * k / 13
        x, z = 3.6 * math.cos(a), 3.4 + 3.6 * math.sin(a)
        if z < 6.9:
            L.add(L.rng.choice(["candle", "candles", "skull_candle"]), x, z, math.degrees(-a) + 90, folder="Ritual")
            if k % 3 == 0:
                L.light(x, 0.8, z, "candle")
    L.light(0, 2.6, 1.2, "ritual")
    L.add("altar_wood", 0, 0.4, 180, folder="Ritual", col="box")
    L.add("skull", 0, 0.4, 180, y=1.18, folder="Ritual")
    L.add("ribcage", -2.2, 1.9, 30, folder="Ritual")
    L.add("bones", 2.4, 5.2, 140, folder="Ritual")
    L.add("cow_dead", 4.9, 4.6, 40, folder="Ritual", col="box")
    L.add("scarecrow_skull", -5.2, 5.2, 215, folder="Ritual")
    L.trunk(-5.2, 5.2, 0.3)
    for x, z in ((-6.4, -4.4), (6.4, -3.6), (-6.3, 2.6)):
        L.jack(x, z)
    tree = Model("hanging_tree")
    tips = sorted(tree.pos, key=lambda p: -p[1])
    for k in (0, 40, 90, 150):
        t = tips[k]
        ox, oz = rotate(200, t[0], t[2])
        L.crow(ox, 3.4 + oz, t[1], "tree")


def farmhouse_yard(L):
    h = L.building("farmhouse", -35, -35.5, 180, 1.2)
    L.door(h, WEST, -0.45, "Farmhouse")
    for z in (-1.68, 0.80, 3.2):
        L.eyes(h, WEST, z, 3.96)
    L.eyes(h, WEST, 0.80, 1.65)
    for x in (-1.37, 1.37):
        L.eyes(h, NORTH, x, 4.7)
    L.eyes(h, NORTH, 0, 7.0)
    g = L.building("guest_house", -24.8, -30.2, 180, 1.2)
    L.door(g, NORTH, 1.55, "GuestHouse")
    L.wall(-24.9, -33.4, 1.7, 1.6, 1.0)             # porch of the boarded-up front door
    L.eyes(g, NORTH, 2.8, 2.4)
    L.eyes(g, NORTH, -2.75, 2.4)
    L.eyes(g, WEST, -1.23, 2.28)
    L.fence(-YARD, -YARD, -18, -YARD, "picket_fence", gaps=[-28])
    L.fence(-YARD, -YARD, -YARD, -24, "picket_fence", gaps=[-34])
    L.fence(-18, -YARD, -18, -23, "picket_fence", gaps=[-39])
    L.fence(-YARD, -23.6, -23.1, -23.6, "rail_fence", gaps=[-41.5])
    L.add("well", -24.5, -41.2, 200, folder="Props", col="box")
    L.add("windpump", -21.0, -43.0, 215, folder="Buildings")
    L.wall(-21, -43, 2.0, 2.0)
    L.tall.append((Model("windpump"), -21.0, -43.0, 215, 1.0))
    L.tree("dead_tree_2", -42.5, -42.5, 1.1, crow=True)
    L.tree("dead_willow_2", -29.4, -26.6, 0.9, crow=True)
    for x, z in ((-32.6, -42.3), (-37.4, -42.3)):
        L.jack(x, z)
    L.jack(-40.4, -33.4, small=True)
    L.jack(-40.2, -37.8, small=True)
    L.jack(-29.9, -28.0, small=True)
    L.light(-35, 2.4, -42.2, "window")
    L.add("bench", -39.8, -31.0, 270, folder="Props", col="box")
    L.add("barrel", -30.4, -39.9, 0, folder="Props", col="box")
    L.add("crate", -29.6, -39.0, 15, folder="Props", col="box")
    L.add("donkey", -43.0, -27.0, 130, folder="Animals", col="box")
    L.lantern_post(-31.2, -44.9)
    L.lantern_post(-22.6, -36.4)
    for k in range(3):
        L.add("grave_b" if k == 1 else "cross_a", -44.3, -39.8 + k * 1.7, 270, folder="Halloween")
    L.perch((h["m"], h["x"], h["z"], 180, 1.0), 0, 1.0, "roof")
    L.perch((g["m"], g["x"], g["z"], 180, 1.0), -2.0, 0.0, "roof")


def orchard(L):
    L.fence(-18, -YARD, 7.4, -YARD, gaps=[-10])
    L.fence(7.4, -YARD, 7.4, -23.1, gaps=[-32])
    kinds = ["dead_tree_1", "dead_tree_4", "dead_tree_5", "dead_willow_1", "dead_willow_4", "dead_tree_2"]
    for i in range(5):
        for j in range(4):
            if (i, j) in ((1, 0), (4, 2), (0, 1)):
                continue
            x, z = -15.2 + i * 5.0 + L.rng.uniform(-0.5, 0.5), -43.0 + j * 5.3 + L.rng.uniform(-0.5, 0.5)
            L.tree(L.rng.choice(kinds), x, z, L.rng.uniform(0.75, 0.95), crow=(i + j) % 2 == 0)
    L.add("cart", -2.8, -37.4, 60, folder="Props", col="box")
    L.add("sacks", -1.0, -36.0, 20, folder="Props")
    L.add("crate", 0.4, -40.3, 30, folder="Props", col="box")
    L.add("coffin", -12.8, -31.0, 250, folder="Halloween", col="box")
    L.add("bones_b", -7.6, -29.8, 120, folder="Halloween")
    L.jack(-9.0, -26.0)
    L.jack(3.4, -34.6, small=True)
    L.lantern_post(-7.2, -45.0)
    L.lantern_post(-4.6, -34.2)


def barn_yard(L):
    L.fence(12.6, -YARD, YARD, -YARD, gaps=[27])
    L.fence(12.6, -YARD, 12.6, -23.1, gaps=[-29])
    L.fence(YARD, -YARD, YARD, -12.6, gaps=[-27])
    L.fence(23.1, -12.6, YARD, -12.6, gaps=[28])
    b = L.building("big_barn", 38.0, -35.5, 180)
    L.door(b, WEST, 1.0, "BigBarn")
    L.eyes(b, NORTH, 0, 4.94)
    L.eyes(b, NORTH, 0.4, 1.5)
    for z in (-3.26, -1.14, 3.2):
        L.eyes(b, WEST, z, 2.64)
    c = L.building("barn", 19.5, -36.2, 180)
    L.door(c, NORTH, -3.1, "Barn")
    L.eyes(c, NORTH, 0, 4.47)
    for z in (-2.97, -1.04, 2.87):
        L.eyes(c, WEST, z, 2.47)
    s = L.building("silo_house", 27.6, -36.8, 180, boxes=[(1.05, 0, 4.2, 4.0), (-2.1, -0.1, 2.1, 1.9)])
    L.door(s, NORTH, 2.02, "Silo")
    L.building("coop", 16.6, -26.2, 180, 0.9)
    L.add("tractor", 27.2, -29.4, 235, folder="Props", col="box")
    L.jack(29.2, -31.4, small=True)
    # cattle pen: the herd stands still and stares at the hanging tree
    L.fence(29.5, -24.6, YARD, -24.6, gaps=[37])
    L.fence(29.5, -24.6, 29.5, -12.6, gaps=[-15.5])
    for k, (x, z) in enumerate(((33.0, -21.4), (36.2, -18.0), (40.2, -21.0), (42.6, -16.6), (38.8, -15.0), (33.2, -16.6))):
        L.add("bull" if k == 2 else "cow", x, z, math.degrees(math.atan2(-x, -z)), folder="Animals", col="box")
    L.add("cow_dead", 43.6, -21.8, 80, folder="Animals", col="box")
    for x, z, m in ((24.4, -43.6, "hay_bale"), (23.0, -43.8, "hay_bale"), (43.9, -29.4, "hay_bundle"), (33.0, -43.8, "hay_bale"),
                    (44.2, -18.8, "hay_bundle"), (23.6, -26.2, "hay_bale")):
        L.add(m, x, z, L.rng.uniform(-15, 15), folder="Props", col="box")
    L.jack(23.9, -43.4, y=0.88, small=True)
    L.jack(33.0, -41.9)
    L.jack(42.6, -42.4)
    L.add("log_stack", 14.6, -31.9, 90, folder="Props", col="box")
    L.add("barrel", 32.3, -39.7, 0, folder="Props", col="box")
    L.add("barrel", 32.0, -38.8, 0, folder="Props", col="box")
    L.lantern_post(24.7, -45.0)
    L.lantern_post(31.0, -25.8)
    L.lantern_post(44.6, -14.2)
    for lx, lz in ((0, 4.0), (0, 1.0), (0.4, -3.5)):
        L.perch((b["m"], b["x"], b["z"], 180, 1.0), lx, lz, "roof")
    for lz in (3.8, 2.6, -1.5):
        L.perch((c["m"], c["x"], c["z"], 180, 1.0), 0, lz, "roof")


def wheat_field(L):
    L.fence(23.1, -7.4, YARD, -7.4, gaps=[33.5])
    L.fence(YARD, -7.4, YARD, 15.0, gaps=[-1])
    L.fence(23.1, 15.0, YARD, 15.0, gaps=[29])
    w = L.building("tower_windmill", 39.0, 7.2, 180)
    L.door(w, NORTH, 0.0, "Windmill")
    for h in (4.0, 5.2, 6.4):
        L.eyes(w, NORTH, 0, h)
    for i in range(10):
        for j in range(10):
            x, z = 25.0 + i * 2.05, -5.6 + j * 2.05
            if 31.9 < x < 35.2 or z < -4 and x > 35 or 26.9 < x < 31.9 and 0.9 < z < 3.6 or x > 34 and (z > -2.6) \
                    or 26.8 < x < 31.2 and z > 9.6:
                continue
            L.add(f"wheat_patch_{L.rng.choice('ab')}", x, z, L.rng.choice([0, 90, 180, 270]), folder="Wheat")
    L.add("scythe", 35.4, 1.2, 40, folder="Props")
    L.add("scythe", 30.2, 3.0, 200, folder="Props")
    for x, z in ((36.0, 12.6), (37.4, 13.3), (42.9, 12.4), (43.4, 10.6)):
        L.add("straw_sheaf", x, z, 0, folder="Props", col="box")
    L.add("cart", 43.3, 2.4, 330, folder="Props", col="box")
    L.add("sacks", 36.0, 4.9, 10, folder="Props", col="box")
    L.add("horse", 43.0, -4.6, 250, folder="Animals", col="box")
    L.add("scarecrow_gourd", 28.0, -1.4, 225, folder="Halloween")
    L.trunk(28.0, -1.4, 0.3)
    L.crow(28.0, -1.4, 2.42, "scarecrow")
    L.jack(37.0, 3.4)
    L.jack(41.2, 3.4, small=True)
    L.lantern_post(44.9, -3.6)
    m = w["m"]
    L.perch((m, w["x"], w["z"], 180, 1.0), 0, -0.6, "roof")
    L.perch((m, w["x"], w["z"], 180, 1.0), 2.35, 0.0, "roof")


def family_plot(L):
    """Mortimer's corner."""
    L.fence(23.6, 18.2, YARD, 18.2, "iron_fence", gaps=[29])
    L.fence(23.6, 18.2, 23.6, YARD, "iron_fence", gaps=[40])
    L.fence(YARD, 18.2, YARD, YARD, "iron_fence", gaps=[31])
    L.fence(23.6, YARD, YARD, YARD, "iron_fence", gaps=[34])
    c = L.building("crypt", 39.6, 38.2, 180, boxes=[(0, -0.7, 4.2, 4.4), (-1.75, 2.5, 0.8, 0.8), (1.75, 2.5, 0.8, 0.8)])
    L.wall(39.6, 38.2, 4.8, 6.4, CRYPT_STEP)        # the stone base you step up on
    pts = [L.on_wall(c, NORTH, 0, h) for h in (0.8, 1.4)]
    L.actor("BP_TrickOrTreatDoor", c["x"], min(p[1] for p in pts), y=CRYPT_STEP, yaw=NORTH, label="TrickOrTreatDoor_Crypt")
    L.actor("BP_Mortimer", 31.2, 27.4, yaw=CAMERA, s=1.2, label="Mortimer")
    L.wall(30.6, 26.8, 3.2, 3.2, 2.5)
    stones = ["gravestone", "grave_a", "grave_b", "cross_a", "cross_b", "grave_open"]
    for r in range(3):
        for k in range(4):
            x, z = 26.4 + k * 2.9 + L.rng.uniform(-0.2, 0.2), 33.2 + r * 3.6 + L.rng.uniform(-0.2, 0.2)
            if k == 3 and r != 0 or r == 2 and k == 2:
                continue
            L.add(L.rng.choice(stones), x, z, 180 + L.rng.uniform(-9, 9), folder="Halloween", col="box")
            if L.rng.random() < 0.4:
                L.add("candles", x + 0.9, z - 0.6, 0, folder="Halloween")
                L.light(x + 0.9, 0.8, z - 0.6, "candle", 0.8)
    for k in range(3):
        L.add(["cross_a", "gravestone", "grave_b"][k], 37.0 + k * 2.8, 22.4, 180 + L.rng.uniform(-8, 8), folder="Halloween", col="box")
    L.add("arch", 29.0, 18.2, 0, folder="Halloween")
    L.tree("dead_tree_1", 25.6, 21.4, 1.0, crow=True, r=0.5)
    L.tree("dead_willow_2", 43.6, 27.0, 1.0, crow=True)
    L.tree("dead_birch_1", 43.8, 43.6, 1.0)
    L.add("coffin", 34.8, 43.2, 100, folder="Halloween", col="box")
    L.add("plaque", 36.6, 27.0, 180, folder="Halloween", col="box")
    L.light(36.6, 1.3, 26.6, "ghost")
    L.add("bench", 34.6, 21.0, 180, folder="Halloween", col="box")
    L.lantern_post(26.4, 27.8)
    L.jack(36.9, 34.0)
    L.jack(42.4, 33.9, small=True)
    L.light(39.6, 2.9, 33.6, "ghost")
    L.perch((c["m"], c["x"], c["z"], 180, 1.0), 0, 2.7, "roof")
    L.perch((c["m"], c["x"], c["z"], 180, 1.0), 0, -1.0, "roof")


def slaughter_yard(L):
    L.fence(-7.4, 23.1, -7.4, YARD, gaps=[33])
    L.fence(-7.4, YARD, 21.0, YARD, gaps=[4])
    L.fence(21.0, 23.1, 21.0, YARD, gaps=[40])
    o = L.building("open_barn", 10.6, 36.2, 180)
    L.door(o, WEST, 0.6, "SlaughterShed")
    b = L.building("small_barn", -1.6, 37.4, 270)
    L.door(b, WEST, 2.3, "SmokeHouse")
    L.door(b, NORTH, 0.4, "SmokeHouseSide")
    for x in (8.4, 10.6, 12.8):                    # hung in the open front
        L.add("ribcage", x, 32.9, 180, y=1.35, folder="Halloween")
    L.light(10.6, 1.9, 31.7, "ritual", 0.7)
    L.building("water_tower", 17.6, 29.0, 0, 3.0)
    for x, z in ((6.0, 31.2), (14.9, 33.6), (3.2, 27.0)):
        L.add("bear_trap", x, z, L.rng.uniform(0, 360), folder="Props")
    L.add("cow_dead", 9.3, 27.4, 200, folder="Animals", col="box")
    L.add("bones", 12.4, 30.2, 70, folder="Halloween")
    L.add("bones_b", 7.6, 30.4, 10, folder="Halloween")
    L.add("campfire", 1.8, 30.0, 0, folder="Props")
    L.add("cauldron", 1.8, 30.0, 0, y=0.28, folder="Props", col="box")
    L.light(1.8, 1.1, 29.4, "fire")
    for x, z in ((15.6, 38.4), (16.6, 38.0), (16.2, 39.3), (-5.6, 26.0)):
        L.add("barrel", x, z, 0, folder="Props", col="box")
    L.add("crate", 18.8, 43.8, 12, folder="Props", col="box")
    L.add("crate", 17.8, 44.0, -5, folder="Props", col="box")
    L.jack(-4.4, 27.4, small=True)
    L.lantern_post(7.0, 44.9)
    L.perch((o["m"], o["x"], o["z"], 180, 1.0), 0, 0.0, "roof")
    L.perch((o["m"], o["x"], o["z"], 180, 1.0), 2.0, 0.0, "roof")
    L.perch((b["m"], b["x"], b["z"], 270, 1.0), 0, 0.5, "roof")


def scarecrow_field(L):
    L.fence(-YARD, 2.7, -23.1, 2.7, gaps=[-31])
    L.fence(-YARD, 2.7, -YARD, YARD, gaps=[11, 35])
    L.fence(-YARD, YARD, -12.6, YARD, gaps=[-24])
    L.fence(-12.6, 23.1, -12.6, YARD, gaps=[29])
    for i in range(9):                              # furrows, broken by walking lanes
        for j in range(8):
            x, z = -43.6 + i * 3.3, 25.6 + j * 2.35
            if j in (1, 5) or x > -15 or (i, j) in ((6, 0), (6, 7), (5, 7)):
                continue
            L.add("furrow", x, z, 0, s=[1.62, 1.0, 1.0], folder="Field")
    for i in range(5):
        for j in range(4):
            if i != 3:
                L.add("furrow", -43.4 + i * 3.6, 7.2 + j * 2.35 + (j > 1) * 2.4, 0, s=[1.7, 1.0, 1.0], folder="Field")
    crows = [("scarecrow_pumpkin", -38.4, 15.0), ("scarecrow_skull", -28.0, 9.4), ("scarecrow_gourd", -40.0, 28.0),
             ("scarecrow_pumpkin", -30.4, 33.0), ("scarecrow_skull", -20.4, 38.0), ("scarecrow_gourd", -37.4, 41.4),
             ("scarecrow_pumpkin", -20.0, 27.0)]
    for k, (m, x, z) in enumerate(crows):
        L.add(m, x, z, 225 + L.rng.uniform(-22, 22), folder="Halloween")
        L.trunk(x, z, 0.3)
        L.crow(x, z, 2.42, "scarecrow")
        ox, oz = 0.72 * math.cos(0.8), 0.72 * math.sin(0.8)
        if k % 2:
            L.crow(x + ox * 0.6, z - oz * 0.6, 1.78, "scarecrow")
    L.add("pickup", -16.6, 41.6, 205, folder="Props", col="box")
    L.add("tractor_wheel", -14.6, 37.4, 0, folder="Props", col="box")
    for x, z in ((-26.0, 20.6), (-27.8, 21.4), (-43.8, 20.8), (-14.6, 25.6)):
        L.add("hay_bale", x, z, L.rng.uniform(-25, 25), folder="Props", col="box")
    L.add("debris_wood", -18.2, 44.0, 40, folder="Props")
    L.tree("dead_tree_4", -43.4, 24.0, 1.0, crow=True)
    L.jack(-26.0, 20.6, y=0.88, small=True)
    L.jack(-33.6, 16.6)
    L.jack(-42.6, 32.2)
    L.jack(-24.2, 36.2)
    L.lantern_post(-44.9, 14.4)
    L.lantern_post(-21.0, 44.9)
    L.lantern_post(-34.6, 31.4)
    L.lantern_post(-26.6, 26.4)


def pumpkin_patch(L):
    L.fence(-YARD, -23.6, -YARD, -2.7, gaps=[-13])
    L.fence(-YARD, -2.7, -23.1, -2.7, gaps=[-29])
    L.actor("BP_PumpkinKid", -34.6, -13.0, yaw=CAMERA, label="PumpkinKid", PosterPlace=[-3180.0, -2020.0, 165.0])
    L.wall(-34.3, -12.7, 1.3, 1.3, 1.6)
    L.add("post", -31.63, -20.03, 180, folder="Props")          # the kid's own poster goes here
    L.trunk(-31.63, -20.03, 0.2)
    n = 0
    while n < 26:
        x, z = L.rng.uniform(-44.4, -25.4), L.rng.uniform(-21.8, -4.6)
        if math.hypot(x + 34.6, z + 13) < 3.4 or abs(z + 13) < 1.7 and x < -35 or abs(x + 29) < 1.6 or abs(x + 41.5) < 1.4 and z < -13 \
                or L.blocked(x, z, 1.0):
            continue
        L.add(["pumpkin_vine", "pumpkin_vine", "pumpkin_big", "pumpkin"][n % 4], x, z, L.rng.uniform(0, 360), folder="Field")
        n += 1
    for x, z in ((-36.9, -11.0), (-33.0, -15.6), (-26.4, -8.6), (-43.6, -5.0), (-26.2, -19.6)):
        L.jack(x, z)
    L.add("cart", -39.8, -19.4, 120, folder="Props", col="box")
    L.add("pumpkin_big", -39.8, -19.4, 0, y=0.75, folder="Field")
    L.add("hay_bundle", -31.4, -8.0, 40, folder="Props", col="box")
    L.add("shovel", -38.0, -7.4, 0, folder="Props")
    L.lantern_post(-44.9, -15.6)
    L.tree("dead_tree_5", -25.4, -14.0, 0.9, crow=True)


def roads(L):
    # blocked stretches of the ring road: go through a yard instead
    L.wall(1.5, -RING, 1.2, 9.6)                    # north: fallen tree and a broken cart
    L.add("cart", 1.2, -50.4, 75, folder="Barricades")
    for z, m in ((-52.6, "hay_bale"), (-47.3, "hay_bundle"), (-48.6, "barrel"), (-49.3, "crate")):
        L.add(m, 1.5, z, 80, folder="Barricades")
    L.add("debris_wood", 0.2, -48.0, 30, folder="Barricades")
    L.wall(RING, 16.6, 9.6, 1.2)                    # east: log stacks
    for x in (46.9, 50.0, 52.6):
        L.add("log_stack", x, 16.6, 90, folder="Barricades")
    L.jack(48.4, 15.0)
    L.wall(-RING, 23.0, 9.6, 1.2)                   # west: dead cattle behind hay
    for x in (-47.0, -48.6, -50.3, -52.0, -53.4):
        L.add("hay_bale", x, 23.0, L.rng.uniform(-8, 8), folder="Barricades")
    L.add("cow_dead", -49.6, 24.8, 70, folder="Barricades")
    L.jack(-50.3, 22.9, y=0.88, small=True)
    # the dark stretch: five lamps that go out one by one (south road)
    L.actor("BP_DarkStreet", 1.5, RING, label="DarkStreet", Lamps=[f"StreetLamp{k + 1}" for k in range(5)])
    for k in range(5):
        L.actor("BP_StreetLamp", -7.6 + k * 5.15, 53.1, label=f"StreetLamp{k + 1}")
        L.trunk(-7.6 + k * 5.15, 53.1, 0.2)
        L.crow(-7.6 + k * 5.15, 53.0, 4.75, "lamp") if k in (0, 3) else None
    for x, z in ((-46.4, -51.6), (51.8, -46.4), (51.6, 47.0), (-51.6, 47.4), (-51.6, -2.2), (12.8, -51.6), (51.6, -12.8), (-12.8, 51.8)):
        L.lantern_post(x, z)
    # signposts at the maze entrances
    for x, z in ((-24.4, -1.9), (8.3, -24.4), (24.4, -11.9), (-11.9, 24.4)):
        L.add("post_skull", x, z, 225, folder="Halloween")
        L.trunk(x, z, 0.2)
        L.crow(x, z, Model("post_skull").max[1], "post")
    L.add("post", 12.83 + 0.17, 21.43 + 0.17, 180, folder="Props")   # BP_PumpkinKid's default poster place
    L.trunk(13.0, 21.6, 0.2)


def border(L):
    B = BORDER
    for a, b in (((-B, -B), (B, -B)), ((-B, B), (B, B)), ((-B, -B), (-B, B)), ((B, -B), (B, B))):
        L.fence(*a, *b, "tall_fence")
    kinds = ["pine_1", "pine_3", "pine_5", "pine_3", "dead_tree_1", "dead_tree_2", "dead_willow_2", "dead_birch_2",
             "autumn_tree_1", "autumn_tree_2", "autumn_tree_3"]
    v = -B - 13
    while v < B + 13.5:
        for depth, s in ((2.6, 0.85), (7.0, 1.05), (12.0, 1.25)):
            for x, z in ((v, -B - depth), (v, B + depth), (-B - depth, v), (B + depth, v)):
                if abs(x) > B + 1.5 or abs(z) > B + 1.5:
                    # keep the camera's view clear: low, bare trees right behind the north and west fences
                    near = depth < 3 and (z < -B or x < -B)
                    L.add(L.rng.choice(kinds[4:8] if near else kinds), x + L.rng.uniform(-1.4, 1.4), z + L.rng.uniform(-0.9, 0.9),
                          L.rng.uniform(0, 360), s=round(s * L.rng.uniform(0.85, 1.15), 2), folder="Forest")
        v += 4.6


def posts_posters(L):
    """Posters (2 at the portal, the rest spread over the farm) on their own posts."""
    for x, z in ((-46.6, -46.9), (-13.6, -46.9), (30.6, -47.0), (46.8, -31.0), (46.9, 3.0), (46.9, 34.6), (24.6, 46.9), (-4.0, 46.9),
                 (-28.4, 46.8), (-46.8, 38.6), (-46.9, 7.0), (-46.9, -9.4)):
        L.add("post", x, z, 180, folder="Props")
        L.trunk(x, z, 0.2)
        L.actor("BP_PosterSpot", x - 0.17, z - 0.17, y=1.65, yaw=CAMERA)


def spots(L, cells):
    keys = [("FarmhouseYard", -43.2, -30.6), ("Orchard", 0.4, -28.4), ("BarnYard", 44.5, -43.8), ("CattlePen", 41.6, -13.9),
            ("WheatField", 29.2, 2.2), ("FamilyPlot", 41.4, 31.4), ("SlaughterYard", 14.2, 26.0), ("Field", -33.8, 38.6),
            ("PumpkinPatch", -27.0, -17.4)]
    for name, x, z in keys:
        L.actor("BP_KeySpawnPoint", x, z, label=f"KeySpawn_{name}", PhotoAngle=round(math.degrees(math.atan2(-z, -x)) % 360, 0))
    ends = sorted(dead_ends(L, cells), key=lambda c: -c[1] - c[0] * 0.1)
    free = [c for c in ends if c not in ENTRANCES.values()] or cells
    # the maze key goes to the dead end farthest from the other keys
    free.sort(key=lambda c: -min(math.dist(cell(*c), k[1:]) for k in keys))
    x, z = cell(*free[0])
    L.actor("BP_KeySpawnPoint", x, z, label="KeySpawn_CornMaze", PhotoAngle=270.0)
    candy = [(-40.6, -43.6), (-27.4, -35.6), (-15.9, -36.8), (4.6, -44.4), (14.2, -42.6), (25.6, -26.6), (34.4, -29.2), (31.2, -13.9),
             (25.0, 13.4), (44.4, 6.6), (24.9, 44.6), (43.9, 20.0), (-5.8, 44.4), (19.4, 41.9), (-35.4, 21.6), (-44.4, 44.4), (-43.9, -21.6)]
    for x, z in candy:
        L.actor("BP_CandySpot", x, z, yaw=round(CAMERA + L.rng.uniform(-60, 60)), label=None)
    more = [c for c in cells if c not in free and abs(c[0] - 4) + abs(c[1] - 4) > 3 and c not in ENTRANCES.values()]
    for c in (free[1:] + L.rng.sample(more, 5))[:3]:
        x, z = cell(*c)
        L.actor("BP_CandySpot", x + 1.1, z + 1.1, yaw=round(CAMERA + L.rng.uniform(-40, 40)))
    L.actor("BP_SmartMonster", 49.0, -49.0, y=1.2, label="SmartPumpkinMonster_1", IsAmbusher=True)
    L.actor("BP_SmartMonster", -49.0, 49.0, y=1.5, label="SmartPumpkinMonster_2")


def watchers(L):
    """Faces that peek over the border fence and out of the corn."""
    k = -BORDER + 5
    while k < BORDER - 4:
        L.actor("BP_FenceSpot", k, BORDER, y=1.75, yaw=NORTH)
        L.actor("BP_FenceSpot", BORDER, k, y=1.75, yaw=WEST)
        k += 5.4
    for x, z, rot in L.rng.sample(L.maze_edges, min(44, len(L.maze_edges))):
        L.actor("BP_FenceSpot", x, z, y=1.75, yaw=WEST if rot else NORTH)
    for n in (1, 2):
        L.actor("BP_FenceFace", 0, 0, y=-6.0, label=f"FenceFace_{n}", **({"FirstStage": 3} if n == 2 else {}))


def ground_cover(L):
    e = BORDER - 0.8
    L.scatter("grass_tuft", 520, -e, -e, e, e, (0.5, 0.9), 0.1)
    L.scatter("rock_b", 45, -e, -e, e, e, (0.5, 1.0), 0.3)
    keep = [i for i in L.items if i["model"] in ("grass_tuft", "rock_b")]
    for i in keep:                                  # not on roads, in corridors or in the clearing
        x, z = i["x"], i["z"]
        if on_road(x, z) or abs(x) < 7 and -12 < z < 7:
            L.items.remove(i)
    for x, z in ((-52.6, -30), (-52.8, 12), (-20, -52.8), (30, -52.8), (52.6, -30), (52.8, 28), (-34, 52.6), (30, 52.8), (52.4, 0)):
        L.add(L.rng.choice(["bush", "stump", "rock_a", "bush"]), x, z, L.rng.uniform(0, 360), folder="Nature")


SPOKES = [((-RING, 0), (-MAZE, 0)), ((10, -RING), (10, -MAZE)), ((RING, -10), (MAZE, -10)), ((-10, RING), (-10, MAZE))]


def on_road(x, z, pad=0.0):
    if abs(max(abs(x), abs(z)) - RING) < ROAD_W / 2 - 0.4 + pad:
        return True
    for (x0, z0), (x1, z1) in SPOKES:
        if min(x0, x1) - 1.8 - pad < x < max(x0, x1) + 1.8 + pad and min(z0, z1) - 1.8 - pad < z < max(z0, z1) + 1.8 + pad:
            return True
    return False


# ------------------------------------------------------------------ checks
def check(L):
    problems = []
    step, r = 0.25, 0.42
    n = int(2 * (BORDER + 1) / step)
    solid = bytearray(n * n)
    to = lambda v: int((v + BORDER + 1) / step)

    def block(x0, z0, x1, z1):
        for j in range(max(0, to(z0)), min(n, to(z1) + 1)):
            for i in range(max(0, to(x0)), min(n, to(x1) + 1)):
                solid[j * n + i] = 1
    for w in L.walls:
        if w["h"] < 0.4:                            # a step, not a wall
            continue
        block(w["x"] - w["w"] / 2 - r, w["z"] - w["d"] / 2 - r, w["x"] + w["w"] / 2 + r, w["z"] + w["d"] / 2 + r)
    for c in L.colliders:
        block(c["x"] - c["r"] - r, c["z"] - c["r"] - r, c["x"] + c["r"] + r, c["z"] + c["r"] + r)
    for it in L.items:
        if it["col"] == "box" and it["y"] < 1:
            m = Model(it["model"])
            pts = [rotate(it["rot"], a, b) for a in (m.min[0], m.max[0]) for b in (m.min[2], m.max[2])]
            block(it["x"] + min(p[0] for p in pts) - r, it["z"] + min(p[1] for p in pts) - r,
                  it["x"] + max(p[0] for p in pts) + r, it["z"] + max(p[1] for p in pts) + r)
    start = to(L.start["z"]) * n + to(L.start["x"])
    dist, todo = {start: 0}, [start]
    for c in todo:
        for d in (1, -1, n, -n):
            if not solid[c + d] and c + d not in dist:
                dist[c + d] = dist[c] + step
                todo.append(c + d)

    def reach(x, z, tol=0.0):
        k = int(tol / step)
        best = [dist[(to(z) + b) * n + to(x) + a] for a in range(-k, k + 1) for b in range(-k, k + 1)
                if (to(z) + b) * n + to(x) + a in dist]
        return min(best) if best else None

    cam = (-math.cos(math.radians(50)) * math.sqrt(0.5), math.sin(math.radians(50)), -math.cos(math.radians(50)) * math.sqrt(0.5))

    def hidden(x, y, z):
        for m, bx, bz, rot, s in L.tall:
            if math.hypot(x - bx, z - bz) > 22:
                continue
            ox, oz = rotate(-rot, x + cam[0] * 0.3 - bx, z + cam[2] * 0.3 - bz)
            dx, dz = rotate(-rot, cam[0], cam[2])
            if m.ray((ox, y + cam[1] * 0.3, oz), (dx, cam[1], dz)):
                return True
        return False
    need = {"BP_TrickOrTreatDoor": 0, "BP_KeySpawnPoint": 0, "BP_CandySpot": 1.3, "BP_PosterSpot": 1.3, "BP_Mortimer": 3.2,
            "BP_PumpkinKid": 1.8, "BP_SmartMonster": 0.5, "BP_Portal": 0.8}
    for a in L.actors:
        if a["bp"] not in need:
            continue
        x, z = a["x"], a["z"]
        if a["bp"] == "BP_TrickOrTreatDoor":
            x, z = (x, z - 1.15) if a["yaw"] == NORTH else (x - 1.15, z)
        d = reach(x, z, need[a["bp"]])
        if d is None:
            problems.append(f"{a['label']} at ({x:.1f}, {z:.1f}) cannot be reached")
        a["_d"] = d
        if hidden(x if a["bp"] != "BP_PosterSpot" else x, max(a["y"], 0.7), z):
            problems.append(f"{a['label']} at ({x:.1f}, {z:.1f}) is hidden from the camera by a building")
    keys = [a for a in L.actors if a["bp"] == "BP_KeySpawnPoint"]
    near = min(math.dist((a["x"], a["z"]), (b["x"], b["z"])) for a in keys for b in keys if a is not b)
    if near < 18:
        problems.append(f"two key spots are only {near:.0f} m apart")
    walk = [a["_d"] for a in keys if a["_d"]]
    print(f"walk from the portal to a key: {min(walk):.0f} to {max(walk):.0f} m; closest pair of keys {near:.0f} m; "
          f"{len(dist) * step * step:.0f} m2 walkable")
    for a in L.actors:
        a.pop("_d", None)
    return problems


def generate(seed):
    L = Layout(seed)
    cells = maze(L)
    clearing(L)
    farmhouse_yard(L)
    orchard(L)
    barn_yard(L)
    wheat_field(L)
    family_plot(L)
    slaughter_yard(L)
    scarecrow_field(L)
    pumpkin_patch(L)
    roads(L)
    border(L)
    posts_posters(L)
    spots(L, cells)
    watchers(L)
    ground_cover(L)
    problems = check(L)
    out = {"name": "Blackroot Farm", "seed": seed, "size": 2 * (BORDER + 1), "ground_size": 140.0,
           "player_start": L.start, "items": L.items, "walls": L.walls, "colliders": L.colliders, "lights": L.lights,
           "actors": L.actors, "maze_edges": L.maze_edges}
    return out, problems, L


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--out", default=os.path.join(HERE, "farm_layout.json"))
    args = ap.parse_args()
    data, problems, L = generate(args.seed)
    if problems:
        print("\n".join("PROBLEM: " + p for p in problems))
        sys.exit("farm_layout.json not written")
    with open(args.out, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"{len(data['items'])} models, {len(data['walls'])} walls, {len(data['lights'])} lights, {L.count}")
