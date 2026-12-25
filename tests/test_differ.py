"""Hand-made toy files only. None comes from the generator, and no scored format is touched here."""

import inspect
from random import Random

import pytest

from coldread import differ
from coldread.compile import compile_ksy
from coldread.differ import infer
from coldread.score import leaf_spans

SIZES = [90, 104, 131, 77, 160, 118, 300, 377]


def noise(rng, n):
    return bytes(rng.randrange(256) for _ in range(n))


def total(body, order, width=2, magic=b"TOY"):
    return magic + (len(magic) + width + len(body)).to_bytes(width, order) + body


def spans(tmp_path, files):
    compiled = compile_ksy(infer(files), tmp_path / "parser")
    assert compiled.ok, infer(files) + compiled.stderr
    out = []
    for i, data in enumerate(files):
        path = tmp_path / f"{i}.bin"
        path.write_bytes(data)
        parsed = leaf_spans(compiled.module_path, path)
        assert parsed.status == "ok", infer(files) + parsed.detail
        out.append([tuple(s) for s in parsed.value])
    return out


@pytest.mark.parametrize("order", ["little", "big"])
def test_header_then_noise(tmp_path, order):
    rng = Random(1)
    files = [total(bytes([9, i % 3]) + noise(rng, n), order) for i, n in enumerate(SIZES)]
    for data, got in zip(files, spans(tmp_path, files)):
        assert got == [(0, 3), (3, 2), (5, 1), (6, 1), (7, len(data) - 7)]


def test_a_size_that_covers_only_the_data(tmp_path):
    rng = Random(2)
    files = [b"TOY" + n.to_bytes(4, "big") + bytes([1 + i % 2]) + noise(rng, n) for i, n in enumerate(SIZES)]
    for data, got in zip(files, spans(tmp_path, files)):
        assert got == [(0, 3), (3, 4), (7, 1), (8, len(data) - 8)]


@pytest.mark.parametrize("gap", [0, 1])
def test_length_then_text(tmp_path, gap):
    rng = Random(3)
    files, texts = [], [5, 9, 14, 7, 30, 11, 22, 18]
    for i, (n, t) in enumerate(zip(SIZES, texts)):
        files.append(total(bytes([t]) + bytes([0x80 + i % 3] * gap) + bytes(rng.randrange(97, 123) for _ in range(t))
                           + noise(rng, n), "little"))
    for data, t, got in zip(files, texts, spans(tmp_path, files)):
        s = 6 + gap
        assert got == [(0, 3), (3, 2), (5, 1)] + [(6, 1)] * gap + [(s, t), (s + t, len(data) - s - t)]


@pytest.mark.parametrize("trailing", [False, True])
def test_count_then_records(tmp_path, trailing):
    rng = Random(4)
    files, counts = [], [4, 7, 5, 9, 12, 6, 30, 41]
    for n in counts:
        body = b"".join(noise(rng, 4) + b"\xc3" + bytes([rng.randrange(3)]) for _ in range(n))
        files.append(total(bytes([n]) + body + noise(rng, rng.randrange(10, 60) if trailing else 0), "big"))
    for data, n, got in zip(files, counts, spans(tmp_path, files)):
        records = [s for r in range(n) for s in ((6 + 6 * r, 4), (10 + 6 * r, 1), (11 + 6 * r, 1))]
        end = 6 + 6 * n
        assert got == [(0, 3), (3, 2), (5, 1)] + records + ([(end, len(data) - end)] if trailing else [])


@pytest.mark.parametrize("trailer,own", [(0, 0), (0, 3), (2, 0)])
def test_chunks(tmp_path, trailer, own):
    rng = Random(5)
    files, wanted = [], []
    for i in range(8):
        body, want, position = b"", [], 5
        for _ in range(3 + i):
            n = rng.choice([rng.randrange(3, 40), 300])  # some above 255, or the length could be one byte
            body += bytes([rng.randrange(1, 4)]) + (n + own).to_bytes(2, "big") + noise(rng, n + trailer)
            want += [(position, 1), (position + 1, 2), (position + 3, n)] + [(position + 3 + n, trailer)] * bool(trailer)
            position += 3 + n + trailer
        files.append(total(body, "big"))
        wanted.append([(0, 3), (3, 2)] + want)
    assert spans(tmp_path, files) == wanted


@pytest.mark.parametrize("record", [lambda r: b"\xee" + noise(r, 4) + bytes([r.randrange(3)]),
                                    lambda r: noise(r, 2) + bytes([r.randrange(3)]) + b"\xee"])
def test_a_fixed_number_of_records(tmp_path, record):
    rng = Random(6)
    files = [total(b"".join(record(rng) for _ in range(9)) + noise(rng, n), "little") for n in SIZES]
    k = len(record(rng))
    for data, got in zip(files, spans(tmp_path, files)):
        assert got[2 + 3 * 9:] == [(5 + 9 * k, len(data) - 5 - 9 * k)]
        assert all((5 + r * k, 1 if k == 6 else 2) in got for r in range(9))


def test_noise_alone_gives_one_block(tmp_path):
    rng = Random(7)
    files = [noise(rng, n) for n in SIZES]
    assert spans(tmp_path, files) == [[(0, n)] for n in SIZES]


def test_it_sees_only_bytes_and_is_deterministic():
    assert list(inspect.signature(infer).parameters) == ["files"]
    assert "import" not in inspect.getsource(differ).replace("from dataclasses import dataclass, field", "")
    files = [noise(Random(i), n) for i, n in enumerate(SIZES)]
    assert infer(files) == infer(files)
