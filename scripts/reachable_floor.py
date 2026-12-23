"""How far can enumerated u1 fields get within the answer limit? Usage: reachable_floor.py <tokenizer.json>"""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

import tokenizers

from coldread import MAX_NEW_TOKENS
from coldread.baseline import ENUMERATED_U1, enumerated_prefix
from coldread.generate import generate_all
from coldread.score import score_grammar

tokenizer = tokenizers.Tokenizer.from_file(sys.argv[1])
count = lambda ksy: len(tokenizer.encode(f"```yaml\n{ksy}```").ids) + 1  # plus the end token
fits = max(n for n in range(395) if count(enumerated_prefix(n)) <= MAX_NEW_TOKENS)
root = Path(tempfile.mkdtemp())
generate_all(root)


def score(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    samples = {p.stem: p for p in (folder / "samples").iterdir()}
    n = min(fits, min(p.stat().st_size for p in samples.values()) - 6)
    result = score_grammar(enumerated_prefix(n), manifest, samples)
    assert result["parsed_all"]
    return manifest["idiom"], result["scores"]["earned"]["f1"]


with ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(score, sorted(root.iterdir())))
by_idiom = {i: mean(f for k, f in rows if k == i) for i, _ in rows}
print(json.dumps({"full_enumeration_tokens": count(ENUMERATED_U1), "limit": MAX_NEW_TOKENS,
                  "fields_that_fit": fits, "mean_earned_f1": sum(f for _, f in rows) / len(rows),
                  "by_idiom": by_idiom}, indent=1))
