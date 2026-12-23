"""Every wording of the Kaitai Struct guide shown to the model. Run 1 used `original`.

The others were written after run 1, where answers copied the original's invented fields. They state
the syntax in sentences, so there is no grammar to mistake for a template. Two of them add a worked
example that includes its own input bytes and shares no idiom with the benchmark.
"""

from coldread.render import CHEAT_SHEET, TASK

RULES = """\
How to write a .ksy grammar (Kaitai Struct, a YAML format):
- The only top-level keys are `meta`, `seq` and, when needed, `types`.
- `meta` comes first. Nested inside it are `id`, a lowercase name for the format, and `endian`, either le or be. \
Neither is ever a top-level key.
- `seq` lists the fields in file order. Each list item begins with `id`, a unique lowercase name.
- For an integer, set `type` to u1, u2, u4 or u8 (unsigned) or s1, s2, s4 or s8 (signed). The digit is the size in bytes.
- For raw bytes, set `size` and leave `type` out. There is no type named bytes.
- For text, set `type` to str and also set `size` and `encoding`.
- For bytes that are the same in every file, set `contents` to those bytes, copied from the samples.
- `size` takes a number, the name of an earlier field, or arithmetic on earlier fields.
- To take all bytes left in the file, set `size-eos` to true instead of giving `size`.
- To repeat a field a known number of times, set `repeat` to expr and `repeat-expr` to a number or an earlier field's \
name. To repeat it until the end of the file, set `repeat` to eos.
- To group several fields into a record, define the record under `types`: its name, and nested inside that its own \
`seq`. Then use that name as a field's `type`."""

EXAMPLE_BYTES = bytes.fromhex("07e60b1e14d2f3a8f5fa")

EXAMPLE_KSY = """\
meta:
  id: buoy_log
  endian: be
seq:
  - id: year
    type: u2
  - id: month
    type: u1
  - id: day
    type: u1
  - id: position
    type: coordinates
  - id: end_mark
    contents: [0xf5, 0xfa]
types:
  coordinates:
    seq:
      - id: latitude
        type: s2
      - id: longitude
        type: s2"""

EXAMPLE = f"""\
Example of the notation, for a different and unrelated format. A 10-byte file holds
{EXAMPLE_BYTES.hex(" ")}
which is the year 2022, the month 11, the day 30, a latitude, a longitude and two fixed closing bytes. Its grammar is:
{EXAMPLE_KSY}
Nothing in this example applies to the samples: their fields, sizes and byte order must come from their own bytes."""

CLOSING = """\
Now write the grammar for the 8 samples above. Reply with one complete .ksy grammar in a single ```yaml code block \
and nothing else."""

# Reasoning probe. Identical to `example_after` except for the reply instruction, here and in the task text.
# The wordings say to analyse but not what to look for: a hint such as "check for lengths" would be a second change.
_ONLY = "Reply with one complete .ksy grammar in a single ```yaml code block and nothing else."
_REPLY = """\
Reply in two parts. First, your analysis in plain text. Then one complete .ksy grammar in a single ```yaml code block. \
Only the code block is graded."""
REASONING_TASK = TASK.replace(_ONLY, _REPLY)
_FREE = "Work out from the samples what each field is and how you can tell."
_BYTEWISE = """\
Go through the samples from the first byte onwards, comparing the same positions across samples. For each group of \
bytes, say what you observe and what field it implies."""
_BRIEF = f"{_FREE} Keep the analysis under 300 words."
_META = "The first line inside the code block is `meta:`."


def _reasoning(how: str, extra: str = "") -> tuple:
    closing = f"Now analyse the 8 samples above, then write their grammar. {how}\n{_REPLY}{extra and ' ' + extra}"
    return None, f"{RULES}\n\n{EXAMPLE}\n\n{closing}", REASONING_TASK


# name: (text placed before the samples, text placed after everything else[, task text])
PROMPTS = {
    "original": (CHEAT_SHEET, None),
    "rules_before": (RULES, None),
    "rules_after": (None, f"{RULES}\n\n{CLOSING}"),
    "example_before": (f"{RULES}\n\n{EXAMPLE}", None),
    "example_after": (None, f"{RULES}\n\n{EXAMPLE}\n\n{CLOSING}"),
    "reason_free": _reasoning(_FREE),
    "reason_bytewise": _reasoning(_BYTEWISE),
    "reason_brief": _reasoning(_BRIEF),
    "reason_free_meta": _reasoning(_FREE, _META),
}
CANDIDATES = ("rules_before", "rules_after", "example_before", "example_after")

# The prompt the scored rerun uses, chosen by the rule in results/rerun_notes.md. Frozen; do not edit.
PILOT_PROMPT = "example_after"

REASONING_CANDIDATES = ("reason_free", "reason_bytewise", "reason_brief", "reason_free_meta")
PROBE_PROMPT = "reason_free_meta"  # chosen by the rule in results/probe_notes.md. Frozen; do not edit.
PROBE_MAX_NEW_TOKENS = 3072

# Text that can only come from the prompt. Three or more in one answer counts as copying it.
# Every arm must list its own here: an arm that shows grammars without marks cannot be checked.
COPY_MARKS = {
    "original": ("contents: [0x01, 0x02]", "repeat-expr: a", "if: a > 3", "type: point"),
    "example": ("buoy_log", "id: year", "id: month", "id: day", "id: position", "coordinates", "id: latitude",
                "id: longitude", "end_mark", "[0xf5, 0xfa]"),
}


COPY_LIMIT = 0.05  # an arm with a larger share of copied first answers gets no reported score


def copied(ksy: str) -> bool:
    return any(sum(mark in ksy for mark in marks) >= 3 for marks in COPY_MARKS.values())
