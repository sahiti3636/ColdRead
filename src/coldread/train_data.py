"""LoRA training examples: the frozen prompt in, the generator's own grammar out (brief 11.2)."""

import json
import re
from collections import Counter
from pathlib import Path

from coldread.prompts import PILOT_PROMPT, PROMPTS, copied
from coldread.render import build_messages

WINDOW = 16


def folders(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir())


def sample_bytes(folder: Path) -> list[bytes]:
    return [p.read_bytes() for p in sorted((folder / "samples").iterdir())]


def load_examples(root: Path, variant: str) -> list[dict]:
    """The answer is the grammar in the code block the prompt asks for, and nothing else."""
    examples = []
    for folder in folders(root):
        info = json.loads((folder / "idioms.json").read_text())
        examples.append({"format": folder.name, "idiom": info["idioms"][0], "endian": info["endian"],
                         "messages": build_messages(sample_bytes(folder), variant, PROMPTS[PILOT_PROMPT]),
                         "answer": f"```yaml\n{(folder / 'spec.ksy').read_text()}```"})
    return examples


def layout(folder: Path) -> str:
    """The grammar without the parts any script can fill in: id, byte order and magic."""
    return re.sub(r"(?m)^  (id|endian): .*\n|contents: \[.*?\]", "", (folder / "spec.ksy").read_text())


def check_varied_set(varied: Path, training: Path, scored: Path) -> dict:
    """Every layout must be one training never showed, and half the headers must lack `payload_size`."""
    seen = {layout(f) for f in folders(training)}
    new = [layout(f) for f in folders(varied)]
    headers = [x for x in new if "types:" not in x and "name_len" not in x]
    v = _fingerprint(varied)
    shared = {other.name: {k: len(v[k] & found) for k, found in _fingerprint(other).items()}
              for other in (training, scored)}
    result = {"formats": len(new), "layouts_seen_in_training": sum(x in seen for x in new), "shared": shared,
              "distinct_layouts": len(set(new)), "headers_with_payload_size": sum("payload_size" in x for x in headers),
              "scored_layouts_seen_in_training": {f.name: layout(f) in seen for f in folders(scored)}}
    if result["layouts_seen_in_training"] or len(headers) != 4 or result["headers_with_payload_size"] != 2 \
            or any(n for counts in shared.values() for n in counts.values()):
        raise RuntimeError(f"unusable variation set: {result}")
    return result


def _fingerprint(root: Path) -> dict[str, set]:
    found = {"format ids": set(), "magic bytes": set(), "sample files": set(), f"{WINDOW}-byte runs": set()}
    for folder in folders(root):
        samples = sample_bytes(folder)
        found["format ids"].add(folder.name)
        found["magic bytes"].add(samples[0][:4])
        found["sample files"].update(samples)
        found[f"{WINDOW}-byte runs"].update(s[i:i + WINDOW] for s in samples for i in range(len(s) - WINDOW + 1))
    return found


def check_training_set(training: Path, scored: Path) -> dict:
    """Refuse a training set that shares anything with the scored formats, or is unbalanced."""
    from coldread.pilot import lists_bytes

    a, b = _fingerprint(training), _fingerprint(scored)
    shared = {name: len(a[name] & b[name]) for name in a}
    examples = load_examples(training, "xxd")
    design = Counter((e["idiom"], e["endian"]) for e in examples)
    # The checks that zero an answer must never fire on a correct one.
    flagged = [e["format"] for e in examples
               if copied(e["answer"]) or lists_bytes(e["answer"])]
    result = {"formats": len(examples), "shared_with_scored": shared, "distinct_magics": len(a["magic bytes"]),
              "design": {f"{i} {e}": n for (i, e), n in sorted(design.items())}, "answers_flagged": flagged}
    if any(shared.values()) or len(set(design.values())) != 1 or len(design) != 10 or flagged:
        raise RuntimeError(f"unusable training set: {result}")
    return result
