"""Phase 0 checks that need Linux and ksc but no GPU. Runs in Docker and on Kaggle."""

import platform
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from coldread import KAITAI_RUNTIME_VERSION, KSC_VERSION
from coldread.compile import compile_ksy, ksc_version
from coldread.sandbox import run_sandboxed

# `outer` starts at byte 4. `sized` is a substream; `unsized` is the control.
SUBSTREAM_KSY = """
meta: {id: probe, endian: le}
seq:
  - {id: magic, size: 4}
  - {id: sized, type: pair, size: 6}
  - {id: unsized, type: pair}
  - {id: items, type: pair, size: 4, repeat: expr, repeat-expr: 2}
types:
  pair:
    seq:
      - {id: a, type: u1}
      - {id: b, type: u2}
"""

LOOP_KSY = """
meta: {id: probe}
seq:
  - {id: forever, size: 0, repeat: until, repeat-until: 'false'}
"""

EOF_KSY = """
meta: {id: probe, endian: le}
seq:
  - {id: len, type: u4}
  - {id: body, size: len}
"""

BOUNDS_KSY = """
meta: {id: probe}
seq:
  - {id: magic, contents: [1, 2, 3, 4]}
"""

# Runs inside the sandbox, next to the generated parser.
DRIVER = '''
import time

def allocate(n):
    return len(bytearray(n))

def baseline_memory():
    for line in open("/proc/self/status"):
        if line.startswith("VmSize"):
            return int(line.split()[1])

def spin():
    while True:
        pass

def parse(path):
    from probe import Probe
    obj = Probe.from_file(path)
    obj._read()
    return True

def debug_spans(path):
    from probe import Probe
    obj = Probe.from_file(path)
    obj._read()
    pair = lambda p: {k: dict(v) for k, v in p._debug.items()}
    return {
        "root": {k: {x: y for x, y in v.items()} for k, v in obj._debug.items()},
        "sized": pair(obj.sized),
        "unsized": pair(obj.unsized),
        "items": [pair(i) for i in obj.items],
    }
'''


def _run_grammar(ksy: str, func: str, data: bytes):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "parser"
        compiled = compile_ksy(ksy, out)
        if not compiled.ok:
            raise RuntimeError(f"probe grammar did not compile: {compiled.stderr}")
        driver = out / "driver.py"
        driver.write_text(DRIVER)
        sample = Path(tmp) / "sample.bin"
        sample.write_bytes(data)
        return asdict(run_sandboxed(driver, func, str(sample)))


def _run_driver(func: str, *args, **kwargs):
    with tempfile.TemporaryDirectory() as tmp:
        driver = Path(tmp) / "driver.py"
        driver.write_text(DRIVER)
        return asdict(run_sandboxed(driver, func, *args, **kwargs))


def substream_behaviour() -> dict:
    result = _run_grammar(SUBSTREAM_KSY, "debug_spans", bytes(range(1, 22)))
    if result["status"] != "ok":
        return {"conclusion": "probe failed", "raw": result}
    spans = result["value"]
    starts = {
        "sized": spans["sized"]["a"]["start"],       # absolute would be 4
        "unsized": spans["unsized"]["a"]["start"],   # absolute is 10
        "items": [i["a"]["start"] for i in spans["items"]],  # absolute would be 13, 17
    }
    if starts["sized"] == 0 and starts["items"] == [0, 0] and starts["unsized"] == 10:
        conclusion = "relative"
    elif starts == {"sized": 4, "unsized": 10, "items": [13, 17]}:
        conclusion = "absolute"
    else:
        conclusion = "unexpected"
    return {"conclusion": conclusion, "inner_starts": starts, "raw": spans}


def run_checks() -> dict:
    jobs = {
        "baseline_vmsize_kb": lambda: _run_driver("baseline_memory"),
        "alloc_100mb": lambda: _run_driver("allocate", 100 * 1024**2),
        "alloc_1gb": lambda: _run_driver("allocate", 1024**3),
        "spin_wall": lambda: _run_driver("spin"),
        "spin_cpu": lambda: _run_driver("spin", wall_limit_s=15),
        "infinite_loop_grammar": lambda: _run_grammar(LOOP_KSY, "parse", b"abc"),
        "eof_grammar": lambda: _run_grammar(EOF_KSY, "parse", b"\xff\xff\xff\x7fabc"),
        "bounds_grammar": lambda: _run_grammar(BOUNDS_KSY, "parse", b"abcd"),
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
        sandbox = {name: future.result() for name, future in futures.items()}
    substream = substream_behaviour()
    found_ksc = ksc_version()

    def saw(name, status, mechanism=None):
        r = sandbox[name]
        return r["status"] == status and (mechanism is None or r["mechanism"] == mechanism)

    checks = {
        "ksc_version_pinned": found_ksc == KSC_VERSION,
        "runtime_version_pinned": version("kaitaistruct") == KAITAI_RUNTIME_VERSION,
        "alloc_100mb_allowed": saw("alloc_100mb", "ok"),
        "alloc_1gb_is_oom": saw("alloc_1gb", "oom", "MemoryError"),
        "wall_clock_timeout": saw("spin_wall", "timeout", "wall_clock"),
        "cpu_timeout": saw("spin_cpu", "timeout", "SIGXCPU"),
        # ksc appends every repeated element to a list, so an endless repeat may hit either limit first.
        "infinite_loop_grammar_killed": sandbox["infinite_loop_grammar"]["status"] in ("timeout", "oom"),
        "eof_recorded": saw("eof_grammar", "eof"),
        "bounds_recorded": saw("bounds_grammar", "bounds"),
        "substream_behaviour_known": substream["conclusion"] in ("relative", "absolute"),
    }
    return {
        "environment": {"python": sys.version, "platform": platform.platform(), "ksc": found_ksc,
                        "kaitaistruct": version("kaitaistruct")},
        "checks": checks,
        "passed": all(checks.values()),
        "sandbox": sandbox,
        "substream": substream,
    }


if __name__ == "__main__":
    import json

    report = run_checks()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["passed"] else 1)
