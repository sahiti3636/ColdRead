import sys
from pathlib import Path

import pytest

pytest.importorskip("yaml")
sys.path.insert(0, "scripts")
from extension_report import byte_order_reading, cell_group, difference, helps, order_width_reading
from replay import paired


def test_registered_readings():
    assert order_width_reading(0.80, 0.60, 0.01) == "confirmed"
    assert order_width_reading(0.80, 0.61, 0.01) == order_width_reading(0.79, 0.1, 0.5) == order_width_reading(1, 0, 0) == "not confirmed"
    assert byte_order_reading(0, {"le": 12, "be": 15}) == "read from the file size"
    assert byte_order_reading(36, {"le": 11, "be": 15}) == "a cue"
    assert byte_order_reading(40, {"le": 8, "be": 20}) == "unresolved"  # enough in total, but only by favouring one order
    assert byte_order_reading(35, {"le": 10, "be": 10}) == "unresolved"
    assert helps([0.2, 0.3, 0.1]) == "helps" and helps([0.6, 0.6, 0.0]) == "not shown to help" and "fewer" in helps([0.9, 0.9])


def test_groups_from_names():
    assert cell_group("cell_mrs_4_1") == "new width" and cell_group("cell_srm_2_3") == "reserved combination"


def rows(arm, values, layouts):
    return [{"arm": arm, "set": "s", "format": f"f{i}", "layout": l, "corrected": v} for i, (v, l) in enumerate(zip(values, layouts))]


def test_repeats_of_one_layout_count_once():
    table = rows("a", [1, 1, 1, 0], "xxxy") + rows("b", [0, 0, 0, 0], "xxxy")
    result = paired(table, "a", "b", "s")
    assert result["layouts"] == 2 and result["difference"] == 0.75 and (result["low"], result["high"]) == (0, 1)
    assert paired(table[:-1], "a", "b", "s") is None  # a missing answer is a gap, never a silent zero


def test_difference_is_signed():
    d = difference(rows("a", [1, 1], "xy"), rows("a", [0, 0], "uv"))
    assert d["difference"] == d["low"] == d["high"] == 1
