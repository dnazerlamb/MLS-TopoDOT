"""Step 5: build the spine (control line with chainage) from one vehicle run in the image position file.
Writes spine_DNL.csv and spine_info_DNL.json in the work folder.
Chainage increases in the direction the chosen run was driven. Left and right are as seen looking up chainage.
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
            _f.write("step05 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C


def gaussian_smooth(v, sigma):
    import numpy as np
    if sigma <= 0:
        return v.copy()
    half = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-half, half + 1) / sigma) ** 2)
    num = np.convolve(v, k, mode="same")
    den = np.convolve(np.ones_like(v), k, mode="same")
    return num / den


def run(settings, args):
    import numpy as np
    found = C.read_json(C.need_file(C.wpath(settings, "found_files_DNL.json"), "step 3"))
    pf = found.get("position_file")
    if not pf:
        raise C.StepError("Step 3 did not choose a position file.")
    sp = settings["spine"]
    bbox = found["package_bbox"]
    tb = {int(k): v for k, v in found["tile_bounds"].items()}
    margin = sp["margin_beyond_tiles_m"]

    header, rows, _ = C.read_table(pf["path"])
    cols = C.detect_columns(header)
    x, y, z, t = C.table_xyzt(header, rows, cols, pf.get("xy_swapped", False))
    ok = np.isfinite(x) & np.isfinite(y)
    order = np.arange(len(x))
    has_time = np.mean(np.isfinite(t)) > 0.95
    if has_time:
        order = np.argsort(np.where(np.isfinite(t), t, np.inf), kind="stable")
    x, y, z, t, ok = x[order], y[order], z[order], t[order], ok[order]
    x, y, z, t = x[ok], y[ok], z[ok], t[ok]
    print(f"Position file: {pf['path']}")
    print(f"Rows with a position: {len(x)}. Sorted by time: {'yes' if has_time else 'no (file order used)'}")

    # split into runs
    d = np.hypot(np.diff(x), np.diff(y))
    brk = d > sp["run_gap_metres"]
    if has_time:
        brk |= np.diff(t) > sp["run_gap_seconds"]
    starts = np.r_[0, np.nonzero(brk)[0] + 1]
    ends = np.r_[starts[1:], len(x)]
    inside = ((x >= bbox[0] - margin) & (x <= bbox[2] + margin) & (y >= bbox[1] - margin) & (y <= bbox[3] + margin))
    runs = []
    for a, b in zip(starts, ends):
        ni = int(inside[a:b].sum())
        if ni:
            runs.append((ni, a, b))
    runs.sort(key=lambda r: (-r[0], r[1]))
    print(f"Runs that pass through the package area: {len(runs)}")
    for ni, a, b in runs[:10]:
        idx = np.nonzero(inside[a:b])[0] + a
        dx, dy = x[idx[-1]] - x[idx[0]], y[idx[-1]] - y[idx[0]]
        brg = (np.degrees(np.arctan2(dx, dy)) + 360) % 360
        tt = f", time {t[idx[0]]:.1f} to {t[idx[-1]]:.1f}" if has_time else ""
        print(f"  run starting at row {a}: {ni} frames inside, heading {brg:.0f} deg{tt}")
    if not runs:
        raise C.StepError("No vehicle run passes through the package area.")
    ni, a, b = runs[0]
    idx = np.nonzero(inside[a:b])[0] + a
    i0, i1 = idx[0], idx[-1] + 1
    px, py, pz = x[i0:i1], y[i0:i1], z[i0:i1]
    keep = np.r_[True, np.hypot(np.diff(px), np.diff(py)) > 0.5]
    px, py, pz = px[keep], py[keep], pz[keep]
    if len(px) < 3:
        raise C.StepError("Chosen run has fewer than 3 frames in the package area.")

    # resample at 1 m, smooth, resample at station spacing
    s = np.r_[0, np.cumsum(np.hypot(np.diff(px), np.diff(py)))]
    s1 = np.arange(0, s[-1], 1.0)
    rx, ry, rz = np.interp(s1, s, px), np.interp(s1, s, py), np.interp(s1, s, pz)
    sig = sp["smoothing_sigma_m"]
    rx, ry = gaussian_smooth(rx, sig), gaussian_smooth(ry, sig)
    s2 = np.r_[0, np.cumsum(np.hypot(np.diff(rx), np.diff(ry)))]
    step = sp["station_spacing_m"]
    ch = np.arange(0, s2[-1], step)
    ex, ny, ez = np.interp(ch, s2, rx), np.interp(ch, s2, ry), np.interp(ch, s2, rz)
    tx, ty = np.gradient(ex), np.gradient(ny)
    L = np.hypot(tx, ty)
    tx, ty = tx / L, ty / L

    # keep stations inside a tile (plus margin), as one unbroken stretch
    intile = np.zeros(len(ch), bool)
    for b_ in tb.values():
        intile |= (ex >= b_[0] - 5) & (ex <= b_[2] + 5) & (ny >= b_[1] - 5) & (ny <= b_[3] + 5)
    if not intile.any():
        raise C.StepError("No spine station lies inside a tile.")
    k0, k1 = np.nonzero(intile)[0][[0, -1]]
    sl = slice(k0, k1 + 1)
    ch, ex, ny, ez, tx, ty = ch[sl] - ch[k0], ex[sl], ny[sl], ez[sl], tx[sl], ty[sl]

    # difference between raw frames and smoothed spine, as a check
    dev = []
    for X, Y in zip(px, py):
        j = np.argmin((ex - X) ** 2 + (ny - Y) ** 2)
        dev.append(abs((X - ex[j]) * ty[j] - (Y - ny[j]) * tx[j]))
    dev = np.array(dev)

    rows_out = [[i, C.fmt(float(ch[i]), 3), C.fmt(float(ex[i]), 4), C.fmt(float(ny[i]), 4), C.fmt(float(ez[i]), 3),
                 C.fmt(float(tx[i]), 6), C.fmt(float(ty[i]), 6)] for i in range(len(ch))]
    C.write_csv(C.wpath(settings, "spine_DNL.csv"), ["station", "chainage", "easting", "northing", "camera_z", "dir_e", "dir_n"], rows_out)
    tiles_hit = sorted(k for k, b_ in tb.items() if np.any((ex >= b_[0]) & (ex <= b_[2]) & (ny >= b_[1]) & (ny <= b_[3])))
    info = {"position_file": pf["path"], "run_first_row": int(a), "frames_used": int(len(px)), "stations": int(len(ch)),
            "length_m": float(ch[-1]), "spacing_m": step, "tiles_with_stations": tiles_hit,
            "start": [float(ex[0]), float(ny[0])], "end": [float(ex[-1]), float(ny[-1])]}
    C.write_json(C.wpath(settings, "spine_info_DNL.json"), info)
    brg = (np.degrees(np.arctan2(ex[-1] - ex[0], ny[-1] - ny[0])) + 360) % 360
    print(f"Spine: {len(ch)} stations every {step} m, length {ch[-1]:.1f} m, overall heading {brg:.0f} deg")
    print(f"Spine start E {ex[0]:.2f} N {ny[0]:.2f}; end E {ex[-1]:.2f} N {ny[-1]:.2f}")
    print(f"Frames used: {len(px)}. Sideways distance from frames to smoothed spine: median {np.median(dev):.3f} m, max {dev.max():.3f} m")
    print(f"Tiles with spine stations: {tiles_hit}")
    missing = sorted(set(int(k) for k in found["tiles"]) - set(tiles_hit))
    if missing:
        print(f"WARNING: tiles with no spine station: {missing}")
    print(f"Saved: {C.wpath(settings, 'spine_DNL.csv')}")


if __name__ == "__main__":
    C.run_step("step05", "Build spine and chainage", run)
