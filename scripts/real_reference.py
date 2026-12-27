"""True spans of the real formats, from the Kaitai project's own grammars. Usage: real_reference.py <out.json>  (Linux only)"""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import coldread.structure
from coldread.compile import KSC, ksc_version
from coldread.sandbox import run_sandboxed

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/real"


def main() -> None:
    report = {"python": sys.version, "ksc": ksc_version(), "formats": {}}
    for folder in sorted(p for p in ROOT.iterdir() if p.is_dir()):
        out, reference = Path(tempfile.mkdtemp()), folder / "reference.ksy"
        # Compiled directly: the 500-line limit in compile_ksy is for model output, and one reference is longer.
        subprocess.run([KSC, "-t", "python", "--debug", "--outdir", str(out), str(reference)], check=True, capture_output=True)
        module, = out.glob("*.py")
        paths, parsed = sorted((folder / "samples").iterdir()), {}
        for path in paths:
            result = run_sandboxed(Path(coldread.structure.__file__).resolve(), "_in_child", str(module), str(path))
            assert result.status == "ok", (folder.name, path.name, result.detail)
            parsed[path.stem] = [tuple(x) for x in result.value["leaves"]]
        first = {(spans[0], path.read_bytes()[:spans[0][1]]) for path, spans in zip(paths, parsed.values())}
        signature = len(first) == 1 and next(iter(first))[0][1] >= 2
        canonical = {}
        for path in paths:
            size, at, spans = path.stat().st_size, 0, []
            for i, (offset, length) in enumerate(parsed[path.stem]):
                assert offset == at, f"{folder.name} {path.name}: gap or overlap at {at}"
                spans.append({"offset": offset, "length": length, "is_giveaway": i == 0 and signature, "internally_ambiguous": False})
                at += length
            if at < size:
                spans.append({"offset": at, "length": size - at, "is_giveaway": True, "internally_ambiguous": False})
            canonical[path.stem] = spans
        report["formats"][folder.name] = {
            "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(),
            "samples_sha256": {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}, "canonical_spans": canonical}
        print(folder.name, [sum(not x["is_giveaway"] for x in s) for s in canonical.values()])
    Path(sys.argv[1]).write_text(json.dumps(report, sort_keys=True) + "\n")


main()
