"""Step 1: check that Python, the libraries, the stage 2 files and the folders are all in order.
Reads only. Writes nothing except the log and RESULTS_DNL.md.
"""
import os
import sys
import shutil

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__":
    try:
        import time as _t
        with open(os.path.join(HERE, "status_DNL.txt"), "w", encoding="ascii", errors="replace") as _f:
            _f.write("step01 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C


def run(settings, args):
    problems = []
    print(f"Python: {sys.version.split()[0]} at {sys.executable}")
    print(f"Stage 2 folder: {HERE}")

    # libraries
    for mod in ("numpy", "laspy", "lazrs"):
        try:
            m = __import__(mod)
            print(f"Library {mod}: OK, version {getattr(m, '__version__', 'unknown')}, from {os.path.dirname(getattr(m, '__file__', '') or '')}")
        except Exception as e:
            print(f"Library {mod}: NOT LOADED ({e.__class__.__name__}: {e})")
            problems.append(f"library {mod} does not load")
    try:
        b = C.las_backend()
        print(f"LAZ reader: {b}")
        if b is None:
            problems.append("no LAZ reader available (lazrs)")
    except Exception as e:
        print(f"LAZ reader: NOT AVAILABLE ({e})")
        problems.append("no LAZ reader")

    # files in this folder against the manifest
    man = os.path.join(HERE, "MANIFEST_DNL.txt")
    if not os.path.isfile(man):
        problems.append("MANIFEST_DNL.txt missing")
        print("MANIFEST_DNL.txt: MISSING")
    else:
        bad = 0
        with open(man, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                digest, name = line.split(None, 1)
                p = os.path.join(HERE, name)
                if not os.path.isfile(p):
                    print(f"File {name}: MISSING")
                    bad += 1
                    continue
                with open(p, "rb") as fh:
                    data = fh.read().replace(b"\r\n", b"\n")
                import hashlib
                got = hashlib.sha256(data).hexdigest()
                state = "OK" if got == digest else "DIFFERENT FROM THE VERSION SENT"
                if got != digest:
                    bad += 1
                print(f"File {name}: {state}")
        if bad:
            problems.append(f"{bad} stage 2 file(s) missing or different")

    # folders
    p = settings["paths"]
    for key in ("project_dir", "dataset_dir", "python_libs_dir"):
        ok = os.path.isdir(p[key])
        print(f"Folder {key}: {'found' if ok else 'NOT FOUND'}: {p[key]}")
        if not ok:
            problems.append(f"folder {key} not found")
    wd = p["work_dir"]
    try:
        os.makedirs(wd, exist_ok=True)
        test = os.path.join(wd, "write_test_DNL.txt")
        with open(test, "w") as f:
            f.write("test")
        os.remove(test)
        print(f"Work folder: can write: {wd}")
    except Exception as e:
        print(f"Work folder: CANNOT WRITE ({e}): {wd}")
        problems.append("cannot write the work folder")
    try:
        du = shutil.disk_usage(os.path.dirname(wd.rstrip('/\\')) or wd)
        print(f"Free disk space for the work folder: {du.free / 1e9:.1f} GB")
    except Exception as e:
        print(f"Free disk space: could not be read ({e})")

    print("settings_DNL.json is not checked against the manifest, so it can be edited. Values in use:")
    print(f"  tiles {settings['package']['tiles']}, work folder {settings['paths']['work_dir']}")
    t = settings["agreement_thresholds"]
    print(f"Agreement thresholds: edge of pavement {t['eop_horizontal_m']} m horizontal, "
          f"hinge {t['hinge_horizontal_m']} m horizontal, {t['vertical_m']} m vertical")
    print(f"Tiles to run: {settings['package']['tiles']}")

    if problems:
        raise C.StepError("Setup check found problems: " + "; ".join(problems))
    print("All setup checks passed.")


if __name__ == "__main__":
    C.run_step("step01", "Setup check", run)
