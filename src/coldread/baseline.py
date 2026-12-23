"""Scripted grammars that understand nothing about a format."""

# The brief's trivial baseline: the three giveaway fields and nothing else.
TRIVIAL = """\
meta: {id: trivial, endian: le}
seq:
  - {id: magic, size: 4}
  - {id: file_len, type: u2}
  - {id: rest, size-eos: true}
"""

# Every byte is its own field. Shows how much of a score one-byte fields give away for free.
ALL_BYTES = """\
meta: {id: all_bytes}
seq:
  - {id: bytes, type: u1, repeat: eos}
"""

# The same, after the two giveaways any script can find.
HEADER_THEN_BYTES = """\
meta: {id: header_then_bytes, endian: le}
seq:
  - {id: magic, size: 4}
  - {id: file_len, type: u2}
  - {id: bytes, type: u1, repeat: eos}
"""

BASELINES = {"trivial": TRIVIAL, "all_bytes": ALL_BYTES, "header_then_bytes": HEADER_THEN_BYTES}


def expected_trivial_f1(canonical: list[dict]) -> float:
    """The trivial baseline emits 3 spans and matches 2, against n true leaves (brief 7.2)."""
    return 4 / (len(canonical) + 3)
