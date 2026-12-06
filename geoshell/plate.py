"""A flat, full-colour relief plate of a small patch of England (prototype; Tarporley by default).

    python -m geoshell.plate                         # both variants -> build/plates/tarporley_{flat,standing}.obj
    python -m geoshell.plate --centre 355300 362350 --size-m 2000 --plate-mm 200 --exaggeration 2

Open data only:

  * Shape: Environment Agency LiDAR Composite DSM 1 m (first return: buildings and trees) and DTM 1 m (bare
    ground), from the Defra WCS. Open Government Licence.
  * Colour: Sentinel-2 cloudless mosaic by EOX (s2cloudless, 10 m; Copernicus data), as the base; sharpened with
    OpenStreetMap buildings, roads and water (Overpass API, ODbL), and trees from the LiDAR (DSM - DTM).

The result is a Wavefront OBJ with a colour on every vertex, the same as `tiles --colour texture`: Bambu Studio's
OBJ import simplifies the colours and matches each to a CMYKW mixed filament (see docs/plate.md). Two variants:

  * flat: lying on the bed, terrain up. The colour lands on top surfaces.
  * standing: on its south edge, terrain facing the front (-Y), with a foot behind it. The colour lands on walls,
    which is where Bambu's mixed-colour sublayers blend best.

Coordinates are OSGB 1936 / British National Grid (EPSG:27700) metres.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageDraw

from . import colour as C

UA = {"User-Agent": "geoshell-plate/0.1 (relief print prototype)"}
DSM_WCS = ("https://environment.data.gov.uk/spatialdata/lidar-composite-digital-surface-model-first-return-dsm-1m/wcs",
           "df4e3ec3-315e-48aa-aaaf-b5ae74d7b2bb__Lidar_Composite_Elevation_FZ_DSM_1m")
DTM_WCS = ("https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs",
           "13787b9a-26a4-4775-8523-806d13af58fc__Lidar_Composite_Elevation_DTM_1m")
S2_WMS = "https://tiles.maps.eox.at/wms"
S2_LAYER = "s2cloudless-2024"
OVERPASS = "https://overpass-api.de/api/interpreter"

TARPORLEY = (355300.0, 362350.0)     # E, N: the High Street a little north of centre, more to the south
TREE_M = 2.5                         # LiDAR height over the ground that counts as a tree (outside buildings)
ROOF = "#8E7E78"                     # weathered slate and clay
ROADS = {"#5F5F62": ("motorway", "trunk", "primary", "secondary"), "#76767A": ("tertiary", "unclassified", "residential"),
         "#9A938A": ("service", "track", "pedestrian", "living_street")}   # paths are under a nozzle wide: left out
ROAD_W = {"motorway": 14, "trunk": 12, "primary": 10, "secondary": 9, "tertiary": 7, "unclassified": 6,
          "residential": 6, "living_street": 5, "service": 4, "pedestrian": 4, "track": 3,
          "footway": 2, "path": 2, "bridleway": 2, "cycleway": 2}     # m on the ground
WATER = "#3E78B8"
BODY = "#F2F2F2"                     # back, sides and foot: white filament, no mixing


# ------------------------------------------------------------------------------------- WGS84 <-> British National Grid
def _ll_to_en(lat, lon):
    """WGS84 lat, lon (deg) -> OSGB36 easting, northing (m): Helmert to OSGB36, then the OS transverse Mercator.
    About 3 m accurate, which is under a pixel of the Sentinel-2 colour."""
    lat, lon = np.radians(lat), np.radians(lon)
    a, b = 6378137.0, 6356752.3142
    e2 = 1 - (b / a) ** 2
    nu = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    x, y, z = nu * np.cos(lat) * np.cos(lon), nu * np.cos(lat) * np.sin(lon), (1 - e2) * nu * np.sin(lat)
    s = -20.4894e-6
    rx, ry, rz = (np.radians(v / 3600) for v in (-0.1502, -0.2470, -0.8421))
    x2 = -446.448 + (1 + s) * x - rz * y + ry * z
    y2 = 125.157 + rz * x + (1 + s) * y - rx * z
    z2 = -542.060 - ry * x + rx * y + (1 + s) * z
    a, b = 6377563.396, 6356256.909                                         # Airy 1830
    e2 = 1 - (b / a) ** 2
    p = np.hypot(x2, y2)
    phi = np.arctan2(z2, p * (1 - e2))
    for _ in range(10):
        nu = a / np.sqrt(1 - e2 * np.sin(phi) ** 2)
        phi = np.arctan2(z2 + e2 * nu * np.sin(phi), p)
    lam = np.arctan2(y2, x2)
    F0, phi0, lam0, N0, E0 = 0.9996012717, np.radians(49), np.radians(-2), -100000.0, 400000.0
    n = (a - b) / (a + b)
    nu = a * F0 / np.sqrt(1 - e2 * np.sin(phi) ** 2)
    rho = a * F0 * (1 - e2) / (1 - e2 * np.sin(phi) ** 2) ** 1.5
    eta2 = nu / rho - 1
    dp, sp = phi - phi0, phi + phi0
    M = b * F0 * ((1 + n + 5 / 4 * n ** 2 + 5 / 4 * n ** 3) * dp - (3 * n + 3 * n ** 2 + 21 / 8 * n ** 3) * np.sin(dp) * np.cos(sp)
                  + (15 / 8 * n ** 2 + 15 / 8 * n ** 3) * np.sin(2 * dp) * np.cos(2 * sp) - 35 / 24 * n ** 3 * np.sin(3 * dp) * np.cos(3 * sp))
    c, t = np.cos(phi), np.tan(phi)
    I, II = M + N0, nu / 2 * np.sin(phi) * c
    III = nu / 24 * np.sin(phi) * c ** 3 * (5 - t ** 2 + 9 * eta2)
    IIIA = nu / 720 * np.sin(phi) * c ** 5 * (61 - 58 * t ** 2 + t ** 4)
    IV, V = nu * c, nu / 6 * c ** 3 * (nu / rho - t ** 2)
    VI = nu / 120 * c ** 5 * (5 - 18 * t ** 2 + t ** 4 + 14 * eta2 - 58 * t ** 2 * eta2)
    dl = lam - lam0
    return E0 + IV * dl + V * dl ** 3 + VI * dl ** 5, I + II * dl ** 2 + III * dl ** 4 + IIIA * dl ** 6


class Grid:
    """The patch: a square of BNG, sampled every `step` m, row 0 at the north edge (image order)."""

    def __init__(self, centre, size_m, step):
        self.e0, self.n0 = centre[0] - size_m / 2, centre[1] - size_m / 2
        self.size, self.step = size_m, step
        self.n = int(round(size_m / step)) + 1
        # A quadratic fit, both ways, between BNG and WGS84 over the patch (well under a metre over 2 km)
        lat0, lon0 = 53.16, -2.67
        for _ in range(4):                                           # walk the seed onto the centre
            e, n = _ll_to_en(lat0, lon0)
            lat0 += (centre[1] - n) / 111_200; lon0 += (centre[0] - e) / (111_200 * math.cos(math.radians(lat0)))
        g = np.linspace(-1, 1, 9) * size_m * 0.75
        dlat, dlon = np.meshgrid(g / 111_200, g / (111_200 * math.cos(math.radians(lat0))))
        lat, lon = lat0 + dlat.ravel(), lon0 + dlon.ravel()
        e, n = _ll_to_en(lat, lon)
        self._fwd = self._fit(lat, lon, e, n)
        self._inv = self._fit(e, n, lat, lon)

    @staticmethod
    def _fit(x, y, u, v):
        x0, y0 = x.mean(), y.mean()
        A = lambda x, y: np.stack([np.ones_like(x), x - x0, y - y0, (x - x0) ** 2, (x - x0) * (y - y0), (y - y0) ** 2], -1)
        cu, cv = (np.linalg.lstsq(A(x, y), w, rcond=None)[0] for w in (u, v))
        return lambda x, y: (A(np.asarray(x, float), np.asarray(y, float)) @ cu, A(np.asarray(x, float), np.asarray(y, float)) @ cv)

    def en(self):
        """Easting and northing of every sample, (n, n) each."""
        k = np.arange(self.n) * self.step
        return np.meshgrid(self.e0 + k, self.n0 + self.size - k)

    def to_ll(self, e, n):
        return self._inv(e, n)

    def to_px(self, lat, lon):
        e, n = self._fwd(lat, lon)
        return (e - self.e0) / self.step, (self.n0 + self.size - n) / self.step

    def bbox_ll(self, pad=50.0):
        e = np.array([self.e0 - pad, self.e0 + self.size + pad]); n = np.array([self.n0 - pad, self.n0 + self.size + pad])
        E, N = np.meshgrid(e, n)
        lat, lon = self.to_ll(E.ravel(), N.ravel())
        return lat.min(), lon.min(), lat.max(), lon.max()


# --------------------------------------------------------------------------------------------------------- download
def _get(url, path, data=None, say=print):
    if not os.path.exists(path):
        say(f"downloading {url[:110]}...")
        req = urllib.request.Request(url, data=data, headers=UA)
        with urllib.request.urlopen(req, timeout=300) as r:
            blob = r.read()
        with open(path, "wb") as f:
            f.write(blob)
    with open(path, "rb") as f:
        return f.read()


def _lidar(service, grid, path, say):
    """The 1 m LiDAR raster over the patch (a margin of a metre round it), as float metres, row 0 north."""
    import tifffile
    url, cov = service
    e0, n0 = math.floor(grid.e0) - 1, math.floor(grid.n0) - 1
    e1, n1 = math.ceil(grid.e0 + grid.size) + 2, math.ceil(grid.n0 + grid.size) + 2
    q = urllib.parse.urlencode({"service": "WCS", "version": "2.0.1", "request": "GetCoverage", "CoverageId": cov,
                                "format": "image/tiff"}) + f"&subset=E({e0},{e1})&subset=N({n0},{n1})"
    blob = _get(url + "?" + q, path, say=say)
    a = tifffile.imread(io.BytesIO(blob)).astype(float)
    a[(a < -100) | (a > 2000)] = np.nan
    if np.isnan(a).any():                                      # gaps (water, missing flights): nearest good value
        from scipy import ndimage
        idx = ndimage.distance_transform_edt(np.isnan(a), return_distances=False, return_indices=True)
        a = a[tuple(idx)]
    return a, e0, n1                                            # raster, its west edge and north edge (m)


def _resample(a, e_w, n_n, grid, order=1):
    """A 1 m raster (west edge e_w, north edge n_n) onto the grid: the mean over each step x step cell."""
    from scipy import ndimage
    if grid.step > 1:
        a = ndimage.uniform_filter(a, size=int(round(grid.step)), mode="nearest")
    E, N = grid.en()
    return ndimage.map_coordinates(a, [n_n - N - 0.5, E - e_w - 0.5], order=order, mode="nearest")


def _sentinel(grid, path, say):
    """Sentinel-2 cloudless (EOX) over the patch, resampled onto the grid. sRGB 0-255, (n, n, 3)."""
    from scipy import ndimage
    s, w, nlat, e = grid.bbox_ll()
    W = H = 512
    q = urllib.parse.urlencode({"service": "WMS", "version": "1.1.1", "request": "GetMap", "layers": S2_LAYER,
                                "styles": "", "srs": "EPSG:4326", "bbox": f"{w},{s},{e},{nlat}",
                                "width": W, "height": H, "format": "image/png"})
    img = np.asarray(Image.open(io.BytesIO(_get(S2_WMS + "?" + q, path, say=say))).convert("RGB"), float)
    E, N = grid.en()
    lat, lon = grid.to_ll(E, N)
    r, c = (nlat - lat) / (nlat - s) * H - 0.5, (lon - w) / (e - w) * W - 0.5
    return np.stack([ndimage.map_coordinates(img[..., k], [r, c], order=3, mode="nearest") for k in range(3)], -1).clip(0, 255)


def _osm(grid, path, say):
    s, w, n, e = grid.bbox_ll()
    q = (f'[out:json][timeout:90];(way["building"]({s},{w},{n},{e});way["highway"]({s},{w},{n},{e});'
         f'way["natural"="water"]({s},{w},{n},{e});way["waterway"]({s},{w},{n},{e});'
         f'relation["building"]({s},{w},{n},{e}););out geom;')
    return json.loads(_get(OVERPASS, path, urllib.parse.urlencode({"data": q}).encode(), say=say))


# ----------------------------------------------------------------------------------------------------------- colour
def colour_map(grid, sentinel, ndsm, osm):
    """sRGB 0-255 for every sample: Sentinel-2, lifted as the globe's imagery is (colour.tone); trees from the
    LiDAR darkened and greened; then OSM water, roads and buildings painted over it."""
    rgb = C._lab_to_rgb(_lift(C.lab(sentinel)))
    n = grid.n
    layers = {k: Image.new("L", (n, n), 0) for k in ("building", "water", *ROADS)}
    draw = {k: ImageDraw.Draw(v) for k, v in layers.items()}
    px_m = 1.0 / grid.step
    for el in osm.get("elements", []):
        geom = el.get("geometry")
        if not geom:
            continue
        lat = np.array([p["lat"] for p in geom]); lon = np.array([p["lon"] for p in geom])
        x, y = grid.to_px(lat, lon)
        pts = list(zip(x.tolist(), y.tolist()))
        t = el.get("tags", {})
        if "building" in t and len(pts) > 2:
            draw["building"].polygon(pts, fill=255)
        elif t.get("natural") == "water" and len(pts) > 2:
            draw["water"].polygon(pts, fill=255)
        elif "waterway" in t:
            draw["water"].line(pts, fill=255, width=max(1, int(round(3 * px_m))))
        elif "highway" in t:
            hw = t["highway"]
            for col, kinds in ROADS.items():
                if hw in kinds:
                    draw[col].line(pts, fill=255, width=max(1, int(round(ROAD_W[hw] * px_m))), joint="curve")
    m = {k: np.asarray(v) > 127 for k, v in layers.items()}
    trees = (ndsm > TREE_M) & ~m["building"]
    L = C.lab(rgb)
    L[trees, 0] *= 0.78                                          # canopy reads darker and greener than the field
    L[trees, 1] = np.minimum(L[trees, 1], -12.0)
    L[trees, 2] = np.maximum(L[trees, 2], 16.0)
    rgb = C._lab_to_rgb(L)
    for col in ROADS:                                            # tree cover hides footpaths and lanes under it
        on = m[col] & ~(trees & (col == "#9A938A"))
        rgb[on] = C.hex_rgb(col)
    rgb[m["water"]] = C.hex_rgb(WATER)
    rgb[m["building"]] = _roofs(grid, m["building"])
    return rgb, {k: int(v.sum()) for k, v in m.items()} | {"trees": int(trees.sum())}


def _lift(L):
    """Gentler than colour.tone: the Sentinel mosaic is already stretched for the screen."""
    L = np.array(L, float)
    L[..., 0] = 100.0 * (np.clip(L[..., 0], 0, 100) / 100.0) ** 0.85
    L[..., 1:] *= 1.2
    return L


def _roofs(grid, mask):
    """Roof colour with a little variation from building to building, so a terrace doesn't read as one slab."""
    from scipy import ndimage
    lab_, n = ndimage.label(mask)
    rng = np.random.default_rng(1)
    base = C.lab(np.array(C.hex_rgb(ROOF), float))
    shades = base + np.c_[rng.normal(0, 6, n + 1), rng.normal(0, 3, n + 1), rng.normal(0, 3, n + 1)]
    return C._lab_to_rgb(shades[lab_[mask]])


# ------------------------------------------------------------------------------------------------------------- mesh
def plate_mesh(h_mm, step_mm, base_mm):
    """A closed heightfield block: top surface h_mm (n x n, row 0 north) over a flat bottom at z = 0.
    x east, y north, z up, the south-west corner at the origin. Returns (v, f, top) with top the number of
    top-surface vertices (they come first, in grid order)."""
    n = h_mm.shape[0]
    k = np.arange(n) * step_mm
    X, Y = np.meshgrid(k, k[::-1])
    top = np.c_[X.ravel(), Y.ravel(), (h_mm + base_mm).ravel()]
    idx = np.arange(n * n).reshape(n, n)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    f = [np.c_[a, c, b], np.c_[b, c, d]]                             # outward (+z) with row 0 at the north
    ring = np.r_[idx[-1, :], idx[::-1, -1][1:], idx[0, ::-1][1:], idx[:, 0][1:-1]]   # anticlockwise from SW
    m = len(ring)
    bot = top[ring].copy(); bot[:, 2] = 0.0
    centre = np.array([[k[-1] / 2, k[-1] / 2, 0.0]])
    v = np.vstack([top, bot, centre])
    nb, cb = n * n, n * n + m
    r = np.arange(m); r1 = (r + 1) % m
    f.append(np.c_[ring[r], nb + r, ring[r1]])                       # walls
    f.append(np.c_[ring[r1], nb + r, nb + r1])
    f.append(np.c_[nb + r1, nb + r, np.full(m, cb)])                 # bottom (-z)
    return v, np.vstack(f).astype(np.int64), n * n


def box(x0, y0, z0, x1, y1, z1):
    v = np.array([[x, y, z] for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)], float)
    f = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                  [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]], np.int64)
    return v, f


def _check_closed(f):
    e = np.sort(np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], 1)
    _, cnt = np.unique(e, axis=0, return_counts=True)
    return bool((cnt == 2).all())


def _shaded(rgb, h, step_m, path):
    """A preview: the colour, lit from the north-west by the relief."""
    gy, gx = np.gradient(h, step_m)
    nrm = np.dstack([-gx, gy, np.ones_like(h)]); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    light = np.array([-1, 1, 1.5]); light = light / np.linalg.norm(light)
    shade = np.clip(0.45 + 0.75 * (nrm @ light), 0.25, 1.3)
    Image.fromarray(np.clip(rgb * shade[..., None], 0, 255).astype(np.uint8)).save(path)


# -------------------------------------------------------------------------------------------------------------- main
def build(name, centre, size_m, plate_mm, exaggeration, base_mm, step_m, data_dir, out_dir, say=print):
    os.makedirs(out_dir, exist_ok=True)
    cache = os.path.join(data_dir, name)
    os.makedirs(cache, exist_ok=True)
    tag = f"{int(centre[0])}_{int(centre[1])}_{int(size_m)}"
    grid = Grid(centre, size_m, step_m)
    dsm, ew, nn = _lidar(DSM_WCS, grid, os.path.join(cache, f"dsm_{tag}.tif"), say)
    dtm, ew2, nn2 = _lidar(DTM_WCS, grid, os.path.join(cache, f"dtm_{tag}.tif"), say)
    hs, hg = _resample(dsm, ew, nn, grid), _resample(dtm, ew2, nn2, grid)
    s2 = _sentinel(grid, os.path.join(cache, f"s2_{S2_LAYER}_{tag}.png"), say)
    osm = _osm(grid, os.path.join(cache, f"osm_{tag}.json"), say)
    rgb, counts = colour_map(grid, s2, hs - hg, osm)
    say(f"grid {grid.n} x {grid.n} at {step_m} m; ground {hg.min():.1f}-{hg.max():.1f} m, surface up to {hs.max():.1f} m")
    say("colour samples: " + ", ".join(f"{k} {v}" for k, v in counts.items()))

    scale = plate_mm / size_m                                       # mm a metre
    h_mm = (hs - hg.min()) * scale * exaggeration
    step_mm = step_m * scale
    v, f, ntop = plate_mesh(h_mm, step_mm, base_mm)
    cols = np.tile(np.array(C.hex_rgb(BODY), float), (len(v), 1))
    cols[:ntop] = rgb.reshape(-1, 3)
    assert _check_closed(f), "plate mesh is not closed"
    say(f"plate {plate_mm:.0f} x {plate_mm:.0f} mm, {base_mm} mm base, relief {h_mm.max():.1f} mm "
        f"({exaggeration}x; 1:{1000 / scale:.0f}); {len(f)} triangles")

    Image.fromarray(rgb.astype(np.uint8)).save(os.path.join(out_dir, f"{name}_colour.png"))
    _shaded(rgb, hs, step_m, os.path.join(out_dir, f"{name}_preview.png"))

    flat = os.path.join(out_dir, f"{name}_flat.obj")
    C.write_colour_obj(flat, v, f, cols)
    say(f"flat: {flat}")

    # Standing: (x, y, z) -> (x, -z, y), a proper rotation: north is up, the terrain faces -Y (the front of the
    # plate in Bambu Studio), the back is the plane Y = 0. A foot behind it keeps 150 mm of 5 mm plate upright.
    vs = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
    fv, ff = box(0.0, -1.0, 0.0, plate_mm, FOOT_DEPTH, FOOT_H)     # 1 mm into the plate's base, so they fuse
    V = np.vstack([vs, fv]); F = np.vstack([f, ff + len(vs)])
    cs = np.vstack([cols, np.tile(np.array(C.hex_rgb(BODY), float), (len(fv), 1))])
    stand = os.path.join(out_dir, f"{name}_standing.obj")
    C.write_colour_obj(stand, V, F, cs)
    say(f"standing: {stand} ({plate_mm:.0f} mm tall, foot {FOOT_DEPTH:.0f} mm deep)")
    return flat, stand


FOOT_DEPTH, FOOT_H = 30.0, 6.0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m geoshell.plate", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default="tarporley")
    p.add_argument("--centre", nargs=2, type=float, default=TARPORLEY, metavar=("E", "N"), help="BNG metres")
    p.add_argument("--size-m", type=float, default=2000.0, help="side of the square on the ground (default 2000)")
    p.add_argument("--plate-mm", type=float, default=200.0, help="side of the plate (default 200: 1:10,000)")
    p.add_argument("--exaggeration", type=float, default=2.0, help="vertical exaggeration (default 2)")
    p.add_argument("--base-mm", type=float, default=3.0, help="solid plate under the lowest ground (default 3)")
    p.add_argument("--step-m", type=float, default=2.0, help="mesh and colour spacing on the ground (default 2)")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--out", default=os.path.join("build", "plates"))
    a = p.parse_args(argv)
    build(a.name, tuple(a.centre), a.size_m, a.plate_mm, a.exaggeration, a.base_mm, a.step_m, a.data_dir, a.out)


if __name__ == "__main__":
    main()
