# Colour tiles for the Bambu Lab P3C (prototype)

A prototype that colours the tiles from satellite imagery, for a tool-changer printer: the Bambu Lab P3C
(7 tools, SwapTek). Two ideas, side by side:

* **palette**: seven solid filaments, one per tool. Simple, and the colours are as strong as the filament.
* **cmykw**: Bambu's PLA Palette (Cyan, Magenta, Yellow, Key, White) in tools 1-5, and Bambu Studio's
  *mixed filaments* (thin alternating sub-layers of two or three of them) for the other shades.

| | palette | cmykw |
|---|---|---|
| Whole globe | ![](colour_map_palette.jpg) | ![](colour_map_cmykw.jpg) |
| The Alps pair (00-12, 00-13) | ![](colour_alps_palette.jpg) | ![](colour_alps_cmykw.jpg) |

## How it works

* **Imagery:** NASA Blue Marble Next Generation, July 2004 (no relief shading), 21600 x 10800, about 1.9 km a
  pixel at the equator; a tile's 0.5 mm colour grid is about 1.6 km on the 1.5 m globe. Downloaded once into
  the data folder.
* **Sea** is coloured by depth from the same ETOPO grid as the terrain (the imagery's water is near black):
  shelf above -200 m, then (cmykw only) the slope down to -3000 m, then deep ocean.
* **Land:** k-means in CIELAB on area-uniform samples of the land (5 clusters for palette, 8 for cmykw), lifted a
  little in lightness and saturation (a filament surface is much less bright than a screen), then each cluster
  is matched to a different filament or measured CMYKW recipe that is nearest to it (Hungarian assignment,
  CIELAB distance).
* **In the 3MF:** each colour is a *modifier part* in Bambu's own format: a closed slab that follows the
  terrain, from 1.2 mm under the surface to 1.5 mm above it, assigned to that colour's filament. The tile body is
  the pair's most common colour, so the inside, the fins and the pins' posts are that colour. Bambu Studio shows
  the modifiers in the object list and can change any of them.
* The colour grid is cleaned with a 3 x 3 majority filter, and corner-only contacts are removed, so each slab is
  a clean manifold.

## Use

    python -m geoshell colours palette          # solve the colours, print the filament list, a map and a survey (build/colour)
    python -m geoshell colours cmykw
    python -m geoshell tiles 00-12 00-13 --colour palette   # -> build/tiles/shellpair_00-12_00-13_offset20_1fins_palette.3mf
    python -m geoshell tiles 00-12 00-13 --colour cmykw

The first run downloads the imagery and decodes it to a 700 MB `.npy` in the data folder; later runs read that.
The colour choice is saved in `data/colour_{palette,cmykw}.json`, so every tile uses the same filaments.

## In Bambu Studio

1. **File > Import > Import Configs...** and pick the files in [`presets/p3c`](../presets/p3c): process presets
   "geoshell 0.08mm Vertical Tiles P3C" and "geoshell 0.16mm Vertical Tiles P3C" (the same settings as the P2S
   ones, on Bambu's "0.08mm High Quality @BBL P3C", with the prime tower on), and filament presets "geoshell PLA
   Matte P3C", "geoshell PLA Basic P3C" and "geoshell PLA Palette P3C".
2. Open the `.3mf`. Bambu Studio asks whether to load the file's settings: either is fine; then pick the P3C
   and the geoshell process preset.
3. **palette:** set filaments 1-7 to the colours in the table below, in that order (slot = filament number).
   Load the spools in the same tools.
4. **cmykw:** the file is a Bambu Studio project, set up already: printer Bambu Lab P3C 0.4 nozzle, process
   **"0.20mm Standard @BBL P3C"** (Bambu's defaults, with *Mixed color sublayer* on), filaments 1-5 PLA Palette
   Cyan, Magenta, Yellow, Key (black) and White, and mixed filaments 6-15 with the components and ratios in the
   table below. Load the file's settings when Bambu Studio asks; nothing else needs setting. The geoshell process
   presets are not used for cmykw.
5. **Prime tower:** a pair fills most of the 256 mm plate. **cmykw:** the file puts the pair in the plate's
   corner (turned about the vertical if that leaves more room) and the prime tower in the strip beside it: 30 mm
   wide for the Alps pair instead of Bambu's 60 mm, and without its corner ribs, which reach about 10 mm out and
   would leave the plate. Those are the only changes to Bambu's defaults. **palette:** with the tower on, the
   command line reported it off the plate or in conflict with the tiles wherever it was put; with the tower off,
   the pair sliced. In the app, drag the tower into the free strip at the plate's left edge (x 2-37, y 45-256 with
   the pair centred), or turn it off.
6. Check the seam preview (the seams belong on the backs), and slice.

## How Bambu Studio mixes colours

From Bambu's [Color Mixing](https://wiki.bambulab.com/en/bambu-studio/color-mixing) guide and the Bambu Studio
source (`FilamentMixer.cpp`, `ToolOrdering.cpp`):

* A mixed filament is 2 or 3 physical filaments of one type (all PLA) in a ratio. The physical filaments come
  first in the list, then the mixed ones. In the project file a mix is `filament_is_mixed` = 1, its
  `filament_mixed_components` the 1-based slots ("1,2") and its `filament_mixed_sublayer_ratios` the ratios,
  summing to 1 ("0.75,0.25").
* **Mixed color sublayer on** (Bambu's recommendation for a 0.4 mm nozzle, with the 0.20 or 0.24 mm presets):
  each layer of a mixed colour is split into thinner sublayers, one per component, in its ratio (a 75/25 mix at
  0.20 mm prints 0.15 mm then 0.05 mm). Sublayers go down to 0.02 mm; very thin ones can mark the surface, so
  extreme ratios (1:9) are best avoided.
* **Sublayer off** (for 0.08-0.12 mm layers): one component a layer, alternating in the ratio. Even ratios (1:1,
  1:2, 1:3) blend; extreme ones stripe. The earlier version of these files was in this mode by accident (0.08 mm,
  sublayer off), with ratios such as 15/85, which is the poor case.
* Dark filaments dominate; two-component mixes are cleaner and more predictable than three. Do not combine
  variable layer height with sublayers. Mixing suits near-vertical walls best, which is what a standing tile's
  terrain is.
* Bambu's other route is **Texture to Color Painting**: import a textured OBJ, glTF, GLB or FBX, and Bambu Studio
  simplifies the colours and matches each to a CMYKW mix itself ("Use official mixing kit"). It could take the
  imagery straight onto the mesh, with any number of colours, but it paints the surface rather than making the
  slabs geoshell uses, and a 12-million-triangle pair is a heavy texture import. Not tried yet.

## What to buy

Spools are 1 kg, and include purge (below) and 10% spare. Shares are of the globe's surface.

**palette** (one filament per tool):

| Tool | Filament | Hex | For | Surface | Spools |
|---|---|---|---|---|---|
| 1 | Bambu PLA Matte Dark Blue | #042F56 | Deep sea | 66% | 36 |
| 2 | Bambu PLA Basic Cyan | #0086D6 | Shelf sea | 5% | 5 |
| 3 | Bambu PLA Matte Dark Green | #68724D | Forest | 11% | 10 |
| 4 | Bambu PLA Basic Bronze | #847D48 | Scrub and tundra | 6% | 6 |
| 5 | Bambu PLA Matte Caramel | #AE835B | Dry land | 5% | 5 |
| 6 | Bambu PLA Matte Latte Brown | #D3B7A7 | Desert | 4% | 4 |
| 7 | Bambu PLA Basic Jade White | #FFFFFF | Ice and snow | 4% | 3 |

**cmykw** (Bambu PLA Palette): tools 1-5 hold Cyan (32 spools), Magenta (10), Yellow (7), Key (9) and White
(7). Tools 6 and 7 stay empty. The colours are mixed filaments in Bambu Studio:

| Filament | Mix | For | Surface |
|---|---|---|---|
| 5 | White | Ice and snow | 3% |
| 6 | Cyan 75 + Magenta 25 | Deep ocean | 53% |
| 7 | Cyan 70 + Magenta 15 + White 15 | Ocean slope | 12% |
| 8 | Yellow 25 + Key 75 | Forest (darker) | 6% |
| 9 | Cyan 20 + Yellow 30 + Key 50 | Forest (lighter) | 5% |
| 10 | Cyan 80 + White 20 | Shelf sea | 5% |
| 11 | Yellow 30 + Key 55 + White 15 | Scrub and tundra (darker) | 5% |
| 12 | Magenta 15 + Yellow 40 + Key 45 | Scrub and tundra (lighter) | 4% |
| 13 | Cyan 20 + Magenta 30 + Yellow 50 | Dry land | 3% |
| 14 | Yellow 15 + Key 15 + White 70 | Desert (lighter) | 3% |
| 15 | Key 15 + White 85 | Desert (darker) | 0.5% |

`python -m geoshell colours ...` prints these lists; the full detail is in `data/colour_*.json`.

## Time, filament and cost for the whole globe

160 pairs: 99 with land at 0.08 mm, 61 of open ocean at 0.16 mm.

| | No colour | palette | cmykw |
|---|---|---|---|
| Tool changes | 0 | about 670,000 | about 610,000 |
| Print time (slicer) | 2,160 h (90 days) | 3,850-6,100 h (160-255 days), likely 4,600 h | 3,700-5,700 h (155-240 days), likely 4,400 h |
| Filament in the tiles | 30 kg | 33 kg | 33 kg |
| Purge (tool changes) | 0 | 7-40 kg, likely 25 kg | 6-37 kg, likely 23 kg |
| Spools to buy (1 kg) | 34 | 69 | 65 |
| Filament cost (£22 a spool) | about £750 | about £1,500 | about £1,450 |

The days are of non-stop printing on one P3C; the "likely" figures use 10 s and 38 mg a change.

**These whole-globe figures are for 0.08 mm layers with one component a layer.** The cmykw files now use Bambu's
0.20 mm default with sublayers, which on the Alps pair roughly halves the tool changes and cuts the slicer time
by about a third (below); the cmykw column has not been re-run for that yet.

| Alps pair (00-12, 00-13), Bambu Studio 2.9 | palette, 0.08 mm, no tower | cmykw, 0.20 mm + sublayers, 30 mm tower |
|---|---|---|
| Layers | 2,379 | 952 |
| Tool changes | 10,340 | 4,736 (tools 1-5 only) |
| Print time (slicer) | 3 d 5 h | 1 d 9 h 34 m (app); 2 d 2 h (command line) |
| Filament | 235 g | 406 g with the tower and flushing |

The app and the command line slice the same file to the same tool changes, but their time models differ by
about 50%. 0.20 mm layers also carry less of the mountains' relief than the 0.08 mm the plain tiles use.

* **Measured on the Alps pair** (Bambu Studio command line, P3C, 0.08 mm, 2,379 layers): without colour,
  15 h 52 min and 185 g. With the palette colours, 10,340 tool changes (4.3 a layer), 235 g, and 23.3 h of
  printing before any tool changes: each colour region gets its own walls. The command line puts the whole
  print at 3 days 5 h, as it allows about 18 s a change.
* **The rest of the globe:** the survey counts, for every pair, how many colours each layer crosses, scaled by
  the Alps slice (it counted 1.35 times the survey's figure). The extra walls and mass are scaled the same way.
  Ocean pairs (0.16 mm) need almost no changes; an ocean pair is taken as 11/18 of a land pair's time, as on the
  P2S. Add 5-15% for real prints, as the README says.
* **Per change:** 6-18 s (Bambu's P3C profile allows 4 s for the swap; the command line's model is 18 s) and
  10-60 mg of purge (the command line, without a prime tower, wastes under 10 mg; Bambu quotes 38 mg a swap for
  SwapTek; a 7-filament test cube with a prime tower used 60 mg). Spools are counted at 38 mg.
* So a colour land pair like the Alps takes about 2-3 days instead of 16-18 h. Fewer colours per pair, and
  0.16 mm layers on gentle land, save the most. Bambu Studio sliced the pair without a prime tower; whether the
  P3C prints cleanly without one is not known yet.

**The frame** (from the layout: 42 hubs, 120 struts, 320 tiles, 162 joints), for the 1.5 m globe:

| Part | Number | Rough cost |
|---|---|---|
| 16 mm aluminium tube, 16 swg | about 48 m (10 x 5 m lengths) | £180 |
| 10 x 3 mm N52 magnets, with 0.5 mm shims | 960 | £150-500 |
| 8 x 8 mm steel tile pins (3 a tile) | 960 | £50-100 |
| 4 x 30 mm steel pins (strut ends and stalks) | about 360 | £35 |
| M3 x 20 (stalks), M3 x 35 and nuts (hub caps) | 240, about 230 | £25 |
| M5 x 35 (spacers), M5 x 20 (stalks), M5 washers | 42, 120, 162 | £20 |
| Epoxy | | £20 |
| **Total** | | **about £500-900** |

The axle, polar hubs and stand are not in this release, so they are not counted; nor are the printed hubs,
plates, stalks and spacers (PETG). Prices are rough UK retail from December 2026; bulk magnets are the big
unknown.

## Caveats

* **Tool changes dominate.** A colour change is per layer, and a land pair has around 2,400 layers at 0.08 mm,
  so every colour on a tile costs a swap on nearly every layer it crosses. Fewer colours on a pair, or 0.16 mm
  layers, cut this most.
* **Not printed yet.** This is a prototype: the files slice in Bambu Studio 2.9 (the cmykw Alps pair checked in
  the app: it loads its own settings, lists 6-15 as mixed filaments with their ratios, and slices without
  warnings), but no colour tile has been printed.
* **PLA, not PETG.** The printed tiles were PETG; the colour ranges (and PLA Palette) are PLA. The tiles only
  glue and clip together, so PLA should do, but PLA softens at about 55 °C: keep the globe out of strong sun.
* **CMYKW gamut.** Bambu's measured recipes have no dark navy and no warm sand: deep ocean comes out a dusty
  blue-violet and deserts khaki or grey. Mixed filaments also show their sub-layer stripes on steep walls.
* **Estimates.** The command line's time per tool change (about 18 s, with a flush) is probably high for the
  P3C's swap; the numbers above take the tool-change count from the slicer and a range for each change.
