"""
gen_layout.py
Generates suburb_layout.json: the "Hollow Lane" Halloween suburb maze, as a list
of placed Kenney models, invisible collision walls, lights and gameplay spots.
build_suburb.py (Unreal) and the three.js preview both read that file, so
the preview shows exactly what Unreal builds.

Run with plain Python 3 (no dependencies):
    python gen_layout.py            -> writes suburb_layout.json next to this file
    python gen_layout.py --seed 7   -> a different maze / decoration roll

Coordinate frame (glTF / three.js): metres, Y up, ground plane X/Z.
    +X = east, -Z = north. rot = degrees about +Y (counter-clockwise seen
    from above), so a model's +Z front faces south at rot 0, east at 90,
    north at 180, west at 270. build_suburb.py converts this frame to Unreal.

Layout: a 16 x 16 grid of 7 m tiles. Streets run on rows/columns 0, 5, 10, 15
(a 4 x 4 grid of intersections, 3 x 3 blocks of 28 m). The centre block is the
graveyard (the goal, its gate on the north street). The other 8 blocks hold two
houses each, back to back, split by a fence. Some street segments between
intersections are closed (road works, a car crash, a spooky barricade, or a
cul-de-sac), chosen so the streets form a maze: one main route from the start
corner (south-west) to the graveyard gate, plus dead ends and one loop. A strip
of autumn forest behind a fence closes the map.
"""
import argparse
import json
import math
import os
import random

T = 7.0                 # tile size in metres (1 Kenney city-kit unit)
GRID = 16               # tiles per side (0..15)
STREET = [0, 5, 10, 15]  # street rows / columns
MARGIN = 2              # forest tiles outside the outer street ring
HALF = GRID / 2.0

# Metres per model unit, per kit (Kenney models are in arbitrary units).
SCALE = {"suburban": 7.0, "roads": 7.0, "car": 1.7, "nature": 5.5, "graveyard": 2.5}

# Footprint half-sizes (x, z) of the suburban buildings, in model units.
HOUSE_HALF = {
    "a": (0.65, 0.51), "b": (0.91, 0.57), "c": (0.64, 0.51), "d": (0.88, 0.51),
    "e": (0.65, 0.51), "f": (0.71, 0.70), "g": (0.73, 0.59), "h": (0.65, 0.46),
    "i": (0.64, 0.51), "j": (0.69, 0.46), "k": (0.46, 0.51), "l": (0.52, 0.51),
    "m": (0.71, 0.71), "n": (0.89, 0.69), "o": (0.64, 0.51), "p": (0.62, 0.50),
    "q": (0.62, 0.46), "r": (0.51, 0.51), "s": (0.70, 0.54), "t": (0.66, 0.70),
    "u": (0.71, 0.54),
}
# Spookier subset first; variation b = brick/orange roofs, c = slate roofs.
HOUSE_TYPES = list("abcdefghijlnopstu")
HOUSE_TEX = ["b", "c", "b", "c", "a", "c", "b", "c"]

DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
CCW = {"E": "N", "N": "W", "W": "S", "S": "E"}   # +90 deg about +Y
# Openings of each road piece at rot 0 (measured from the models).
ROAD_PIECES = [
    ("road-crossroad", {"N", "S", "E", "W"}),
    ("road-intersection", {"W", "E", "S"}),
    ("road-straight", {"E", "W"}),
    ("road-bend", {"W", "S"}),
    ("road-end-round", {"E"}),
]


class Layout:
    def __init__(self, rng):
        self.rng = rng
        self.items, self.walls, self.colliders, self.lights = [], [], [], []
        self.spots = {}

    def add(self, kit, model, x, z, rot=0.0, s=None, col="none", tex=None, y=0.0):
        it = {"kit": kit, "model": model, "x": round(x, 3), "z": round(z, 3),
              "rot": round(rot % 360, 2), "s": s if s is not None else SCALE[kit], "col": col}
        if y:
            it["y"] = round(y, 3)
        if tex:
            it["tex"] = tex
        self.items.append(it)
        return it

    def wall(self, x, z, w, d, h=3.0):
        """Invisible blocking box, w along X, d along Z (axis aligned)."""
        self.walls.append({"x": round(x, 3), "z": round(z, 3), "w": round(w, 3), "d": round(d, 3), "h": h})

    def trunk(self, x, z, r=0.5, h=3.0):
        """Invisible cylinder so tree trunks block without the canopy blocking."""
        self.colliders.append({"x": round(x, 3), "z": round(z, 3), "r": r, "h": h})

    def light(self, x, y, z, color, intensity, radius, kind="pumpkin"):
        self.lights.append({"x": round(x, 3), "y": round(y, 3), "z": round(z, 3), "color": color,
                            "intensity": intensity, "radius": radius, "kind": kind})


def tile_center(i, j):
    return (i - HALF + 0.5) * T, (j - HALF + 0.5) * T


def local_to_world(cx, cz, face_rot, lx, lz):
    """Lot-local (front = +Z) to world, for a lot centred at cx,cz rotated by face_rot."""
    a = math.radians(face_rot)
    # rotation about +Y: x' = x cos + z sin, z' = -x sin + z cos
    return cx + lx * math.cos(a) + lz * math.sin(a), cz - lx * math.sin(a) + lz * math.cos(a)


# ----------------------------------------------------------------------------- maze
def node_edges():
    edges = []
    for b in range(4):
        for a in range(3):
            edges.append(((a, b), (a + 1, b)))          # horizontal street segment
    for a in range(4):
        for b in range(3):
            edges.append(((a, b), (a, b + 1)))          # vertical street segment
    return edges


START_NODE = (0, 3)
GATE_EDGE = ((1, 1), (2, 1))   # north street of the centre block


def bfs(open_edges, start):
    adj = {}
    for u, v in open_edges:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, []).append(u)
    dist, todo = {start: 0}, [start]
    while todo:
        u = todo.pop(0)
        for v in adj.get(u, []):
            if v not in dist:
                dist[v] = dist[u] + 1
                todo.append(v)
    return dist, adj


def make_maze(rng):
    """Random spanning tree over the 16 intersections that keeps the gate street
    open, picked (out of many rolls) for a long route to the gate and many dead
    ends; then one extra street is reopened to make a loop."""
    edges = node_edges()
    best = None
    for _ in range(400):
        parent = {}

        def find(n):
            while parent.get(n, n) != n:
                n = parent[n]
            return n

        tree = [GATE_EDGE]
        parent[find(GATE_EDGE[0])] = find(GATE_EDGE[1])
        order = edges[:]
        rng.shuffle(order)
        for u, v in order:
            if (u, v) == GATE_EDGE:
                continue
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
                tree.append((u, v))
        dist, adj = bfs(tree, START_NODE)
        route = min(dist[GATE_EDGE[0]], dist[GATE_EDGE[1]])
        dead_ends = sum(1 for n, vs in adj.items() if len(vs) == 1 and n != START_NODE)
        score = route * 3 + dead_ends
        if best is None or score > best[0]:
            best = (score, tree)
    tree = best[1]
    closed = [e for e in edges if e not in tree]
    # Reopen one closed street far from the start: a loop to escape the monster.
    dist, _ = bfs(tree, START_NODE)
    closed.sort(key=lambda e: -(dist[e[0]] + dist[e[1]]))
    loop = closed.pop(0)
    return tree + [loop], closed


# ----------------------------------------------------------------------------- roads
def edge_tiles(edge):
    (a1, b1), (a2, b2) = edge
    if b1 == b2:   # horizontal
        return [(STREET[a1] + k, STREET[b1]) for k in range(1, 5)]
    return [(STREET[a1], STREET[b1] + k) for k in range(1, 5)]


def build_roads(L, closed):
    road = set()
    for i in range(GRID):
        for j in range(GRID):
            if i in STREET or j in STREET:
                road.add((i, j))
    rng = L.rng
    kinds = ["culdesac", "roadwork", "crash", "spooky", "culdesac", "spooky", "roadwork", "crash"]
    rng.shuffle(kinds)
    closures = []
    for n, e in enumerate(closed):
        kind = kinds[n % len(kinds)]
        tiles = edge_tiles(e)
        if kind == "culdesac":
            road.discard(tiles[1])
            road.discard(tiles[2])
        closures.append((e, kind, tiles))

    for (i, j) in sorted(road):
        need = {d for d, (di, dj) in DIRS.items() if (i + di, j + dj) in road}
        x, z = tile_center(i, j)
        placed = False
        for model, opens in ROAD_PIECES:
            if len(opens) != len(need):
                continue
            cur, rot = set(opens), 0
            for _ in range(4):
                if cur == need:
                    L.add("roads", model, x, z, rot, col="box")
                    placed = True
                    break
                cur, rot = {CCW[d] for d in cur}, rot + 90
            if placed:
                break
        if not placed:
            L.add("roads", "road-square", x, z, 0, col="box")
    return road, closures


def build_closures(L, closures):
    rng = L.rng
    for (e, kind, tiles) in closures:
        horizontal = e[0][1] == e[1][1]
        # The closure sits on the border between the 2nd and 3rd tile (block midline).
        (x1, z1), (x2, z2) = tile_center(*tiles[1]), tile_center(*tiles[2])
        mx, mz = (x1 + x2) / 2, (z1 + z2) / 2
        across = 90 if horizontal else 0      # rot that lays a model's X axis across the street
        # unit vector across the street, in world X/Z
        ax, az = (0.0, 1.0) if horizontal else (1.0, 0.0)
        if horizontal:
            L.wall(mx, mz, 0.8, T + 1.0)
        else:
            L.wall(mx, mz, T + 1.0, 0.8)

        def across_pt(t, off=0.0):
            # t along the street width (-T/2..T/2), off along the street
            return mx + ax * t + (off if horizontal else 0), mz + az * t + (0 if horizontal else off)

        if kind == "culdesac":
            # grass gap: hedge-like fence, a pumpkin patch and a scarecrow
            for t in (-2.4, 0.0, 2.4):
                x, z = across_pt(t)
                L.add("suburban", "fence", x, z, across, s=[7.0, 7.0, 7.0], col="box")
            for k in range(7):
                x, z = across_pt(rng.uniform(-3, 3), rng.uniform(1.0, 3.0) * rng.choice([-1, 1]))
                L.add("graveyard", rng.choice(["pumpkin", "pumpkin-tall"]), x, z, rng.uniform(0, 360), s=rng.uniform(2.4, 3.4))
            x, z = across_pt(0, 3.5)
            L.add("graveyard", "character-keeper", x, z, rng.uniform(0, 360), s=2.2)
            x, z = across_pt(0, -3.5)
            L.add("graveyard", "hay-bale-bundled", x, z, across, s=2.5)
            for t in (-4.2, 4.2):
                x, z = across_pt(rng.choice([-1.8, 1.8]), t)
                tr = L.add("nature", rng.choice(["tree_oak_fall", "tree_detailed_fall", "tree_fat_fall"]), x, z, rng.uniform(0, 360))
                L.trunk(x, z)
        elif kind == "roadwork":
            for t in (-2.6, -0.9, 0.9, 2.6):
                x, z = across_pt(t)
                L.add("roads", "construction-fence", x, z, across + 90, col="none")
            for t in (-3.0, -1.0, 1.0, 3.0):
                x, z = across_pt(t, -1.4)
                L.add("roads", "construction-cone", x, z, rng.uniform(0, 360))
                x, z = across_pt(t * 0.8, 1.4)
                L.add("roads", "construction-cone", x, z, rng.uniform(0, 360))
            x, z = across_pt(-3.1, 0.8)
            L.add("roads", "construction-light", x, z, 0)
            L.light(x, 1.6, z, [1.0, 0.55, 0.1], 20, 500, "warning")
            x, z = across_pt(2.0, -0.7)
            L.add("graveyard", "pumpkin-carved", x, z, rng.uniform(0, 360), s=2.2)
            L.light(x, 0.4, z, [1.0, 0.45, 0.1], 25, 450)
        elif kind == "crash":
            street_rot = 90 if horizontal else 0   # car length (model Z) along the street
            x, z = across_pt(-1.6, 0.6)
            L.add("car", rng.choice(["sedan", "suv", "van"]), x, z, street_rot + 70, col="box")
            x, z = across_pt(1.7, -0.6)
            L.add("car", rng.choice(["police", "taxi", "hatchback-sports"]), x, z, street_rot - 115, col="box")
            for k in range(4):
                x, z = across_pt(rng.uniform(-3, 3), rng.uniform(-3, 3))
                L.add("car", rng.choice(["debris-tire", "debris-door", "box"]), x, z, rng.uniform(0, 360))
            for t in (-3.1, 3.1):
                x, z = across_pt(t, 2.6)
                L.add("roads", "construction-cone", x, z, 0)
        else:  # spooky barricade
            for t in (-2.5, 0.0, 2.5):
                x, z = across_pt(t)
                L.add("graveyard", "iron-fence", x, z, across, s=[2.5, 2.5, 2.5])
            for t in (-3.0, -1.5, 1.2, 3.0):
                x, z = across_pt(t, -1.0)
                L.add("graveyard", rng.choice(["pumpkin-carved", "pumpkin-tall-carved"]), x, z, rng.uniform(150, 210), s=2.2)
                L.light(x, 0.4, z, [1.0, 0.45, 0.1], 25, 450)
            x, z = across_pt(-0.6, -1.6)
            L.add("graveyard", "hay-bale", x, z, across, s=2.5)
            x, z = across_pt(1.8, 1.5)
            L.add("graveyard", "gravestone-cross", x, z, across + 180, s=2.5)


# ----------------------------------------------------------------------------- lots
def build_lot(L, cx, cz, face, w=28.0, d=14.0):
    """One house lot. cx,cz = lot centre, face = rot that turns local +Z (front) to the street."""
    rng = L.rng
    def P(lx, lz):
        return local_to_world(cx, cz, face, lx, lz)

    htype = L.next_house()
    hx2, hz2 = HOUSE_HALF[htype]
    hw, hd = hx2 * T, hz2 * T
    side = rng.choice([-1, 1])                    # house + driveway on this side, garden on the other
    # zones along local X (for side=+1): garden [-w/2, house_left) | house | driveway [w/2-4, w/2]
    drive_x = side * (w / 2 - 2.2)
    hx = side * (w / 2 - 4.6 - hw - rng.uniform(0.0, 1.2))
    hz = -d / 2 + 0.6 + hd
    front = hz + hd
    x, z = P(hx, hz)
    L.add("suburban", f"building-type-{htype}", x, z, face, col="box", tex=L.next_tex())
    L.house_count += 1

    # walkway door -> sidewalk
    pz = front + 1.4
    while pz < d / 2:
        x, z = P(hx, pz)
        L.add("suburban", "path-stones-long", x, z, face)
        pz += 2.8
    # driveway with a parked car (some lots)
    pz = d / 2 - 1.4
    while pz > hz - 1.0:
        x, z = P(drive_x, pz)
        L.add("suburban", "driveway-long", x, z, face, s=[9.5, 7.0, 7.0])
        pz -= 2.8
    if rng.random() < 0.6:
        x, z = P(drive_x, (front + hz) / 2 + rng.uniform(-0.5, 1.5))
        L.add("car", rng.choice(["sedan", "suv", "van", "hatchback-sports", "truck"]), x, z,
              face + rng.choice([0, 180]) + rng.uniform(-4, 4), col="box")

    # jack-o'-lanterns on the porch / steps, with lights
    porch = [(-1.6, 0.7), (1.6, 0.7), (-1.5, 2.0), (1.5, 2.3), (-2.6, 0.9)]
    for k, (ox, oz) in enumerate(porch[:rng.randint(2, 5)]):
        x, z = P(hx + ox, front + oz)
        carved = k < 3 or rng.random() < 0.5
        model = rng.choice(["pumpkin-carved", "pumpkin-tall-carved"]) if carved else rng.choice(["pumpkin", "pumpkin-tall"])
        L.add("graveyard", model, x, z, face + rng.uniform(-25, 25), s=rng.uniform(2.4, 3.0))
        if carved:
            L.light(x, 0.5, z, [1.0, 0.42, 0.08], 30, 520)

    # bushes along the house front
    for ox in (-hw + 1.0, hw - 1.0):
        x, z = P(hx + ox, front + 0.6)
        L.add("suburban", "planter", x, z, face)

    # the garden side: two fall trees, a Halloween decoration, hedge and pumpkins
    g0, g1 = -w / 2 + 1.0, abs(hx) - hw - 1.0          # garden span in u, where local x = side * u
    trees = ["tree_oak_fall", "tree_default_fall", "tree_detailed_fall", "tree_fat_fall", "tree_plateau_fall", "tree_tall_fall"]
    for (tx, tz) in ((g0 + 2.6, d / 2 - 2.8), (g0 + 2.2, -d / 2 + 2.6)):
        x, z = P(side * tx, tz)          # garden coordinates u are negative: local x = side * u
        L.add("nature", rng.choice(trees), x, z, rng.uniform(0, 360), s=rng.uniform(5.0, 6.4))
        L.trunk(x, z)
    mid = (g0 + 4.5 + g1) / 2
    L.next_decor()(L, P, side * mid, rng.uniform(-1.0, 1.5), face)
    if rng.random() < 0.6:   # low hedge along the sidewalk
        hxp = g0 + 5.0
        while hxp < g1:
            x, z = P(side * hxp, d / 2 - 0.7)
            L.add("suburban", "planter", x, z, face + 90)
            hxp += 2.4
    for k in range(rng.randint(3, 6)):
        x, z = P(side * rng.uniform(g0 + 4.0, max(g0 + 4.5, g1)), rng.uniform(front - 1.0, d / 2 - 1.6))
        L.add("graveyard", rng.choice(["pumpkin", "pumpkin-tall", "pumpkin", "pumpkin-carved"]), x, z, rng.uniform(0, 360),
              s=rng.uniform(2.2, 3.2))
    if rng.random() < 0.5:
        x, z = P(side * rng.uniform(g0 + 4.0, max(g0 + 4.5, g1)), rng.uniform(-d / 2 + 1.5, front - 1.0))
        L.add("nature", "mushroom_redGroup", x, z, rng.uniform(0, 360), s=4.0)


def decor_graves(L, P, lx, lz, face):
    for k, ox in enumerate((-2.2, 0.0, 2.2)):
        x, z = P(lx + ox, lz - 0.6 * (k % 2))
        L.add("graveyard", L.rng.choice(["gravestone-round", "gravestone-cross", "gravestone-roof", "gravestone-bevel"]),
              x, z, face + L.rng.uniform(-12, 12), s=2.2)
    x, z = P(lx, lz + 1.6)
    L.add("graveyard", "character-skeleton", x, z, face + 180, s=2.2, y=0.0)


def decor_ghost(L, P, lx, lz, face):
    x, z = P(lx, lz)
    L.add("graveyard", "character-ghost", x, z, face, s=2.4)
    for ox in (-1.6, 1.6):
        x, z = P(lx + ox, lz + 0.8)
        L.add("graveyard", "lantern-candle", x, z, 0, s=2.5)
        L.light(x, 0.8, z, [0.55, 0.9, 0.5], 18, 380, "lantern")


def decor_haybale(L, P, lx, lz, face):
    x, z = P(lx, lz)
    L.add("graveyard", "hay-bale", x, z, face, s=2.5)
    for ox in (-0.7, 0.6):
        x, z = P(lx + ox, lz)
        L.add("graveyard", "pumpkin-carved", x, z, face, s=1.8, y=0.92)
        L.light(x, 1.3, z, [1.0, 0.42, 0.08], 25, 450)
    x, z = P(lx + 1.8, lz + 0.8)
    L.add("graveyard", "character-keeper", x, z, face, s=2.2)


def decor_coffin(L, P, lx, lz, face):
    x, z = P(lx, lz)
    L.add("graveyard", "coffin", x, z, face + 90, s=2.5)
    x, z = P(lx + 1.8, lz + 0.4)
    L.add("graveyard", "character-zombie", x, z, face + 200, s=2.2)
    x, z = P(lx - 1.7, lz + 0.3)
    L.add("graveyard", "candle-multiple", x, z, 0, s=2.5)
    L.light(x, 0.6, z, [1.0, 0.6, 0.25], 15, 350, "candle")


def decor_pumpkinpatch(L, P, lx, lz, face):
    for k in range(6):
        x, z = P(lx + L.rng.uniform(-2.5, 2.5), lz + L.rng.uniform(-1.2, 1.2))
        L.add("graveyard", L.rng.choice(["pumpkin", "pumpkin-tall"]), x, z, L.rng.uniform(0, 360), s=L.rng.uniform(2.4, 3.4))
    x, z = P(lx, lz + 1.6)
    L.add("graveyard", "pumpkin-tall-carved", x, z, face, s=2.8)
    L.light(x, 0.5, z, [1.0, 0.42, 0.08], 30, 500)


DECORS = [decor_graves, decor_ghost, decor_haybale, decor_coffin, decor_pumpkinpatch]


def build_house_block(L, a, b, facing):
    """Two lots back to back. facing 'NS': fronts on the north and south streets."""
    i0, j0 = STREET[a] + 1, STREET[b] + 1
    (x0, z0), (x1, z1) = tile_center(i0, j0), tile_center(i0 + 3, j0 + 3)
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    W = 4 * T
    if facing == "NS":
        build_lot(L, cx, cz - W / 4, 180)   # front north
        build_lot(L, cx, cz + W / 4, 0)     # front south
        fence_line(L, cx - W / 2, cz, cx + W / 2, cz)
    else:
        build_lot(L, cx + W / 4, cz, 90)    # front east
        build_lot(L, cx - W / 4, cz, 270)   # front west
        fence_line(L, cx, cz - W / 2, cx, cz + W / 2)


def fence_line(L, x0, z0, x1, z1, model="fence", kit="suburban", seg_units=0.48, wall=True):
    length = math.hypot(x1 - x0, z1 - z0)
    s = SCALE[kit]
    n = max(1, round(length / (seg_units * s)))
    sx = length / n / seg_units                       # stretch along the fence to close gaps
    rot = 0 if abs(z1 - z0) < 1e-6 else 90            # model runs along X
    for k in range(n):
        t = (k + 0.5) / n
        L.add(kit, model, x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, rot, s=[round(sx, 3), s, s], col="box")
    if wall:
        if rot == 0:
            L.wall((x0 + x1) / 2, z0, length, 0.6)
        else:
            L.wall(x0, (z0 + z1) / 2, 0.6, length)


# ----------------------------------------------------------------------------- graveyard
def build_graveyard(L, a, b):
    rng = L.rng
    i0, j0 = STREET[a] + 1, STREET[b] + 1
    (x0, z0), (x1, z1) = tile_center(i0, j0), tile_center(i0 + 3, j0 + 3)
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    h = 2 * T - 0.8                     # fence inset from the sidewalk
    gs = 2.5
    # iron fence: the model's bars sit at local z ~ -0.33 units; rot turns bars toward the outside
    def iron_run(xa, za, xb, zb, rot):
        length = math.hypot(xb - xa, zb - za)
        n = max(1, round(length / gs))
        seg = length / n                 # metres per piece; the model is 1 unit long
        for k in range(n):
            t = (k + 0.5) / n
            px, pz = xa + (xb - xa) * t, za + (zb - za) * t
            L.add("graveyard", rng.choice(["iron-fence"] * 5 + ["iron-fence-damaged"]), px, pz, rot,
                  s=[round(seg, 3), gs, gs], col="box")
    gate = 2.8
    # north side (gate in the middle), model bars toward -Z (north) at rot 0
    iron_run(cx - h, cz - h, cx - gate, cz - h, 180)
    iron_run(cx + gate, cz - h, cx + h, cz - h, 180)
    iron_run(cx - h, cz + h, cx + h, cz + h, 0)
    iron_run(cx - h, cz - h, cx - h, cz + h, 270)
    iron_run(cx + h, cz - h, cx + h, cz + h, 90)
    L.wall(cx - (h + gate) / 2, cz - h, h - gate, 0.6)
    L.wall(cx + (h + gate) / 2, cz - h, h - gate, 0.6)
    L.wall(cx, cz + h, 2 * h, 0.6)
    L.wall(cx - h, cz, 0.6, 2 * h)
    L.wall(cx + h, cz, 0.6, 2 * h)
    for sx in (-1, 1):
        L.add("graveyard", "pillar-square", cx + sx * (gate + 0.3), cz - h, 0, s=3.0, col="box")
        L.add("graveyard", "lantern-candle", cx + sx * (gate + 0.3), cz - h, 0, s=2.5, y=2.0)
        L.light(cx + sx * (gate + 0.3), 2.8, cz - h, [0.5, 1.0, 0.45], 40, 700, "lantern")
    L.add("graveyard", "lightpost-double", cx - 6, cz - h + 3, 90, s=3.5, col="box")
    L.light(cx - 6, 4.2, cz - h + 3, [0.55, 1.0, 0.5], 60, 1100, "lantern")
    L.add("graveyard", "lightpost-double", cx + 6, cz - h + 3, 90, s=3.5, col="box")
    L.light(cx + 6, 4.2, cz - h + 3, [0.55, 1.0, 0.5], 60, 1100, "lantern")

    # the crypt (goal), door facing the gate (north)
    L.add("graveyard", "crypt-large", cx, cz + 3.0, 180, s=3.5, col="box")
    L.add("graveyard", "crypt-large-roof", cx, cz + 3.0, 180, s=3.5)
    L.spots["goal"] = {"x": cx, "z": round(cz + 3.0 - 1.2 * 3.5 - 1.2, 3)}
    for sx in (-1, 1):
        L.add("graveyard", "fire-basket", cx + sx * 3.6, cz - 2.2, 0, s=3.0)
        L.light(cx + sx * 3.6, 1.2, cz - 2.2, [1.0, 0.5, 0.15], 60, 900, "fire")
    L.add("graveyard", "altar-stone", cx, cz - 4.2, 0, s=2.5, col="box")
    for ox in (-0.8, 0.0, 0.8):
        L.add("graveyard", "candle-multiple", cx + ox, cz - 4.2, 0, s=2.0, y=1.2)
    L.light(cx, 2.0, cz - 4.2, [1.0, 0.6, 0.25], 30, 500, "candle")

    # rows of graves on both sides of the central path
    stones = ["gravestone-round", "gravestone-cross", "gravestone-roof", "gravestone-bevel", "gravestone-decorative",
              "gravestone-broken", "gravestone-wide", "cross-wood", "gravestone-cross-large"]
    for sx in (-1, 1):
        for row in range(4):
            for col in range(2):
                gx = cx + sx * (5.5 + col * 3.2) + rng.uniform(-0.3, 0.3)
                gz = cz - 9.5 + row * 4.2
                L.add("graveyard", rng.choice(stones), gx, gz, 180 + rng.uniform(-10, 10), s=2.5, col="box")
                if rng.random() < 0.5:
                    L.add("graveyard", "grave", gx, gz + 1.7, 180, s=2.2)
                if rng.random() < 0.3:
                    L.add("graveyard", "candle", gx + 0.7, gz - 0.6, 0, s=2.5)
    for (px, pz) in ((-11, -11), (11, -11), (-11, 11), (11, 11), (-11, 2), (11, 4)):
        L.add("graveyard", rng.choice(["pine-fall", "pine-fall-crooked", "pine-crooked"]), cx + px, cz + pz,
              rng.uniform(0, 360), s=3.6)
        L.trunk(cx + px, cz + pz, 0.7)
    L.add("graveyard", "character-ghost", cx - 3.0, cz + 8.5, 200, s=2.4, y=0.5)
    L.add("graveyard", "character-vampire", cx + 2.6, cz - 6.5, 150, s=2.3)
    L.add("graveyard", "shovel-dirt", cx + 8.5, cz + 9.0, 30, s=2.5)
    L.add("graveyard", "coffin", cx - 8.5, cz + 9.5, 75, s=2.5)
    L.add("graveyard", "urn-round", cx - 1.5, cz - 6.0, 0, s=2.5)
    L.add("graveyard", "urn-round", cx + 1.5, cz - 6.0, 0, s=2.5)
    for k in range(10):
        L.add("graveyard", rng.choice(["pumpkin", "pumpkin-tall", "pumpkin-carved"]),
              cx + rng.uniform(-12, 12), cz + rng.uniform(-12, 12), rng.uniform(0, 360), s=2.0)


# ----------------------------------------------------------------------------- street furniture, edges
def build_streetlights(L, rng):
    # one curved street light at a corner of most intersections
    for a in range(4):
        for b in range(4):
            if rng.random() < 0.25:
                continue
            i, j = STREET[a], STREET[b]
            x, z = tile_center(i, j)
            # corner offset toward the block interior (avoid the outer forest side)
            sx = 1 if a < 3 else -1
            sz = 1 if b < 3 else -1
            px, pz = x + sx * (T / 2 + 0.6), z + sz * (T / 2 + 0.6)
            # arm points along local -Z; turn it toward the intersection
            rot = math.degrees(math.atan2(sx, sz))  # local -Z -> direction (-sx, -sz)
            L.add("roads", "light-curved", px, pz, rot, col="box")
            hx, hz = local_to_world(px, pz, rot, 0, -0.17 * T)
            L.light(hx, 4.3, hz, [0.75, 0.8, 1.0], 80, 1600, "street")


def build_parked_cars(L, open_edges, rng):
    cars = ["sedan", "suv", "van", "hatchback-sports", "taxi", "truck", "delivery"]
    for e in rng.sample(open_edges, 5):
        tiles = edge_tiles(e)
        i, j = tiles[rng.choice([0, 3])]
        x, z = tile_center(i, j)
        horizontal = e[0][1] == e[1][1]
        side = rng.choice([-1, 1])
        if horizontal:
            L.add("car", rng.choice(cars), x, z + side * 1.9, 90 + (0 if side > 0 else 180), col="box")
        else:
            L.add("car", rng.choice(cars), x + side * 1.9, z, 0 if side > 0 else 180, col="box")


def build_border(L, rng):
    lo = (-HALF) * T                     # outer edge of the outer streets
    hi = (HALF) * T
    # fence + wall right behind the outer sidewalks
    fence_line(L, lo - 0.4, lo - 0.4, hi + 0.4, lo - 0.4)
    fence_line(L, lo - 0.4, hi + 0.4, hi + 0.4, hi + 0.4)
    fence_line(L, lo - 0.4, lo - 0.4, lo - 0.4, hi + 0.4)
    fence_line(L, hi + 0.4, lo - 0.4, hi + 0.4, hi + 0.4)
    # autumn forest in the margin
    trees = ["tree_oak_fall", "tree_default_fall", "tree_detailed_fall", "tree_fat_fall", "tree_tall_fall",
             "tree_cone_fall", "tree_plateau_fall", "tree_simple_fall"]
    step = 4.2
    m = MARGIN * T
    v = lo - m + 1.5
    while v < hi + m - 1.0:
        for depth in (2.0, 6.0, 10.5):
            for (x, z) in ((v, lo - depth), (v, hi + depth), (lo - depth, v), (hi + depth, v)):
                x += rng.uniform(-1.2, 1.2)
                z += rng.uniform(-1.2, 1.2)
                if rng.random() < 0.2:
                    L.add("graveyard", rng.choice(["pine-fall", "pine-fall-crooked"]), x, z, rng.uniform(0, 360), s=rng.uniform(3.0, 4.0))
                else:
                    L.add("nature", rng.choice(trees), x, z, rng.uniform(0, 360), s=rng.uniform(5.0, 7.0))
        v += step


# ----------------------------------------------------------------------------- main
def generate(seed):
    rng = random.Random(seed)
    L = Layout(rng)
    houses = HOUSE_TYPES[:]
    rng.shuffle(houses)
    L.house_count = 0
    L.next_house = lambda: houses[L.house_count % len(houses)]
    tex_i = iter(range(10 ** 6))
    L.next_tex = lambda: HOUSE_TEX[next(tex_i) % len(HOUSE_TEX)]
    decor = DECORS[:]
    rng.shuffle(decor)
    dec_i = iter(range(10 ** 6))
    L.next_decor = lambda: decor[next(dec_i) % len(decor)]

    open_edges, closed = make_maze(rng)
    road, closures = build_roads(L, closed)
    build_closures(L, closures)
    for a in range(3):
        for b in range(3):
            if (a, b) == (1, 1):
                build_graveyard(L, a, b)
            else:
                build_house_block(L, a, b, "NS" if (a + b) % 2 == 0 else "EW")
    build_streetlights(L, rng)
    build_parked_cars(L, [e for e in open_edges if e != GATE_EDGE], rng)
    build_border(L, rng)

    sx, sz = tile_center(STREET[START_NODE[0]], STREET[START_NODE[1]])
    L.spots["player_start"] = {"x": sx, "z": sz, "rot": 180}
    far = [(3, 0), (3, 3)]
    L.spots["monsters"] = [dict(zip(("x", "z"), tile_center(STREET[a], STREET[b]))) for a, b in far]
    size = (GRID + 2 * MARGIN) * T
    return {
        "name": "Hollow Lane",
        "seed": seed,
        "tile": T,
        "bounds": {"x": 0, "z": 0, "size": size},
        "maze": {"open": open_edges, "closed": [[list(e[0]), list(e[1]), k] for e, k, _ in closures],
                 "start_node": START_NODE, "gate_edge": GATE_EDGE},
        "house_count": L.house_count,
        "items": L.items, "walls": L.walls, "colliders": L.colliders, "lights": L.lights, "spots": L.spots,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "suburb_layout.json"))
    args = ap.parse_args()
    data = generate(args.seed)
    with open(args.out, "w") as f:
        json.dump(data, f, indent=0)
    print(f"{args.out}: {len(data['items'])} models, {data['house_count']} houses, {len(data['walls'])} walls, "
          f"{len(data['lights'])} lights; closed streets: {[k for *_, k in data['maze']['closed']]}")
