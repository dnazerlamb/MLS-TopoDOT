"""Step 8: confidence checker and QA pack.

For each station, side and feature (edge of pavement, hinge):
- Select, do not average: the pick comes from the highest-ranked method that passes its own checks.
- Then independent checks:
    repeat        the same method on the front half and back half of the slab (different points) agrees
    cross_method  another method agrees (edge of pavement: colour is from the camera, a different sensor)
    continuity    the pick does not jump away from its neighbours along the road
    anchor        edge of pavement had a painted line anchor; hinge had an edge of pavement to start from
    order         line, then edge of pavement, then hinge, going outward
    plausible     shoulder width inside the range in the settings
- Colour: green = primary method, every check passed. Amber = fallback method or a check failed.
  Red = no method passed, or order/plausible failed, or too many checks failed.

Writes in the work folder, output_DNL subfolder:
  vertices_DNL.csv, flagged_vertices_DNL.csv, flagged_segments_DNL.csv, summary_DNL.txt,
  strings_DNL.dxf (open or reference in MicroStation), qa_DNL/QA_index_DNL.html with one cross-section picture per flag.
No accuracy is claimed: there is no benchmark. Colours describe agreement between methods only.
"""
import os
import sys
import html

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__":
    try:
        import time as _t
        with open(os.path.join(HERE, "status_DNL.txt"), "w", encoding="ascii", errors="replace") as _f:
            _f.write("step08 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C
import methods_DNL as M
from step06_sections_DNL import load_spine
from step07_methods_DNL import load_sections

COLOURS = {"green": 3, "amber": 2, "red": 1}
RANKV = {"green": 0, "amber": 1, "red": 2}


def check_feature(recs, feat, settings):
    """recs: list over stations for one side. Returns list of result dicts."""
    import numpy as np
    thr = settings["agreement_thresholds"]
    ck = settings["checks"]
    tol_h = thr["eop_horizontal_m"] if feat == "eop" else thr["hinge_horizontal_m"]
    tol_v = thr["vertical_m"]
    rank = settings[feat]["method_rank"]
    out = []
    for r in recs:
        res = r[feat]
        sel = r[f"{feat}_selected"]
        o = {"station": r["station"], "chainage": r["chainage"], "side": r["side"], "feature": feat,
             "method": sel, "u": None, "z": None, "fails": [], "notes": [], "dev": {}}
        if sel is None:
            o["fails"].append("no method passed its own checks")
            o["notes"] = [f"{m}: " + "; ".join(res[m]["full"]["fails"]) for m in rank]
            out.append(o)
            continue
        pick = res[sel]["full"]
        o["u"], o["z"] = pick["u"], pick["z"]
        if sel != rank[0]:
            o["notes"].append(f"fallback: {rank[0]} failed ({'; '.join(res[rank[0]]['full']['fails'])})")
        # repeat
        a, b = res[sel]["A"], res[sel]["B"]
        if a["found"] and b["found"] and a["u"] is not None and b["u"] is not None:
            dh = abs(a["u"] - b["u"])
            dz = abs(a["z"] - b["z"]) if (a["z"] is not None and b["z"] is not None) else None
            o["dev"]["repeat_h"] = dh
            o["dev"]["repeat_v"] = dz
            if dh > tol_h or dz is None or dz > tol_v:
                o["fails"].append("repeat")
                o["notes"].append(f"halves disagree by {dh:.3f} m across" + (f", {dz:.3f} m height" if dz is not None else ", no height"))
        else:
            o["fails"].append("repeat")
            o["notes"].append("a half-slab repeat found nothing")
        # cross-method
        others = [m for m in rank if m != sel and res[m]["full"]["own_ok"]]
        if others:
            d = {m: abs(res[m]["full"]["u"] - pick["u"]) for m in others}
            best = min(d, key=d.get)
            o["dev"]["cross_h"] = d[best]
            o["dev"]["cross_method"] = best
            if d[best] > tol_h:
                o["fails"].append("cross_method")
                o["notes"].append("other methods disagree: " + ", ".join(f"{m} {v:.2f} m" for m, v in d.items()))
        else:
            o["fails"].append("cross_method")
            o["notes"].append("no other method passed its own checks")
        # anchor
        if feat == "eop" and not r["line"]["anchor_ok"]:
            o["fails"].append("anchor")
            o["notes"].append("no consistent painted line next to it")
        if feat == "hinge" and r["eop_selected"] is None:
            o["fails"].append("anchor")
            o["notes"].append("no edge of pavement to start from")
        # order and plausible
        line_u = r["line"]["anchor"]
        if feat == "eop":
            if line_u is not None and pick["u"] <= line_u:
                o["fails"].append("order")
                o["notes"].append("inside the painted line")
        else:
            if r["eop_selected"]:
                e_u = r["eop"][r["eop_selected"]]["full"]["u"]
                w = pick["u"] - e_u
                o["dev"]["shoulder_w"] = w
                if w <= 0:
                    o["fails"].append("order")
                    o["notes"].append("hinge inside edge of pavement")
                elif not (ck["shoulder_width_min_m"] <= w <= ck["shoulder_width_max_m"]):
                    o["fails"].append("plausible")
                    o["notes"].append(f"shoulder width {w:.2f} m out of range")
            elif line_u is not None and pick["u"] <= line_u:
                o["fails"].append("order")
                o["notes"].append("hinge inside the painted line")
        out.append(o)

    # continuity
    sp = settings["spine"]["station_spacing_m"]
    k = max(1, int(round(ck["continuity_window_m"] / 2 / sp)))
    tol_c = ck["continuity_tol_eop_m"] if feat == "eop" else ck["continuity_tol_hinge_m"]
    us = np.array([o["u"] if o["u"] is not None else np.nan for o in out], float)
    for i, o in enumerate(out):
        if o["u"] is None:
            continue
        nb = np.r_[us[max(0, i - k):i], us[i + 1:i + 1 + k]]
        nb = nb[np.isfinite(nb)]
        if len(nb) < ck["min_neighbours"]:
            o["fails"].append("continuity")
            o["notes"].append("isolated pick (too few neighbours)")
            continue
        dev = abs(o["u"] - float(np.median(nb)))
        o["dev"]["continuity"] = dev
        if dev > tol_c:
            o["fails"].append("continuity")
            o["notes"].append(f"jumps {dev:.2f} m from neighbours")

    # colour
    for o in out:
        f = set(o["fails"])
        n_amber = len(f & set(ck["amber_if_failed"]))
        if o["u"] is None or (f & set(ck["red_if_failed"])) or n_amber >= ck["red_if_amber_failures_at_least"]:
            o["colour"] = "red"
        elif n_amber or o["method"] != rank[0]:
            o["colour"] = "amber"
        else:
            o["colour"] = "green"
        o["severity"] = RANKV[o["colour"]] * 100 + len(o["fails"]) * 10 + min(9, sum(
            v / tol_h for kk, v in o["dev"].items() if isinstance(v, float) and kk in ("repeat_h", "cross_h", "continuity")))
    return out


def to_en(spine, i, side, u):
    off = u if side == "R" else -u
    return spine["e"][i] + off * spine["ty"][i], spine["n"][i] - off * spine["tx"][i]


# ------------------------------------------------------------------ DXF (R12, plain text)

def write_dxf(path, layers, polylines, points, texts):
    L = []
    a = L.append
    a("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n")
    a("0\nSECTION\n2\nTABLES\n")
    a("0\nTABLE\n2\nLTYPE\n70\n1\n0\nLTYPE\n2\nCONTINUOUS\n70\n0\n3\nSolid line\n72\n65\n73\n0\n40\n0.0\n0\nENDTAB\n")
    a(f"0\nTABLE\n2\nLAYER\n70\n{len(layers)}\n")
    for name, col in layers.items():
        a(f"0\nLAYER\n2\n{name}\n70\n0\n62\n{col}\n6\nCONTINUOUS\n")
    a("0\nENDTAB\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n")
    for layer, pts in polylines:
        if len(pts) < 2:
            continue
        a(f"0\nPOLYLINE\n8\n{layer}\n66\n1\n10\n0.0\n20\n0.0\n30\n0.0\n70\n8\n")
        for x, y, z in pts:
            a(f"0\nVERTEX\n8\n{layer}\n10\n{x:.4f}\n20\n{y:.4f}\n30\n{z:.4f}\n70\n32\n")
        a(f"0\nSEQEND\n8\n{layer}\n")
    for layer, (x, y, z) in points:
        a(f"0\nPOINT\n8\n{layer}\n10\n{x:.4f}\n20\n{y:.4f}\n30\n{z:.4f}\n")
    for layer, (x, y, z), hgt, txt in texts:
        a(f"0\nTEXT\n8\n{layer}\n10\n{x:.4f}\n20\n{y:.4f}\n30\n{z:.4f}\n40\n{hgt:.3f}\n1\n{txt}\n")
    a("0\nENDSEC\n0\nEOF\n")
    with open(path, "w", encoding="ascii", errors="replace") as f:
        f.write("".join(L))


# ------------------------------------------------------------------ cross-section picture (SVG)

def section_svg(path, rec, prof, o, title_lines):
    import numpy as np
    W, H = 960, 560
    ml, mr = 60, 20
    zt, zb = 70, 340        # height panel
    it_, ib = 370, 500      # intensity panel
    win = rec["hinge_window"] if o["feature"] == "hinge" else rec["eop_window"]
    lo = max(0.0, min([v for v in [rec["line"]["anchor"], win[0]] if v is not None]) - 1.5)
    hi = win[1] + 1.5
    if o["feature"] == "eop":
        hi = min(hi, win[1] + 1.0)
    p = prof
    m = p.valid & (p.u >= lo) & (p.u <= hi) & np.isfinite(p.z)
    if m.sum() < 2:
        return False
    uu, zz, ii = p.u[m], p.z[m], p.I[m]
    z0, z1 = float(zz.min()) - 0.05, float(zz.max()) + 0.05
    i0, i1 = float(np.nanmin(ii)), float(np.nanmax(ii)) + 1

    def X(u):
        return ml + (u - lo) / (hi - lo) * (W - ml - mr)

    def Yz(z):
        return zb - (z - z0) / (z1 - z0) * (zb - zt)

    def Yi(i):
        return ib - (i - i0) / (i1 - i0) * (ib - it_)

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial" font-size="12">',
         '<rect width="100%" height="100%" fill="white"/>']
    for k, t in enumerate(title_lines):
        s.append(f'<text x="{ml}" y="{18 + 15 * k}" font-size="{13 if k == 0 else 11}" font-weight="{"bold" if k == 0 else "normal"}">{html.escape(t)}</text>')
    s.append(f'<rect x="{ml}" y="{zt}" width="{W - ml - mr}" height="{zb - zt}" fill="none" stroke="#999"/>')
    s.append(f'<rect x="{ml}" y="{it_}" width="{W - ml - mr}" height="{ib - it_}" fill="none" stroke="#999"/>')
    s.append(f'<text x="5" y="{zt + 10}">{z1:.2f}</text><text x="5" y="{zb}">{z0:.2f}</text>')
    s.append(f'<text x="5" y="{(zt + zb) / 2}">height</text><text x="5" y="{(it_ + ib) / 2}">intensity</text>')
    # ticks every metre
    for t in np.arange(np.ceil(lo), hi + 1e-9, 1.0):
        s.append(f'<line x1="{X(t):.1f}" y1="{ib}" x2="{X(t):.1f}" y2="{ib + 5}" stroke="#666"/>'
                 f'<text x="{X(t) - 8:.1f}" y="{ib + 18}">{t:.0f}</text>')
    s.append(f'<text x="{W / 2 - 120}" y="{ib + 36}">distance out from the spine (m), side {o["side"]}</text>')
    pts = " ".join(f"{X(a):.1f},{Yz(b):.1f}" for a, b in zip(uu, zz))
    s.append(f'<polyline points="{pts}" fill="none" stroke="#444" stroke-width="1"/>')
    for a, b in zip(uu, zz):
        s.append(f'<circle cx="{X(a):.1f}" cy="{Yz(b):.1f}" r="1.6" fill="#444"/>')
    ipts = " ".join(f"{X(a):.1f},{Yi(b):.1f}" for a, b in zip(uu, ii) if np.isfinite(b))
    s.append(f'<polyline points="{ipts}" fill="none" stroke="#777" stroke-width="1"/>')
    # two fitted lines
    tl = rec["hinge"]["twoline"]["full"]
    if tl["found"] and o["feature"] == "hinge":
        b, zb_, s1, s2 = tl["u"], tl["z"], tl["s1"], tl["s2"]
        a0, a1 = tl["fit_lo"], tl["fit_hi"]
        s.append(f'<line x1="{X(a0):.1f}" y1="{Yz(zb_ + s1 * (a0 - b)):.1f}" x2="{X(b):.1f}" y2="{Yz(zb_):.1f}" stroke="#0a0" stroke-width="2"/>')
        s.append(f'<line x1="{X(b):.1f}" y1="{Yz(zb_):.1f}" x2="{X(a1):.1f}" y2="{Yz(zb_ + s2 * (a1 - b)):.1f}" stroke="#0a0" stroke-width="2"/>')
    marks = []
    if rec["line"]["anchor"] is not None:
        marks.append(("painted line", rec["line"]["anchor"], "#00f", 1))
    cols = {"intensity": "#1f77b4", "colour": "#c0c", "roughness": "#8c564b", "twoline": "#0a0", "curvature": "#f80"}
    grp = rec[o["feature"]]
    for mth, d in grp.items():
        if d["full"]["found"] and d["full"]["u"] is not None:
            marks.append((mth + ("" if d["full"]["own_ok"] else " (failed own checks)"), d["full"]["u"], cols.get(mth, "#000"), 1))
    if o["u"] is not None:
        marks.append(("CHOSEN PICK", o["u"], {"green": "#0a0", "amber": "#d90", "red": "#d00"}[o["colour"]], 3))
    for k, (lab, u, col, wdt) in enumerate(marks):
        if lo <= u <= hi:
            s.append(f'<line x1="{X(u):.1f}" y1="{zt}" x2="{X(u):.1f}" y2="{ib}" stroke="{col}" stroke-width="{wdt}" stroke-dasharray="{"" if wdt > 1 else "4,3"}"/>')
        s.append(f'<text x="{W - 250}" y="{zt + 15 + 14 * k}" fill="{col}">{html.escape(lab)} at {u:.2f} m</text>')
    s.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(s))
    return True


# ------------------------------------------------------------------ main

def run(settings, args):
    import numpy as np
    spine = load_spine(settings)
    raw = C.read_json(C.need_file(C.wpath(settings, "picks_raw_DNL.json"), "step 7"))
    if raw["signature"] != spine["signature"]:
        raise C.StepError("picks_raw_DNL.json was made from a different spine. Run steps 6 and 7 again.")
    recs = raw["records"]
    out_dir = os.path.dirname(C.wpath(settings, "output_DNL", "x"))
    qa_dir = os.path.dirname(C.wpath(settings, "output_DNL", "qa_DNL", "x"))
    sp = settings["spine"]["station_spacing_m"]
    thr = settings["agreement_thresholds"]

    results = []
    byside = {}
    for side in ("L", "R"):
        rs = sorted([r for r in recs if r["side"] == side], key=lambda r: r["station"])
        byside[side] = rs
        for feat in ("eop", "hinge"):
            results += check_feature(rs, feat, settings)
    for o in results:
        if o["u"] is not None:
            o["e"], o["n"] = to_en(spine, o["station"], o["side"], o["u"])
        else:
            o["e"] = o["n"] = None

    hdr = ["station", "chainage", "side", "feature", "colour", "method", "easting", "northing", "z",
           "offset_from_spine", "failed_checks", "repeat_h", "repeat_v", "cross_h", "continuity", "notes"]

    def row(o):
        d = o["dev"]
        off = None if o["u"] is None else (o["u"] if o["side"] == "R" else -o["u"])
        return [o["station"], C.fmt(o["chainage"], 1), o["side"], o["feature"], o["colour"], o["method"] or "",
                C.fmt(o["e"], 4), C.fmt(o["n"], 4), C.fmt(o["z"], 4), C.fmt(off, 3), " ".join(o["fails"]),
                C.fmt(d.get("repeat_h"), 3), C.fmt(d.get("repeat_v"), 3), C.fmt(d.get("cross_h"), 3),
                C.fmt(d.get("continuity"), 3), " | ".join(o["notes"])]

    C.write_csv(os.path.join(out_dir, "vertices_DNL.csv"), hdr,
                [row(o) for o in sorted(results, key=lambda o: (o["feature"], o["side"], o["station"]))])
    flagged = sorted([o for o in results if o["colour"] != "green"], key=lambda o: (-o["severity"], o["chainage"]))
    C.write_csv(os.path.join(out_dir, "flagged_vertices_DNL.csv"), hdr, [row(o) for o in flagged])

    # flagged segments
    segs = []
    for side in ("L", "R"):
        for feat in ("eop", "hinge"):
            seq = sorted([o for o in results if o["side"] == side and o["feature"] == feat], key=lambda o: o["station"])
            cur = None
            for o in seq:
                if o["colour"] == "green":
                    cur = None
                    continue
                if cur is None or o["station"] != cur["last"] + 1:
                    cur = {"side": side, "feature": feat, "items": [], "last": o["station"]}
                    segs.append(cur)
                cur["items"].append(o)
                cur["last"] = o["station"]
    for sgm in segs:
        it = sgm["items"]
        sgm["worst"] = max(it, key=lambda o: o["severity"])
        sgm["colour"] = sgm["worst"]["colour"]
        sgm["from"], sgm["to"] = it[0]["chainage"], it[-1]["chainage"]
        cnt = {}
        for o in it:
            for f in o["fails"]:
                cnt[f] = cnt.get(f, 0) + 1
        sgm["reasons"] = ", ".join(f"{k} x{v}" for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]))
        sgm["score"] = RANKV[sgm["colour"]] * 1e6 + len(it) * 100 + sgm["worst"]["severity"]
    segs.sort(key=lambda s_: (-s_["score"], s_["from"]))
    for k, sgm in enumerate(segs):
        sgm["id"] = k + 1

    # pictures and HTML
    sec = load_sections(settings, spine)
    minp = settings["sections"]["min_points_per_bin"]
    rec_ix = {(r["side"], r["station"]): r for r in recs}
    npics = 0
    for sgm in segs:
        if npics >= settings["qa"]["max_section_pictures"]:
            sgm["pic"] = None
            continue
        o = sgm["worst"]
        rec = rec_ix[(o["side"], o["station"])]
        prof = M.make_profile(sec, o["station"], o["side"], "full", minp)
        name = f"flag{sgm['id']:04d}_CH{o['chainage']:08.1f}_{o['side']}_{o['feature'].upper()}_DNL.svg"
        title = [f"Flag {sgm['id']}: {o['feature'].upper()} side {o['side']}, worst at chainage {o['chainage']:.1f} "
                 f"({sgm['colour'].upper()}), segment {sgm['from']:.1f} to {sgm['to']:.1f}, {len(sgm['items'])} vertices",
                 "Failed: " + (" ".join(o["fails"]) or "none"),
                 ("Notes: " + " | ".join(o["notes"]))[:160]]
        ok = section_svg(os.path.join(qa_dir, name), rec, prof, o, title)
        sgm["pic"] = name if ok else None
        npics += int(ok)

    # summary
    lines = []
    lines.append(f"Package: {settings['package']['name']}  Tiles: {settings['package']['tiles']}")
    lines.append(f"Agreement thresholds used: edge of pavement {thr['eop_horizontal_m']} m, hinge {thr['hinge_horizontal_m']} m "
                 f"horizontal; {thr['vertical_m']} m vertical (surveyor's starting values, not TfNSW).")
    lines.append("No accuracy figure: there is no benchmark. Green means the methods agreed, not that the pick is proven correct.")
    lines.append(f"Station spacing {sp} m. Chainage 0 is the start of the spine. Left/right looking up chainage.")
    lines.append("")
    lines.append("feature side stations   green        amber        red          length green/amber/red (m)")
    for feat in ("eop", "hinge"):
        for side in ("L", "R"):
            sel = [o for o in results if o["feature"] == feat and o["side"] == side]
            n = len(sel)
            c = {k: sum(o["colour"] == k for o in sel) for k in ("green", "amber", "red")}
            lines.append(f"{feat:7s} {side:4s} {n:8d}   " + "  ".join(f"{c[k]:5d} {c[k] / n:5.0%}" for k in ("green", "amber", "red"))
                         + f"    {c['green'] * sp:.0f} / {c['amber'] * sp:.0f} / {c['red'] * sp:.0f}")
    lines.append("")
    cnt = {}
    for o in results:
        for f in o["fails"]:
            cnt[(o["feature"], f)] = cnt.get((o["feature"], f), 0) + 1
    lines.append("How often each check failed (feature, check: count of vertices):")
    for (feat, f), v in sorted(cnt.items(), key=lambda kv: (kv[0][0], -kv[1])):
        lines.append(f"  {feat}, {f}: {v}")
    lines.append("")
    lines.append(f"Flagged segments: {len(segs)} ({sum(s_['colour'] == 'red' for s_ in segs)} red, "
                 f"{sum(s_['colour'] == 'amber' for s_ in segs)} amber). Pictures made: {npics}.")
    lines.append("Worst 15 flagged segments:")
    for sgm in segs[:15]:
        lines.append(f"  #{sgm['id']} {sgm['colour'].upper():5s} {sgm['feature']:5s} {sgm['side']} CH {sgm['from']:.1f}-{sgm['to']:.1f} "
                     f"({len(sgm['items'])} vertices): {sgm['reasons']}")
    # spread of agreements on green vertices, for tuning only
    for feat in ("eop", "hinge"):
        g = [o for o in results if o["feature"] == feat and o["colour"] == "green"]
        if g:
            rh = np.array([o["dev"]["repeat_h"] for o in g])
            ch_ = np.array([o["dev"]["cross_h"] for o in g])
            lines.append(f"{feat} green vertices: half-slab repeat differences median {np.median(rh):.3f} m, "
                         f"95th pct {np.percentile(rh, 95):.3f} m; cross-method differences median {np.median(ch_):.3f} m, "
                         f"95th pct {np.percentile(ch_, 95):.3f} m (agreement between methods, not accuracy)")
    summary = "\n".join(lines)
    with open(os.path.join(out_dir, "summary_DNL.txt"), "w", encoding="utf-8") as f:
        f.write(summary + "\n")
    print(summary)

    seg_hdr = ["flag_id", "colour", "feature", "side", "chainage_from", "chainage_to", "vertices", "worst_chainage",
               "worst_easting", "worst_northing", "reasons", "picture"]
    C.write_csv(os.path.join(out_dir, "flagged_segments_DNL.csv"), seg_hdr, [
        [s_["id"], s_["colour"], s_["feature"], s_["side"], C.fmt(s_["from"], 1), C.fmt(s_["to"], 1), len(s_["items"]),
         C.fmt(s_["worst"]["chainage"], 1), C.fmt(s_["worst"]["e"], 3), C.fmt(s_["worst"]["n"], 3), s_["reasons"], s_["pic"] or ""]
        for s_ in segs])

    # HTML index
    h = ["<!doctype html><html><head><meta charset='utf-8'><title>QA flags DNL</title>",
         "<style>body{font-family:Segoe UI,Arial;margin:16px}td,th{border:1px solid #ccc;padding:3px 6px;font-size:13px}"
         "table{border-collapse:collapse}.red{background:#fdd}.amber{background:#ffe9b3}</style></head><body>",
         "<h2>QA flags, worst first</h2><pre>" + html.escape(summary) + "</pre>",
         "<table><tr><th>#</th><th>colour</th><th>feature</th><th>side</th><th>chainage</th><th>vertices</th>"
         "<th>worst at</th><th>E</th><th>N</th><th>reasons</th><th>picture</th></tr>"]
    for s_ in segs:
        w = s_["worst"]
        pic = f"<a href='{s_['pic']}'>open</a>" if s_["pic"] else ""
        h.append(f"<tr class='{s_['colour']}'><td>{s_['id']}</td><td>{s_['colour']}</td><td>{s_['feature']}</td><td>{s_['side']}</td>"
                 f"<td>{s_['from']:.1f} to {s_['to']:.1f}</td><td>{len(s_['items'])}</td><td>{w['chainage']:.1f}</td>"
                 f"<td>{C.fmt(w['e'], 2)}</td><td>{C.fmt(w['n'], 2)}</td><td>{html.escape(s_['reasons'])}</td><td>{pic}</td></tr>")
    h.append("</table></body></html>")
    with open(os.path.join(qa_dir, "QA_index_DNL.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(h))

    # DXF
    layers = {f"DNL_{f.upper()}_{c.upper()}": COLOURS[c] for f in ("eop", "hinge") for c in COLOURS}
    layers.update({"DNL_LINE_ANCHOR": 5, "DNL_SPINE": 8, "DNL_FLAGS_RED": 1, "DNL_FLAGS_AMBER": 2})
    polys = []
    for side in ("L", "R"):
        for feat in ("eop", "hinge"):
            seq = sorted([o for o in results if o["side"] == side and o["feature"] == feat], key=lambda o: o["station"])
            cur_col, cur = None, []
            for a_, b_ in zip(seq[:-1], seq[1:]):
                if a_["u"] is None or b_["u"] is None or b_["station"] != a_["station"] + 1:
                    if cur:
                        polys.append((f"DNL_{feat.upper()}_{cur_col.upper()}", cur))
                    cur_col, cur = None, []
                    continue
                col = max(a_["colour"], b_["colour"], key=lambda c: RANKV[c])
                pa, pb = (a_["e"], a_["n"], a_["z"]), (b_["e"], b_["n"], b_["z"])
                if col != cur_col:
                    if cur:
                        polys.append((f"DNL_{feat.upper()}_{cur_col.upper()}", cur))
                    cur_col, cur = col, [pa, pb]
                else:
                    cur.append(pb)
            if cur:
                polys.append((f"DNL_{feat.upper()}_{cur_col.upper()}", cur))
        # line anchor, for reference
        cur = []
        for r in byside[side]:
            if r["line"]["found"] and r["line"]["anchor_ok"]:
                e, n = to_en(spine, r["station"], side, r["line"]["u_out"])
                p = M.make_profile(sec, r["station"], side, "full", minp)
                z = M.z_at(p, r["line"]["u_out"])
                if np.isfinite(z):
                    cur.append((e, n, z))
                    continue
            if cur:
                polys.append(("DNL_LINE_ANCHOR", cur))
            cur = []
        if cur:
            polys.append(("DNL_LINE_ANCHOR", cur))
    zs = [o["z"] for o in results if o["z"] is not None]
    zmid = float(np.median(zs)) if zs else 0.0
    polys.append(("DNL_SPINE", [(e, n, zmid) for e, n in zip(spine["e"], spine["n"])]))
    pts, txts = [], []
    th = settings["qa"]["flag_text_height_m"]
    for s_ in segs:
        w = s_["worst"]
        if w["e"] is None:
            rr = rec_ix[(w["side"], w["station"])]
            wnd = rr["hinge_window"] if w["feature"] == "hinge" else rr["eop_window"]
            mid = 0.5 * (wnd[0] + wnd[1])
            e, n = to_en(spine, w["station"], w["side"], mid)
            z = zmid
        else:
            e, n, z = w["e"], w["n"], w["z"]
        lay = "DNL_FLAGS_RED" if s_["colour"] == "red" else "DNL_FLAGS_AMBER"
        pts.append((lay, (e, n, z)))
        txts.append((lay, (e, n, z), th, f"#{s_['id']} {w['feature'].upper()} {w['side']} CH{w['chainage']:.1f}"))
    write_dxf(os.path.join(out_dir, "strings_DNL.dxf"), layers, polys, pts, txts)
    print("")
    print(f"Saved in {out_dir}:")
    for nme in ("vertices_DNL.csv", "flagged_vertices_DNL.csv", "flagged_segments_DNL.csv", "summary_DNL.txt", "strings_DNL.dxf"):
        print(f"  {nme}")
    print(f"  qa_DNL\\QA_index_DNL.html and {npics} cross-section pictures")


if __name__ == "__main__":
    C.run_step("step08", "Confidence checker and QA pack", run)
