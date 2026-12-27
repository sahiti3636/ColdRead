"""Prompts with solved training examples, chosen at random or by similarity of the bytes."""

import json
import math
from collections import Counter
from pathlib import Path
from random import Random

from coldread import SEED
from coldread.prompts import PILOT_PROMPT, PROMPTS
from coldread.render import build_messages, hexdump, masks, variance_mask
from coldread.train_data import folders, sample_bytes

K = 3  # examples per prompt
SHOWN = 3  # files shown per example, the smallest ones
LAGS = 12


def features(samples: list[bytes]) -> list[float]:
    """Observable from the bytes alone: how lengths vary, which leading bytes vary and how, and how strongly bytes repeat."""
    sizes = [len(s) for s in samples]
    out = [math.log(min(sizes)) / 6, math.log(max(sizes)) / 6]
    for i in range(6, 22):  # after the signature and the length: how many values, and is it text or small
        column = [s[i] for s in samples if len(s) > i]
        out += [len(set(column)) / 8, sum(b < 10 for b in column) / 8, sum(32 <= b < 127 for b in column) / 8]
    for lag in range(1, LAGS + 1):  # share of bytes equal to the one `lag` earlier: high at a record's length
        out.append(sum(s[i] == s[i - lag] for s in samples for i in range(6 + lag, len(s))) / max(1, sum(len(s) - 6 - lag for s in samples)))
    tail = variance_mask(samples, True)[:8]
    out += [float(v) for v in tail] + [0.0] * (8 - len(tail))
    printable = [sum(32 <= b < 127 for b in s[6:]) / (len(s) - 6) for s in samples]
    # Do bytes 6 to 9 follow the file's length? Counts and string lengths do.
    for i in range(6, 10):
        column = [s[i] for s in samples]
        mx, my = sum(sizes) / 8, sum(column) / 8
        spread = math.sqrt(sum((x - mx) ** 2 for x in sizes) * sum((y - my) ** 2 for y in column))
        out.append(sum((x - mx) * (y - my) for x, y in zip(sizes, column)) / spread if spread else 0.0)
    return out + [sum(printable) / len(printable), min(printable), max(printable)]


class Index:
    """Training formats without any whose layout, names ignored, is in `excluded`."""

    def __init__(self, training: Path, excluded: set[str], key):
        self.rows = []
        for folder in folders(training):
            ksy = (folder / "spec.ksy").read_text()
            if key(ksy) not in excluded:
                samples = sample_bytes(folder)
                self.rows.append({"format": folder.name, "ksy": ksy, "samples": samples, "features": features(samples)})
        columns = list(zip(*(r["features"] for r in self.rows)))
        self.mean = [sum(c) / len(c) for c in columns]
        self.scale = [math.sqrt(sum((x - m) ** 2 for x in c) / len(c)) or 1.0 for c, m in zip(columns, self.mean)]

    def nearest(self, samples: list[bytes], k: int = K) -> list[dict]:
        mine = features(samples)

        def distance(row: dict) -> float:
            return sum(((a - b) / s) ** 2 for a, b, s in zip(mine, row["features"], self.scale))

        return sorted(self.rows, key=lambda r: (distance(r), r["format"]))[:k]

    def random(self, format_id: str, k: int = K) -> list[dict]:
        return Random(f"{SEED}:{format_id}").sample(self.rows, k)


def example_text(row: dict) -> str:
    shown = sorted(row["samples"], key=len)[:SHOWN]
    files = "\n\n".join(f"File {i} ({len(d)} bytes)\n{hexdump(d, 'xxd')}" for i, d in enumerate(shown, 1))
    summary = masks(row["samples"])
    return f"{files}\n\n{summary}\n\nIts grammar:\n```yaml\n{row['ksy']}```"


def messages(samples: list[bytes], examples: list[dict]) -> list[dict]:
    """The frozen prompt, with solved examples in front of the task when there are any."""
    base = build_messages(samples, "xxd", PROMPTS[PILOT_PROMPT])
    if examples:
        blocks = "\n\n".join(f"Solved example {i}, from another format:\n{example_text(e)}" for i, e in enumerate(examples, 1))
        base[1]["content"] = (f"Here are {len(examples)} solved examples. They are other formats, so the answer for the new samples may differ from all of "
                              f"them.\n\n{blocks}\n\nEnd of the examples. The task:\n\n{base[1]['content']}")
    return base


def plan(formats: Path, training: Path, excluded: set[str], key) -> list[dict]:
    """For every test format: its files and the examples each arm shows."""
    index, out = Index(training, excluded, key), []
    for folder in folders(formats):
        samples = sample_bytes(folder)
        out.append({"format": folder.name, "samples": samples, "none": [], "random": index.random(folder.name),
                    "retrieved": index.nearest(samples)})
    return out


def family_hits(rows: list[dict], training: Path, formats: Path) -> dict:
    """How often a shown example is of the right family. A check on retrieval, not a score."""
    kind = {f.name: json.loads((f / "idioms.json").read_text())["idioms"][0] for f in folders(training)}
    want = {f.name: json.loads((f / "idioms.json").read_text())["idioms"][0] for f in folders(formats)}
    count = Counter()
    for row in rows:
        for arm in ("random", "retrieved"):
            count[arm] += sum(kind[e["format"]] == want[row["format"]] for e in row[arm])
    return {arm: count[arm] / (K * len(rows)) for arm in ("random", "retrieved")}
