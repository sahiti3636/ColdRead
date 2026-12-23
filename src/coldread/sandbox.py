"""Run a Python function in a resource-limited subprocess and say how it failed.

Linux only: macOS does not enforce RLIMIT_AS.
"""

import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MEMORY_LIMIT_BYTES = 512 * 1024 * 1024
CPU_LIMIT_S = 5
WALL_LIMIT_S = 3.0
_REPORT_RESERVE_BYTES = 16 * 1024 * 1024
_PACKAGE_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class SandboxResult:
    status: str  # ok | timeout | oom | eof | bounds | other
    mechanism: str  # what was actually observed, e.g. "wall_clock" or "MemoryError"
    value: Any = None
    detail: str = ""
    where: str = ""  # the field being parsed at the point of failure, when the child could say
    seconds: float = 0.0


def run_sandboxed(target: Path, func: str, *args: Any, wall_limit_s: float = WALL_LIMIT_S) -> SandboxResult:
    """Call `func(*args)` from the file `target`. Arguments and result must be JSON-safe."""
    if sys.platform != "linux":
        raise RuntimeError("the sandbox needs Linux; run this in Docker or on Kaggle")

    with tempfile.TemporaryDirectory() as tmp:
        result_path = Path(tmp) / "result.json"
        job = json.dumps({"target": str(target), "func": func, "args": args, "result": str(result_path)})
        # A minimal environment, so parsers never see Kaggle tokens.
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(_PACKAGE_ROOT),
            "PYTHONHASHSEED": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        start = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "coldread.sandbox"], input=job, capture_output=True,
                text=True, errors="replace", env=env, cwd=tmp, timeout=wall_limit_s,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult("timeout", "wall_clock", seconds=time.monotonic() - start)
        seconds = time.monotonic() - start

        if proc.returncode == -signal.SIGXCPU:
            return SandboxResult("timeout", "SIGXCPU", seconds=seconds)
        try:
            report = json.loads(result_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return SandboxResult("other", f"exit_{proc.returncode}", detail=proc.stderr[-2000:], seconds=seconds)
        return SandboxResult(seconds=seconds, **report)


def _classify(exc: BaseException) -> str:
    from kaitaistruct import KaitaiStructError

    if isinstance(exc, MemoryError):
        return "oom"
    if isinstance(exc, EOFError):  # includes Kaitai's EndOfStreamError
        return "eof"
    if isinstance(exc, KaitaiStructError):
        return "bounds"
    return "other"


def _locate() -> str:
    try:
        return sys.modules["sandbox_target"].describe_failure()
    except Exception:  # best effort: most targets cannot say, and memory may be exhausted
        return ""


def _child() -> None:
    import resource

    import kaitaistruct  # noqa: F401  (loaded before the limit so it cannot be the cause of an oom)

    job = json.loads(sys.stdin.read())
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    # The hard limit sits one second above, so SIGXCPU arrives before SIGKILL.
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_LIMIT_S, CPU_LIMIT_S + 1))
    # Held inside the limit and released on failure, so an exhausted child can still report why.
    reserve = bytearray(_REPORT_RESERVE_BYTES)

    try:
        spec = importlib.util.spec_from_file_location("sandbox_target", job["target"])
        module = importlib.util.module_from_spec(spec)
        sys.modules["sandbox_target"] = module
        sys.path.insert(0, str(Path(job["target"]).parent))
        spec.loader.exec_module(module)
        value = getattr(module, job["func"])(*job["args"])
        report = {"status": "ok", "mechanism": "returned", "value": value}
        text = json.dumps(report)
    except BaseException as exc:
        reserve = None  # noqa: F841
        failure = (_classify(exc), type(exc).__name__, str(exc)[:2000], _locate())
        text = None
    # Outside the handler the traceback is gone, and with it whatever the parser had allocated.
    if text is None:
        text = json.dumps(dict(zip(("status", "mechanism", "detail", "where"), failure)))
    Path(job["result"]).write_text(text)


if __name__ == "__main__":
    _child()
