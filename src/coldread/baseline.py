"""Four scripted grammars that understand nothing about a format: the floor for every score.

They are rescored with every run and reported beside the model's results.
"""

_HEADER = "meta: {{id: {id}, endian: le}}\nseq:\n  - {{id: magic, size: 4}}\n  - {{id: file_len, type: u2}}\n"
MAX_BODY = 394  # the largest sample, 400 bytes, less magic and file length

# The three giveaway fields and nothing else.
TRIVIAL = _HEADER.format(id="trivial") + "  - {id: rest, size-eos: true}\n"

# Every remaining byte as a repeated u1. Scored as one raw block, because that is all it claims.
BYTE_SLICER = _HEADER.format(id="byte_slicer") + "  - {id: bytes, type: u1, repeat: eos}\n"

# Every remaining byte as its own named u1. No repeat, so the raw-block rule does not apply; where all
# true fields are one byte wide its spans are identical to the correct answer's.
ENUMERATED_U1 = _HEADER.format(id="enumerated_u1") + "".join(
    f"  - {{id: b{i}, type: u1, if: not _io.eof}}\n" for i in range(MAX_BODY))

# What the model wrote most often in run 2: a familiar header, whatever the bytes say.
BLIND_TEMPLATE = """meta: {id: blind_template, endian: le}
seq:
  - {id: magic, size: 4}
  - {id: version, type: u1}
  - {id: flags, type: u1}
  - {id: data, size-eos: true}
"""

BASELINES = {"trivial": TRIVIAL, "byte_slicer": BYTE_SLICER, "enumerated_u1": ENUMERATED_U1,
             "blind_template": BLIND_TEMPLATE}


def enumerated_prefix(n: int) -> str:
    """The first `n` bytes after the header as named u1 fields, then one raw block."""
    return (_HEADER.format(id="enumerated_prefix")
            + "".join(f"  - {{id: b{i}, type: u1}}\n" for i in range(n)) + "  - {id: rest, size-eos: true}\n")


def expected_trivial_f1(canonical: list[dict]) -> float:
    """The trivial baseline emits 3 spans and matches 2, against n true leaves (brief 7.2)."""
    return 4 / (len(canonical) + 3)
