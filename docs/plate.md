# Full-colour relief plates (prototype: Tarporley)

`python -m geoshell.plate` builds a flat relief plate of a small patch of England, coloured for Bambu Studio's
CMYKW colour mixing, in two variants:

    python -m geoshell.plate      # -> build/plates/tarporley_{flat,standing}.obj, _colour.png, _preview.png

| | |
|---|---|
| Area | 2.0 km square round Tarporley (BNG centre 355300, 362350) |
| Plate | 200 x 200 mm, 1:10,000; 2x relief (18.8 mm); 3 mm base |
| Mesh | a 2 m grid (0.2 mm on the plate), about 2 million triangles, a colour on every top vertex |
| flat | lying on the bed, terrain up |
| standing | on its south edge, terrain facing the front (-Y), north up, with a 30 mm x 6 mm foot behind it |

## Data (all open)

* **Shape:** Environment Agency LiDAR Composite **DSM** 1 m (first return: buildings, trees) and **DTM** 1 m
  (bare ground), from the Defra WCS. Open Government Licence.
* **Colour:** EOX **Sentinel-2 cloudless 2024** (10 m; contains modified Copernicus Sentinel data; EOX licence
  CC BY-NC-SA 4.0, so personal and non-commercial use) as the base, sharpened with:
  * **OpenStreetMap** (Overpass API, ODbL) buildings, roads and water, drawn at the grid's 2 m;
  * trees from the LiDAR (DSM - DTM over 2.5 m outside buildings), darkened and greened.
* The Environment Agency's own aerial photography (10-50 cm) would be much sharper than Sentinel-2, but it is
  published only as ECW zips per 5 km tile with no licence stated, so it is not used.

## In Bambu Studio

As for the desk globe's texture tiles ([desk.md](desk.md)): a P3C project with the five PLA Palette filaments and
"0.20mm Standard @BBL P3C" (Mixed color sublayer on), then **File > Import** the `.obj`, Simplify Colors to 96, and
Filament Matching with **Color mixing** and the official mixing kit.

* **flat:** the colour is on top surfaces. With sublayers, a top surface shows mainly its last sublayer's colour,
  so mixes read less well than on walls; a few top layers in the right colour help.
* **standing:** the terrain is a wall, where mixed sublayers blend best (as for the globe tiles), and the
  print's layers run east-west across the map. It is 200 mm tall on a 30 mm foot; a brim is a good idea.

Not sliced or printed yet.
