"""
paint_ground.py
Paints T_FarmGround.jpg (the whole farm floor: grass, dirt roads, worn yards, maze
corridors, ploughed soil, the ritual circle) from farm_layout.json.

    pip install numpy pillow
    python paint_ground.py
Run it again after changing the layout. North is up, 1 pixel = 3.4 cm.
"""
import json
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import gen_farm_layout as g

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(g.MODELS, "..", "Farm_Generated")
layout = json.load(open(os.path.join(HERE, "farm_layout.json")))
SIZE, W = 4096, layout["ground_size"]
rng = np.random.default_rng(3)
px = lambda v: (v + W / 2) / W * SIZE
k = SIZE / W


def noise(cells, octaves=4):
    out, amp, tot = np.zeros((SIZE, SIZE), np.float32), 1.0, 0.0
    for o in range(octaves):
        n = cells * 2 ** o
        im = Image.fromarray(rng.random((n, n), dtype=np.float32)).resize((SIZE, SIZE), Image.BICUBIC)
        out += np.asarray(im) * amp
        tot += amp
        amp *= 0.55
    out /= tot
    return (out - out.min()) / (out.max() - out.min())


big, mid, fine = noise(9), noise(40), noise(320, 3)
wobble = (mid - 0.5) * 0.9 + (fine - 0.5) * 0.35


def mask(draw_fn, soft=0.6, rough=1.0):
    """Shape drawn by draw_fn -> soft mask with a ragged edge. soft in metres."""
    im = Image.new("L", (SIZE // 2, SIZE // 2), 0)
    draw_fn(ImageDraw.Draw(im), lambda v: px(v) / 2, k / 2)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(soft * k / 2)).resize((SIZE, SIZE), Image.BILINEAR), np.float32) / 255
    return np.clip((a + wobble * rough * 0.75 - 0.5) * 3.2 + 0.5, 0, 1)


col = lambda *c: np.array(c, np.float32)
img = np.empty((SIZE, SIZE, 3), np.float32)
g0, g1, g2 = col(58, 62, 38), col(82, 80, 46), col(44, 48, 34)
img[:] = g0
img += (g1 - g0) * np.clip(big * 1.7 - 0.45, 0, 1)[..., None]
img += (g2 - g0) * np.clip(mid * 1.9 - 0.9, 0, 1)[..., None]


def blend(m, c, c2=None, by=None):
    global img
    c = c if c2 is None else c + (c2 - c) * by[..., None]
    img = img * (1 - m[..., None]) + c * m[..., None]


def rect(d, p, s, x0, z0, x1, z1):
    d.rectangle([p(x0), p(z0), p(x1), p(z1)], fill=255)


DIRT, DIRT2, SOIL, SOIL2 = col(104, 82, 58), col(78, 60, 43), col(62, 45, 32), col(46, 34, 26)
# forest floor outside the fence
blend(1 - mask(lambda d, p, s: rect(d, p, s, -55, -55, 55, 55), 1.5), col(38, 38, 28), col(58, 45, 30), mid)
# worn yards, then soil fields
blend(mask(lambda d, p, s: [d.ellipse([p(x - a), p(z - b), p(x + a), p(z + b)], fill=int(255 * f)) for x, z, a, b, f in (
    (-35, -36, 6.5, 9, .8), (-25, -33, 7, 7, .8), (37, -35, 9, 10, .9), (20, -40, 8, 6, .9), (27, -30, 6, 6, .9), (37, -18, 9, 6, 1),
    (10, 31, 10, 7, 1), (-2, 36, 7, 7, .9), (17, 36, 5, 9, .8), (39, 32, 5, 5, .8), (31, 27, 5, 5, .9), (29, 20, 3, 4, .9), (39, 1, 4, 5, .9),
    (33.5, 4, 2.4, 13, .9), (-34, -13, 5, 4, 1))], 1.2, 1.5), DIRT, DIRT2, mid)
blend(mask(lambda d, p, s: [rect(d, p, s, *a) for a in ((-45.4, 5, -25, 18.6), (-45.4, 24.4, -14, 43.8), (-44.8, -22.4, -25, -4.2),
                                                       (24, -6.6, 32, 14), (34, -6.6, 45, -4))], 0.7), SOIL, SOIL2, fine)
# corn block
blend(mask(lambda d, p, s: rect(d, p, s, -23.2, -23.2, 23.2, 23.2), 0.6), col(70, 56, 36), col(96, 78, 42), fine)


def paths(d, p, s):
    r, w = g.RING, g.ROAD_W / 2
    for a in ((-r - w, -r - w, r + w, -r + w), (-r - w, r - w, r + w, r + w), (-r - w, -r, -r + w, r), (r - w, -r, r + w, r)):
        rect(d, p, s, *a)
    for (x0, z0), (x1, z1) in g.SPOKES:
        rect(d, p, s, min(x0, x1) - (0 if x0 != x1 else 2.0), min(z0, z1) - (0 if z0 != z1 else 2.0),
             max(x0, x1) + (0 if x0 != x1 else 2.0), max(z0, z1) + (0 if z0 != z1 else 2.0))


road = mask(paths, 0.45)
blend(road, DIRT * 1.04, DIRT2, np.clip(big * .6 + mid * .7 - .2, 0, 1))
# wheel ruts
def ruts(d, p, s):
    r = g.RING
    for o in (-0.85, 0.85):
        a = r + o
        d.rectangle([p(-a), p(-a), p(a), p(a)], outline=255, width=max(1, int(0.38 * s)))
        for (x0, z0), (x1, z1) in g.SPOKES:
            (d.line([p(x0), p(z0 + o), p(x1), p(z1 + o)], fill=255, width=int(0.38 * s)) if z0 == z1
             else d.line([p(x0 + o), p(z0), p(x1 + o), p(z1)], fill=255, width=int(0.38 * s)))
blend(mask(ruts, 0.14, 0.8) * 0.75, DIRT2 * 0.72)
# trodden middle of the maze corridors
blend(mask(lambda d, p, s: [rect(d, p, s, *a) for a in corridor], 0.7, 1.2) * 0.85 if (corridor := [
    (min(a[0], b[0]) - 1.2, min(a[1], b[1]) - 1.2, max(a[0], b[0]) + 1.2, max(a[1], b[1]) + 1.2)
    for e in g.generate(layout["seed"])[2].maze_open for a, b in [sorted(g.cell(*c) for c in e)]]) else 0, DIRT * 0.9, DIRT2, mid)
# ritual clearing: scorched earth, painted circle
blend(mask(lambda d, p, s: rect(d, p, s, -7, -12, 7, 7), 0.8), col(66, 50, 40), col(44, 34, 30), mid)
blend(mask(lambda d, p, s: d.ellipse([p(-3.2), p(0.2), p(3.2), p(6.6)], fill=255), 0.8) * 0.8, col(26, 22, 22))


def sigil(d, p, s):
    cx, cz = 0, 3.4
    for r, w in ((4.6, .16), (4.25, .08), (2.7, .1)):
        d.ellipse([p(cx - r), p(cz - r), p(cx + r), p(cz + r)], outline=255, width=max(2, int(w * s)))
    pts = [(cx + 4.25 * math.sin(2 * math.pi * i / 7), cz - 4.25 * math.cos(2 * math.pi * i / 7)) for i in range(7)]
    for i in range(7):
        a, b = pts[i], pts[(i + 3) % 7]
        d.line([p(a[0]), p(a[1]), p(b[0]), p(b[1])], fill=255, width=max(2, int(.1 * s)))
im = Image.new("L", (SIZE, SIZE), 0)
sigil(ImageDraw.Draw(im), px, k)
m = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255 * np.clip(1.5 - fine * 1.1, 0.25, 1)
blend(m, col(128, 22, 16))
# old blood: slaughter yard, altar, cattle
def splats(d, p, s):
    r = np.random.default_rng(8)
    for x, z, a in ((10.4, 31, 1.4), (9.2, 27.6, 1.2), (0, 0.6, .9), (4.9, 4.8, 1.2), (43.6, -21.6, 1.1), (-49.4, 25, 1.1), (6, 32, .6), (12.8, 32, .8)):
        for _ in range(16):
            q, t, f = r.uniform(.08, .5) * a, r.uniform(0, 6.3), r.uniform(0, 1) ** .7 * a
            d.ellipse([p(x + f * math.cos(t) - q), p(z + f * math.sin(t) - q), p(x + f * math.cos(t) + q), p(z + f * math.sin(t) + q)], fill=255)
blend(mask(splats, 0.06, 0.5) * 0.7, col(58, 16, 13))
# contact shadow under buildings, straw and leaf flecks everywhere
blend(mask(lambda d, p, s: [rect(d, p, s, w["x"] - w["w"] / 2 - .3, w["z"] - w["d"] / 2 - .3, w["x"] + w["w"] / 2 + .5, w["z"] + w["d"] / 2 + .5)
                            for w in layout["walls"] if w["h"] == 4.0], 0.5, 0.3) * 0.55, col(24, 21, 18))
fl = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(fl)
for _ in range(26000):
    x, z, a, l = rng.uniform(0, SIZE), rng.uniform(0, SIZE), rng.uniform(0, 6.3), rng.uniform(3, 8)
    c = [(150, 118, 60), (120, 74, 38), (96, 88, 52), (40, 36, 26)][rng.integers(4)]
    d.line([x, z, x + l * math.cos(a), z + l * math.sin(a)], fill=c + (int(rng.uniform(60, 170)),), width=2)
img *= (0.9 + 0.2 * fine)[..., None]
res = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
res = Image.alpha_composite(res, fl).convert("RGB")
os.makedirs(OUT, exist_ok=True)
res.save(os.path.join(OUT, "T_FarmGround.jpg"), quality=90)
print("painted", os.path.normpath(os.path.join(OUT, "T_FarmGround.jpg")))
