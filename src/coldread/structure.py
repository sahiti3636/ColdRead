"""Score what boundary F1 cannot see: field roles, length and count references, and array structure.

Everything is read from one sandboxed parse per file, so the boundary scores come from the same run.
"""

import importlib.util
import tempfile
from pathlib import Path

from coldread.compile import compile_ksy
from coldread.sandbox import run_sandboxed
from coldread.schema import references
from coldread.score import precision_recall_f1, score_spans


def _tree(obj, base: int, path: str, fields: list, arrays: list) -> None:
    from kaitaistruct import KaitaiStruct

    def visit(value, where: dict, name: str) -> None:
        start, end = base + where["start"], base + where["end"]
        fields.append([name, start, end - start])
        if isinstance(value, KaitaiStruct):
            inner = base if value._io is obj._io else start
            if value._io is obj._io or value._io.size() == end - start:
                _tree(value, inner, name, fields, arrays)

    for name, where in obj._debug.items():
        full = f"{path}/{name}" if path else name
        if "arr" in where:
            arrays.append([full, [[base + w["start"], w["end"] - w["start"]] for w in where["arr"]]])
            for i, (item, w) in enumerate(zip(getattr(obj, name), where["arr"])):
                visit(item, w, f"{full}[{i}]")
        else:
            visit(getattr(obj, name), where, full)


def _in_child(module_path: str, sample_path: str) -> dict:
    """Runs inside the sandbox only."""
    from kaitaistruct import KaitaiStruct

    from coldread.score import _walk

    spec = importlib.util.spec_from_file_location("generated_parser", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = next(v for v in vars(module).values()
                if isinstance(v, type) and issubclass(v, KaitaiStruct) and v.__module__ == module.__name__)
    obj = root.from_file(sample_path)
    obj._read()
    leaves, fields, arrays = [], [], []
    _walk(obj, 0, leaves)
    _tree(obj, 0, "", fields, arrays)
    return {"leaves": sorted(leaf[:2] for leaf in leaves), "fields": fields, "arrays": arrays}


def _all_in_child(module_path: str, *sample_paths: str) -> list[dict]:
    """Runs inside the sandbox only. Every file in one process; any failure fails the call."""
    return [_in_child(module_path, p) for p in sample_paths]


def parse_files(ksy: str, samples: dict[str, Path]) -> tuple[bool, dict[str, dict | None]]:
    """(did it compile, parse of each file or None where parsing failed)."""
    with tempfile.TemporaryDirectory() as tmp:
        compiled = compile_ksy(ksy, Path(tmp) / "parser")
        if not compiled.ok:
            return False, dict.fromkeys(samples)
        module, files = str(compiled.module_path), {n: str(Path(p).resolve()) for n, p in samples.items()}
        together = run_sandboxed(Path(__file__).resolve(), "_all_in_child", module, *files.values())
        if together.status == "ok":
            return True, dict(zip(files, together.value))
        out = {}  # something failed or ran out of time: judge every file on its own, under the full limits
        for name, path in files.items():
            result = run_sandboxed(Path(__file__).resolve(), "_in_child", module, path)
            out[name] = result.value if result.status == "ok" else None
        return True, out


def _strip(path: str) -> tuple[str, ...]:
    return tuple(part.split("[")[0] for part in path.split("/"))


def links(ksy: str, parsed: dict) -> set[tuple[str, int, int, int]]:
    """(length or count, start and size of the field it is read from, where the governed data starts)."""
    out = set()
    spans = {path: (start, size) for path, start, size in parsed["fields"]}
    governed = [(_strip(p), p, start) for p, start, _ in parsed["fields"]]
    governed_arrays = [(_strip(p), p, units[0][0]) for p, units in parsed["arrays"] if units]
    for what, path, name in references(ksy):
        for stripped, full, start in (governed_arrays if what == "count" else governed):
            if stripped != path:
                continue
            scope = full.rsplit("/", 1)[0] if "/" in full else ""
            while True:  # the same record first, then outwards
                source = spans.get(f"{scope}/{name}" if scope else name)
                if source or not scope:
                    break
                scope = scope.rsplit("/", 1)[0] if "/" in scope else ""
            if source:
                out.add((what, *source, start))
    return out


def units(parsed: dict) -> set[tuple[int, int]]:
    return {tuple(u) for _, group in parsed["arrays"] for u in group}



def score_file(ksy: str, truth_ksy: str, answer: dict, truth: dict, canonical: list[dict], fields: dict[tuple, str]) -> dict:
    """`fields` maps (offset, size) to the true field name, for every true field in this file."""
    earned = score_spans(canonical, [tuple(x) for x in answer["leaves"]])["earned"]
    want, got = links(truth_ksy, truth), links(ksy, answer)
    blob = next((offset for (offset, _), name in fields.items() if name == "blob"), None)
    # The key ends in "the rest of the file". Sizing that part from a length field instead is right, not a false link.
    got = {link for link in got if link in want or link[3] != blob}
    names = {(start, size): path.split("/")[-1].split("[")[0] for path, start, size in answer["fields"]}
    scored = {(c["offset"], c["length"]) for c in canonical if not c["is_giveaway"] and len(c["fields"]) == 1}
    matched = [s for s in scored if s in names]
    return {"earned": earned,
            "references": precision_recall_f1(want, got)["f1"] if want or got else None,
            "arrays": precision_recall_f1(units(truth), units(answer))["f1"] if truth["arrays"] else None,
            "roles_right": sum(names[s] == fields.get(s) for s in matched), "roles_of": len(matched)}
