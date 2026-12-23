import json
import sys
from random import Random

import pytest

from coldread.determinability import analyse
from coldread.generate import generate_all, tree_hash
from coldread.idioms import FieldDef
from coldread.score import collapse


def canonical(left, right, pairs):
    fields = [left, right]
    samples = [[("a", a), ("b", b)] for a, b in pairs]
    return analyse(fields, samples, "le")["canonical"][0]


def random_pairs(widths, n=8):
    rng = Random(1)
    return [tuple(bytes(rng.randrange(1, 256) for _ in range(w)) for w in widths) for _ in range(n)]


def test_generation_is_reproducible(tmp_path):
    generate_all(tmp_path / "a")
    generate_all(tmp_path / "b")
    generate_all(tmp_path / "c", seed=1)
    assert tree_hash(tmp_path / "a") == tree_hash(tmp_path / "b") != tree_hash(tmp_path / "c")


def test_hash_sees_a_single_changed_sample_byte(tmp_path):
    generate_all(tmp_path)
    before = tree_hash(tmp_path)
    sample = tmp_path / "fmt_0001/samples/sample_00.bin"
    data = bytearray(sample.read_bytes())
    data[-1] ^= 1
    sample.write_bytes(data)
    assert tree_hash(tmp_path) != before


@pytest.mark.parametrize("seed", range(5))
def test_invariants_hold_for_other_seeds(tmp_path, seed):
    generate_all(tmp_path, seed=seed)
    idioms, designs = [], []
    for folder in sorted(tmp_path.iterdir()):
        manifest = json.loads((folder / "manifest.json").read_text())
        idioms.append(manifest["idiom"])
        designs.append((manifest["idiom"], manifest["endian"]))
        order = "little" if manifest["endian"] == "le" else "big"
        files = {p.stem: p.read_bytes() for p in (folder / "samples").iterdir()}
        sizes = sorted(map(len, files.values()))
        assert 64 <= sizes[0] and sizes[5] <= 200 and 260 <= sizes[6] and sizes[7] <= 400
        for field in manifest["fields"]:
            values = [data[o:o + n] for name, data in files.items() for o, n in field["spans"][name]]
            if field["type"] in ("u1", "u2", "u4"):
                width = int(field["type"][1])
                assert max(int.from_bytes(v, order) for v in values) >= 256 ** (width - 1)
            if field["id"] == "file_len":
                assert all(int.from_bytes(d[4:6], order) == len(d) for d in files.values())
        assert not any(f["id"] == "blob" for f in manifest["fields"] if manifest["idiom"] == "tlv_chunks")
    assert all(idioms.count(i) == 4 for i in set(idioms)) and len(idioms) == 20
    assert all(designs.count(d) == 2 for d in set(designs)) and len(set(designs)) == 10


def test_two_free_integers_merge():
    a, b = FieldDef("a", "a", "u2", is_free=True), FieldDef("b", "b", "u2", is_free=True)
    spans = canonical(a, b, random_pairs((2, 2)))
    assert [(s["length"], s["internally_ambiguous"]) for s in spans] == [(4, True)]


def test_constant_byte_separates_fields():
    a, b = FieldDef("a", "a", "u1"), FieldDef("b", "b", "u1", is_free=True)
    spans = canonical(a, b, [(b"\x07", y) for _, y in random_pairs((1, 1))])
    assert [(s["length"], s["internally_ambiguous"]) for s in spans] == [(1, False), (1, False)]


def test_two_small_sets_merge_but_anchor_separates():
    pairs = [(bytes([1 + i % 2]), bytes([1 + i % 3])) for i in range(8)]
    a, b = FieldDef("a", "a", "u1"), FieldDef("b", "b", "u1")
    assert len(canonical(a, b, pairs)) == 1
    assert len(canonical(a, FieldDef("b", "b", "u1", anchored="x"), pairs)) == 2


def test_collapse_only_forgives_exact_tiling():
    assert collapse([(0, 2), (2, 2)], [(0, 4)]) == [(0, 4)]
    assert collapse([(0, 2), (2, 1)], [(0, 4)]) == [(0, 2), (2, 1)]  # gap
    assert collapse([(0, 2), (2, 3)], [(0, 4)]) == [(0, 2), (2, 3)]  # overhang
    assert collapse([(0, 1), (1, 1)], []) == [(0, 1), (1, 1)]  # not ambiguous


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_sized_subtypes_yield_absolute_offsets(tmp_path):
    from coldread.compile import compile_ksy
    from coldread.score import leaf_spans

    ksy = """
meta: {id: nested, endian: le}
seq:
  - {id: head, size: 3}
  - {id: outer, type: outer, size: 8}
  - {id: tail, type: u1, repeat: eos}
types:
  outer:
    seq:
      - {id: x, type: u1}
      - {id: inner, type: inner, size: 4}
  inner:
    seq:
      - {id: y, type: u2}
"""
    sample = tmp_path / "s.bin"
    sample.write_bytes(bytes(13))
    result = leaf_spans(compile_ksy(ksy, tmp_path / "p").module_path, sample)
    assert result.value == [[0, 3], [3, 1], [4, 2], [11, 2]]  # the bare u1 repeat is one raw block


def test_formats_match_the_pinned_hash(tmp_path):
    from coldread import FORMATS_SHA256

    generate_all(tmp_path)
    assert tree_hash(tmp_path) == FORMATS_SHA256


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_self_check_catches_a_consistent_byte_order_bug(tmp_path, monkeypatch):
    """Integers written in the opposite order to the .ksy and manifest leave every span intact."""
    from coldread.idioms import Structure
    from coldread.verify import check_format

    monkeypatch.setattr(Structure, "pack", lambda self, value, width: value.to_bytes(
        width, "big" if self.endian == "le" else "little"))
    generate_all(tmp_path)
    for number in (1, 2, 5, 6):
        problems = check_format(tmp_path / f"fmt_{number:04d}")["problems"]
        assert problems and all("parser=" in p for p in problems), problems


def test_development_formats_are_pinned_and_disjoint_from_the_scored_ones(tmp_path):
    from coldread import DEV_FORMATS_SHA256, DEV_SEED

    generate_all(tmp_path / "scored")
    generate_all(tmp_path / "dev", DEV_SEED)
    assert tree_hash(tmp_path / "dev") == DEV_FORMATS_SHA256
    scored, dev = ({p.read_bytes() for p in (tmp_path / d).rglob("*.bin")} for d in ("scored", "dev"))
    assert len(scored) == len(dev) == 160 and not scored & dev
    assert not {b[:4] for b in scored} & {b[:4] for b in dev}  # not even a magic in common
