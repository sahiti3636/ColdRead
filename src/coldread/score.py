"""Score a grammar: extract its leaf spans in the sandbox and compare them with the ground truth."""

import importlib.util
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.compile import compile_ksy
from coldread.sandbox import SandboxResult, run_sandboxed

Span = tuple[int, int]


def _walk(obj, base: int, out: list) -> None:
    from kaitaistruct import KaitaiStruct

    def visit(name: str, value, start: int, end: int) -> None:
        # `process` (zlib and so on) can change the length, and then positions inside the decoded
        # buffer mean nothing in the file. Such a field counts as one opaque leaf.
        decoded = hasattr(obj, f"_raw__raw_{name}")
        if isinstance(value, KaitaiStruct) and not (decoded and value._io.size() != end - start):
            # A sized sub-type gets its own stream, whose positions restart at 0.
            _walk(value, base if value._io is obj._io else base + start, out)
        elif end > start:
            out.append([base + start, end - start, value if type(value) is int else None])

    for name, where in obj._debug.items():
        value = getattr(obj, name)
        if "arr" in where:
            # A repeated unit one byte wide (a bare u1, or a record holding only one) says "some bytes"
            # and nothing more, exactly like `size: N`, so it is one leaf rather than N.
            if where["arr"] and all(w["end"] - w["start"] <= 1 for w in where["arr"]):
                start, end = where["arr"][0]["start"], where["arr"][-1]["end"]
                if end > start:
                    out.append([base + start, end - start, None])
                continue
            for item, item_where in zip(value, where["arr"]):
                visit(name, item, item_where["start"], item_where["end"])
        else:
            visit(name, value, where["start"], where["end"])


_root = None  # the object being parsed, so a failure can be located afterwards


def describe_failure() -> str:
    """Path of the field being read when parsing stopped. Called by the sandbox child."""
    from kaitaistruct import KaitaiStruct

    path, obj = [], _root
    while isinstance(obj, KaitaiStruct):
        name = next((n for n, w in obj._debug.items() if "end" not in w), None)
        if name is None:
            break
        obj, items = getattr(obj, name, None), obj._debug[name].get("arr")
        if items:
            path.append(f"{name}[{len(items) - 1}]")
            obj = obj[len(items) - 1] if isinstance(obj, list) and len(obj) == len(items) else None
        else:
            path.append(name)
    return "/".join(path)


def _leaves_in_child(module_path: str, sample_path: str) -> list:
    """Runs inside the sandbox only."""
    global _root
    from kaitaistruct import KaitaiStruct

    spec = importlib.util.spec_from_file_location("generated_parser", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = next(v for v in vars(module).values()
                if isinstance(v, type) and issubclass(v, KaitaiStruct) and v.__module__ == module.__name__)
    obj = _root = root.from_file(sample_path)
    obj._read()
    out: list = []
    _walk(obj, 0, out)
    return sorted(out, key=lambda leaf: leaf[:2])


def leaves(module_path: Path, sample_path: Path) -> SandboxResult:
    """Parse a sample in the sandbox. On success `value` is a list of [offset, length, integer value
    as the parser read it, or None], in file order."""
    return run_sandboxed(Path(__file__).resolve(), "_leaves_in_child", str(module_path), str(sample_path))


def leaf_spans(module_path: Path, sample_path: Path) -> SandboxResult:
    """Like `leaves`, but `value` is just the [offset, length] pairs."""
    result = leaves(module_path, sample_path)
    if result.status == "ok":
        result.value = [leaf[:2] for leaf in result.value]
    return result


def collapse(predicted: list[Span], ambiguous: list[Span]) -> list[Span]:
    """Merge predicted spans that exactly tile an internally ambiguous true span (brief 4.7)."""
    result = sorted(predicted)
    for offset, length in ambiguous:
        end = offset + length
        inside = [s for s in result if s[0] >= offset and s[0] + s[1] <= end]
        position = offset
        for start, size in inside:
            if start != position:
                break
            position += size
        else:
            if len(inside) > 1 and position == end:
                result = sorted([s for s in result if s not in inside] + [(offset, length)])
    return result


def precision_recall_f1(truth: set[Span], predicted: set[Span]) -> dict[str, float]:
    hits = len(truth & predicted)
    return {"precision": hits / len(predicted) if predicted else 0.0,
            "recall": hits / len(truth) if truth else 0.0,
            "f1": 2 * hits / (len(truth) + len(predicted)) if truth or predicted else 0.0}


def score_spans(canonical: list[dict], predicted: list[Span]) -> dict[str, dict[str, float]]:
    """Boundary scores for one sample, over all leaves and over earned leaves (brief 7.2)."""
    truth = {(t["offset"], t["length"]) for t in canonical}
    giveaways = {(t["offset"], t["length"]) for t in canonical if t["is_giveaway"]}
    ambiguous = [(t["offset"], t["length"]) for t in canonical if t["internally_ambiguous"]]
    found = set(collapse(sorted(set(predicted)), ambiguous))
    # A predicted span leaves the earned score only if it matches a giveaway; misses stay in.
    return {"all": precision_recall_f1(truth, found),
            "earned": precision_recall_f1(truth - giveaways, found - giveaways)}


ZERO = {kind: {"precision": 0.0, "recall": 0.0, "f1": 0.0} for kind in ("all", "earned")}


def _mean(scores: list[dict]) -> dict:
    return {kind: {m: sum(s[kind][m] for s in scores) / len(scores) for m in ZERO[kind]} for kind in ZERO}


def score_grammar(ksy: str, manifest: dict, samples: dict[str, Path]) -> dict:
    """Compile a grammar, parse every sample, and average the scores. Any failure scores 0."""
    result = {"compiled": False, "compiler_stderr": "", "parsed_all": False, "failure": None,
              "samples": {}, "scores": ZERO}
    with tempfile.TemporaryDirectory() as tmp:
        compiled = compile_ksy(ksy, Path(tmp) / "parser")
        result["compiled"], result["compiler_stderr"] = compiled.ok, compiled.stderr
        if not compiled.ok:
            result["failure"] = "compile_error"
            return result
        names = sorted(samples)
        with ThreadPoolExecutor(max_workers=4) as pool:
            parses = list(pool.map(lambda n: leaf_spans(compiled.module_path, samples[n]), names))

    for name, parse in zip(names, parses):
        entry = {"status": parse.status, "mechanism": parse.mechanism, "field": parse.where,
                 "seconds": round(parse.seconds, 3), "detail": parse.detail[:300]}
        if parse.status == "ok":
            entry["scores"] = score_spans(manifest["canonical_spans"][name], [tuple(s) for s in parse.value])
        result["samples"][name] = entry
    failures = [p.status for p in parses if p.status != "ok"]
    if failures:
        result["failure"] = failures[0]
    else:
        result["parsed_all"] = True
        result["scores"] = _mean([e["scores"] for e in result["samples"].values()])
    return result
