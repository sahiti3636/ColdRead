"""Drive the pilot with scripted stand-ins for the model."""

import json
import sys
import time

import pytest

from coldread.generate import generate_all
from coldread.pilot import Generation, extract_ksy, run_pilot, summarise

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")


def test_extract_ksy():
    assert extract_ksy("Sure:\n```yaml\nmeta: 1\n```\nDone\n```\nother\n```") == "meta: 1\n"
    assert extract_ksy("```\nmeta: 1\n") == "meta: 1\n"  # cut off before the closing fence
    assert extract_ksy("meta: 1") == "meta: 1\n"
    scratch = "Let me analyze:\n```\n00 01 02\n```\nSo:\n"
    assert extract_ksy(scratch + "```yaml\nmeta:\n  id: foo\n```") == "meta:\n  id: foo\n"
    assert extract_ksy(scratch + "```\nmeta:\n  id: foo\n```") == "meta:\n  id: foo\n"
    assert extract_ksy("~~~yaml\nmeta: 1\n~~~") == "meta: 1\n"
    assert extract_ksy("```yaml meta: {id: a}```") == "meta: {id: a}\n"
    assert extract_ksy("```python\nx = 1\n```") == "x = 1\n"


class Scripted:
    """Answers from a list, one per call, recording what it was asked."""

    def __init__(self, answer):
        self.answer, self.seen = answer, []

    def generate(self, messages):
        self.seen.append(messages)
        text, truncated = self.answer(messages)
        return Generation(text, 100 + len(self.seen), 10, truncated, 0.0)


@pytest.fixture
def two_formats(tmp_path):
    import shutil

    generate_all(tmp_path / "all")
    for name in ("fmt_0004", "fmt_0017"):
        shutil.copytree(tmp_path / "all" / name, tmp_path / "formats" / name)
    return tmp_path / "formats"


@linux_only
def test_broken_then_repaired(two_formats, tmp_path):
    truth = {(f / "samples/sample_00.bin").read_bytes()[:4].hex(" "): (f / "spec.ksy").read_text()
             for f in two_formats.iterdir()}

    def answer(messages):
        if len(messages) == 2:
            return "```yaml\nmeta: {id: x}\nseq: [{id: a, type: nope}]\n```", False
        prompt = messages[1]["content"]
        spec = next(s for magic, s in truth.items()
                    if f"\n{magic} " in prompt or f": {magic[:2]}{magic[3:5]} {magic[6:8]}{magic[9:]} " in prompt)
        return f"```yaml\n{spec}```", False

    model = Scripted(answer)
    runs = run_pilot(model, two_formats, tmp_path / "runs.jsonl")
    assert [len(m) for m in model.seen] == [2] * 4 + [4] * 4  # all first attempts, then repairs
    repair = model.seen[-1][-1]["content"]
    assert "nope" in repair and "/tmp" not in repair
    summary = summarise(runs)
    for v in summary["variants"].values():
        assert v["pass@1"]["earned"]["f1"] == 0 and v["pass@1"]["failures"] == {"compile_error": 2}
        assert v["pass@3"]["earned"]["f1"] == 1.0 and v["pass@3"]["multi_file_parse_rate"] == 1.0
    assert not summary["gate1"]["passed"]
    assert len((tmp_path / "runs.jsonl").read_text().splitlines()) == 8


@linux_only
def test_truncated_answer_scores_zero_even_if_it_compiles(two_formats, tmp_path):
    model = Scripted(lambda m: ("```yaml\nmeta: {id: x}\nseq: [{id: a, size-eos: true}]\n", True))
    runs = run_pilot(model, two_formats, tmp_path / "runs.jsonl")
    assert len(model.seen) == 4  # it compiled, so no repair turn
    for a in (r["attempts"][0] for r in runs):
        assert a["failure"] == "truncated" and a["compiled"] and a["scores"]["all"]["f1"] == 0
    first = summarise(runs)["variants"]["xxd"]["pass@1"]
    assert (first["compilation_rate"], first["truncation_rate"], first["truncated_but_compiled"]) == (1, 1, 2)


@linux_only
def test_truncated_and_broken_is_counted_in_both_rates(two_formats, tmp_path):
    runs = run_pilot(Scripted(lambda m: ("```yaml\nmeta: {id: x", True)), two_formats, tmp_path / "runs.jsonl")
    first = summarise(runs)["variants"]["xxd"]["pass@1"]
    assert (first["compilation_rate"], first["truncation_rate"], first["truncated_but_compiled"]) == (0, 1, 0)
    assert runs[0]["attempts"][0]["failure_before_truncation"] == "compile_error"


@linux_only
def test_no_repairs_after_the_deadline(two_formats, tmp_path):
    model = Scripted(lambda m: ("nonsense", False))
    runs = run_pilot(model, two_formats, tmp_path / "runs.jsonl", deadline=time.monotonic())
    assert len(model.seen) == 4 and all(r["repairs_cut_short"] for r in runs)
    json.dumps(summarise(runs))


@linux_only
def test_one_crash_does_not_end_the_run(two_formats, tmp_path):
    calls = []

    def answer(messages):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("no kernel available")
        return "```yaml\nmeta: {id: x}\nseq: [{id: a, size-eos: true}]\n```", False

    runs = run_pilot(Scripted(answer), two_formats, tmp_path / "runs.jsonl")
    failures = [r["attempts"][0]["failure"] for r in runs]
    assert failures == [None, "harness_error", None, None] and len(calls) == 4
    assert "no kernel available" in runs[1]["attempts"][0]["traceback"]
    assert summarise(runs)["harness_errors"] == 1
    with pytest.raises(FileExistsError):
        run_pilot(Scripted(answer), two_formats, tmp_path / "runs.jsonl")


@linux_only
def test_develop_compares_prompts_without_repairs(two_formats, tmp_path):
    from coldread.pilot import develop
    from coldread.prompts import CANDIDATES, EXAMPLE_KSY

    model = Scripted(lambda m: (EXAMPLE_KSY if "buoy_log" in m[1]["content"] else "nonsense", False))
    table = develop(model, two_formats, tmp_path)
    assert list(table) == list(CANDIDATES) and len(model.seen) == 4 * len(CANDIDATES)
    assert table["example_after"]["variants"]["xxd"]["copied_from_prompt"] == 2
    assert table["rules_after"]["variants"]["xxd"]["copied_from_prompt"] == 0


def test_only_the_final_block_of_a_reasoned_answer_counts():
    from coldread.pilot import extract_final_ksy

    grammar = "meta:\n  id: b\n"
    text = f"Analysis\n```\n00 01\n```\nmaybe\n```yaml\nmeta:\n  id: a\n```\nso\n```yaml\n{grammar}```\nDone"
    assert extract_final_ksy(text) == grammar
    assert extract_final_ksy(f"Analysis\n```\n{grammar}```") == grammar
    assert extract_final_ksy("Analysis: meta: seq: but no block") == ""
    assert extract_final_ksy("```\n00 01\n```") == ""
    assert extract_final_ksy("x\n```yaml\nmeta:\n  id: b") == grammar  # cut off mid-block


@linux_only
def test_reasoned_answers_are_scored_from_the_block(two_formats, tmp_path):
    spec = "```yaml\nmeta: {id: x}\nseq: [{id: a, size-eos: true}]\n```"
    model = Scripted(lambda m: ("just talk" if len(model.seen) == 1 else "Bytes 0-3 are fixed.\n" + spec, False))
    runs = run_pilot(model, two_formats, tmp_path / "r.jsonl", prompt="reason_free", variants=("xxd",))
    assert [r["attempts"][0]["failure"] for r in runs] == ["no_grammar", None]
    assert len(model.seen) == 2  # one layout, and no repair without a compiler error
    assert "nothing else" not in model.seen[0][1]["content"]
    assert list(summarise(runs)["variants"]) == ["xxd"]


@linux_only
def test_an_arm_that_copies_its_prompt_gets_no_score(two_formats, tmp_path):
    from coldread.prompts import EXAMPLE_KSY

    runs = run_pilot(Scripted(lambda m: (EXAMPLE_KSY, False)), two_formats, tmp_path / "r.jsonl")
    summary = summarise(runs)
    assert not summary["copy_gate"]["passed"] and summary["gate1"]["earned_f1"] is None
    assert summary["variants"]["xxd"]["pass@1"]["earned"] is None
    json.dumps(summary)


def test_every_prompt_showing_a_grammar_has_copy_marks():
    from coldread.prompts import COPY_MARKS, PROMPTS

    for name, guide in PROMPTS.items():
        shown = "\n".join(filter(None, guide[:2]))
        if "seq:\n" in shown:
            assert any(all(m in shown for m in marks) for marks in COPY_MARKS.values()), name


def test_enumeration_counts_numbered_runs_only():
    from coldread.pilot import longest_enumeration

    assert longest_enumeration("".join(f"  - id: f{i}\n    type: u1\n" for i in range(9))) == 9
    assert longest_enumeration("  - id: magic\n    size: 4\n  - id: x1\n    type: u1\n") == 1


def test_byte_listing_is_caught_in_the_generators_own_style():
    from coldread.pilot import lists_bytes, longest_enumeration

    flow = "seq:\n" + "".join(f"  - {{id: byte_{i}, type: u1}}\n" for i in range(9))
    assert longest_enumeration(flow) == 9 and lists_bytes(flow)
    assert lists_bytes("seq:\n  - {id: all, type: u1, repeat: eos}\n")
    assert lists_bytes("seq:\n  - id: all\n    type: u1\n    repeat: eos\n")
    assert not lists_bytes("seq:\n  - {id: n, type: u1}\n  - {id: r, type: record, repeat: expr, repeat-expr: n}\n")


def test_training_set_is_balanced_and_overlap_is_refused(tmp_path):
    from coldread.train_data import check_training_set

    generate_all(tmp_path / "scored")
    generate_all(tmp_path / "train", 555001, 4, "train")
    assert check_training_set(tmp_path / "train", tmp_path / "scored")["answers_flagged"] == []
    generate_all(tmp_path / "copy", prefix="fmt")
    with pytest.raises(RuntimeError, match="unusable"):
        check_training_set(tmp_path / "copy", tmp_path / "scored")


def test_varied_ground_truth_scores_1_and_is_never_flagged(tmp_path):
    from coldread import VARIED_FORMATS_SHA256, VARIED_PREFIX, VARIED_SEED
    from coldread.generate import tree_hash
    from coldread.pilot import lists_bytes
    from coldread.score import score_grammar

    generate_all(tmp_path, VARIED_SEED, 4, VARIED_PREFIX, True)
    assert tree_hash(tmp_path) == VARIED_FORMATS_SHA256
    for folder in sorted(tmp_path.iterdir()):
        ksy = (folder / "spec.ksy").read_text()
        manifest = json.loads((folder / "manifest.json").read_text())
        result = score_grammar(ksy, manifest, {p.stem: p for p in (folder / "samples").iterdir()})
        assert result["scores"]["earned"]["f1"] == 1.0 and not lists_bytes(ksy)
