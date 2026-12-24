import json

import pytest

yaml = pytest.importorskip("yaml")
from coldread import TRAIN_PREFIX, TRAIN_SEED, VARIED_PREFIX, VARIED_SEED
from coldread.generate import generate_all
from lora_metrics import measure, parse, shape

OK = {"compiled": True, "truncated": False, "parsed_all": True}
FAILS_IF_TRUE = {"payload_size_invented", "says_little_endian", "sizes_blob_from_length_and_parses"}


@pytest.fixture(scope="module")
def sets(tmp_path_factory):
    root = tmp_path_factory.mktemp("sets")
    generate_all(root / "frozen")
    generate_all(root / "varied", VARIED_SEED, 4, VARIED_PREFIX, True)
    generate_all(root / "train", TRAIN_SEED, 120, TRAIN_PREFIX)
    return {n: [((f / "spec.ksy").read_text(), json.loads((f / "manifest.json").read_text()))
                for f in sorted((root / n).iterdir())] for n in ("frozen", "varied", "train")}


def test_the_true_grammar_passes_everything_it_can(sets):
    for ksy, manifest in sets["frozen"] + sets["varied"]:
        for key, value in measure(ksy, OK, parse(ksy), manifest).items():
            if value is not None and key not in FAILS_IF_TRUE:
                assert value, (manifest["format"], key)
        assert not measure(ksy, OK, parse(ksy), manifest)["payload_size_invented"]


def test_no_training_layout_is_exact_on_the_varied_set(sets):
    known = {json.dumps(shape(parse(k))) for k, _ in sets["train"]}
    assert not known & {json.dumps(shape(parse(k))) for k, _ in sets["varied"]}
    assert known & {json.dumps(shape(parse(k))) for k, _ in sets["frozen"]}


def test_sizing_the_blob_from_its_length_field_is_noticed(sets):
    ksy, manifest = next((k, m) for k, m in sets["varied"] if "payload_size" in k)
    better = ksy.replace("{id: blob, size-eos: true}", "{id: blob, size: payload_size}")
    assert not measure(ksy, OK, parse(ksy), manifest)["sizes_blob_from_length_and_parses"]
    assert measure(better, OK, parse(ksy), manifest)["sizes_blob_from_length_and_parses"]


def test_an_unreadable_answer_fails_every_measure(sets):
    ksy, manifest = sets["frozen"][0]
    result = measure("seq: [", {**OK, "compiled": False}, parse(ksy), manifest)
    assert not any(result.values())


def test_bands_have_fixed_boundaries():
    from lora_side_by_side import band

    read, maybe, none = "real structure reading", "suggestive, not sufficient", "no evidence"
    assert band(list("abcaa")) == read and band(list("ababa")) == maybe and band(list("aaaaa")) == none
    assert band(list("abca")) == maybe and band(list("aab")) == maybe and band(list("aaa")) == none
    assert band(list("ab")) == none and band([]) == none
