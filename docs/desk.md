# The 30 cm desk globe

`--desk` builds a small globe: 300 mm across the equator, made of 20 tiles (one per face of the icosahedron),
glued edge to edge. There is no frame, and there are no pins or magnets.

    python -m geoshell --desk find 46.5 10             # -> 00-00 (the Alps)
    python -m geoshell --desk tiles 00-00 01-00        # a pair -> build/tiles/shellpair_00-00_01-00_offset20_1fins.3mf
    python -m geoshell --desk tiles 00-00 --colour texture   # also an .obj with a colour on every vertex

| | 1.5 m globe | desk globe |
|---|---|---|
| Diameter | 1500 mm | 300 mm |
| Tiles | 320, about 220 mm a side | 20, 158 mm a side |
| Relief | 5x: Everest 5.2 mm | 15x: Everest 3.1 mm, the deepest trench about 3.9 mm down |
| Shell | at least 4 mm under the terrain | at least 2 mm |
| Mounting | pins and magnets on a geodesic frame | glued edge to edge; filament pegs line the seams up |
| Poles | not supported yet | a 6.4 mm hole for a 6 mm axle |

`--diameter-mm` and `--exaggeration` still change the size and relief.

## What changes, and why

* **Fewer, bigger tiles.** At 30 cm, 320 tiles would be 44 mm a side: too small for the pins and magnets, and
  far too many to print and glue. One tile per icosahedron face is 158 mm a side and fits the plate standing up.
* **No frame.** The 1.5 m globe hangs its tiles on a frame 49 mm under the surface. At 30 cm the frame would fill
  most of the inside. The tiles glue to each other instead and make a closed shell.
* **Pegs.** Every seam has three holes, 1.95 mm across and 4 mm deep into each tile, square to the seam. Push a
  8 mm length of 1.75 mm filament into each before gluing, so the two tiles line up. The holes are placed from
  data both tiles share (the back's edge curve and the terrain along the seam), so they meet. Each sits between
  the back and the lowest terrain near it, with about 0.7 mm or more of wall round it, and none breaks the terrain.
* **Poles.** Ten tiles have a corner on a pole. Their corner is cut off, so the five tiles round each pole leave
  a 6.4 mm hole for a 6 mm axle (rod or tube) through the globe.
* **Thinner shell.** At least 2 mm under the terrain (median about 2.5 mm), and the seam walls at least 4 mm deep.
* **Elevation.** The tiles use the 1 arc-minute grid (about 0.05 mm on this globe), smoothed to the mesh. The 30"
  grid is much finer than the tile mesh at this size.

## Printing

* Pair the tiles as 00-00 + 01-00, 02-00 + 03-00, ... 18-00 + 19-00 (each pair are neighbours). Ten pairs.
* A pair builds in about a minute: about 4 million triangles, a 49 MB `.3mf`, 206 x 116 mm on the plate and
  128 mm tall, about 94 cm³ (the two shells are about 72 cm³ of it; the rest is the fin and tabs).
* Print settings as for the big tiles (see the README), or the colour project (below).

## Assembly

1. Snap off the fins and tabs.
2. Push filament pegs into one tile's seam holes, put a little glue (CA or epoxy) on the seam's lip, and press the
   neighbour on. Build each hemisphere (the five polar tiles and the five next to them) round the axle, then join
   the two halves along the zigzag of the equator.
3. The axle runs through the two pole holes. A stand is not part of this release.

## Full colour from a texture

`--colour texture` writes, next to the `.3mf`, an `.obj` with a colour on every vertex: the Blue Marble imagery on
land (lifted in lightness and colour as for the schemes in [colour.md](colour.md)), and a blue ramp by depth at sea.
Everything that isn't terrain (the back, walls, fins) is light grey. This doesn't cut the tile into colour slabs:
the slicer's colour import paints the triangles itself.

### In Bambu Studio (tried with 02.09, Bambu Lab P3C, tile 00-00)

1. Start a project with the P3C and the five PLA Palette filaments (Cyan, Magenta, Yellow, Black, White) on
   tools 1-5, process **0.20mm Standard @BBL P3C** (Mixed color sublayer is on by default). Opening one of the
   `--colour cmykw` projects and starting a new project from it does this (it keeps the filament list).
2. **File > Import** (Ctrl+I) the `.obj`. Bambu Studio reads the vertex colours (about 25 s for a tile) and
   opens two dialogs:
   * **Simplify Colors:** Colour Count, default 3, up to 96. Use 96 (it takes about 30 s). Tile 00-00 had
     65,692 colours before.
   * **Filament Matching:** tick **Color mixing**, and use **Use official mixing kits** (it finds the CMYKW kit
     already in the project). Without Color mixing most colours have no filament and Confirm stays greyed out.
     With it, each colour is matched to a mix of the five filaments. Then Confirm.
3. The tile comes in standing, as built, with its colours painted on its triangles.

Result for tile 00-00 (Europe and the Arctic, one tile with its own fins):

| | |
|---|---|
| Mixed filaments | 37 (filaments 6-42), each 2 or 3 of the five, in steps of 5% |
| Supports | off (the grey parts are the tile's own fins) |
| Slice (Bambu's estimate) | 16 h 4 min, 636 layers of 0.2 mm |
| Filament | 224 g: Cyan 35, Magenta 29, Yellow 32, Black 33, White 96 |
| Tool changes | 3,134 |

Much of the weight is purge and the 60 mm prime tower, not the tile (the shell and fins are about 68 cm³). A
pair shares its layers, so it should cost less per tile; not measured yet. Not printed yet.
