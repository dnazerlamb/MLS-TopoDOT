"""Step 7: run every pick method on every cross-section, both sides, on the full slab and on each half.
Writes picks_raw_DNL.json in the work folder. Nothing is coloured or accepted here; that is step 8.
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
            _f.write("step07 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C
import methods_DNL as M
from step06_sections_DNL import load_spine

EOP_METHODS = ["intensity", "colour", "roughness"]
HINGE_METHODS = ["twoline", "curvature"]


def load_sections(settings, spine):
    import numpy as np
    d = np.load(C.need_file(C.wpath(settings, "sections_DNL.npz"), "step 6"))
    if str(d["signature"]) != spine["signature"]:
        raise C.StepError("sections_DNL.npz was made from a different spine. Run step 6 again with --force.")
    return {k: d[k] for k in d.files}


def clean(d):
    import numpy as np
    out = {}
    for k, v in d.items():
        if isinstance(v, (np.floating, float)):
            v = float(v)
            out[k] = None if (v != v) else round(v, 5)
        elif isinstance(v, (np.integer,)):
            out[k] = int(v)
        elif isinstance(v, (np.bool_,)):
            out[k] = bool(v)
        else:
            out[k] = v
    return out


def run(settings, args):
    import numpy as np
    spine = load_spine(settings)
    sec = load_sections(settings, spine)
    S = len(spine["e"])
    sc, la, ec, hc = settings["sections"], settings["line_anchor"], settings["eop"], settings["hinge"]
    tol_v = settings["agreement_thresholds"]["vertical_m"]
    minp = sc["min_points_per_bin"]
    rank_e = [m for m in ec["method_rank"] if m in EOP_METHODS]
    rank_h = [m for m in hc["method_rank"] if m in HINGE_METHODS]
    records = []
    for side in ("L", "R"):
        # pass 1: line anchor
        raw = np.full(S, np.nan)
        lines = []
        for i in range(S):
            p = M.make_profile(sec, i, side, "full", minp)
            ln = M.detect_line(p, la)
            lines.append(ln)
            if ln["found"]:
                raw[i] = ln["u_out"]
        h = la["smooth_stations"] // 2
        pad = np.pad(raw, h, constant_values=np.nan)
        win = np.lib.stride_tricks.sliding_window_view(pad, 2 * h + 1)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            smooth = np.nanmedian(win, axis=1)
        # pass 2: edge of pavement and hinge
        for i in range(S):
            prof = {s: M.make_profile(sec, i, side, s, minp) for s in M.SUBSETS}
            ln = lines[i]
            q = M.choose_line_run(ln.get("runs", []), smooth[i], la["max_jump_from_smooth_m"])
            anchor_ok = q is not None
            anchor = q[1] if anchor_ok else (smooth[i] if np.isfinite(smooth[i]) else np.nan)
            rec = {"station": i, "chainage": round(float(spine["ch"][i]), 3), "side": side,
                   "line": clean({"found": anchor_ok, "u_in": q[0] if q else None, "u_out": q[1] if q else None,
                                  "smooth": smooth[i], "anchor": anchor, "anchor_ok": anchor_ok,
                                  "bright_stripes": len(ln.get("runs", []))})}
            # every bright stripe is masked for the step detector
            mask = np.ones(len(prof["full"].u), bool)
            for (r_in, r_out, _) in ln.get("runs", []):
                mask &= ~((prof["full"].u >= r_in - 0.05) & (prof["full"].u <= r_out + 0.05))
            if np.isfinite(anchor):
                lo, hi = anchor + ec["gap_after_line_m"], anchor + ec["max_beyond_line_m"]
            else:
                lo, hi = ec["fallback_min_m"], ec["fallback_max_m"]
            rec["eop_window"] = [round(float(lo), 3), round(float(hi), 3)]
            eop = {}
            for m in EOP_METHODS:
                eop[m] = {}
                for s, p in prof.items():
                    X = M.eop_features(p, m)
                    r = M.step_detect(p, X, p.valid & mask, lo, hi, ec)
                    fails, z = M.eop_own_checks(p, r, m, ec, tol_v)
                    if m == "colour" and not p.has_colour:
                        fails = ["no colour on points"] + fails
                    r.update(z=z, own_ok=not fails, fails=fails)
                    eop[m][s] = clean(r)
            rec["eop"] = eop
            sel = next((m for m in rank_e if eop[m]["full"]["own_ok"]), None)
            rec["eop_selected"] = sel
            # hinge window
            if sel:
                e_u = eop[sel]["full"]["u"]
                lo, hi, fit_lo = e_u + hc["min_beyond_eop_m"], e_u + hc["max_beyond_eop_m"], e_u + 0.05
            elif np.isfinite(anchor):
                lo, hi = anchor + hc["fallback_from_line_min_m"], anchor + hc["fallback_from_line_max_m"]
                fit_lo = lo - hc["fit_half_length_m"]
            else:
                lo, hi = hc["fallback_min_m"], hc["fallback_max_m"]
                fit_lo = lo - hc["fit_half_length_m"]
            rec["hinge_window"] = [round(float(lo), 3), round(float(hi), 3), round(float(fit_lo), 3)]
            hg = {}
            for m in HINGE_METHODS:
                hg[m] = {}
                for s, p in prof.items():
                    if m == "twoline":
                        r = M.hinge_twoline(p, lo, hi, fit_lo, hc)
                    else:
                        r = M.hinge_curvature(p, lo, hi, hc)
                    fails = M.hinge_own_checks(p, r, m, hc, tol_v)
                    r.update(own_ok=not fails, fails=fails)
                    hg[m][s] = clean(r)
            rec["hinge"] = hg
            rec["hinge_selected"] = next((m for m in rank_h if hg[m]["full"]["own_ok"]), None)
            records.append(rec)
            if (i + 1) % 200 == 0:
                print(f"  side {side}: {i + 1} of {S} stations done")
    C.write_json(C.wpath(settings, "picks_raw_DNL.json"), {"signature": spine["signature"], "records": records})
    print(f"Saved: {C.wpath(settings, 'picks_raw_DNL.json')}")

    # plain report of what each method managed (not accuracy)
    print("What each method found, full slab (share of stations):")
    for side in ("L", "R"):
        rs = [r for r in records if r["side"] == side]
        n = len(rs)
        la_found = sum(r["line"]["found"] for r in rs) / n
        la_ok = sum(r["line"]["anchor_ok"] for r in rs) / n
        offs = [r["line"]["u_out"] for r in rs if r["line"]["found"]]
        med = f"{np.median(offs):.2f} m" if offs else "none"
        print(f"  Side {side}: line anchor found {la_found:.0%}, consistent with neighbours {la_ok:.0%}, median offset {med}")
        for grp, ms in (("eop", EOP_METHODS), ("hinge", HINGE_METHODS)):
            for m in ms:
                f = sum(r[grp][m]["full"]["found"] for r in rs) / n
                o = sum(r[grp][m]["full"]["own_ok"] for r in rs) / n
                us = [r[grp][m]["full"]["u"] for r in rs if r[grp][m]["full"]["own_ok"]]
                med = f"{np.median(us):.2f} m" if us else "none"
                print(f"  Side {side}: {grp} {m:10s} found {f:.0%}, passed own checks {o:.0%}, median offset {med}")
        for grp in ("eop", "hinge"):
            c = {}
            for r in rs:
                c[r[f"{grp}_selected"]] = c.get(r[f"{grp}_selected"], 0) + 1
            print(f"  Side {side}: {grp} method selected: " + ", ".join(f"{k}: {v}" for k, v in sorted(c.items(), key=lambda kv: str(kv[0]))))


if __name__ == "__main__":
    C.run_step("step07", "Run pick methods on cross-sections", run)
