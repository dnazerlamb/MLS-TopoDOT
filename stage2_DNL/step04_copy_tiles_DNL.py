"""Step 4: copy the package tiles into the work folder and prove each copy is identical.
The originals are only read. Copies are named <original name>_copy_DNL.laz.
Safe to run again: tiles already copied and checked are skipped.
"""
import os
import sys
import shutil
import hashlib

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if __name__ == "__main__":
    try:
        import time as _t
        with open(os.path.join(HERE, "status_DNL.txt"), "w", encoding="ascii", errors="replace") as _f:
            _f.write("step04 STARTED " + _t.strftime("%Y-%m-%d %H:%M:%S") + " (still running, or it stopped before finishing)\n")
    except Exception:
        pass
import common_DNL as C


def copy_with_hash(src, dst, block=8 * 1024 * 1024):
    h = hashlib.sha256()
    tmp = dst + ".partial"
    with open(src, "rb") as fi, open(tmp, "wb") as fo:
        while True:
            b = fi.read(block)
            if not b:
                break
            h.update(b)
            fo.write(b)
    os.replace(tmp, dst)
    return h.hexdigest()


def run(settings, args):
    found = C.read_json(C.need_file(C.wpath(settings, "found_files_DNL.json"), "step 3"))
    tiles = found["tiles"]
    out_dir = C.wpath(settings, "tiles_copy_DNL", "x")
    out_dir = os.path.dirname(out_dir)
    index_path = C.wpath(settings, "tiles_copy_DNL.json")
    index = C.read_json(index_path) if os.path.isfile(index_path) else {}

    total = sum(os.path.getsize(p) for p in tiles.values())
    free = shutil.disk_usage(out_dir).free
    print(f"Tiles to copy: {len(tiles)}, total {total / 1e9:.2f} GB. Free space: {free / 1e9:.1f} GB.")
    need = sum(os.path.getsize(p) for k, p in tiles.items() if k not in index)
    if need * 1.2 > free:
        raise C.StepError("Not enough free disk space for the copies.")

    for k in sorted(tiles, key=int):
        src = tiles[k]
        stem, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(out_dir, f"{stem}_copy_DNL{ext.lower()}")
        if k in index and os.path.isfile(dst) and os.path.getsize(dst) == index[k]["size"]:
            print(f"Tile {k}: already copied and checked, skipped.")
            continue
        print(f"Tile {k}: copying {os.path.getsize(src) / 1e6:.0f} MB ...")
        h_src = copy_with_hash(src, dst)
        h_dst = C.sha256_file(dst)
        if h_src != h_dst or os.path.getsize(src) != os.path.getsize(dst):
            os.remove(dst)
            raise C.StepError(f"Copy of tile {k} does not match the original; copy removed. Run this step again.")
        index[k] = {"source": src, "copy": dst, "size": os.path.getsize(dst), "sha256": h_dst}
        C.write_json(index_path, index)
        print(f"Tile {k}: copied and checked (SHA-256 {h_dst[:16]}...): {dst}")
    missing = [k for k in tiles if k not in index]
    if missing:
        raise C.StepError(f"Tiles not copied: {missing}")
    print(f"All {len(index)} tiles copied and checked. List saved: {index_path}")


if __name__ == "__main__":
    C.run_step("step04", "Copy package tiles", run)
