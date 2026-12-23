"""Leaf span extraction. Boundary F1 is added in Phase 3."""

import importlib.util
from pathlib import Path

from coldread.sandbox import SandboxResult, run_sandboxed

Span = tuple[int, int]


def _walk(obj, base: int, out: list) -> None:
    from kaitaistruct import KaitaiStruct

    def visit(value, start: int, end: int) -> None:
        if isinstance(value, KaitaiStruct):
            # A sized sub-type gets its own stream, whose positions restart at 0.
            _walk(value, base if value._io is obj._io else base + start, out)
        elif end > start:
            out.append([base + start, end - start, value if type(value) is int else None])

    for name, where in obj._debug.items():
        value = getattr(obj, name)
        if "arr" in where:
            for item, item_where in zip(value, where["arr"]):
                visit(item, item_where["start"], item_where["end"])
        else:
            visit(value, where["start"], where["end"])


def _leaves_in_child(module_path: str, sample_path: str) -> list:
    """Runs inside the sandbox only."""
    from kaitaistruct import KaitaiStruct

    spec = importlib.util.spec_from_file_location("generated_parser", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = next(v for v in vars(module).values()
                if isinstance(v, type) and issubclass(v, KaitaiStruct) and v.__module__ == module.__name__)
    obj = root.from_file(sample_path)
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
