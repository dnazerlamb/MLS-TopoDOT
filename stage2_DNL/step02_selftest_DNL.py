"""Step 2: self-test on made-up (synthetic) data with known answers.

Builds a small fake road (two LAZ tiles, 220 m, curved) with a flush seal edge, a gravel shoulder, a rounded
hinge and a grass batter, plus a fake image position file. Two hard patches are put in on purpose:
  right side, chainage about 98 to 114: a parked vehicle hides the shoulder and batter,
  left side, chainage about 158 to 178: long grass over the hinge.
Then runs steps 3 to 8 on it and compares the output with the known answers.

This proves the tools work on this computer. It says nothing about accuracy on real data.
Everything is written inside the stage 2 folder, in selftest_DNL. Real data is not touched.
"""
import os
import sys
import copy
import shutil
import types
import math

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__":
    try:
        import time as _t
        with open(os.path.join(HERE, "status_DNL.txt"), "w", encoding="ascii", errors="replace") as _f:
            _f.write("step02 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C

R_ARC = 800.0
E0, N0 = 381000.0, 6052000.0
THETA0 = math.pi / 2 + 0.1
LS = 220.0
CE, CN = E0 - R_ARC * math.cos(THETA0), N0 - R_ARC * math.sin(THETA0)
ZC0, GRADE = 120.0, 0.01
CROWN, SHOULDER, BATTER, ROUND = -0.025, -0.04, -0.25, 1.0
OCCL = (100.0, 116.0)   # road s-range, right side
GRASS = (160.0, 180.0)  # road s-range, left side


def e_true(side, s):
    import numpy as np
    return np.where(side == 1, 4.0 + 0.15 * np.sin(2 * np.pi * s / 150), 3.9 + 0.10 * np.cos(2 * np.pi * s / 120))


def h_true(side, s):
    import numpy as np
    return e_true(side, s) + np.where(side == 1, 1.0 + 0.15 * np.sin(2 * np.pi * s / 90), 1.4)


def z_true(side, s, u):
    import numpy as np
    e, h = e_true(side, s), h_true(side, s)
    zc = ZC0 + GRADE * s
    z = zc + CROWN * np.minimum(u, e)
    z = z + SHOULDER * np.clip(u - e, 0, None)
    zh = zc + CROWN * e + SHOULDER * (h - e)
    after = zh + BATTER * np.clip(u - h, 0, 3.5)
    z = np.where(u > h, after, z)
    # round the hinge; the two straight lines still meet at h
    d = u - h
    blend = np.abs(d) < ROUND / 2
    zr = zh + SHOULDER * d + (BATTER - SHOULDER) * (d + ROUND / 2) ** 2 / (2 * ROUND)
    return np.where(blend, zr, z)


def to_xy(s, v):
    import numpy as np
    th = THETA0 - s / R_ARC
    r = R_ARC - v
    return CE + r * np.cos(th), CN + r * np.sin(th)


def to_sv(e, n):
    import numpy as np
    th = np.arctan2(n - CN, e - CE)
    return (THETA0 - th) * R_ARC, R_ARC - np.hypot(e - CE, n - CN)


def make_data(folder, rng):
    import numpy as np
    import laspy
    os.makedirs(folder, exist_ok=True)
    vs = np.arange(-15.0, 15.0, 0.25)
    S, V = [], []
    for v0 in vs:
        dens = 2000.0 * np.exp(-abs(v0 + 0.125 - 1.75) / 3.5) + 60.0
        k = rng.poisson(dens * 0.25 * LS)
        S.append(rng.uniform(0, LS, k))
        V.append(rng.uniform(v0, v0 + 0.25, k))
    s, v = np.concatenate(S), np.concatenate(V)
    side = np.where(v >= 0, 1, 0)
    u = np.abs(v)
    e, h = e_true(side, s), h_true(side, s)
    occl = (side == 1) & (s > OCCL[0]) & (s < OCCL[1]) & (u > 3.0) & (u < 12.0)
    s, v, side, u, e, h = s[~occl], v[~occl], side[~occl], u[~occl], e[~occl], h[~occl]
    n = len(s)
    surf = np.where(u <= e, 0, np.where(u <= h, 1, 2))
    line = ((u >= e - 0.55) & (u <= e - 0.40)) | (u <= 0.05)
    zn = np.choose(surf, [0.006, 0.012, 0.025])
    grass = (side == 0) & (s > GRASS[0]) & (s < GRASS[1]) & (np.abs(u - h) < 1.2)
    zn = np.where(grass, 0.06, zn)
    z = z_true(side, s, u) + rng.normal(0, 1, n) * zn + np.where(grass, np.abs(rng.normal(0, 0.05, n)), 0)
    inten = np.choose(surf, [18000, 26000, 23000]) + rng.normal(0, 1, n) * np.choose(surf, [2500, 4000, 4000])
    inten = np.where(line, 42000 + rng.normal(0, 3000, n), inten)
    base = np.array([[60, 60, 62], [150, 130, 105], [90, 120, 60]], float)
    rgb = base[surf] + rng.normal(0, 15, (n, 3))
    rgb = np.where(line[:, None], 220 + rng.normal(0, 10, (n, 3)), rgb)
    cls = np.full(n, 2)
    # vegetation over the grass patch, and a parked vehicle over the occluded patch
    kg = rng.poisson(30 * 20 * 2.4)
    gs, gu = rng.uniform(*GRASS, kg), rng.uniform(-1.2, 1.2, kg)
    gu = h_true(np.zeros(kg, int), gs) + gu
    gz = z_true(np.zeros(kg, int), gs, gu) + rng.uniform(0.1, 0.5, kg)
    kv = rng.poisson(300 * 16 * 2)
    vs_, vu = rng.uniform(OCCL[0] + 2, OCCL[1] - 2, kv), rng.uniform(3.2, 5.2, kv)
    vz = z_true(np.ones(kv, int), vs_, vu) + rng.uniform(0.3, 1.8, kv)
    s = np.r_[s, gs, vs_]
    v = np.r_[v, -gu, vu]
    z = np.r_[z, gz, vz]
    inten = np.r_[inten, np.full(kg, 20000.0), np.full(kv, 30000.0)]
    rgb = np.vstack([rgb, np.tile([70, 110, 50], (kg, 1)), np.tile([200, 30, 30], (kv, 1))])
    cls = np.r_[cls, np.full(kg, 3), np.full(kv, 1)]
    x, y = to_xy(s, v)
    xm = 0.5 * (x.min() + x.max())
    for tile, m in ((601, x < xm), (602, x >= xm)):
        hd = laspy.LasHeader(point_format=7, version="1.4")
        hd.scales = [0.0001, 0.0001, 0.0001]
        hd.offsets = [float(np.floor(x.min())), float(np.floor(y.min())), 0.0]
        las = laspy.LasData(hd)
        las.x, las.y, las.z = x[m], y[m], z[m]
        las.intensity = np.clip(inten[m], 0, 65535).astype(np.uint16)
        las.classification = cls[m].astype(np.uint8)
        c16 = (np.clip(rgb[m], 0, 255) * 256).astype(np.uint16)
        las.red, las.green, las.blue = c16[:, 0], c16[:, 1], c16[:, 2]
        sub = os.path.join(folder, "Scans", f"{tile // 10 * 10}")
        os.makedirs(sub, exist_ok=True)
        las.write(os.path.join(sub, f"SYN_PC9999_GDA2020_Z55_Tile_{tile}.laz"))
    # image position file: run 1 drives up chainage in the right lane, run 2 back down in the left lane
    img = os.path.join(folder, "Imagery")
    os.makedirs(img, exist_ok=True)
    rows = []
    fr = 0
    for t0, vv, rev in ((1000.0, 1.75, False), (5000.0, -1.75, True)):
        ss = np.arange(-30.0, LS + 30.0, 10.0)
        if rev:
            ss = ss[::-1]
        for k, s0 in enumerate(ss):
            ex, ny = to_xy(s0, vv)
            zz = z_true(np.array(1 if vv > 0 else 0), np.array(s0), np.array(abs(vv))) + 3.3
            rows.append([fr, f"{t0 + k * 0.36:.3f}", f"{ex:.3f}", f"{ny:.3f}", f"{float(zz):.3f}", "90.0", "0.0", "0.0"])
            fr += 1
    C.write_csv(os.path.join(img, "Ladybug_cam0_positions.csv"),
                ["Frame", "Time", "Easting", "Northing", "Height", "Heading", "Pitch", "Roll"], rows)
    C.write_csv(os.path.join(folder, "tracker.csv"), ["Tile", "Status", "Notes"], [[601, "done", "x"], [602, "done", "y"]])
    return len(x)


def evaluate(settings):
    import numpy as np
    import csv
    path = os.path.join(settings["paths"]["work_dir"], "output_DNL", "vertices_DNL.csv")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    thr = settings["agreement_thresholds"]
    ok_all = True
    print("")
    print("SELF-TEST RESULTS (synthetic data, known answers):")
    print("feature side  n   green amber red | across error median / 95th / max (m) | within tolerance | wrong greens")
    for feat in ("eop", "hinge"):
        tol = thr["eop_horizontal_m"] if feat == "eop" else thr["hinge_horizontal_m"]
        for side in ("L", "R"):
            rs = [r for r in rows if r["feature"] == feat and r["side"] == side]
            col = [r["colour"] for r in rs]
            errs, wrong, zerr = [], 0, []
            for r in rs:
                if not r["easting"]:
                    continue
                s, v = to_sv(float(r["easting"]), float(r["northing"]))
                sd = 1 if side == "R" else 0
                u = v if side == "R" else -v
                ut = float((e_true if feat == "eop" else h_true)(np.array(sd), np.array(s)))
                if feat == "eop":
                    zt = float(z_true(np.array(sd), np.array(s), np.array(ut)))
                else:
                    e = float(e_true(np.array(sd), np.array(s)))
                    zt = ZC0 + GRADE * s + CROWN * e + SHOULDER * (ut - e)
                dh, dz = abs(u - ut), abs(float(r["z"]) - zt)
                errs.append(dh)
                zerr.append(dz)
                if r["colour"] == "green" and (dh > tol or dz > thr["vertical_m"]):
                    wrong += 1
            errs = np.array(errs)
            n = len(rs)
            g, a, rd = col.count("green"), col.count("amber"), col.count("red")
            within = np.mean(errs <= tol) if len(errs) else 0
            print(f"{feat:7s} {side:4s} {n:3d}  {g / n:5.0%} {a / n:5.0%} {rd / n:4.0%} |"
                  f" {np.median(errs):.3f} / {np.percentile(errs, 95):.3f} / {errs.max():.3f}"
                  f" | {within:6.0%} | {wrong}")
            if wrong > 0 or g / n < 0.5:
                ok_all = False
    # hard patches
    sp_a = np.genfromtxt(os.path.join(settings["paths"]["work_dir"], "spine_DNL.csv"), delimiter=",", skip_header=1)
    s_sp, _ = to_sv(sp_a[:, 2], sp_a[:, 3])
    for feat, side, (a_, b_), label in (("hinge", "R", OCCL, "parked vehicle"), ("hinge", "L", GRASS, "long grass")):
        idx = np.nonzero((s_sp > a_ + 4) & (s_sp < b_ - 4))[0]
        cols = [r["colour"] for r in rows if r["feature"] == feat and r["side"] == side and int(r["station"]) in set(idx.tolist())]
        ng = cols.count("green")
        print(f"Hard patch ({label}), {feat} side {side}: {len(cols)} vertices, green {ng}, amber {cols.count('amber')}, red {cols.count('red')}")
        if feat == "hinge" and side == "R" and ng > 0:
            ok_all = False
    return ok_all


def run(settings, args):
    import numpy as np
    base = os.path.join(HERE, "selftest_DNL")
    if os.path.isdir(base) and os.path.basename(base) == "selftest_DNL":
        shutil.rmtree(base)
    s = copy.deepcopy(settings)
    s["paths"]["dataset_dir"] = os.path.join(base, "data_DNL")
    s["paths"]["work_dir"] = os.path.join(base, "work_DNL")
    s["paths"]["image_positions_csv"] = ""
    s["package"]["tiles"] = [601, 602]
    s["package"]["name"] = "SELFTEST"
    s["qa"]["max_section_pictures"] = 20
    rng = np.random.default_rng(20261124)
    print("Making synthetic data ...")
    npts = make_data(s["paths"]["dataset_dir"], rng)
    print(f"Synthetic data made: 2 tiles, {npts:,} points.")
    ns = types.SimpleNamespace(force=True, tile=None)
    import step03_find_files_DNL as s3
    import step04_copy_tiles_DNL as s4
    import step05_spine_DNL as s5
    import step06_sections_DNL as s6
    import step07_methods_DNL as s7
    import step08_checker_DNL as s8
    for name, mod in (("step 3", s3), ("step 4", s4), ("step 5", s5), ("step 6", s6), ("step 7", s7), ("step 8", s8)):
        print(f"\n--- self-test running {name} ---")
        mod.run(s, ns)
    ok = evaluate(s)
    if not ok:
        raise C.StepError("Self-test did not pass (see the table above).")
    print("SELF-TEST PASSED: no wrong greens, at least half of each string green, parked-vehicle patch not green.")


if __name__ == "__main__":
    C.run_step("step02", "Self-test on synthetic data", run)
