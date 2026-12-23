import sys
from pathlib import Path

import pytest

import bundle
import coldread

ROOT = Path(__file__).resolve().parents[1]
linux_only = pytest.mark.skipif(sys.platform != "linux", reason="sandbox needs Linux")


@linux_only
def test_phase0_checks_pass():
    from coldread.phase0 import run_checks

    report = run_checks()
    assert report["passed"], report["checks"]


@linux_only
def test_bad_grammar_reports_compiler_stderr(tmp_path):
    from coldread.compile import compile_ksy

    result = compile_ksy("meta: {id: x}\nseq: [{id: a, type: nope}]", tmp_path / "out")
    assert not result.ok and "nope" in result.stderr


@linux_only
def test_overlong_grammar_rejected(tmp_path):
    from coldread.compile import compile_ksy

    assert not compile_ksy("\n" * 501, tmp_path / "out").ok


def test_bundle_is_deterministic_and_complete():
    first, second = bundle.build_blob(), bundle.build_blob()
    assert first == second
    names = [arc for _, arc in bundle.collect()]
    assert "entry.py" in names and "coldread/sandbox.py" in names
    assert names == sorted(names)


def test_pins_agree_across_files():
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    assert coldread.KSC_DEB_URL in dockerfile and coldread.KSC_DEB_SHA256 in dockerfile
    pinned = f"kaitaistruct=={coldread.KAITAI_RUNTIME_VERSION}"
    assert pinned in dockerfile and pinned in (ROOT / "pyproject.toml").read_text()
    assert coldread.MODEL_KAGGLE_REF in (ROOT / "kernel/kernel-metadata.json").read_text()
