"""geoshell: printable relief-globe tiles and the parts that hold them.

    python -m geoshell data                       download the elevation data (once; about 2.4 GB)
    python -m geoshell find 46.5 10               which tile covers a latitude, longitude
    python -m geoshell tiles 00-12 00-13          a pair of tiles, standing back to back (.3mf)
    python -m geoshell tiles 14-11                one tile on its own
    python -m geoshell hubs                       the printed frame hubs, lids and pin plugs
    python -m geoshell joints --tile 00-12        the plates, stalks and spacers under a tile
    python -m geoshell pinguide                   guides for gluing the tile pins in at the right depth and lean

Sizes: --diameter-mm (default 1500) and --exaggeration (default 5) apply to every command; --desk gives the
30 cm desk globe (20 glued tiles, 15x relief).
"""
from __future__ import annotations

import argparse
import dataclasses
import os

from . import geometry as G


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m geoshell", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", default="data", help="where the elevation data lives (default ./data)")
    p.add_argument("--diameter-mm", type=float, help="equatorial diameter (default 1500)")
    p.add_argument("--exaggeration", type=float, help="vertical exaggeration (default 5)")
    p.add_argument("--desk", action="store_true",
                   help="the 30 cm desk globe: 20 tiles glued edge to edge, 15x relief, a 6 mm axle (see docs/desk.md)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("data", help="download ETOPO 2022 and build the 30\" grid (resumable)")

    sp = sub.add_parser("find", help="the tile covering a place")
    sp.add_argument("lat", type=float)
    sp.add_argument("lon", type=float)

    sp = sub.add_parser("tiles", help="one tile, or two as a back-to-back pair")
    sp.add_argument("tile", nargs="+", help="tile ids, e.g. 00-12 00-13")
    sp.add_argument("--spacing", type=float, help="mesh spacing on the surface, mm (default 0.1; 0.3 for a quick look)")
    sp.add_argument("--offset", type=float, default=0.2, help="pair: slide along the plate, as a share of the base length")
    sp.add_argument("--clear", type=float, default=2.0, help="pair: closest the two shells come, mm")
    sp.add_argument("--stl", action="store_true", help="also write an .stl (large; the .3mf is what gets printed)")
    sp.add_argument("--colour", choices=("palette", "cmykw", "texture"),
                    help="full colour for a tool changer: one filament per tool, or CMYKW mixes (see `colours`); "
                         "texture: also an .obj with a colour on every vertex, for the slicer's colour import")
    sp.add_argument("--out", default=os.path.join("build", "tiles"))

    sp = sub.add_parser("colours", help="solve a colour scheme from the whole globe; shopping list, map, survey")
    sp.add_argument("scheme", choices=("palette", "cmykw"))
    sp.add_argument("--out", default=os.path.join("build", "colour"))

    sp = sub.add_parser("hubs", help="one of each hub shape, with lids and pin plugs")
    sp.add_argument("--out", default=os.path.join("build", "hubs"))

    sp = sub.add_parser("joints", help="plates and stalks or spacers for the joints under some tiles")
    sp.add_argument("--tile", action="append", default=[], help="the joints under this tile (repeatable)")
    sp.add_argument("--joint", action="append", default=[], help="one joint, such as hub36 or s35-36 (repeatable)")
    sp.add_argument("--all", action="store_true", help="every joint on the globe")
    sp.add_argument("--out", default=os.path.join("build", "joints"))

    sp = sub.add_parser("pinguide", help="gluing guides for the tile pins (three per tile)")
    sp.add_argument("--count", type=int, default=18, help="guides on the plate (default 18: six tiles)")
    sp.add_argument("--out", default=os.path.join("build", "jigs"))

    args = p.parse_args(argv)
    cfg = G.Config(**G.DESK) if args.desk else G.Config()
    if args.diameter_mm:
        cfg = dataclasses.replace(cfg, diameter_mm=args.diameter_mm)
    if args.exaggeration:
        cfg = dataclasses.replace(cfg, exaggeration=args.exaggeration)

    if cfg.mount == "glued" and args.cmd in ("hubs", "joints", "pinguide"):
        p.error(f"the desk globe has no frame, joints or pins: `{args.cmd}` is for the 1.5 m globe")
    known = G.Layout(cfg).by_id
    for tid in getattr(args, "tile", []) or []:
        if tid not in known:
            p.error(f"no tile {tid!r}: ids run from 00-00 to {G.Layout(cfg).tiles[-1].id} (use `find LAT LON`)")

    if args.cmd == "data":
        from .data import fetch_all
        fetch_all(args.data_dir)

    elif args.cmd == "find":
        t = G.Layout(cfg).find(args.lat, args.lon)
        print(t.id)

    elif args.cmd == "tiles":
        from . import pair
        from .shell import SPACING_MM
        if len(args.tile) > 2:
            p.error("give one tile, or two for a pair")
        say = pair.timer()
        os.makedirs(args.out, exist_ok=True)
        ctx = pair.Context(cfg, args.data_dir, say=say, colour=args.colour)
        spacing = args.spacing or SPACING_MM
        suffix = (f"_{args.spacing}mm" if args.spacing else "") + (f"_{args.colour}" if args.colour else "")
        if len(args.tile) == 2:
            path, info = pair.build_pair(ctx, args.tile, args.out, spacing, args.offset, args.clear, args.stl, say, suffix)
        else:
            path, info = pair.build_single(ctx, args.tile[0], args.out, spacing, args.stl, say, suffix)
        say(f"{path} {info}")

    elif args.cmd == "colours":
        import json
        from . import colour as C
        from .pair import GLOBAL_60S
        os.makedirs(args.out, exist_ok=True)
        glob = G.load_geotiff(os.path.join(args.data_dir, GLOBAL_60S))
        im = C.Imagery(args.data_dir)
        s = C.scheme_for(args.scheme, args.data_dir, glob, im)
        s.save(os.path.join(args.out, f"scheme_{args.scheme}.json"))
        C.preview_map(s, glob, im, os.path.join(args.out, f"map_{args.scheme}.png"))
        sv = C.survey(s, cfg, glob, im)
        json.dump(sv, open(os.path.join(args.out, f"survey_{args.scheme}.json"), "w"), indent=0)
        for e in sorted(s.colours, key=lambda e: e["slot"]):
            print(f"  filament {e['slot']}: {e['role']:22s} {e['name']:40s} {e['hex']}  {100 * e['share']:5.1f}% of the globe")

    elif args.cmd == "hubs":
        from .hub import write_hubs
        write_hubs(cfg, args.out)

    elif args.cmd == "joints":
        from . import pair
        ctx = pair.Context(cfg, args.data_dir, terrain=False)
        want = set(args.joint)
        for tid in args.tile:
            want |= {q["joint"] for q in ctx.plan.tiles[tid]["pins"]}
        if not (want or args.all):
            p.error("say which joints: --tile, --joint or --all")
        missing = want - set(ctx.plan.joints)
        if missing:
            p.error(f"no such joint: {sorted(missing)}")
        names = [k for k in ctx.plan.joints if args.all or k in want]
        from .joints import write_joints
        write_joints(ctx.plan, cfg, names, args.out)

    elif args.cmd == "pinguide":
        from .jig import write_guides
        write_guides(cfg, args.out, args.count)


if __name__ == "__main__":
    main()
