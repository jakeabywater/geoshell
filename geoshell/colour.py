"""Colour for the tiles: NASA Blue Marble imagery on land, ETOPO depth at sea, printed on a tool changer.

Two schemes, both for Bambu Studio and a tool-changing printer such as the Bambu Lab P3C (seven tools):

  * palette: one filament per tool, seven at most. Two blues for the sea (the shelf, and deeper), and five land
    colours: the imagery's land clustered into five, each matched to a real Bambu PLA Matte or PLA Basic colour.
  * cmykw: the five PLA Palette filaments the P3C can ship with (Cyan, Magenta, Yellow, Key, White) on tools 1-5,
    and Bambu Studio "mixed filaments" made from them for every other colour. Each mix is one Bambu has measured
    (Bambu Studio's resources/filament_mixing/standard_color_recipes.json), so its colour is known, not modelled.

Colour reaches the slicer as modifier parts: per colour, one closed slab that follows the terrain, from DEPTH
under it to ABOVE over it, set to that colour's filament. Everything inside a slab prints in its colour: the
terrain's outer walls (all that shows) and a little under them. The rest of the tile, its infill, back and fins,
takes the colour that covers most of the pair, so it needs no slab and the most common colour costs no tool
changes. The colour grid is RES on the tile, cleaned of specks smaller than about a nozzle width.

The scheme (which colours, and what they are made of) is solved once from the whole globe and saved next to the
data, so every tile uses the same one.
"""
from __future__ import annotations

import json
import math
import os
import subprocess

import numpy as np

from . import geometry as G

IMAGERY = "world.200407.3x21600x10800.jpg"         # Blue Marble Next Generation, July 2004, no shading, 2 km
IMAGERY_URL = "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-base/july/" + IMAGERY
HERE = os.path.join(os.path.dirname(__file__), "colourdata")
SCHEMES = ("palette", "cmykw")

RES = 0.5            # colour grid on the tile, mm (the imagery is about 0.22 mm a pixel on a 1.5 m globe)
DEPTH = 1.2          # colour reaches this far under the lowest terrain near it (three 0.4 mm walls)
ABOVE = 1.5          # slabs stand this far over the highest terrain near them
GROW = 1.02          # slabs reach a little past the tile's edges, so the seam walls' tops are coloured too
SHELF_M = -200.0     # sea: the continental shelf ...
SLOPE_M = -3000.0    # ... the slope (cmykw only), then the deep ocean
TONE_L, TONE_C = 0.7, 1.25   # satellite colour is dark: lift lightness and chroma before matching to filament

SEA_TARGETS = {      # sea colours to aim for (sRGB), shallowest first
    "palette": [("Shelf sea", "#4C8FD0"), ("Deep sea", "#163D7A")],
    "cmykw": [("Shelf sea", "#62A8DC"), ("Ocean slope", "#2E6DB4"), ("Deep ocean", "#163D7A")],
}
LAND_CLUSTERS = {"palette": 5, "cmykw": 8}
PALETTE_TYPES = ("PLA Matte", "PLA Basic")
CMYKW_ORDER = ("Cyan", "Magenta", "Yellow", "Key", "White")       # physical tools 1-5, as Bambu Studio wants them


# ---------------------------------------------------------------------------------------------------- colour maths
def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[k:k + 2], 16) for k in (0, 2, 4)], float)


def rgb_hex(c):
    c = np.clip(np.round(c), 0, 255).astype(int)
    return "#%02X%02X%02X" % tuple(c)


def lab(rgb):
    """sRGB 0-255 (..., 3) -> CIE Lab (D65)."""
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = (c @ M.T) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def tone(L):
    """Satellite colour, made printable: lighter and a little more saturated."""
    L = np.array(L, float)
    L[..., 0] = 100.0 * (np.clip(L[..., 0], 0, 100) / 100.0) ** TONE_L
    L[..., 1:] *= TONE_C
    return L


# --------------------------------------------------------------------------------------------------------- imagery
def fetch_imagery(data_dir, say=print):
    path = os.path.join(data_dir, IMAGERY)
    if os.path.exists(path) and os.path.getsize(path) > 15_000_000:
        say(f"{IMAGERY}: already here")
        return path
    say(f"downloading {IMAGERY} (21 MB) ...")
    tmp = path + ".part"
    subprocess.run(["curl", "-L", "-s", "--fail", "--max-time", "1800", "-o", tmp, IMAGERY_URL], check=False)
    if not (os.path.exists(tmp) and os.path.getsize(tmp) > 15_000_000):
        raise SystemExit(f"download failed: {IMAGERY_URL}")
    os.replace(tmp, path)
    return path


class Imagery:
    """The Blue Marble mosaic (equirectangular, row 0 at 90 N), sampled bilinearly; decoded once to a .npy."""

    def __init__(self, data_dir):
        npy = os.path.join(data_dir, os.path.splitext(IMAGERY)[0] + ".npy")
        if not os.path.exists(npy):
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            src = fetch_imagery(data_dir)
            np.save(npy + ".part.npy", np.asarray(Image.open(src).convert("RGB")))
            os.replace(npy + ".part.npy", npy)
        self.im = np.load(npy, mmap_mode="r")

    def sample(self, lat, lon):
        H, W, _ = self.im.shape
        fr = np.clip((90.0 - np.asarray(lat, float)) / 180.0 * H - 0.5, 0, H - 1)
        fc = ((np.asarray(lon, float) + 180.0) / 360.0 * W - 0.5) % W
        r0 = np.floor(fr).astype(np.int64); c0 = np.floor(fc).astype(np.int64)
        r1 = np.minimum(r0 + 1, H - 1); c1 = (c0 + 1) % W
        tr = (fr - r0)[:, None]; tc = (fc - c0)[:, None]
        im = self.im
        top = im[r0, c0] * (1 - tc) + im[r0, c1] * tc
        bot = im[r1, c0] * (1 - tc) + im[r1, c1] * tc
        return top * (1 - tr) + bot * tr


def is_water(h, rgb):
    """Sea and lakes: the mosaic's water is near black and bluish; below sea level and dark (shallow, sediment-
    coloured seas such as the Bahamas banks) counts too. Dry land below sea level (the Caspian depression, the
    Dead Sea's shores, Death Valley) is bright, so stays land."""
    rgb = np.asarray(rgb, float)
    dark = (rgb.max(1) < 26) & (rgb[:, 2] >= rgb[:, 0])
    return dark | ((np.asarray(h) < 0) & (rgb.sum(1) < 110))


# ---------------------------------------------------------------------------------------------------------- scheme
class Scheme:
    """Which colour every place on the globe gets, and what each colour is printed with.

    colours: list of dicts (name, hex, kind 'sea' or 'land', slot = the filament number in Bambu Studio, and how it
    is made: one filament, or a mix of physical filaments with ratios). centroids: the land clusters (imagery Lab);
    land: cluster -> colour. sea: depth bounds (m), shallowest first, and the colour for each band."""

    def __init__(self, d):
        self.d = d
        self.name = d["scheme"]
        self.colours = d["colours"]
        self.centroids = np.array(d["centroids"], float)
        self.land = np.array(d["land"], int)
        self.sea_bounds = list(d["sea_bounds"])
        self.sea = list(d["sea"])

    def classify(self, h, rgb):
        h = np.asarray(h, float); rgb = np.asarray(rgb, float)
        out = np.empty(len(h), np.int64)
        w = is_water(h, rgb)
        if (~w).any():
            L = lab(rgb[~w])
            d = ((L[:, None, :] - self.centroids[None]) ** 2).sum(2)
            out[~w] = self.land[d.argmin(1)]
        if w.any():
            band = np.zeros(int(w.sum()), np.int64)
            for b in self.sea_bounds:                   # deeper than each bound: one band further
                band += h[w] < b
            out[w] = np.array(self.sea)[band]
        return out

    def slots(self):
        return [c["slot"] for c in self.colours]

    def save(self, path):
        json.dump(self.d, open(path, "w"), indent=1)

    @classmethod
    def load(cls, path):
        return cls(json.load(open(path)))


def _palette_candidates():
    F = json.load(open(os.path.join(HERE, "bambu_filaments.json")))["filaments"]
    F = [f for f in F if f["type"] in PALETTE_TYPES]
    return F, lab(np.array([hex_rgb(f["hex"]) for f in F]))


def _cmykw_candidates():
    R = json.load(open(os.path.join(HERE, "cmykw_recipes.json")))
    comp = R["components"]
    names = {"Black": "Key"}
    cands = [dict(components=[names.get(k, k)], ratios=[100], hex=comp.get(k, "#000000").upper())
             for k in ("Cyan", "Magenta", "Yellow", "Black", "White")]
    cands += [dict(components=[names.get(k, k) for k in r["components"]], ratios=r["ratios"], hex=r["hex"].upper())
              for r in R["recipes"]]
    return cands, lab(np.array([hex_rgb(c["hex"]) for c in cands]))


def build_scheme(name, elev, imagery, n=400_000, seed=0, say=print):
    """Solve a scheme from the whole globe: cluster the land's colour (by area), then match every target colour
    (land clusters, lifted by tone(); the sea's fixed blues) to a different real filament or measured mix."""
    from scipy.cluster.vq import kmeans2
    from scipy.optimize import linear_sum_assignment
    if name not in SCHEMES:
        raise SystemExit(f"colour scheme must be one of {SCHEMES}")
    rng = np.random.default_rng(seed)
    u = rng.normal(size=(n, 3)); u /= np.linalg.norm(u, axis=1)[:, None]      # uniform on the sphere: by area
    lat = np.degrees(np.arcsin(u[:, 2])); lon = np.degrees(np.arctan2(u[:, 1], u[:, 0]))
    h = elev.sample(lat, lon); rgb = imagery.sample(lat, lon)
    w = is_water(h, rgb)
    Lland = lab(rgb[~w])
    k = LAND_CLUSTERS[name]
    cent, lbl = kmeans2(Lland, k, seed=seed, minit="++", iter=50)
    share = np.bincount(lbl, minlength=k) / n
    sea_t = SEA_TARGETS[name]
    bounds = [SHELF_M] if len(sea_t) == 2 else [SHELF_M, SLOPE_M]
    band = np.zeros(int(w.sum()), np.int64)
    for b in bounds:
        band += h[w] < b
    sea_share = np.bincount(band, minlength=len(sea_t)) / n
    targets = np.vstack([lab(np.array([hex_rgb(x) for _, x in sea_t])), tone(cent)])
    cands, cl = _palette_candidates() if name == "palette" else _cmykw_candidates()
    cost = np.sqrt(((targets[:, None, :] - cl[None]) ** 2).sum(2))
    ti, ci = linear_sum_assignment(cost)
    pick = dict(zip(ti, ci))
    colours = []
    for t in range(len(targets)):
        c = cands[pick[t]]
        sea = t < len(sea_t)
        share_t = float(sea_share[t] if sea else share[t - len(sea_t)])
        aim = sea_t[t][1] if sea else rgb_hex(np.clip(_lab_to_rgb(targets[t]), 0, 255))
        e = dict(kind="sea" if sea else "land", share=round(share_t, 4), aim=aim, delta_e=round(float(cost[t, pick[t]]), 1))
        if name == "palette":
            e.update(name=f"{c['type']} {c['name']}", hex=c["hex"], filament=dict(type=c["type"], colour=c["name"], code=c["code"]))
        else:
            e.update(hex=c["hex"], components=c["components"], ratios=c["ratios"])
        colours.append(e)
    # land colours get names from what they look like; slots: palette in order of area (the sea first), cmykw:
    # pure components on their own tool (1-5), mixes from 6
    for t, e in enumerate(colours):
        if e["kind"] == "sea":
            e["role"] = sea_t[t][0]
        else:
            e["role"] = _describe(cent[t - len(sea_t)])
    for role in {e["role"] for e in colours}:                 # two clusters, one description: lighter and darker
        same = [t for t, e in enumerate(colours) if e["role"] == role]
        if len(same) > 1:
            same.sort(key=lambda t: targets[t][0])
            words = ["darker", "lighter"] if len(same) == 2 else [f"tone {r + 1} of {len(same)}" for r in range(len(same))]
            for t, w in zip(same, words):
                colours[t]["role"] = f"{role} ({w})"
    if name == "palette":
        order = sorted(range(len(colours)), key=lambda t: (colours[t]["kind"] != "sea", -colours[t]["share"]))
        for s, t in enumerate(order):
            colours[t]["slot"] = s + 1
    else:
        nxt = len(CMYKW_ORDER) + 1
        for t in sorted(range(len(colours)), key=lambda t: -colours[t]["share"]):
            e = colours[t]
            if len(e["components"]) == 1:
                e["slot"] = CMYKW_ORDER.index(e["components"][0]) + 1
                e["name"] = f"PLA Palette {e['components'][0]}"
            else:
                e["slot"] = nxt; nxt += 1
                e["name"] = "Mix " + " + ".join(f"{c} {r}%" for c, r in zip(e["components"], e["ratios"]))
    d = dict(scheme=name, imagery=IMAGERY, colours=colours, centroids=cent.round(3).tolist(),
             land=list(range(len(sea_t), len(sea_t) + k)), sea_bounds=bounds, sea=list(range(len(sea_t))),
             tone=dict(L=TONE_L, C=TONE_C), samples=n, seed=seed)
    s = Scheme(d)
    say(f"colour scheme '{name}': " + ", ".join(f"{e['slot']}: {e['role']} -> {e['name']}" for e in colours))
    return s


def _lab_to_rgb(L):
    L = np.asarray(L, float)
    fy = (L[..., 0] + 16) / 116; fx = fy + L[..., 1] / 500; fz = fy - L[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560], [0.0556434, -0.2040259, 1.0572252]])
    c = np.clip(xyz @ M.T, 0, 1)
    return 255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def _describe(L):
    """A plain name for a land cluster, from its imagery colour (Lab)."""
    l, a, b = L
    if l > 75:
        return "Ice and snow"
    if l > 55:
        return "Desert, light"
    if a > 8 and b > 15:
        return "Desert, red"
    if l > 40:
        return "Dry land, tan" if a > 0 else "Bare rock and steppe"
    if a < -8:
        return "Forest, dark" if l < 25 else "Grass and crops"
    return "Scrub and tundra" if l > 25 else "Forest, darkest"


def scheme_for(name, data_dir, elev=None, imagery=None, say=print):
    """The saved scheme, or a new one solved from the whole globe (elev: a complete grid, such as the 1' one)."""
    path = os.path.join(data_dir, f"colour_{name}.json")
    if os.path.exists(path):
        return Scheme.load(path)
    if elev is None or imagery is None:
        raise SystemExit(f"no saved colour scheme {path}: build it from the global grid first")
    s = build_scheme(name, elev, imagery, say=say)
    s.save(path)
    return s


# -------------------------------------------------------------------------------------------------------- on a tile
def _dirs(x, y, corners, grow=GROW):
    """Directions for points (x, y) of the unit right triangle, the same map shell.region uses."""
    L = np.stack([1 - x - y, x, y], -1)
    L = (L - 1.0 / 3.0) * grow + 1.0 / 3.0
    return G._unit(L.reshape(-1, 3) @ corners).reshape(L.shape)


def _majority(R, k, passes=2):
    """3 x 3 majority filter (the current class wins ties); -1 marks cells outside the tile, kept as they are."""
    from scipy.ndimage import uniform_filter
    inside = R >= 0
    for _ in range(passes):
        counts = np.stack([uniform_filter((R == c).astype(np.float32), 3, mode="constant") for c in range(k)])
        counts += 0.01 * (np.arange(k)[:, None, None] == R[None])
        R = np.where(inside, counts.argmax(0), -1)
    return R


def _no_pinches(R):
    """No two cells of a colour may touch at a corner only (their slab would not be a closed manifold there):
    give one of the other two cells of that 2 x 2 the same colour."""
    for _ in range(200):
        a, b, c, d = R[:-1, :-1], R[1:, :-1], R[:-1, 1:], R[1:, 1:]     # (i,j) (i+1,j) (i,j+1) (i+1,j+1)
        p1 = (a == d) & (a >= 0) & (b != a) & (c != a)
        p2 = (b == c) & (b >= 0) & (a != b) & (d != b)
        if not (p1.any() or p2.any()):
            return R
        i, j = np.nonzero(p1)
        if len(i):
            R[i, j + 1] = R[i, j]
        i, j = np.nonzero(p2 & ~p1)
        if len(i):
            R[i, j] = R[i + 1, j]
    raise RuntimeError("colour grid: corner contacts did not clear")


def tile_colour(corners, cfg, elev, imagery, scheme, res=RES):
    """The colour grid over one tile: R[i, j] for the cell at ((i + .5)/N, (j + .5)/N) of the unit right triangle
    (-1 outside it), and the radius of the terrain's lowest and highest points round every grid node."""
    from scipy.ndimage import maximum_filter, minimum_filter
    corners = np.asarray(corners, float)
    edge = max(np.linalg.norm(corners[i] - corners[(i + 1) % 3]) for i in range(3)) * cfg.a * GROW
    N = int(math.ceil(edge / res))
    i, j = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    inside = i + j <= N - 1
    U = _dirs((i[inside] + 0.5) / N, (j[inside] + 0.5) / N, corners)
    lat, lon, _ = G.unit_to_geodetic(U, cfg)
    R = np.full((N, N), -1, np.int64)
    R[inside] = scheme.classify(elev.sample(lat, lon), imagery.sample(lat, lon))
    R = _no_pinches(_majority(R, len(scheme.colours)))
    # the terrain round every node, sampled twice as finely as the grid, over the cells on each side of it
    g = np.arange(2 * N + 1) / (2 * N)
    fx, fy = np.meshgrid(g, g, indexing="ij")
    Uf = _dirs(fx.ravel(), fy.ravel(), corners)
    r = G.surface_radius(Uf, cfg, elev).reshape(fx.shape)
    hi = maximum_filter(r, 5, mode="nearest")[::2, ::2]
    lo = minimum_filter(r, 5, mode="nearest")[::2, ::2]
    n = np.arange(N + 1) / N
    nx, ny = np.meshgrid(n, n, indexing="ij")
    Un = _dirs(nx.ravel(), ny.ravel(), corners)
    return dict(R=R, N=N, U=Un, r_top=hi.ravel() + ABOVE, r_bot=lo.ravel() - DEPTH)


def slab_mesh(mask, U, r_top, r_bot):
    """A closed slab over the cells in mask: top and bottom surfaces on the grid nodes, walls round its edge.
    Faces wound outward (the triangle's corners are anticlockwise seen from outside the globe)."""
    N = mask.shape[0]
    NN = (N + 1) ** 2
    node = lambda a, b: a * (N + 1) + b
    ci, cj = np.nonzero(mask)
    n00, n10, n01, n11 = node(ci, cj), node(ci + 1, cj), node(ci, cj + 1), node(ci + 1, cj + 1)
    tris = [np.stack([n00, n10, n11], 1), np.stack([n00, n11, n01], 1),            # top, facing out
            np.stack([n00, n11, n10], 1) + NN, np.stack([n00, n01, n11], 1) + NN]  # bottom, facing in
    M = np.pad(mask, 1)
    for di, dj, a, b in ((0, -1, n00, n10), (1, 0, n10, n11), (0, 1, n11, n01), (-1, 0, n01, n00)):
        open_ = ~M[ci + 1 + di, cj + 1 + dj]
        a_, b_ = a[open_], b[open_]
        tris += [np.stack([a_ + NN, b_ + NN, b_], 1), np.stack([a_ + NN, b_, a_], 1)]
    F = np.concatenate(tris)
    V = np.vstack([U * r_top[:, None], U * r_bot[:, None]])
    used = np.unique(F)
    remap = np.full(2 * NN, -1, np.int64); remap[used] = np.arange(len(used))
    return V[used], remap[F]


def tile_slabs(P, cfg, elev, imagery, scheme, res=RES):
    """Every colour's slab for one shell (in its standing frame, as P['K']), and how many cells each colour has."""
    from manifold3d import Manifold, Mesh
    tc = tile_colour(P["corners"], cfg, elev, imagery, scheme, res)
    R = tc["R"]
    cells = np.bincount(R[R >= 0], minlength=len(scheme.colours))
    slabs = {}
    for k in np.nonzero(cells)[0]:
        v, f = slab_mesh(R == k, tc["U"], tc["r_top"], tc["r_bot"])
        m = Manifold(Mesh(vert_properties=v.astype(np.float32), tri_verts=f.astype(np.uint32)))
        if m.status().name != "NoError":
            raise RuntimeError(f"{P['tid']}: colour {k} slab is not a closed solid ({m.status().name})")
        slabs[int(k)] = m.transform(P["A"])
    return dict(slabs=slabs, cells=cells, grid=R)


# ---------------------------------------------------------------------------------------------- texture (vertex) colour
SEA_RAMP = ((0.0, "#62A8DC"), (SHELF_M, "#62A8DC"), (SLOPE_M, "#2E6DB4"), (-6000.0, "#163D7A"))   # depth (m), sRGB
BODY_RGB = "#F2F2F2"         # everything that isn't terrain: the back, fins, seam walls


def true_colour(lat, lon, elev, imagery):
    """Full colour, not a scheme: the imagery on land, lifted as for the schemes (tone), and a depth ramp at sea
    through the cmykw scheme's sea colours. sRGB 0-255."""
    h = np.asarray(elev.sample(lat, lon), float)
    rgb = imagery.sample(lat, lon)
    out = _lab_to_rgb(tone(lab(rgb)))
    w = is_water(h, rgb)
    if w.any():
        d = np.array([s[0] for s in SEA_RAMP])[::-1]
        L = lab(np.array([hex_rgb(s[1]) for s in SEA_RAMP]))[::-1]
        sea = np.stack([np.interp(np.minimum(h[w], 0.0), d, L[:, k]) for k in range(3)], -1)
        out[w] = _lab_to_rgb(sea)
    return out


def vertex_colours(v, tiles, cfg, elev, imagery, tol=0.03):
    """A colour for every vertex of the written mesh (plate frame): true_colour where the vertex is on some tile's
    terrain (within tol of it, inside the tile), BODY_RGB elsewhere. Returns (rgb 0-255, how many on terrain)."""
    rgb = np.tile(hex_rgb(BODY_RGB), (len(v), 1))
    done = np.zeros(len(v), bool)
    for P in tiles:
        M = P["place"]                                         # globe -> plate
        g = (v - M[:, 3]) @ M[:, :3]                           # plate -> globe (M's 3 x 3 part is a rotation)
        r = np.linalg.norm(g, axis=1)
        U = g / r[:, None]
        W = np.linalg.solve(np.asarray(P["corners"]).T, U.T).T
        inside = (W > -1e-4).all(1) & ~done
        on = inside & (np.abs(r - G.surface_radius(U, cfg, elev)) < tol)
        if on.any():
            lat, lon, _ = G.unit_to_geodetic(U[on], cfg)
            rgb[on] = true_colour(lat, lon, elev, imagery)
            done |= on
    return rgb, int(done.sum())


def write_colour_obj(path, v, f, rgb):
    """Wavefront OBJ with a colour on every vertex (`v x y z r g b`), which Bambu Studio's OBJ import reads."""
    step = 200_000
    c = np.clip(rgb / 255.0, 0, 1)
    with open(path, "w", newline="\n") as out:
        out.write("# geoshell: vertex colours from Blue Marble imagery and ETOPO depth\n")
        for i in range(0, len(v), step):
            out.write("".join(f"v {a:.4f} {b:.4f} {z:.4f} {r:.3f} {g:.3f} {bl:.3f}\n"
                              for (a, b, z), (r, g, bl) in zip(v[i:i + step].tolist(), c[i:i + step].tolist())))
        for i in range(0, len(f), step):
            out.write("".join(f"f {a + 1} {b + 1} {cc + 1}\n" for a, b, cc in f[i:i + step].tolist()))


def preview_map(scheme, elev, imagery, path, width=3600):
    """The whole globe in the scheme's printed colours (equirectangular PNG)."""
    from PIL import Image
    H = width // 2
    lat = 90 - (np.arange(H) + 0.5) * 180 / H
    lon = -180 + (np.arange(width) + 0.5) * 360 / width
    LA, LO = np.meshgrid(lat, lon, indexing="ij")
    cls = scheme.classify(elev.sample(LA.ravel(), LO.ravel()), imagery.sample(LA.ravel(), LO.ravel()))
    pal = np.array([hex_rgb(c["hex"]) for c in scheme.colours], np.uint8)
    Image.fromarray(pal[cls].reshape(H, width, 3)).save(path)


def layer_changes(scheme, present):
    """Tool changes per layer, given which colours each layer meets (present: (layers, colours) bool).

    palette: a layer meeting n colours changes tool n - 1 times, and starts the next layer on the tool it ended on.
    cmykw: a mixed colour alternates its components layer by layer in its ratio, so on one layer physical filament
    f is in use with probability p_f = 1 - prod(1 - share of f in each mix present); a layer uses sum(p_f) tools.
    And the tool a layer ends on is often not wanted by the next: about 2 (1 - max p_f) more per layer (a 75/25
    mix alone, CCCM CCCM, changes twice every four layers)."""
    if scheme.name == "palette":
        return np.maximum(present.sum(1) - 1.0, 0.0)
    W = np.zeros((len(scheme.colours), len(CMYKW_ORDER)))
    for c, e in enumerate(scheme.colours):
        for comp, r in zip(e["components"], e["ratios"]):
            W[c, CMYKW_ORDER.index(comp)] = r / 100.0
    p = 1 - np.exp(present.astype(float) @ np.log(np.clip(1 - W, 1e-9, 1)))
    used = present.any(1)
    return np.where(used, np.maximum(p.sum(1) - 1, 0) + np.minimum(1.0, 2 * (1 - p.max(1))), 0.0)


def survey(scheme, cfg, elev, imagery, res=2.0, say=print):
    """Every tile at a coarse grid: how much of each colour, which colour is its body, and how many colours each
    layer meets, for estimating tool changes. A tile stands on one of its three edges (standing.py picks which),
    so its layers run parallel to that edge: averaged over the three. Tiles are paired in id order on each face."""
    lay = G.Layout(cfg)
    k = len(scheme.colours)
    rows = []
    for t in lay.tiles:
        tc = tile_colour(t.corners, cfg, elev, imagery, scheme, res)
        R, N = tc["R"], tc["N"]
        i, j = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
        ok = R >= 0
        cells = np.bincount(R[ok], minlength=k)
        # the height above each standing edge, as a share of the tile's height: barycentric of the far corner
        L = np.stack([1 - (i + .5) / N - (j + .5) / N, (i + .5) / N, (j + .5) / N], -1)[ok]
        rows.append(dict(tid=t.id, face=t.face, cells=cells, R=R[ok], L=L))
    pairs = []
    by_face = {}
    for r in rows:
        by_face.setdefault(r["face"], []).append(r)
    for face, rs in by_face.items():
        for a in range(0, len(rs), 2):
            pairs.append(rs[a:a + 2])
    out = []
    for pr in pairs:
        cells = sum(r["cells"] for r in pr)
        body = int(np.argmax(cells))
        land = sum(cells[c] for c in range(k) if scheme.colours[c]["kind"] == "land") / cells.sum()
        per_edge = []
        for e in range(3):
            bins = 100                                     # about 2 mm of the tile's height each, as the grid
            present = np.zeros((bins, k), bool)
            for r in pr:
                b = np.minimum((r["L"][:, e] * bins).astype(int), bins - 1)
                present[b, r["R"]] = True
            per_edge.append(float(layer_changes(scheme, present).mean()))
        out.append(dict(tiles=[r["tid"] for r in pr], body=body, land_share=round(float(land), 4),
                        cells=cells.tolist(), changes_per_layer=round(float(np.mean(per_edge)), 2)))
    say(f"surveyed {len(rows)} tiles in {len(out)} pairs")
    return out


def modifier_parts(tiles, scheme):
    """The pair's body colour (most cells) and its modifier parts: (name, verts, tris, filament slot)."""
    cells = sum(P["colour"]["cells"] for P in tiles)
    body = int(np.argmax(cells))
    parts = []
    for P in tiles:
        for k, m in sorted(P["colour"]["slabs"].items()):
            if k == body:
                continue
            me = m.to_mesh()
            c = scheme.colours[k]
            parts.append((f"{P['tid']} {c['role']}", np.asarray(me.vert_properties)[:, :3].astype(float),
                          np.asarray(me.tri_verts).astype(np.int64), c["slot"]))
    share = {f"{scheme.colours[k]['slot']} {scheme.colours[k]['role']}": round(float(cells[k] / cells.sum()), 3)
             for k in np.nonzero(cells)[0]}
    return scheme.colours[body]["slot"], parts, dict(body=scheme.colours[body]["role"], share=share)


PLATE = 256.0        # P3C plate, mm
EDGE = 4.0           # the pair's distance from the plate's edges
TOWER_GAP = 8.0      # between the pair and the prime tower (Bambu keeps the tower's brim and ribs clear of it)
TOWER_MAX = 60.0     # Bambu's default prime tower width on the P3C


def plate_layout(points):
    """Place a pair and its prime tower on the plate. The pair turns only about the vertical (quarter turns) and
    sits in a corner, so the widest strip is left beside it for the tower, which is made narrower than Bambu's
    60 mm default only if the strip needs it. points: every vertex of the pair and its modifiers, (n, 3).
    Returns at=(x, y, quarter_turns) for write_3mf, and the tower (x, y, width)."""
    p = np.asarray(points, float)[:, :2]
    best = None
    for q in range(4):
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[q]
        r = np.c_[p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c]
        lo, hi = r.min(0), r.max(0)
        strip = PLATE - EDGE - (hi[0] - lo[0]) - EDGE           # free width beside the pair, along x
        if best is None or strip > best[0] + 1e-6:
            best = (strip, q, lo, hi)
    strip, q, lo, hi = best
    at = (float(EDGE - lo[0]), float(EDGE - lo[1]), q)
    w = float(min(TOWER_MAX, math.floor(strip - TOWER_GAP - 2 * EDGE)))
    if w < 20:
        raise SystemExit(f"no room for a prime tower beside this pair ({strip:.0f} mm free)")
    tx = EDGE + (hi[0] - lo[0]) + TOWER_GAP + EDGE
    return at, (round(float(tx), 1), round(EDGE + 20.0, 1), w)


def project_settings(scheme, tower=None):
    """Bambu Studio project settings for a cmykw tile (Metadata/project_settings.config), or None for palette.

    Bambu's own defaults, unchanged: Bambu Lab P3C 0.4 nozzle, "0.20mm Standard @BBL P3C" (Mixed color sublayer
    on, as Bambu recommends for mixing with a 0.4 nozzle) and "Bambu PLA Palette" in every slot. The template is
    the Bambu Studio 2.9 command line's export of those presets. Slots 1-5 are the physical PLA Palette filaments
    (Bambu wants them first), then one mixed filament per mix: components as 1-based slots, ratios summing to 1."""
    if scheme.name != "cmykw":
        return None
    cfg = json.load(open(os.path.join(HERE, "p3c_project_settings.json")))
    T = len(cfg["filament_settings_id"])                          # slots in the template
    n = max(len(CMYKW_ORDER), max(scheme.slots()))
    for k, v in cfg.items():                                      # per-filament lists, sized to n
        if not isinstance(v, list):
            continue
        if len(v) == T:
            cfg[k] = (v + [v[0]] * n)[:n]
        elif len(v) == T * T:                                     # flush volumes, from -> to
            off = [x for i, x in enumerate(v) if i % (T + 1)][0]
            cfg[k] = ["0" if i == j else off for i in range(n) for j in range(n)]
        elif len(v) == 2 * T:
            cfg[k] = (v + [v[0]] * 2 * n)[:2 * n]
        elif len(v) == T + 2:                                     # process, filaments, printer
            cfg[k] = (v + [""] * n)[:n + 2]
    comp = json.load(open(os.path.join(HERE, "cmykw_recipes.json")))["components"]
    colour = [comp["Black" if c == "Key" else c].upper() for c in CMYKW_ORDER] + ["#808080"] * (n - len(CMYKW_ORDER))
    mixed, comps, ratios = ["0"] * n, [""] * n, [""] * n
    for e in scheme.colours:
        s = e["slot"] - 1
        colour[s] = e["hex"].upper()
        if len(e["components"]) > 1:
            tot = float(sum(e["ratios"]))
            mixed[s] = "1"
            comps[s] = ",".join(str(CMYKW_ORDER.index(c) + 1) for c in e["components"])
            ratios[s] = ",".join(f"{r / tot:.4f}" for r in e["ratios"])
    cfg.update(filament_colour=colour, filament_is_mixed=mixed, filament_mixed_components=comps,
               filament_mixed_sublayer_ratios=ratios)
    if tower is not None:                                         # from plate_layout: beside the pair
        cfg.update(wipe_tower_x=[f"{tower[0]:g}"], wipe_tower_y=[f"{tower[1]:g}"], prime_tower_width=f"{tower[2]:g}")
        if tower[2] < TOWER_MAX:                                  # a narrow tower: no corner ribs (they reach ~10 mm out)
            cfg["prime_tower_rib_wall"] = "0"
    return cfg
