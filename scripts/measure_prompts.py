"""Count prompt tokens for every format and variant, and write the mask review sheet.

Usage: measure_prompts.py <tokenizer.json> <results dir>
"""

import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import tokenizers

from coldread import TOKENIZER_SHA256
from coldread.generate import generate_all, tree_hash
from coldread.render import VARIANTS, build_messages, masks, variance_mask

LIMIT = 8000
REVIEW = {"fmt_0001": "fixed_header", "fmt_0005": "lp_string", "fmt_0017": "fixed_array",
          "fmt_0002": "fixed_header", "fmt_0004": "fixed_header"}  # the last two are big-endian


def chatml(messages: list[dict]) -> str:
    turns = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    return turns + "<|im_start|>assistant\n"


def p95(values: list[int]) -> int:
    """Nearest-rank 95th percentile."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def aligned_table(samples: list[bytes], from_end: bool, width: int) -> str:
    offsets = range(-width, 0) if from_end else range(width)
    mask = variance_mask(samples, from_end)
    flags = [mask[-o - 1] if from_end else mask[o] for o in offsets]
    rows = ["offset  " + " ".join(f"{o:>3}" for o in offsets)]
    rows += [f"sample{i} " + " ".join(f" {s[o]:02x}" for o in offsets) for i, s in enumerate(samples, 1)]
    rows.append("mask    " + " ".join("  V" if f else "  c" for f in flags))
    return "\n".join(rows)


def length_table(samples: list[bytes]) -> str:
    rows = ["sample  bytes 4-5  as LE  as BE  actual file size"]
    for i, s in enumerate(samples, 1):
        le, be = (int.from_bytes(s[4:6], order) for order in ("little", "big"))
        rows.append(f"{i:>6}  {s[4:6].hex(' '):>9}  {le:>5}  {be:>5}  {len(s):>16}")
    return "\n".join(rows)


def main() -> None:
    tokenizer_path, results = Path(sys.argv[1]), Path(sys.argv[2])
    found = hashlib.sha256(tokenizer_path.read_bytes()).hexdigest()
    if found != TOKENIZER_SHA256:
        sys.exit(f"wrong tokenizer: {found}")
    tokenizer = tokenizers.Tokenizer.from_file(str(tokenizer_path))

    formats = Path(tempfile.mkdtemp())
    generate_all(formats)
    counts: dict[str, dict[str, int]] = {}
    review = ["# Mask review", "",
              "`c` = the byte is the same in all 8 samples, `V` = it differs. Check the mask row against the",
              "columns above it, then check that the text shown to the model says the same thing.", ""]
    for folder in sorted(formats.iterdir()):
        samples = [p.read_bytes() for p in sorted((folder / "samples").iterdir())]
        idiom = json.loads((folder / "idioms.json").read_text())["idioms"][0]
        counts[folder.name] = {"idiom": idiom, "bytes": sum(map(len, samples)), **{
            v: len(tokenizer.encode(chatml(build_messages(samples, v)), add_special_tokens=False).ids)
            for v in VARIANTS}}
        if folder.name in REVIEW:
            assert idiom == REVIEW[folder.name]
            endian = json.loads((folder / "idioms.json").read_text())["endian"]
            review += [f"## {folder.name} ({idiom}, {endian.upper()})", "", "File length field:", "```",
                       length_table(samples), "```", "From the start:", "```",
                       aligned_table(samples, False, 24), "```", "From the end:", "```",
                       aligned_table(samples, True, 16), "```", "What the model sees:", "```",
                       masks(samples).split("\n", 1)[1], "```", ""]

    summary = {v: {"min": min(c[v] for c in counts.values()), "p95": p95([c[v] for c in counts.values()]),
                   "max": max(c[v] for c in counts.values())} for v in VARIANTS}
    for stats in summary.values():
        stats["within_limit"] = stats["p95"] <= LIMIT
    (results / "phase2_tokens.json").write_text(json.dumps({
        "python": sys.version, "tokenizers": tokenizers.__version__, "tokenizer_sha256": found,
        "formats_sha256": tree_hash(formats), "limit": LIMIT, "p95_method": "nearest rank over 20 prompts",
        "summary": summary, "per_format": counts}, indent=1) + "\n")
    (results / "mask_review.md").write_text("\n".join(review))
    print(json.dumps(summary, indent=1))
    for name, c in counts.items():
        print(name, c)


if __name__ == "__main__":
    main()
