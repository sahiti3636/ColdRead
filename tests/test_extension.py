import json
from pathlib import Path

import pytest

pytest.importorskip("yaml")
import coldread
from coldread.fewshot import Index, features, messages
from coldread.generate import generate_all, tree_hash
from coldread.hidden import canonical, correct_key, fresh_samples, originals
from coldread.schema import normal_form, references, structure_form
from coldread.score import score_grammar
from coldread.structure import links, parse_files, units
from coldread.train_data import _fingerprint, folders, sample_bytes
from coldread.wide import (NOCUE_SIZES, ORDERS, RESERVED, SETS, cells, group, layout_key, training_keys, write_set, write_training)

ARMS = ("base", "order", "width", "both", "payload")


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    base = tmp_path_factory.mktemp("extension")
    for name in SETS:
        write_set(base / name, name)
    for arm in ARMS:
        write_training(base / f"train_{arm}", arm)
    generate_all(base / "frozen")
    generate_all(base / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    return base


def test_every_set_is_the_committed_one(root):
    assert {p.name: tree_hash(p) for p in root.iterdir()} == coldread.EXTENSION_SHA256
    assert coldread.EXTENSION_SHA256["train_base"] == coldread.TRAIN_FORMATS_SHA256


def test_wide_layouts_are_distinct_and_new_even_without_names(root):
    keys = [layout_key((f / "spec.ksy").read_text()) for f in folders(root / "wide")]
    assert len(set(keys)) == len(keys) == 68 and not set(keys) & training_keys()


def test_nothing_is_shared_with_any_training_set(root):
    for arm in ARMS:
        train = _fingerprint(root / f"train_{arm}")
        for name in ("frozen", "varied", *SETS):
            test = _fingerprint(root / name)
            assert not any(train[k] & test[k] for k in train), (arm, name)


def test_training_arms_differ_only_as_planned(root):
    def combos(arm):
        out = set()
        for f in folders(root / f"train_{arm}"):
            text = (f / "spec.ksy").read_text()
            if "type: record" in text:
                names = [line.split("id: ")[1].split(",")[0] for line in text.split("record:")[-1].splitlines() if "id: " in line]
                width = int(text.split("id: reading, type: u")[1][0])
                out.add((next(k for k, v in ORDERS.items() if list(v) == names), width))
        return out

    for arm in ("base", "order", "width", "both"):
        assert combos(arm) == set(cells(arm)) and not combos(arm) & RESERVED
    base, order = ({f.name: (f / "spec.ksy").read_text() for f in folders(root / f"train_{a}")} for a in ("base", "order"))
    assert all(order[n] == base[n] for n in base if "type: record" not in base[n])
    payload = [(f / "spec.ksy").read_text() for f in folders(root / "train_payload")]
    assert sum("size: payload_size" in t for t in payload) == sum("id: payload_size" in t for t in payload) > 0


def test_payload_targets_still_parse_their_files(root):
    folder = next(f for f in folders(root / "train_payload") if "size: payload_size" in (f / "spec.ksy").read_text())
    paths = {p.stem: p for p in (folder / "samples").iterdir()}
    result = score_grammar((folder / "spec.ksy").read_text(), json.loads((folder / "manifest.json").read_text()), paths)
    assert result["scores"]["earned"]["f1"] == 1


def test_byte_order_pairs_differ_only_in_byte_order(root):
    for le in root.joinpath("order").glob("*_le"):
        a, b = sample_bytes(le), sample_bytes(le.with_name(le.name[:-2] + "be"))
        assert [len(x) for x in a] == [len(x) for x in b]
        assert [x[4:6] for x in a] == [x[4:6][::-1] for x in b]
        if le.name.startswith("nocue"):
            assert sorted(map(len, a)) == sorted(NOCUE_SIZES)
            assert sorted(x[4] for x in a) == sorted(x[5] for x in a)  # neither position looks like the high byte


def test_factorial_groups():
    assert group("mrs", 2) == "trained layout" and group("mrs", 4) == "new width" and group("rms", 2) == "new order"
    assert group("rms", 4) == "new order and width" and all(group(*r) == "reserved combination" for r in RESERVED)


def test_only_the_seven_known_errors_are_corrected():
    changed = {}
    from coldread.generate import _manifest

    for name in ("frozen", "varied", "part1"):
        for f, (s, shown, analysis) in originals(name).items():
            manifest = _manifest(f, s, shown, analysis)
            fixed, wrong = correct_key(manifest)
            if wrong:
                changed[f] = wrong
            else:
                assert fixed == manifest
            for spans, pieces in zip(fixed["canonical_spans"].values(), shown):
                assert sum(x["length"] for x in spans) == sum(len(d) for _, d in pieces)
    assert sorted(changed) == ["new_0018", "new_0022", "new_0023", "new_0024", "new_0027", "new_0028", "new_0032"]


def test_hidden_files_are_new_and_judged_by_the_shown_verdicts():
    for f, (s, shown, analysis) in list(originals("varied").items())[::4]:
        manifest_spans = canonical(s, shown, analysis)
        assert manifest_spans == analysis["canonical"]
        old = {b"".join(d for _, d in p) for p in shown}
        assert not old & {b"".join(d for _, d in p) for p in fresh_samples(s, shown, f"hidden:{f}")}


A = """meta: {id: a, endian: be}
seq:
  - {id: magic, contents: [1, 2, 3, 4]}
  - {id: count, type: u1}
  - {id: other, type: u1}
  - {id: rows, type: row, repeat: expr, repeat-expr: count}
types:
  row:
    seq:
      - {id: n, type: u1}
      - {id: text, size: n}
"""


def test_names_do_not_matter_but_references_do():
    renamed = A.replace("count", "k").replace("rows", "z").replace("row", "q").replace("{id: n,", "{id: w,").replace("size: n", "size: w")
    assert normal_form(A) == normal_form(renamed)
    assert normal_form(A) != normal_form(A.replace("repeat-expr: count", "repeat-expr: other"))
    assert normal_form(A) != normal_form(A.replace("size: n", "size: _root.count"))
    respelled = A.replace("contents: [1, 2, 3, 4]", "type: u4be")
    assert normal_form(A) != normal_form(respelled) and structure_form(A) == structure_form(respelled)
    assert structure_form(A) != structure_form(A.replace("{id: other, type: u1}", "{id: other, type: u2}"))
    assert normal_form("not: [a grammar") is None


def test_links_and_units(tmp_path):
    path = tmp_path / "a.bin"
    path.write_bytes(bytes([1, 2, 3, 4, 2, 2, 1, 65, 2, 66, 67]))
    ok, parsed = parse_files(A, {"a": path})
    assert ok and references(A) == [("count", ("rows",), "count"), ("length", ("rows", "text"), "n")]
    assert links(A, parsed["a"]) == {("count", 4, 1, 6), ("length", 6, 1, 7), ("length", 8, 1, 9)}
    assert units(parsed["a"]) == {(6, 2), (8, 3)}


def test_one_bad_file_does_not_hide_the_good_ones(tmp_path):
    good, bad = tmp_path / "good.bin", tmp_path / "bad.bin"
    good.write_bytes(bytes([1, 2, 3, 4, 0, 0]))
    bad.write_bytes(bytes([1, 2, 3, 4, 9, 9]))
    ok, parsed = parse_files(A, {"good": good, "bad": bad})
    assert ok and parsed["good"] and parsed["bad"] is None


def test_retrieval_excludes_test_layouts_and_reads_bytes_only(root):
    excluded = {layout_key((f / "spec.ksy").read_text()) for f in folders(root / "varied")}
    index = Index(root / "train_base", excluded, layout_key)
    assert 0 < len(index.rows) < 600 and not {layout_key(r["ksy"]) for r in index.rows} & excluded
    samples = sample_bytes(folders(root / "varied")[0])
    near = index.nearest(samples)
    assert near == index.nearest(samples) and len(near) == 3 and all(isinstance(x, float) for x in features(samples))
    plain, shown = messages(samples, []), messages(samples, near)
    assert shown[1]["content"].endswith(plain[1]["content"]) and all(r["ksy"] in shown[1]["content"] for r in near)


def test_real_formats_are_covered_and_unchanged():
    import hashlib

    key = json.loads(Path("results/real_reference.json").read_text())["formats"]
    assert len(key) == 8
    for name, k in key.items():
        for sample, spans in k["canonical_spans"].items():
            data = Path(f"benchmarks/real/{name}/samples/{sample}.bin").read_bytes()
            assert hashlib.sha256(data).hexdigest() == k["samples_sha256"][sample]
            assert sum(x["length"] for x in spans) == len(data)
