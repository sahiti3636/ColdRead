"""Run both unchanged scripts, once, on the extension sets and the real formats. Usage: extension_scripts.py <out.json>  (Linux only)

Scoring is left to scripts/replay.py, so this only records what they answered."""

import hashlib
import json
import sys
import tempfile
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import coldread
from coldread import differ, differ_generic
from coldread.generate import tree_hash
from coldread.train_data import folders, sample_bytes
from coldread.wide import write_set


def answer(job: tuple[str, str, Path]) -> dict:
    arm, name, folder = job
    try:
        ksy, error = (differ if arm == "script" else differ_generic).infer(sample_bytes(folder)), None
    except Exception:  # a crash is a zero, not a reason to change the code
        ksy, error = "", traceback.format_exc()
    return {"arm": arm, "set": name, "format": folder.name, "ksy": ksy, "error": error}


def main() -> None:
    out, root = Path(sys.argv[1]), Path(tempfile.mkdtemp())
    if out.exists():
        sys.exit(f"{out} exists: the scripts are run once")
    where = {"real": Path(__file__).resolve().parents[1] / "benchmarks/real"}
    for name in ("wide", "factorial"):
        write_set(root / name, name)
        assert tree_hash(root / name) == coldread.EXTENSION_SHA256[name]
        where[name] = root / name
    jobs = [(arm, name, f) for name, path in where.items() for arm in ("script", "script_generic") for f in folders(path)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(answer, jobs))
    hashes = {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (differ, differ_generic)}
    out.write_text(json.dumps({"python": sys.version, "scripts_sha256": hashes,
                               "sets": {n: {"rows": [r for r in rows if r["set"] == n]} for n in where}}, indent=1) + "\n")
    print(len(rows), "answers,", sum(r["error"] is not None for r in rows), "crashes", hashes)


if __name__ == "__main__":
    main()
