"""Turn a format's sample files into a prompt. Takes raw bytes only, so no ground truth can leak in."""

import math
from collections import Counter

VARIANTS = ("xxd", "compact")
ROW = 16
RUN_BUCKETS = ((1, 3), (4, 7), (8, 15), (16, 31), (32, None))

CHEAT_SHEET = """\
Kaitai Struct (.ksy) quick reference. A .ksy file is YAML.
meta:
  id: my_format            # lowercase name, required
  endian: le               # le or be, the default for multi-byte integers
seq:                       # fields in file order
  - id: a
    type: u1               # unsigned integers: u1 u2 u4 u8, signed: s1 s2 s4 s8
  - id: b
    contents: [0x01, 0x02] # fixed bytes
  - id: c
    size: 10               # raw bytes; size may be an expression such as a * 2
  - id: d
    type: str
    size: a
    encoding: ASCII
  - id: e
    type: point            # a type defined under `types`
    repeat: expr           # repeat a set number of times
    repeat-expr: a
  - id: f
    type: point
    repeat: eos            # repeat until the end of the file
  - id: g
    size-eos: true         # all remaining bytes
  - id: h
    type: u2
    if: a > 3              # optional field
types:
  point:
    seq:
      - id: x
        type: s2
      - id: y
        type: s2"""

SYSTEM = "You are an expert in reverse engineering binary file formats."

TASK = """\
Below are 8 sample files that all share one unknown binary format. Work out its structure and \
write a Kaitai Struct grammar that parses every sample from the first byte to the last.

Describe each field separately, with its exact position and size. Do not cover structure you can \
identify with one large block of raw bytes.

Reply with one complete .ksy grammar in a single ```yaml code block and nothing else."""


def variance_mask(samples: list[bytes], from_end: bool = False) -> list[bool]:
    """True where a byte differs between samples, up to the shortest sample's length.

    Entry 0 is the first byte, or the last byte when `from_end` is set.
    """
    aligned = [s[::-1] for s in samples] if from_end else samples
    return [len(set(column)) > 1 for column in zip(*aligned)]


def run_length_encode(mask: list[bool], from_end: bool = False) -> str:
    runs, start = [], 0
    for i in range(1, len(mask) + 1):
        if i == len(mask) or mask[i] != mask[start]:
            first, last = (-i, -start - 1) if from_end else (start, i - 1)
            where = str(first) if first == last else f"{first}..{last}" if from_end else f"{first}-{last}"
            runs.append(f"{where} {'varying' if mask[start] else 'constant'}")
            start = i
    return "bytes " + ", ".join(runs)


def hexdump(data: bytes, variant: str) -> str:
    rows = []
    for offset in range(0, len(data), ROW):
        row = data[offset:offset + ROW]
        if variant == "compact":
            rows.append(row.hex(" "))
        elif variant == "xxd":
            text = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
            rows.append(f"{offset:08x}: {row.hex(' ', -2):<39}  {text}")
        else:
            raise ValueError(f"unknown variant {variant!r}")
    return "\n".join(rows)


def window_entropies(data: bytes) -> list[float]:
    """Shannon entropy in bits per byte of each 16-byte window; a full window's maximum is 4."""
    result = []
    for i in range(0, len(data), ROW):
        window = data[i:i + ROW]
        result.append(sum(n / len(window) * math.log2(len(window) / n) for n in Counter(window).values()))
    return result


def ascii_runs(data: bytes) -> list[int]:
    """How many runs of printable ASCII fall in each length bucket."""
    counts, run = [0] * len(RUN_BUCKETS), 0
    for byte in data + b"\0":
        if 32 <= byte < 127:
            run += 1
        elif run:
            counts[next(i for i, (_, high) in enumerate(RUN_BUCKETS) if high is None or run <= high)] += 1
            run = 0
    return counts


def statistics(samples: list[bytes]) -> str:
    buckets = " ".join(f"{low}-{high}" if high else f"{low}+" for low, high in RUN_BUCKETS)
    lines = [f"Per sample: null-byte ratio | printable ASCII runs by length ({buckets}) | "
             "entropy of each 16-byte window in bits (max 4)"]
    for i, data in enumerate(samples, 1):
        runs = " ".join(map(str, ascii_runs(data)))
        entropy = " ".join(f"{e:.1f}" for e in window_entropies(data))
        lines.append(f"{i}: {data.count(0) / len(data):.2f} | {runs} | {entropy}")
    return "\n".join(lines)


def masks(samples: list[bytes]) -> str:
    return (
        "Which bytes are constant or varying across the 8 samples. These compare bytes at the same "
        "offset, so they stop being meaningful after the first variable-length field.\n"
        f"Aligned from the start: {run_length_encode(variance_mask(samples))}\n"
        f"Aligned from the end (-1 is the last byte): "
        f"{run_length_encode(variance_mask(samples, True), True)}")


def build_messages(samples: list[bytes], variant: str, guide: tuple = (CHEAT_SHEET, None)) -> list[dict]:
    """`guide` is the syntax help before the samples, the text after them and, optionally, another task text."""
    before, after, task = (*guide, TASK)[:3]
    dumps = "\n\n".join(f"Sample {i} ({len(data)} bytes)\n{hexdump(data, variant)}"
                        for i, data in enumerate(samples, 1))
    user = "\n\n".join(filter(None, [task, before, dumps, masks(samples), statistics(samples), after]))
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
