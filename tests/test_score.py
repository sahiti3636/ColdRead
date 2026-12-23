import sys

import pytest

from coldread.score import score_grammar, score_spans


def leaf(offset, length, giveaway=False, ambiguous=False):
    return {"offset": offset, "length": length, "is_giveaway": giveaway, "internally_ambiguous": ambiguous}


TRUTH = [leaf(0, 4, giveaway=True), leaf(4, 2, giveaway=True), leaf(6, 1), leaf(7, 3, ambiguous=True),
         leaf(10, 90, giveaway=True)]


def test_perfect_answer():
    scores = score_spans(TRUTH, [(0, 4), (4, 2), (6, 1), (7, 3), (10, 90)])
    assert scores["all"]["f1"] == scores["earned"]["f1"] == 1.0


def test_splitting_an_ambiguous_span_is_forgiven_but_an_anchored_one_is_not():
    assert score_spans(TRUTH, [(0, 4), (4, 2), (6, 1), (7, 2), (9, 1), (10, 90)])["all"]["f1"] == 1.0
    split = score_spans(TRUTH, [(0, 4), (4, 1), (5, 1), (6, 1), (7, 3), (10, 90)])
    assert split["all"]["recall"] == 4 / 5 and split["all"]["precision"] == 4 / 6
    assert split["earned"]["recall"] == 1.0 and split["earned"]["precision"] == 2 / 4


def test_trivial_answer_earns_exactly_zero():
    scores = score_spans(TRUTH, [(0, 4), (4, 2), (6, 94)])
    assert scores["all"]["f1"] == 4 / (5 + 3)
    assert scores["earned"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_no_predictions_score_zero():
    assert score_spans(TRUTH, [])["earned"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_enum_cardinality_never_exceeds_the_small_set_limit(tmp_path):
    """Condition 3 stops firing above 4 distinct values, which would silently merge boundaries."""
    import json

    from coldread.determinability import SMALL_SET
    from coldread.generate import generate_all

    generate_all(tmp_path, seed=7)
    checked = 0
    for folder in tmp_path.iterdir():
        manifest = json.loads((folder / "manifest.json").read_text())
        for field in manifest["fields"]:
            if field["id"] in ("kind", "flags", "tag", "status"):
                data = {n: (folder / "samples" / f"{n}.bin").read_bytes() for n in field["spans"]}
                values = {data[n][o:o + size] for n, spans in field["spans"].items() for o, size in spans}
                assert len(values) <= SMALL_SET
                checked += 1
    assert checked >= 12


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_one_failing_sample_zeroes_the_whole_grammar(tmp_path):
    ksy = "meta: {id: g}\nseq:\n  - {id: a, size: 4}\n  - {id: b, size: 6}\n"
    (tmp_path / "long.bin").write_bytes(bytes(10))
    (tmp_path / "short.bin").write_bytes(bytes(9))
    manifest = {"canonical_spans": {n: [leaf(0, 4), leaf(4, 6)] for n in ("long", "short")}}
    good = score_grammar(ksy, manifest, {"long": tmp_path / "long.bin"})
    assert good["scores"]["earned"]["f1"] == 1.0
    both = score_grammar(ksy, manifest, {n: tmp_path / f"{n}.bin" for n in ("long", "short")})
    assert both["failure"] == "eof" and not both["parsed_all"] and both["scores"]["earned"]["f1"] == 0.0
    broken = score_grammar("not: a grammar", manifest, {"long": tmp_path / "long.bin"})
    assert broken["failure"] == "compile_error" and broken["compiler_stderr"]
