"""The ablation must be a strict subset of differ.py, and must still do what its surviving heuristics promise."""

import difflib
import inspect
from random import Random

import pytest
import test_differ as toys

from coldread import differ, differ_generic

# The only lines the ablation may hold that differ.py does not: each closes the gap left by a deletion.
ALLOWED = {
    "The generic-only ablation of differ.py: generator-informed parts deleted (results/differ_generic_rules.md).",
    "MAX_GAP = 0", "pass", "Evidence is that count * stride + constant is the file size everywhere.",
    "def find_counted(files: list[bytes], head: int, taken: set[int]) -> Tail | None:",
    "if sum(counts) < 8:", "if not exact:",
    "tail = (find_chunks(files, head) or find_counted(files, head, taken) or find_string(files, head, taken))"}


@pytest.fixture(autouse=True)
def use_the_ablation(monkeypatch):
    monkeypatch.setattr(toys, "infer", differ_generic.infer)


def test_strict_subset():
    full, generic = (inspect.getsource(m).splitlines() for m in (differ, differ_generic))
    added = {line[2:].strip() for line in difflib.ndiff(full, generic) if line.startswith("+ ")}
    assert added - {""} <= ALLOWED
    assert len(generic) < len(full)
    for gone in ("recurring", "find_repeats"):
        assert not hasattr(differ_generic, gone)
    for kept in ("SMALL", "MAX_STRIDE", "HEAD", "ORDERS"):
        assert getattr(differ, kept) == getattr(differ_generic, kept)
    for same in ("find_chunks", "find_string", "size_fields", "measures", "kind", "fixed_part", "header"):
        assert inspect.getsource(getattr(differ, same)) == inspect.getsource(getattr(differ_generic, same))


@pytest.mark.parametrize("order", ["little", "big"])
def test_header(tmp_path, order):
    toys.test_header_then_noise(tmp_path, order)


def test_size_of_the_data(tmp_path):
    toys.test_a_size_that_covers_only_the_data(tmp_path)


def test_string_directly_after_its_length(tmp_path):
    toys.test_length_then_text(tmp_path, 0)


def test_count_proven_by_the_file_size(tmp_path):
    toys.test_count_then_records(tmp_path, False)


@pytest.mark.parametrize("trailer,own", [(0, 0), (0, 3), (2, 0)])
def test_chunks(tmp_path, trailer, own):
    toys.test_chunks(tmp_path, trailer, own)


def test_deleted_knowledge_is_gone(tmp_path):
    (tmp_path / "text").mkdir()
    (tmp_path / "count").mkdir()
    with pytest.raises(AssertionError):
        toys.test_length_then_text(tmp_path / "text", 1)
    with pytest.raises(AssertionError):
        toys.test_count_then_records(tmp_path / "count", True)
    rng = Random(6)
    files = [toys.total(b"".join(b"\xee" + toys.noise(rng, 5) for _ in range(9)) + toys.noise(rng, n), "little") for n in toys.SIZES]
    assert "records" not in differ_generic.infer(files) and "records" in differ.infer(files)
