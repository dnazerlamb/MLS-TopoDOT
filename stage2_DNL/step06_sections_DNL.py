"""Step 6: cut cross-sections square to the spine from the copied tiles.

Each station gets a thin slab of points (half_slab_m each side of the station). Points are put into
offset bins (bin_size_m). For each bin it keeps the point count and sums of height, height squared,
intensity and colour, for the front half and the back half of the slab separately. The two halves hold
different points, so a pick made from each half is an independent repeat.

Safe to run again: tiles already done are skipped. Use --force to redo all tiles.
Writes acc_tile_<n>_DNL.npz per tile and sections_DNL.npz in the work folder.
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
            _f.write("step06 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C

FIELDS = ["n", "sz", "szz", "si", "sr", "sg", "sb", "nother"]


def load_spine(settings):
    import numpy as np
    path = C.need_file(C.wpath(settings, "spine_DNL.csv"), "step 5")
    a = np.genfromtxt(path, delimiter=",", skip_header=1)
    a = np.atleast_2d(a)
    sig = C.sha256_file(path)
    return {"ch": a[:, 1], "e": a[:, 2], "n": a[:, 3], "tx": a[:, 5], "ty": a[:, 6], "signature": sig}


def geometry(settings):
    sc = settings["sections"]
    mo, bs = sc["max_offset_m"], sc["bin_size_m"]
    nb = int(round(2 * mo / bs))
    return mo, bs, nb


def process_tile(settings, spine, path, zref):
    import numpy as np
    import laspy
    sc = settings["sections"]
    mo, bs, nb = geometry(settings)
    hs = sc["half_slab_m"]
    ground = np.array(sc["ground_classes"])
    ignore = np.array(sc["ignore_classes"])
    E, N, TX, TY = spine["e"], spine["n"], spine["tx"], spine["ty"]
    S = len(E)

    with laspy.open(path, laz_backend=C.las_backend()) as f:
        h = f.header
        x0, y0, x1, y1 = h.mins[0], h.mins[1], h.maxs[0], h.maxs[1]
        near = np.nonzero((E >= x0 - mo - 5) & (E <= x1 + mo + 5) & (N >= y0 - mo - 5) & (N <= y1 + mo + 5))[0]
        if len(near) == 0:
            return None, 0, 0
        # lookup grid, 1 m cells: nearest station to each cell centre
        cs = 1.0
        nx, ny = int(np.ceil((x1 - x0) / cs)) + 1, int(np.ceil((y1 - y0) / cs)) + 1
        gx = x0 + (np.arange(nx) + 0.5) * cs
        gy = y0 + (np.arange(ny) + 0.5) * cs
        grid = np.empty((ny, nx), np.int32)
        for r in range(ny):
            d2 = (gx[:, None] - E[near][None, :]) ** 2 + (gy[r] - N[near][None, :]) ** 2
            grid[r] = near[np.argmin(d2, axis=1)]
        size = S * 2 * nb
        acc = {k: np.zeros(size, np.float64) for k in FIELDS}
        kept = 0
        total = 0
        it = f.chunk_iterator(sc["chunk_points"])
        for pts in it:
            px = np.asarray(pts.x, np.float64)
            py = np.asarray(pts.y, np.float64)
            total += len(px)
            ix = np.clip(((px - x0) / cs).astype(np.int64), 0, nx - 1)
            iy = np.clip(((py - y0) / cs).astype(np.int64), 0, ny - 1)
            i0 = grid[iy, ix].astype(np.int64)
            best_i = i0
            best_a = None
            for dlt in (-1, 0, 1):
                ii = np.clip(i0 + dlt, 0, S - 1)
                a = (px - E[ii]) * TX[ii] + (py - N[ii]) * TY[ii]
                if best_a is None:
                    best_a, best_i = a, ii
                else:
                    m = np.abs(a) < np.abs(best_a)
                    best_a = np.where(m, a, best_a)
                    best_i = np.where(m, ii, best_i)
            ii = best_i
            off = (px - E[ii]) * TY[ii] - (py - N[ii]) * TX[ii]   # positive = right of spine
            sel = (np.abs(best_a) <= hs) & (np.abs(off) < mo)
            if not sel.any():
                continue
            cls = np.asarray(pts.classification)[sel]
            ii, off, along = ii[sel], off[sel], best_a[sel]
            b = np.clip(((off + mo) / bs).astype(np.int64), 0, nb - 1)
            half = (along >= 0).astype(np.int64)
            key = (ii * 2 + half) * nb + b
            isg = np.isin(cls, ground)
            other = ~isg & ~np.isin(cls, ignore)
            acc["nother"] += np.bincount(key[other], minlength=size)
            kg = key[isg]
            if len(kg):
                zz = np.asarray(pts.z, np.float64)[sel][isg] - zref
                acc["n"] += np.bincount(kg, minlength=size)
                acc["sz"] += np.bincount(kg, zz, minlength=size)
                acc["szz"] += np.bincount(kg, zz * zz, minlength=size)
                acc["si"] += np.bincount(kg, np.asarray(pts.intensity, np.float64)[sel][isg], minlength=size)
                for fld, nm in (("sr", "red"), ("sg", "green"), ("sb", "blue")):
                    acc[fld] += np.bincount(kg, np.asarray(getattr(pts, nm), np.float64)[sel][isg], minlength=size)
                kept += len(kg)
    nz = np.nonzero(acc["n"] + acc["nother"])[0]
    sparse = {"key": nz.astype(np.int64)}
    for k in FIELDS:
        sparse[k] = acc[k][nz]
    return sparse, kept, total


def run(settings, args):
    import numpy as np
    spine = load_spine(settings)
    copies = C.read_json(C.need_file(C.wpath(settings, "tiles_copy_DNL.json"), "step 4"))
    mo, bs, nb = geometry(settings)
    S = len(spine["e"])
    zrefs = [C.tile_bounds(v["copy"])[4] for v in copies.values()]
    zref = float(np.floor(min(zrefs)))
    print(f"Stations: {S}. Bins per section: {nb} ({bs} m wide, out to {mo} m each side). Slab: +/-{settings['sections']['half_slab_m']} m.")
    only = getattr(args, "tile", None)
    for k in sorted(copies, key=int):
        if only and str(only) != k:
            continue
        out = C.wpath(settings, "acc_DNL", f"acc_tile_{k}_DNL.npz")
        if os.path.isfile(out) and not getattr(args, "force", False):
            old = np.load(out)
            if str(old["signature"]) == spine["signature"] and float(old["zref"]) == zref:
                print(f"Tile {k}: already done, skipped.")
                continue
        print(f"Tile {k}: reading {copies[k]['copy']} ...")
        sparse, kept, total = process_tile(settings, spine, copies[k]["copy"], zref)
        if sparse is None:
            print(f"Tile {k}: no spine station near this tile, nothing to do.")
            sparse = {"key": np.zeros(0, np.int64), **{f: np.zeros(0) for f in FIELDS}}
        np.savez_compressed(out, signature=spine["signature"], zref=zref, **sparse)
        print(f"Tile {k}: {total:,} points read, {kept:,} ground points used in sections.")

    # combine
    size = S * 2 * nb
    tot = {f: np.zeros(size) for f in FIELDS}
    done = 0
    for k in sorted(copies, key=int):
        p = C.wpath(settings, "acc_DNL", f"acc_tile_{k}_DNL.npz")
        if not os.path.isfile(p):
            print(f"Tile {k}: NOT DONE YET")
            continue
        d = np.load(p)
        if str(d["signature"]) != spine["signature"]:
            print(f"Tile {k}: made with an older spine; run this step again with --force")
            continue
        for f in FIELDS:
            np.add.at(tot[f], d["key"], d[f])
        done += 1
    if done < len(copies):
        raise C.StepError(f"Only {done} of {len(copies)} tiles are done. Run this step again.")
    arr = {f: tot[f].reshape(S, 2, nb) for f in FIELDS}
    offsets = -mo + (np.arange(nb) + 0.5) * bs
    np.savez_compressed(C.wpath(settings, "sections_DNL.npz"), offsets=offsets, zref=zref,
                        signature=spine["signature"], half_slab=settings["sections"]["half_slab_m"], **arr)
    print(f"Saved: {C.wpath(settings, 'sections_DNL.npz')}")

    # density report by distance from the spine
    n = arr["n"].sum(axis=1)
    no = arr["nother"].sum(axis=1)
    area = 2 * settings["sections"]["half_slab_m"] * bs
    ao = np.abs(offsets)
    print("Ground points per square metre in the sections, by distance from the spine (left and right together):")
    print("  band (m)     median   10th pct   share of bins empty   share of points not ground")
    for lo, hi in ((0, 1.5), (1.5, 3.5), (3.5, 6), (6, 10), (10, 15), (15, 20)):
        m = (ao >= lo) & (ao < hi)
        dens = n[:, m].ravel() / area
        allp = n[:, m].sum() + no[:, m].sum()
        vf = no[:, m].sum() / allp if allp else float("nan")
        print(f"  {lo:4.1f}-{hi:4.1f}  {np.median(dens):9.0f}  {np.percentile(dens, 10):9.0f}"
              f"  {np.mean(dens == 0):19.2f}  {vf:26.2f}")
    empty_st = int(np.sum(n.sum(axis=1) == 0))
    print(f"Stations with no ground points at all: {empty_st} of {S}")


if __name__ == "__main__":
    C.run_step("step06", "Cut cross-sections", run,
               extra_args=[(["--force"], {"action": "store_true"}), (["--tile"], {"default": None})])
