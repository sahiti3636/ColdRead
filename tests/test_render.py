from random import Random

import pytest

from coldread.generate import generate_all
from coldread.render import (ascii_runs, build_messages, hexdump, run_length_encode, variance_mask,
                             window_entropies)


def expand(text, n, from_end):
    """Rebuild a mask from its run-length text, independently of the encoder."""
    mask = [None] * n
    for run in text.removeprefix("bytes ").split(", "):
        where, kind = run.rsplit(" ", 1)
        ends = where.split("..") if from_end else where.split("-")
        first, last = int(ends[0]), int(ends[-1])
        for offset in range(first, last + 1):
            index = -offset - 1 if from_end else offset
            assert mask[index] is None
            mask[index] = kind == "varying"
    return mask


@pytest.mark.parametrize("from_end", [False, True])
def test_masks_match_a_byte_by_byte_check(tmp_path, from_end):
    generate_all(tmp_path)
    for folder in tmp_path.iterdir():
        samples = [p.read_bytes() for p in sorted((folder / "samples").iterdir())]
        shortest = min(map(len, samples))
        truth = []
        for i in range(shortest):
            seen = {s[len(s) - 1 - i] if from_end else s[i] for s in samples}
            truth.append(len(seen) != 1)
        mask = variance_mask(samples, from_end)
        assert mask == truth
        assert expand(run_length_encode(mask, from_end), shortest, from_end) == truth


def test_run_length_text():
    assert run_length_encode([False, False, True, False]) == "bytes 0-1 constant, 2 varying, 3 constant"
    assert run_length_encode([True, False, False], True) == "bytes -1 varying, -3..-2 constant"


def test_xxd_matches_known_layout():
    data = b"ABCD\x00\x01\xff" + b"z" * 10
    assert hexdump(data, "xxd") == (
        "00000000: 4142 4344 0001 ff7a 7a7a 7a7a 7a7a 7a7a  ABCD...zzzzzzzzz\n"
        "00000010: 7a" + " " * 37 + "  z")


def test_compact_round_trips():
    data = bytes(Random(0).randrange(256) for _ in range(100))
    assert bytes.fromhex(hexdump(data, "compact")) == data


def test_statistics():
    assert window_entropies(bytes(16)) == [0] and window_entropies(bytes(range(16))) == [4]
    assert ascii_runs(b"ab\0abcd\0" + b"x" * 40) == [1, 1, 0, 0, 1]


def test_variants_differ_only_in_the_dump(tmp_path):
    samples = [bytes([i]) * 70 for i in range(8)]
    a, b = (build_messages(samples, v)[1]["content"] for v in ("xxd", "compact"))
    for i, s in enumerate(samples):
        a = a.replace(hexdump(s, "xxd"), f"<{i}>")
        b = b.replace(hexdump(s, "compact"), f"<{i}>")
    assert a == b


def test_cheat_sheet_is_valid_yaml_that_compiles(tmp_path):
    import shutil

    from coldread.compile import KSC, compile_ksy
    from coldread.render import CHEAT_SHEET

    if not shutil.which(KSC):
        pytest.skip("needs ksc")
    result = compile_ksy(CHEAT_SHEET.split("\n", 1)[1], tmp_path / "out")
    assert result.ok, result.stderr


def test_original_prompt_is_unchanged():
    """Run 1's prompt must stay reproducible: this is the hash of what version 4 sent."""
    import hashlib

    samples = [bytes([i]) * 70 for i in range(8)]
    text = build_messages(samples, "xxd")[1]["content"]
    assert hashlib.sha256(text.encode()).hexdigest() == "69de9c4b164ba5e85f46492d80a8bcb04a674a2ccfc286f5196eab5d7bff1203"


def test_worked_example_parses_its_own_bytes(tmp_path):
    import shutil
    import sys

    from coldread.compile import KSC, compile_ksy
    from coldread.prompts import EXAMPLE_BYTES, EXAMPLE_KSY, copied
    from coldread.score import leaves

    assert copied(EXAMPLE_KSY) and not copied("meta:\n  id: x\nseq:\n  - id: magic\n    size: 4\n")
    if not shutil.which(KSC) or sys.platform != "linux":
        pytest.skip("needs ksc on Linux")
    compiled = compile_ksy(EXAMPLE_KSY, tmp_path / "out")
    assert compiled.ok, compiled.stderr
    (tmp_path / "x.bin").write_bytes(EXAMPLE_BYTES)
    parsed = leaves(compiled.module_path, tmp_path / "x.bin")
    assert [tuple(s) for s in parsed.value] == [
        (0, 2, 2022), (2, 1, 11), (3, 1, 30), (4, 2, 0x14d2), (6, 2, 0xf3a8 - 65536), (8, 2, None)]


def test_guide_goes_where_it_is_meant_to():
    from coldread.prompts import CANDIDATES, PROMPTS

    samples = [bytes([i]) * 70 for i in range(8)]
    for name in CANDIDATES:
        text = build_messages(samples, "xxd", PROMPTS[name])[1]["content"]
        assert (text.index("How to write a .ksy") > text.index("Sample 8")) == name.endswith("_after")
        assert "if: a > 3" not in text and "None" not in text


def test_rerun_prompt_is_frozen():
    import hashlib

    from coldread.prompts import PILOT_PROMPT, PROMPTS

    before, after = PROMPTS[PILOT_PROMPT]  # run 2
    assert before is None and hashlib.sha256(after.encode()).hexdigest() == (
        "e37977b06e308cc05a7439cebe004dade755a78b7c46a0072f6413e0969d4438")


def test_probe_prompts_differ_from_run_2_only_in_the_reply_instruction():
    from coldread.prompts import CLOSING, PROMPTS, REASONING_CANDIDATES

    samples = [bytes([i]) * 70 for i in range(8)]
    old = build_messages(samples, "xxd", PROMPTS["example_after"])[1]["content"]
    shared = old[old.index("Sample 1"):old.index(CLOSING)]
    for name in REASONING_CANDIDATES:
        new = build_messages(samples, "xxd", PROMPTS[name])[1]["content"]
        assert shared in new and "nothing else" not in new and new.count("Only the code block is graded.") == 2


def test_probe_prompt_is_frozen():
    import hashlib

    from coldread.prompts import PROBE_PROMPT, PROMPTS

    before, after, task = PROMPTS[PROBE_PROMPT]
    assert before is None and hashlib.sha256((task + after).encode()).hexdigest() == (
        "8beecc2732aa815bdb43673fbf4ef8f2714a36c7c378c4939bf41a2e5deb446b")
