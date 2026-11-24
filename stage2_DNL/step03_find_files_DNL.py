"""Step 3: find the package tiles and the image position file in the dataset folder.
Reads only. Writes found_files_DNL.json in the work folder.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__":
    try:
        import time as _t
        with open(os.path.join(HERE, "status_DNL.txt"), "w", encoding="ascii", errors="replace") as _f:
            _f.write("step03 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C


def analyse_csv(path, bbox, margin=50.0):
    info = {"path": path, "size": os.path.getsize(path)}
    try:
        header, rows, delim = C.read_table(path)
    except Exception as e:
        info["problem"] = f"not readable as a table: {e}"
        return info
    info["header"] = header[:40]
    info["delimiter"] = delim
    info["rows"] = len(rows)
    cols = C.detect_columns(header)
    info["columns"] = {k: header[v] for k, v in cols.items()}
    if "x" not in cols or "y" not in cols:
        info["problem"] = "no easting/northing columns recognised"
        return info
    import numpy as np
    best = None
    for swapped in (False, True):
        x, y, z, t = C.table_xyzt(header, rows, cols, swapped)
        inside = int(np.sum((x >= bbox[0] - margin) & (x <= bbox[2] + margin) &
                            (y >= bbox[1] - margin) & (y <= bbox[3] + margin)))
        if best is None or inside > best[0]:
            best = (inside, swapped)
    info["rows_inside_package"] = best[0]
    info["xy_swapped"] = best[1]
    if best[0] == 0:
        info["problem"] = "no rows inside the package area"
    return info


def run(settings, args):
    root = settings["paths"]["dataset_dir"]
    pk = settings["package"]
    wanted = set(int(t) for t in pk["tiles"])
    lo, hi = pk["tile_number_min"], pk["tile_number_max"]
    if not os.path.isdir(root):
        raise C.StepError(f"Cannot open the dataset folder: {root}")
    print(f"Searching (read only): {root}")
    laz = {}
    csvs = []
    nfiles = 0
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for name in sorted(fn):
            nfiles += 1
            if nfiles % 20000 == 0:
                print(f"  ... {nfiles} files looked at")
            low = name.lower()
            if "dnl" in low:
                continue
            full = os.path.join(dp, name)
            if low.endswith(".laz") or low.endswith(".las"):
                n = C.tile_number_from_name(name, lo, hi)
                if n in wanted:
                    laz.setdefault(n, []).append(full)
            elif low.endswith(".csv"):
                csvs.append(full)
    print(f"Files looked at: {nfiles}. CSV files found: {len(csvs)}.")

    problems = []
    tiles = {}
    for n in sorted(wanted):
        paths = laz.get(n, [])
        if len(paths) == 1:
            tiles[n] = paths[0]
            print(f"Tile {n}: {paths[0]}")
        elif not paths:
            print(f"Tile {n}: NOT FOUND")
            problems.append(f"tile {n} not found")
        else:
            print(f"Tile {n}: MORE THAN ONE FILE: " + " | ".join(paths))
            problems.append(f"tile {n} has more than one file")
    if not tiles:
        raise C.StepError("No package tiles found. " + "; ".join(problems))

    # package area from tile headers (read only)
    bounds = {}
    for n, p in tiles.items():
        b = C.tile_bounds(p)
        bounds[n] = b
        print(f"Tile {n} header: E {b[0]:.1f} to {b[2]:.1f}, N {b[1]:.1f} to {b[3]:.1f}, "
              f"Z {b[4]:.1f} to {b[5]:.1f}, {b[6]:,} points")
    bbox = (min(b[0] for b in bounds.values()), min(b[1] for b in bounds.values()),
            max(b[2] for b in bounds.values()), max(b[3] for b in bounds.values()))
    print(f"Package area: E {bbox[0]:.1f} to {bbox[2]:.1f}, N {bbox[1]:.1f} to {bbox[3]:.1f}")

    # image position candidates
    forced = settings["paths"].get("image_positions_csv", "")
    cand_paths = [forced] if forced else csvs
    infos = []
    for i, p in enumerate(cand_paths):
        if os.path.getsize(p) > 300e6:
            continue
        infos.append(analyse_csv(p, bbox))
        if (i + 1) % 100 == 0:
            print(f"  ... {i + 1} CSV files checked")
    good = [x for x in infos if "problem" not in x]
    good.sort(key=lambda x: (-x["rows_inside_package"], x["path"]))
    print(f"CSV files with easting/northing and rows inside the package: {len(good)}")
    for x in good[:10]:
        print(f"  {x['rows_inside_package']:6d} rows inside | columns {x['columns']} | swapped={x['xy_swapped']} | {x['path']}")
    if not good:
        print("No usable position file. The first few CSV files and why they were not usable:")
        for x in infos[:15]:
            print(f"  {x['path']}: {x.get('problem')} | header: {x.get('header', '')}")
        problems.append("no usable image position file")
    chosen = good[0] if good else None
    if chosen:
        print(f"Position file chosen: {chosen['path']}")
        print(f"  header: {chosen['header']}")

    C.write_json(C.wpath(settings, "found_files_DNL.json"), {
        "tiles": {str(k): v for k, v in tiles.items()},
        "tile_bounds": {str(k): v for k, v in bounds.items()},
        "package_bbox": bbox,
        "position_file": chosen,
        "position_candidates": good[:20],
    })
    print(f"Saved: {C.wpath(settings, 'found_files_DNL.json')}")
    if problems:
        raise C.StepError("; ".join(problems))


if __name__ == "__main__":
    C.run_step("step03", "Find package tiles and image position file", run)
