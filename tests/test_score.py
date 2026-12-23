import sys

import pytest

from coldread.compile import compile_ksy
from coldread.score import leaf_spans, leaves, score_grammar, score_spans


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


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
@pytest.mark.parametrize("body, expected", [
    ("[{id: a, type: u1, repeat: expr, repeat-expr: 6}]", [[0, 6]]),
    ("[{id: a, size: 6}]", [[0, 6]]),
    ("[{id: a, type: one, repeat: eos}]\ntypes: {one: {seq: [{id: x, type: u1}]}}", [[0, 6]]),
    ("[{id: a, type: w, repeat: eos}]\ntypes: {w: {seq: [{id: o, type: one}]}, one: {seq: [{id: x, type: u1}]}}",
     [[0, 6]]),
    ("[{id: a, type: two, repeat: eos}]\ntypes: {two: {seq: [{id: x, type: u1}, {id: y, type: u1}]}}",
     [[i, 1] for i in range(6)]),
    ("[{id: a, type: u2le, repeat: eos}]", [[0, 2], [2, 2], [4, 2]]),
    ("[{id: a, type: r, repeat: eos}]\ntypes: {r: {seq: [{id: x, type: u1, repeat: expr, repeat-expr: 3}]}}",
     [[0, 3], [3, 3]]),
])
def test_only_repeats_wider_than_a_byte_claim_structure(tmp_path, body, expected):
    compiled = compile_ksy(f"meta: {{id: g}}\nseq: {body}\n", tmp_path / "p")
    assert compiled.ok, compiled.stderr
    (tmp_path / "s.bin").write_bytes(bytes(6))
    assert leaf_spans(compiled.module_path, tmp_path / "s.bin").value == expected


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_failures_name_the_field_and_time(tmp_path):
    ksy = """
meta: {id: g, endian: le}
seq: [{id: head, type: u1}, {id: recs, type: rec, repeat: expr, repeat-expr: 3}]
types: {rec: {seq: [{id: n, type: u1}, {id: body, size: n}]}}
"""
    (tmp_path / "s.bin").write_bytes(bytes([9, 1, 0, 200, 0]))
    result = leaves(compile_ksy(ksy, tmp_path / "p").module_path, tmp_path / "s.bin")
    assert (result.status, result.where) == ("eof", "recs[1]/body") and result.seconds > 0


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_decoded_buffers_do_not_leak_offsets(tmp_path):
    import zlib

    packed = zlib.compress(bytes(50))
    body = "types: {t: {seq: [{id: x, size: 1}, {id: y, size-eos: true}]}}\n"
    for name, process, data, expected in [
        ("z", "zlib", packed, [[0, 1], [1, len(packed)]]),  # length changes: one opaque leaf
        ("x", "xor(1)", bytes(9), [[0, 1], [1, 1], [2, 8]]),  # length kept: positions still hold
    ]:
        ksy = (f"meta: {{id: g}}\nseq: [{{id: h, size: 1}}, {{id: a, size: {len(data)}, "
               f"process: {process}, type: t}}]\n{body}")
        compiled = compile_ksy(ksy, tmp_path / name)
        assert compiled.ok, compiled.stderr
        (tmp_path / "s.bin").write_bytes(b"\0" + data)
        assert leaf_spans(compiled.module_path, tmp_path / "s.bin").value == expected
