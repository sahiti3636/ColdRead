"""Sample the pilot's formats and write them, with their manifests, to disk."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from random import Random

from coldread import SEED
from coldread.determinability import analyse
from coldread.idioms import IDIOMS, MAX_FILE, Piece, Structure, design, fill, to_ksy

FORMATS_PER_IDIOM = 4
N_COMPACT, N_LARGE = 6, 2
MAX_ATTEMPTS = 50
MIN_EARNED = 2


def _sample_set(rng: Random, s: Structure) -> list[list[Piece]]:
    sizes = [rng.randrange(68, 201) for _ in range(N_COMPACT)]
    sizes += [rng.randrange(s.min_large + 4, MAX_FILE + 1) for _ in range(N_LARGE)]
    rng.shuffle(sizes)
    return [fill(rng, s, size) for size in sizes]


def violation(s: Structure, samples: list[list[Piece]], analysis: dict, check_sizes: bool = True) -> str | None:
    """The first generator invariant (brief 4.4, 4.5) this sample set breaks, if any."""
    sizes = sorted(sum(len(data) for _, data in pieces) for pieces in samples)
    if check_sizes and not (64 <= sizes[0] and sizes[N_COMPACT - 1] <= 200
                            and s.min_large <= sizes[N_COMPACT] and sizes[-1] <= MAX_FILE):
        return "file_size"
    if not all(analysis["top_byte_seen"].values()):
        return "top_byte"
    counts = [Counter(field_id for field_id, _ in pieces) for pieces in samples]
    lengths = [{field_id: len(data) for field_id, data in pieces} for pieces in samples]
    must_vary = {
        "count_array": [c["marker"] for c in counts],
        "tlv_chunks": [c["tag"] for c in counts],
        "lp_string": [n.get("name") for n in lengths],
    }.get(s.idiom)
    if must_vary and len(set(must_vary)) < 2:
        return "count_or_length_constant"
    if s.has_blob and len({n["blob"] for n in lengths}) < 2:
        return "blob_length_constant"
    for spans in analysis["canonical"]:
        if any(len(x["fields"]) > 1 and {"magic", "file_len", "blob"} & set(x["fields"]) for x in spans):
            return "merged_with_giveaway"
        if sum(not x["is_giveaway"] for x in spans) < MIN_EARNED:
            return "earned_leaves"
    return None


def generate_format(rng: Random, idiom: str, endian: str, log: dict, varied: bool = False) -> tuple[Structure, list[list[Piece]], dict]:
    while True:
        s = design(rng, idiom, endian, varied)
        for _ in range(MAX_ATTEMPTS):
            samples = _sample_set(rng, s)
            analysis = analyse(s.fields, samples, s.endian)
            problem = violation(s, samples, analysis)
            log["attempts"] += 1
            if problem is None:
                return s, samples, analysis
            log["violations"][problem] = log["violations"].get(problem, 0) + 1
        log["discarded_formats"] += 1


def _manifest(format_id: str, s: Structure, samples: list[list[Piece]], analysis: dict) -> dict:
    names = [f"sample_{i:02d}" for i in range(len(samples))]
    spans: dict[str, dict[str, list]] = {f.id: {n: [] for n in names} for f in s.fields}
    for name, pieces in zip(names, samples):
        offset = 0
        for field_id, data in pieces:
            spans[field_id][name].append([offset, len(data)])
            offset += len(data)

    boundaries = analysis["boundaries"]
    fields = []
    for f in s.fields:
        width = f.int_width
        touching = [reason for pair, reason in boundaries.items() if f.id in pair]
        fields.append({
            "id": f.id, "path": f.path, "is_leaf": True, "is_giveaway": f.is_giveaway,
            "is_free_integer": f.is_free, "type": f.type,
            "internally_ambiguous": any(x["internally_ambiguous"] for c in analysis["canonical"]
                                        for x in c if f.id in x["fields"]),
            "endian": s.endian if width and width > 1 else None, "anchored": f.anchored,
            "determinable": {
                "boundary": all(touching),
                "width": analysis["width_ok"].get(f.id, True),
                "endianness": bool(width and width > 1 and f.anchored),
                "signedness": False,
            },
            "spans": spans[f.id],
        })
    return {
        "format": format_id, "idiom": s.idiom, "endian": s.endian, "fields": fields,
        "boundaries": [{"left": a, "right": b, "determined_by": r} for (a, b), r in boundaries.items()],
        "canonical_spans": dict(zip(names, analysis["canonical"])),
    }


def _dump(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def write_format(out: Path, format_id: str, s: Structure, samples: list[list[Piece]], analysis: dict) -> None:
    folder = out / format_id
    (folder / "samples").mkdir(parents=True)
    (folder / "spec.ksy").write_text(to_ksy(s, format_id), encoding="utf-8")
    _dump(folder / "manifest.json", _manifest(format_id, s, samples, analysis))
    _dump(folder / "idioms.json", {"idioms": [s.idiom], "has_blob": s.has_blob, "endian": s.endian})
    for n, pieces in enumerate(samples):
        (folder / "samples" / f"sample_{n:02d}.bin").write_bytes(b"".join(d for _, d in pieces))


def generate_all(out: Path, seed: int = SEED, per_idiom: int = FORMATS_PER_IDIOM, prefix: str = "fmt",
                 varied: bool = False) -> dict:
    """Write every format to `out`, which must be empty, and return the resampling log."""
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    log = {idiom: {"attempts": 0, "discarded_formats": 0, "violations": {}} for idiom in IDIOMS}
    number = 0
    for idiom in IDIOMS:
        for i in range(per_idiom):
            number += 1
            format_id = f"{prefix}_{number:04d}"
            # Balanced within each idiom, so idiom and byte order are never confounded.
            endian = ("le", "be")[i % 2]
            s, samples, analysis = generate_format(Random(f"{seed}:{format_id}"), idiom, endian, log[idiom], varied)
            write_format(out, format_id, s, samples, analysis)
    return log


def tree_hash(root: Path) -> str:
    """SHA-256 over every generated file, including its path and length, in sorted path order."""
    digest = hashlib.sha256()
    for name, path in sorted((p.relative_to(root).as_posix(), p) for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        digest.update(f"{name}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


if __name__ == "__main__":
    target = Path(sys.argv[1])
    print(json.dumps(generate_all(target), indent=2))
    print(tree_hash(target))
