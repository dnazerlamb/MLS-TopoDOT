"""Pick methods on one side of one cross-section (DNL). Pure calculation, no files.

Coordinates: u is the distance outward from the spine on that side (always positive, growing away from the road).
A profile holds per-bin values: point count, mean height, height spread (roughness), mean intensity, colour.

Methods
- Line anchor: the outermost narrow bright stripe (painted edge line). Search anchor only.
- Edge of pavement: the strongest step change across the section in
    intensity, colour (from the Ladybug images), or surface roughness. One step detector, three kinds of evidence.
- Hinge, method "twoline": the intersection of two fitted straight lines, shoulder and batter, never the sharpest point.
- Hinge, method "curvature": the point where the smoothed profile bends downward most. Same data, different method.

Each method also runs its own checks and lists the reasons it fails.
"""
import warnings
import numpy as np

SUBSETS = {"full": [0, 1], "A": [0], "B": [1]}


class Profile:
    pass


def make_profile(sec, i, side, subset, min_pts):
    hs = SUBSETS[subset]
    offs = sec["offsets"]
    nb = len(offs)
    half = nb // 2
    idx = np.arange(half, nb) if side == "R" else np.arange(half - 1, -1, -1)

    def g(f):
        return sec[f][i][hs].sum(axis=0)[idx]

    p = Profile()
    p.side, p.subset = side, subset
    p.u = np.abs(offs[idx])
    p.bin = float(offs[1] - offs[0])
    n = g("n")
    p.n = n
    p.nother = g("nother")
    with np.errstate(invalid="ignore", divide="ignore"):
        mz = g("sz") / n
        var = g("szz") / n - mz ** 2
        p.z = mz + float(sec["zref"])
        p.zsd = np.sqrt(np.clip(var, 0, None))
        p.I = g("si") / n
        r, gg, b = g("sr") / n, g("sg") / n, g("sb") / n
        tot = r + gg + b
        L = tot / 3.0
        cr = np.where(tot > 0, r / tot, np.nan)
        cg = np.where(tot > 0, gg / tot, np.nan)
    p.col = np.column_stack([L, cr, cg])
    p.has_colour = bool(np.nanmax(tot) > 0) if np.any(np.isfinite(tot)) else False
    p.valid = n >= min_pts
    return p


def _nan_running(fn, a, half):
    pad = np.pad(a, half, constant_values=np.nan)
    w = np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return fn(w, axis=1)


def z_at(p, u0, radius=0.10):
    m = p.valid & (np.abs(p.u - u0) <= radius + 1e-9) & np.isfinite(p.z)
    return float(np.mean(p.z[m])) if m.any() else float("nan")


def near_stats(p, u0, radius):
    m = np.abs(p.u - u0) <= radius + 1e-9
    n = float(p.n[m].sum())
    no = float(p.nother[m].sum())
    veg = no / (n + no) if (n + no) > 0 else 1.0
    return n, veg


# ------------------------------------------------------------------ line anchor

def detect_line(p, cfg):
    out = {"found": False}
    I = np.where(p.valid, p.I, np.nan)
    hw = max(1, int(round(cfg["background_half_width_m"] / p.bin)))
    bg = _nan_running(np.nanmedian, I, hw)
    d = I - bg
    win = (p.u >= cfg["search_min_m"]) & (p.u <= cfg["search_max_m"]) & p.valid & np.isfinite(d)
    if win.sum() < 10:
        out["why"] = "too few bins"
        return out
    dd = d[win]
    mad = 1.4826 * float(np.nanmedian(np.abs(dd - np.nanmedian(dd))))
    thr = max(cfg["k_mad"] * mad, cfg["min_contrast"])
    cand = np.zeros(len(d), bool)
    cand[win] = d[win] > thr
    cand[1:-1] |= cand[:-2] & cand[2:]
    edges = np.diff(np.r_[0, cand.astype(np.int8), 0])
    starts = np.nonzero(edges == 1)[0]
    ends = np.nonzero(edges == -1)[0] - 1
    runs = []
    for s, e in zip(starts, ends):
        w = (e - s + 1) * p.bin
        if cfg["min_width_m"] - 1e-9 <= w <= cfg["max_width_m"] + 1e-9:
            runs.append((float(p.u[s] - p.bin / 2), float(p.u[e] + p.bin / 2), float(np.nanmax(d[s:e + 1]))))
    out["runs"] = runs
    if not runs:
        out["why"] = "no narrow bright stripe"
        return out
    u_in, u_out, con = max(runs, key=lambda q: q[1])     # outermost
    out.update(found=True, u_in=u_in, u_out=u_out, contrast=con)
    return out


def choose_line_run(runs, target, max_jump):
    """The run whose outer edge is nearest the smoothed anchor, if close enough."""
    if not runs or not np.isfinite(target):
        return None
    q = min(runs, key=lambda r: abs(r[1] - target))
    return q if abs(q[1] - target) <= max_jump else None


# ------------------------------------------------------------------ step detector (edge of pavement)

def eop_features(p, method):
    if method == "intensity":
        return p.I[:, None]
    if method == "colour":
        return p.col
    if method == "roughness":
        return np.log(p.zsd + 0.002)[:, None]
    raise ValueError(method)


def step_detect(p, X, valid, lo, hi, cfg):
    out = {"found": False, "u": float("nan"), "score": 0.0, "ratio": float("nan"), "sign": 0}
    m = len(p.u)
    v = valid & np.all(np.isfinite(X), axis=1)
    if v.sum() < 2 * cfg["min_bins_each_side"]:
        out["why"] = "too few bins"
        return out
    Xv = np.where(v[:, None], X, 0.0)
    cn = np.r_[0, np.cumsum(v)]
    cs = np.vstack([np.zeros(X.shape[1]), np.cumsum(Xv, axis=0)])
    css = np.vstack([np.zeros(X.shape[1]), np.cumsum(Xv ** 2, axis=0)])
    W = max(2, int(round(cfg["step_window_m"] / p.bin)))
    j = np.arange(1, m)
    ub = p.u[j] - p.bin / 2
    a = np.clip(j - W, 0, m)
    c = np.clip(j + W, 0, m)
    n_in = (cn[j] - cn[a]).astype(float)
    n_out = (cn[c] - cn[j]).astype(float)
    ok = (ub >= lo) & (ub <= hi) & (n_in >= cfg["min_bins_each_side"]) & (n_out >= cfg["min_bins_each_side"])
    if not ok.any():
        out["why"] = "search window empty"
        return out
    with np.errstate(invalid="ignore", divide="ignore"):
        s_in, s_out = cs[j] - cs[a], cs[c] - cs[j]
        q_in, q_out = css[j] - css[a], css[c] - css[j]
        m_in, m_out = s_in / n_in[:, None], s_out / n_out[:, None]
        v_in = (q_in - n_in[:, None] * m_in ** 2) / np.maximum(n_in[:, None] - 1, 1)
        v_out = (q_out - n_out[:, None] * m_out ** 2) / np.maximum(n_out[:, None] - 1, 1)
        floor = 1e-6 * np.var(X[v], axis=0) + 1e-12
        v_in = np.maximum(v_in, floor)
        v_out = np.maximum(v_out, floor)
        t = (m_out - m_in) / np.sqrt(v_in / n_in[:, None] + v_out / n_out[:, None])
        score = np.sqrt(np.mean(t ** 2, axis=1))
    score = np.where(ok & np.isfinite(score), score, 0.0)
    if score.max() <= 0:
        out["why"] = "no step"
        return out
    # peaks: strongest first, none closer than the exclusion distance to a stronger one
    excl = cfg["second_peak_exclusion_m"]
    peaks = []
    for k in np.argsort(-score):
        if score[k] <= 0:
            break
        if all(abs(ub[k] - ub[q]) > excl for q in peaks):
            peaks.append(int(k))
    strongest = score[peaks[0]]
    # edge of pavement = the innermost clear step outboard of the line, not simply the strongest one
    good = [q for q in peaks if score[q] >= cfg["min_score_any"] and score[q] >= cfg["min_fraction_of_strongest"] * strongest]
    k = min(good, key=lambda q: ub[q]) if good else peaks[0]
    zone = cfg["ambiguity_zone_m"]
    rivals = [score[q] for q in peaks if q != k and abs(ub[q] - ub[k]) <= zone]
    second = float(max(rivals)) if rivals else 0.0
    out.update(found=True, u=float(ub[k]), score=float(score[k]), ratio=second / float(score[k]),
               sign=int(np.sign(t[k, 0])), strongest_u=float(ub[peaks[0]]), n_peaks=len(good))
    return out


def eop_own_checks(p, res, method, cfg, tol_v):
    fails = []
    if not res["found"]:
        return [f"no step found ({res.get('why', '')})"], float("nan")
    if res["score"] < cfg["min_score"][method]:
        fails.append(f"weak step (score {res['score']:.1f})")
    if res["ratio"] > cfg["max_second_peak_ratio"]:
        fails.append(f"two similar steps (ratio {res['ratio']:.2f})")
    frac = 1.0 if p.subset == "full" else 0.5
    npts, veg = near_stats(p, res["u"], cfg["density_radius_m"])
    if npts < cfg["min_points_near"] * frac:
        fails.append(f"thin data ({npts:.0f} points)")
    _, veg = near_stats(p, res["u"], 0.5)
    if veg > cfg["max_vegetation_fraction"]:
        fails.append(f"covered ({veg:.0%} points not ground)")
    z = z_at(p, res["u"])
    if not np.isfinite(z):
        fails.append("no height at pick")
        return fails, z
    r = cfg["surface_fit_radius_m"]
    m = p.valid & (np.abs(p.u - res["u"]) <= r) & np.isfinite(p.z)
    if m.sum() >= 4:
        co = np.polyfit(p.u[m] - res["u"], p.z[m], 1)
        if abs(z - co[1]) > tol_v:
            fails.append(f"not on ground surface ({abs(z - co[1]):.3f} m)")
    return fails, z


# ------------------------------------------------------------------ hinge

def _g(d, r):
    """Rounded join between two lines: 0 before the round, d after it, a parabola in between."""
    if r <= 0:
        return np.maximum(d, 0)
    return np.where(d <= -r / 2, 0.0, np.where(d >= r / 2, d, (d + r / 2) ** 2 / (2 * r)))


def _hinge_fit(u, z, b, r=0.0):
    """z = a + s1*(u-b) + (s2-s1)*g(u-b). The two straight lines meet at (b, a) whatever the rounding r."""
    d = u - b
    A = np.column_stack([np.ones_like(d), d, _g(d, r)])
    coef, _, rank, _ = np.linalg.lstsq(A, z, rcond=None)
    res = z - A @ coef
    a, s1, dg = coef
    return (a, s1, s1 + dg), float(res @ res), rank


def _shape_ok(coef, cfg):
    a, s1, s2 = coef
    return (s2 - s1) <= -cfg["min_grade_change"] and cfg["shoulder_slope_min"] <= s1 <= cfg["shoulder_slope_max"]


def hinge_twoline(p, lo, hi, fit_lo, cfg):
    out = {"found": False, "u": float("nan"), "z": float("nan")}
    v = p.valid & np.isfinite(p.z)
    L = cfg["fit_half_length_m"]
    mn = cfg["min_bins_each_side"]
    cands = np.nonzero(v & (p.u >= lo) & (p.u <= hi))[0]
    # stage 1: sharp corner, to find roughly where the break is
    best = None
    for j in cands:
        b = p.u[j]
        mk = v & (p.u >= max(fit_lo, b - L)) & (p.u <= b + L)
        nl, nr = int(np.sum(mk & (p.u < b))), int(np.sum(mk & (p.u > b)))
        if nl < mn or nr < mn:
            continue
        coef, sse, rank = _hinge_fit(p.u[mk], p.z[mk], b)
        # only a falling-off break with a plausible shoulder counts (fill batter or cut with table drain)
        if rank < 3 or not _shape_ok(coef, cfg):
            continue
        crit = sse / (mk.sum() - 3)
        if best is None or crit < best[0]:
            best = (crit, b)
    if best is None:
        out["why"] = "no falling-off break with enough data either side"
        return out
    b1 = best[1]
    # stage 2: same data window, every break position and rounding length
    mk = v & (p.u >= max(fit_lo, b1 - L - 0.5)) & (p.u <= b1 + L + 0.5)
    uu, zz = p.u[mk], p.z[mk]
    res = []
    for b in uu:
        if np.sum(uu < b) < mn or np.sum(uu > b) < mn or b < lo or b > hi:
            continue
        bestr = None
        for r in cfg["rounding_grid_m"]:
            coef, sse, rank = _hinge_fit(uu, zz, b, r)
            if rank == 3 and _shape_ok(coef, cfg) and (bestr is None or sse < bestr[1]):
                bestr = (r, sse, coef)
        if bestr:
            res.append((b,) + bestr)
    if not res:
        out["why"] = "fit failed"
        return out
    sses = np.array([q[2] for q in res])
    bs = np.array([q[0] for q in res])
    k = int(np.argmin(sses))
    n = len(uu)
    sigma2 = sses[k] / max(n - 4, 1)
    inci = sses <= sses[k] + cfg["ci_chi2"] * sigma2
    b, r, _, (a, s1, s2) = res[k]
    out.update(found=True, u=float(b), z=float(a), s1=float(s1), s2=float(s2), rounding=float(r),
               surface_z=float(a + (s2 - s1) * float(_g(np.array(0.0), r))),
               ci_lo=float(bs[inci].min()), ci_hi=float(bs[inci].max()),
               rms=float(np.sqrt(sses[k] / n)), fit_lo=float(uu.min()), fit_hi=float(uu.max()), n=int(n))
    return out


def hinge_curvature(p, lo, hi, cfg):
    out = {"found": False, "u": float("nan"), "z": float("nan")}
    v = p.valid & np.isfinite(p.z)
    rng = v & (p.u >= lo - 1.0) & (p.u <= hi + 1.0)
    if rng.sum() < 10:
        out["why"] = "too few bins"
        return out
    zi = np.interp(p.u, p.u[v], p.z[v])
    w = v.astype(float)
    sig = max(1.0, cfg["curvature_sigma_m"] / p.bin)
    half = int(3 * sig)
    k = np.exp(-0.5 * (np.arange(-half, half + 1) / sig) ** 2)
    zs = np.convolve(zi * w, k, mode="same") / np.maximum(np.convolve(w, k, mode="same"), 1e-9)
    d2 = np.gradient(np.gradient(zs, p.bin), p.bin)
    win = (p.u >= lo) & (p.u <= hi) & v
    if not win.any():
        out["why"] = "search window empty"
        return out
    idx = np.nonzero(win)[0]
    j = idx[int(np.argmin(d2[idx]))]
    curv = float(-d2[j])
    out.update(curv=curv)
    if curv < cfg["min_curvature"]:
        out["why"] = f"no downward bend (curvature {curv:.3f})"
        return out
    # centre of the bend: weighted middle of the connected stretch bending downward around the strongest point.
    # For a rounded hinge this is where the two straight lines would meet.
    c = -d2
    lim = cfg["bend_fraction"] * curv
    a_ = j
    while a_ - 1 >= 0 and c[a_ - 1] > lim:
        a_ -= 1
    b_ = j
    while b_ + 1 < len(c) and c[b_ + 1] > lim:
        b_ += 1
    w = c[a_:b_ + 1] - lim
    uc = float(np.sum(w * p.u[a_:b_ + 1]) / np.sum(w))
    if not (lo <= uc <= hi):
        out["why"] = "bend centre outside the search window"
        return out
    out.update(found=True, u=uc, z=z_at(p, uc), bend_width=float(p.u[b_] - p.u[a_]))
    return out


def hinge_own_checks(p, res, method, cfg, tol_v):
    fails = []
    if not res["found"]:
        return [f"no hinge found ({res.get('why', '')})"]
    if method == "twoline":
        dg = res["s2"] - res["s1"]
        if dg > -cfg["min_grade_change"]:
            fails.append(f"no clear fall-off (grade change {dg:+.3f})")
        if not (cfg["shoulder_slope_min"] <= res["s1"] <= cfg["shoulder_slope_max"]):
            fails.append(f"shoulder slope {res['s1']:+.3f} out of range")
        if not (cfg["batter_slope_min"] <= res["s2"] <= cfg["batter_slope_max"]):
            fails.append(f"batter slope {res['s2']:+.3f} out of range")
        w = res["ci_hi"] - res["ci_lo"]
        if w > cfg["max_ci_width_m"]:
            fails.append(f"hinge poorly defined (range {w:.2f} m)")
        if res["rms"] > cfg["max_rms_m"]:
            fails.append(f"profile not two straight lines (rms {res['rms']:.3f} m)")
        zo = z_at(p, res["u"])
        if not np.isfinite(zo):
            fails.append("no ground at hinge")
        elif abs(res["surface_z"] - zo) > tol_v:
            fails.append(f"fitted surface off ground at hinge ({abs(res['surface_z'] - zo):.3f} m)")
        if res["rounding"] > cfg["max_rounding_m"]:
            fails.append(f"hinge rounded over {res['rounding']:.2f} m")
    else:
        if not np.isfinite(res["z"]):
            fails.append("no ground at hinge")
    frac = 1.0 if p.subset == "full" else 0.5
    npts, veg = near_stats(p, res["u"], cfg["density_radius_m"])
    if npts < cfg["min_points_near"] * frac:
        fails.append(f"thin data ({npts:.0f} points)")
    if veg > cfg["max_vegetation_fraction"]:
        fails.append(f"covered ({veg:.0%} points not ground)")
    return fails
