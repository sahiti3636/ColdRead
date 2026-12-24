import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("yaml")
import coldread
from coldread.generate import tree_hash
from coldread.recombine import SETS, generate_set, plan, shortcuts
from coldread.train_data import folders, sample_bytes
from lora_metrics import parse
from recombination_report import (arms_reading, band, exceeds, front_names, names_reading, record_names,
                                  version_kind_reading)

DESIGN = Path("results/recombination_formats.json")


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    base = tmp_path_factory.mktemp("recombination")
    for name in SETS:
        generate_set(base / name, name, coldread.RECOMBINATION_SEEDS[name], coldread.RECOMBINATION_DRAWS)
    return base


def test_the_sets_match_what_was_committed(root):
    design = json.loads(DESIGN.read_text())
    assert {n: tree_hash(root / n) for n in SETS} == coldread.RECOMBINATION_SHA256 == design["sha256"]
    part1 = [r for r in design["formats"] if r["set"] == "part1"]
    assert len(part1) == 64 and max(r["ceiling"] for r in part1) <= 0.90
    for name in SETS:
        assert sum(e == "le" for *_, e in plan(name)) * 2 == len(plan(name))


def test_arm_b_misleads_every_shortcut_and_arm_a_has_one_large_file(root):
    for folder in folders(root / "arm_b"):
        endian = json.loads((folder / "idioms.json").read_text())["endian"]
        data = sample_bytes(folder)
        assert all(says not in (None, endian) for says in shortcuts(data).values())
        assert sorted(map(len, data)) == [256] * 5 + [257, 512, 513]
        assert "payload_size" not in (folder / "spec.ksy").read_text()
    for folder in folders(root / "arm_a"):
        sizes = sorted(map(len, sample_bytes(folder)))
        assert sizes[-1] >= 512 and sizes[-2] <= 200


def test_exceeding_needs_margin_floor_and_no_byte_listing():
    assert exceeds(0.80, 0.70, False) and not exceeds(0.79, 0.70, False)
    assert exceeds(0.50, 0.20, False) and not exceeds(0.49, 0.20, False)
    assert not exceeds(1.0, 0.5, True)


def hits(new, rep, idioms=3, layouts=6):
    return [{"half": h, "idiom": i % idioms, "layout": i % layouts} for i, h in enumerate(["new"] * new + ["rep"] * rep)]


def test_band_boundaries():
    top, old, maybe, none = ("recombination", "holds only for the combinations already noticed",
                             "suggestive, not sufficient", "no evidence at this power")
    assert band(hits(8, 8), 8) == top and band(hits(7, 9), 5) == old
    assert band(hits(8, 7), 5) == maybe and band(hits(8, 8), 8.1) == maybe
    assert band(hits(8, 8, idioms=2), 1) == maybe and band(hits(8, 8, layouts=5), 1) == maybe
    assert band(hits(6, 6, idioms=2), 1) == maybe and band(hits(6, 5), 0) == none
    assert band(hits(20, 20, idioms=1), 0) == none and band([], 0) == none


def test_side_measures_give_no_reading_below_their_threshold():
    assert names_reading({"recited": 7, "follows the bytes": 0, "other": 0}).startswith("fewer")
    assert names_reading({"recited": 8, "follows the bytes": 2, "other": 0}) == "boundaries read, meanings recited"
    assert names_reading({"recited": 7, "follows the bytes": 2, "other": 1}) == "mixed"
    assert version_kind_reading(15, 15).startswith("fewer")
    assert version_kind_reading(12, 16) == "read" and version_kind_reading(11, 16) == "not shown"


def test_every_combination_of_arm_results_has_a_reading():
    assert "survives" in arms_reading(15, 15) and "contradiction" in arms_reading(14, 15)
    assert "cue" in arms_reading(20, 5) and arms_reading(20, 6) == arms_reading(3, 14) == "unresolved"


def test_names_are_compared_with_the_bytes(root):
    for folder in folders(root / "part1"):
        truth = parse((folder / "spec.ksy").read_text())
        text = (folder / "spec.ksy").read_text()
        if folder.name.startswith("new"):
            assert front_names(truth, truth) is True
            swapped = text.replace("id: version", "id: X").replace("id: kind", "id: version").replace("id: X", "id: kind")
            assert front_names(parse(swapped), truth) is False
        elif "records" in text:
            assert record_names(truth, truth) == "follows the bytes"
            order = [f["id"] for f in truth["types"]["record"]["seq"]]
            for old, new in zip(order, ("marker", "reading", "status")):
                text = text.replace(f"      - {{id: {old},", f"      - {{id: ~{new},")
            assert record_names(parse(text.replace("~", "")), truth) == "recited"


@pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")
def test_true_answers_pass_the_whole_report(root, tmp_path):
    """End to end on perfect answers. Within an idiom, swapped true answers are what the floor is built from."""
    from coldread.score import score_grammar

    small = {"part1": {f"{h}_{n:04d}" for h in ("rep", "new") for n in (1, 9, 17, 25)}}
    for name in SETS:
        with (tmp_path / f"recombination_{name}_runs.jsonl").open("w") as out:
            for folder in folders(root / name):
                manifest = json.loads((folder / "manifest.json").read_text())
                ksy = (folder / "spec.ksy").read_text()
                if folder.name in small.get(name, ()):
                    paths = {p.stem: p for p in (folder / "samples").iterdir()}
                    assert score_grammar(ksy, manifest, paths)["scores"]["earned"]["f1"] == 1.0
                out.write(json.dumps({
                    "format": folder.name, "idiom": manifest["idiom"], "endian": manifest["endian"], "attempt": 1,
                    "prompt": "example_after", "text": f"```yaml\n{ksy}```", "failure": None, "copied": False,
                    "enumerated": False, "truncated": False, "compiled": True, "parsed_all": True, "prompt_tokens": 1,
                    "scores": {"earned": {"f1": 1.0}}}) + "\n")
    done = subprocess.run([sys.executable, "scripts/recombination_report.py", str(tmp_path), str(DESIGN),
                           str(tmp_path / "out.json")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    report = json.loads((tmp_path / "out.json").read_text())
    assert report["part1"]["exceeding"] == 64 and "survives" in report["byte_order"]["reading"]
    # A perfect reader must be able to reach the top band. Under the floor as first drafted it could not.
    assert report["part1"]["swap_expected"] == {"rep": 0.0, "new": 0.0} and report["part1"]["band"] == "recombination"
    assert sum(report["part1"]["swap_expected_as_first_drafted"].values()) > 32
