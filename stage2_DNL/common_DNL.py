"""Shared helpers for the stage 2 tools (DNL).

Every step script imports this file. It
- finds the settings file and the project's Python libraries,
- copies everything printed into a log file and into RESULTS_DNL.md,
- ends every run with the line STEP OK or STEP FAILED.

Do not edit. Change behaviour through settings_DNL.json only.
"""
import os
import sys
import io
import re
import csv
import json
import time
import math
import hashlib
import argparse
import datetime
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOL_VERSION = "stage2 v1.1 (2026-11-24)"
DEFAULT_SETTINGS = os.path.join(HERE, "settings_DNL.json")
RESULTS_FILE = os.path.join(HERE, "RESULTS_DNL.md")
STATUS_FILE = os.path.join(HERE, "status_DNL.txt")
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(s):
    """Remove NUL and other control characters, keep plain text."""
    return _BAD.sub("", s)


def write_status(text):
    try:
        with open(STATUS_FILE, "w", encoding="ascii", errors="replace") as f:
            f.write(clean_text(text) + "\n")
    except Exception:
        pass



class StepError(Exception):
    """A problem the tool understands and can explain in plain words."""


# ----------------------------------------------------------------- settings

def load_settings(path=None):
    path = os.path.abspath(path or DEFAULT_SETTINGS)
    if not os.path.isfile(path):
        raise StepError(f"Settings file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        try:
            s = json.load(f)
        except json.JSONDecodeError as e:
            raise StepError(f"Settings file is not valid JSON ({e}). File: {path}")
    s["_settings_file"] = path
    return s


def add_python_libs(settings):
    d = settings.get("paths", {}).get("python_libs_dir", "")
    for p in (d, os.path.join(d, "site") if d else ""):
        if p and os.path.isdir(p) and p not in sys.path:
            sys.path.append(p)


def work_dir(settings):
    d = settings["paths"]["work_dir"]
    os.makedirs(d, exist_ok=True)
    return d


def wpath(settings, *names):
    p = os.path.join(work_dir(settings), *names)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def need_file(path, made_by):
    if not os.path.isfile(path):
        raise StepError(f"Missing file {path}. It is made by {made_by}; run that step first.")
    return path


def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ----------------------------------------------------------------- logging

class _Tee(io.TextIOBase):
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        s = clean_text(s)
        for st in self.streams:
            try:
                st.write(s)
            except Exception:
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass


def _append_results(step_id, title, command, text):
    if len(text) > 60000:
        text = text[:25000] + "\n\n... (middle of output cut to keep this file short; full text is in logs_DNL) ...\n\n" + text[-25000:]
    text = text.replace("```", "'''")
    block = (f"\n## {step_id}: {title}\n\n"
             f"Written automatically by the tool at {now_text()}.\n\n"
             f"Command: `{command}`\n\n```text\n{text.rstrip()}\n```\n")
    new = not os.path.isfile(RESULTS_FILE)
    with open(RESULTS_FILE, "a", encoding="utf-8") as f:
        if new:
            f.write("# RESULTS_DNL\n")
        f.write(block)


def run_step(step_id, title, func, extra_args=None):
    """Run one step with logging. func(settings, args) does the work."""
    parser = argparse.ArgumentParser(description=title)
    parser.add_argument("--settings", default=DEFAULT_SETTINGS)
    parser.add_argument("--no-results", action="store_true", help="do not write to RESULTS_DNL.md")
    for names, kw in (extra_args or []):
        parser.add_argument(*names, **kw)
    args = parser.parse_args()

    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(errors="replace")
        except Exception:
            pass
    buf = io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout = _Tee(old_out, buf)
    sys.stderr = _Tee(old_err, buf)
    t0 = time.time()
    ok = False
    print(f"=== {step_id}: {title} ===")
    print(f"Tool version: {TOOL_VERSION}")
    print(f"Started: {now_text()}")
    try:
        settings = load_settings(args.settings)
        print(f"Settings file: {settings['_settings_file']}")
        add_python_libs(settings)
        func(settings, args)
        ok = True
    except StepError as e:
        print(f"ERROR: {e}")
    except KeyboardInterrupt:
        print("ERROR: stopped by the user (Ctrl+C).")
    except Exception:
        print("ERROR: unexpected problem. Technical details follow:")
        traceback.print_exc(file=sys.stdout)
    print(f"Finished: {now_text()} (took {(time.time() - t0) / 60:.1f} minutes)")
    print("STEP OK" if ok else "STEP FAILED")
    sys.stdout.flush()
    sys.stdout, sys.stderr = old_out, old_err
    text = buf.getvalue()

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    text = clean_text(text)
    where = []
    try:
        log_dir = os.path.join(HERE, "logs_DNL")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, f"{step_id}_{stamp}_DNL.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        where.append(f"log file not written ({e.__class__.__name__})")
    if not args.no_results:
        try:
            _append_results(step_id, title, " ".join(sys.argv), text)
            where.append("RESULTS_DNL.md updated")
        except Exception as e:
            alt = os.path.join(HERE, f"RESULTS_{step_id}_{stamp}_DNL.md")
            try:
                with open(alt, "w", encoding="utf-8") as f:
                    f.write(f"## {step_id}: {title}\n\n```text\n{text}\n```\n")
                where.append(f"RESULTS_DNL.md could not be written ({e.__class__.__name__}); output saved in {os.path.basename(alt)} instead")
            except Exception as e2:
                where.append(f"RESULTS could not be written ({e.__class__.__name__}, {e2.__class__.__name__})")
    last_error = next((ln for ln in reversed(text.splitlines()) if ln.startswith("ERROR")), "")
    write_status(f"{step_id} {'STEP OK' if ok else 'STEP FAILED'} {now_text()}. " + "; ".join(where)
                 + (f". {last_error[:300]}" if last_error else ""))
    for w in where:
        print(w)
    sys.exit(0 if ok else 1)


# ----------------------------------------------------------------- files

def sha256_file(path, block=8 * 1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def tile_number_from_name(name, lo, hi):
    stem = os.path.splitext(os.path.basename(name))[0]
    nums = [int(m) for m in re.findall(r"\d+", stem)]
    cands = [n for n in nums if lo <= n <= hi]
    return cands[-1] if cands else None


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def fmt(v, nd=3):
    if v is None:
        return ""
    try:
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return ""
    except Exception:
        pass
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


# ----------------------------------------------------------------- position tables

_NAMES = {
    "x": (["x", "easting", "east", "e", "eastingm", "posx", "positionx", "worldx", "xcoord", "camerax", "camx", "mgaeasting", "eastings"],
          ["easting", "east"]),
    "y": (["y", "northing", "north", "n", "northingm", "posy", "positiony", "worldy", "ycoord", "cameray", "camy", "mganorthing", "northings"],
          ["northing", "north"]),
    "z": (["z", "height", "elevation", "elev", "alt", "altitude", "h", "ellipsoidheight", "ellipsoidalheight", "orthometricheight",
           "ahd", "posz", "positionz", "worldz", "zcoord", "cameraz", "camz", "rl"],
          ["height", "elev", "altitude"]),
    "time": (["time", "timestamp", "gpstime", "utctime", "utc", "t", "gpsseconds", "seconds", "secondsofweek", "sow",
              "weekseconds", "gpsweekseconds", "timesec", "times"],
             ["time", "stamp"]),
}


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def detect_columns(header):
    """Return dict role -> column index, found by header names."""
    normed = [_norm(h) for h in header]
    used = set()
    out = {}
    for role in ("x", "y", "z", "time"):
        exact, contains = _NAMES[role]
        idx = None
        for cand in exact:
            for i, h in enumerate(normed):
                if i not in used and h == cand:
                    idx = i
                    break
            if idx is not None:
                break
        if idx is None:
            for i, h in enumerate(normed):
                if i in used:
                    continue
                if any(c in h for c in contains):
                    if role == "time" and ("frame" in h or "index" in h):
                        continue
                    idx = i
                    break
        if idx is not None:
            out[role] = idx
            used.add(idx)
    return out


def _is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def read_table(path, max_rows=None):
    """Read a delimited text table. Returns (header, rows, delimiter) or raises ValueError."""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        lines = []
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("//"):
                continue
            lines.append(s)
            if max_rows is not None and len(lines) > max_rows:
                break
    if len(lines) < 2:
        raise ValueError("fewer than 2 lines")
    sample = lines[:30]
    best = None
    for d in [",", ";", "\t", "|", None]:
        counts = [len(l.split(d)) if d else len(l.split()) for l in sample]
        common = max(set(counts), key=counts.count)
        consistency = counts.count(common)
        if common >= 3 and (best is None or (consistency, common) > (best[1], best[2])):
            best = (d, consistency, common)
    if best is None:
        raise ValueError("could not find a delimiter giving 3 or more columns")
    d = best[0]

    def split(l):
        parts = l.split(d) if d else l.split()
        return [p.strip().strip('"').strip("'") for p in parts]

    header_i = None
    for i, l in enumerate(lines[:10]):
        parts = split(l)
        nonnum = sum(1 for p in parts if p and not _is_number(p))
        if len(parts) >= 3 and nonnum >= max(2, len(parts) // 2):
            header_i = i
            break
    if header_i is None:
        raise ValueError("no header line found (first lines are numbers only)")
    header = split(lines[header_i])
    rows = [split(l) for l in lines[header_i + 1:]]
    return header, rows, ("whitespace" if d is None else d)


def parse_time(s):
    try:
        return float(s)
    except ValueError:
        pass
    for f in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
              "%d/%m/%Y %H:%M:%S.%f", "%d/%m/%Y %H:%M:%S", "%H:%M:%S.%f", "%H:%M:%S"):
        try:
            dt = datetime.datetime.strptime(s.strip().rstrip("Z"), f)
            return dt.hour * 3600 + dt.minute * 60 + dt.second + dt.microsecond / 1e6 + dt.toordinal() * 86400.0
        except ValueError:
            continue
    return float("nan")


def table_xyzt(header, rows, cols, swapped=False):
    """Return lists x, y, z, t as floats (nan where missing)."""
    import numpy as np
    n = len(rows)
    x = np.full(n, np.nan)
    y = np.full(n, np.nan)
    z = np.full(n, np.nan)
    t = np.full(n, np.nan)
    ix, iy = cols["x"], cols["y"]
    if swapped:
        ix, iy = iy, ix
    iz = cols.get("z")
    it = cols.get("time")
    for k, r in enumerate(rows):
        try:
            x[k] = float(r[ix])
            y[k] = float(r[iy])
        except (ValueError, IndexError):
            continue
        if iz is not None:
            try:
                z[k] = float(r[iz])
            except (ValueError, IndexError):
                pass
        if it is not None and it < len(r):
            t[k] = parse_time(r[it])
    return x, y, z, t


# ----------------------------------------------------------------- LAS helpers

def open_las(path):
    import laspy
    return laspy.open(path)


def las_backend():
    import laspy
    for name in ("LazrsParallel", "Lazrs"):
        b = getattr(laspy.LazBackend, name, None)
        if b is not None and b.is_available():
            return b
    return None


def tile_bounds(path):
    with open_las(path) as f:
        h = f.header
        return (float(h.mins[0]), float(h.mins[1]), float(h.maxs[0]), float(h.maxs[1]),
                float(h.mins[2]), float(h.maxs[2]), int(h.point_count))
