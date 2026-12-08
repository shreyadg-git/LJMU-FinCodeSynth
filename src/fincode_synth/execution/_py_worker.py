"""Isolated Python/Pandas execution worker (DESIGN.md §5.2).

Started by :class:`fincode_synth.execution.py_runner.PythonSandbox` as::

    python -I -B <this file>

Protocol: one JSON job per stdin line, one JSON response per stdout line. User code never writes
to the protocol stream (``sys.stdout`` is redirected to a buffer while it runs).

Per job:
  1. static AST policy (:func:`check_policy`) – imports allow-listed, no dunder access, no
     dynamic-code/IO builtins, no writer/IO pandas methods;
  2. fresh namespace with reduced builtins and a guarded ``__import__``;
  3. fixtures bound as DataFrames (mode ``frames``) or ``pd.read_csv`` confined to the job's
     fixture directory (mode ``v1_files``, for v1 code that reads ``data/raw/csv/*.csv``);
  4. limits: ``RLIMIT_FSIZE = 0`` (no file writes), per-job ``RLIMIT_CPU`` budget and a
     wall-clock interval timer; the parent also enforces a watchdog and restarts the worker;
  5. the answer is the variable named by ``result_variable`` (default ``result``), converted to
     the canonical result form by :mod:`fincode_synth.execution.results`.
"""
from __future__ import annotations

import ast
import builtins
import io
import json
import os
import signal
import sys
import tempfile
import time
import traceback
from pathlib import Path

ALLOWED_IMPORTS = frozenset({
    "pandas", "numpy", "math", "datetime", "decimal", "re", "statistics", "collections",
    "itertools", "functools", "operator", "string",
})
BANNED_NAMES = frozenset({
    "exec", "eval", "compile", "open", "input", "globals", "locals", "vars", "getattr", "setattr",
    "delattr", "breakpoint", "__import__", "memoryview", "help", "exit", "quit",
})
BANNED_ATTRS = frozenset({
    "to_csv", "to_parquet", "to_excel", "to_pickle", "to_sql", "to_json", "to_html", "to_feather",
    "to_hdf", "to_stata", "to_clipboard", "to_xml", "to_latex", "to_markdown", "to_orc",
    "read_pickle", "read_sql", "read_sql_query", "read_sql_table", "read_clipboard", "read_hdf",
    "system", "popen", "spawn", "fork", "remove", "unlink", "rmdir", "rmtree",
    "eval", "query",  # DataFrame.eval / query evaluate strings; disallowed for a static policy
})


class PolicyError(Exception):
    pass


def check_policy(code: str) -> list[str]:
    """Return a list of policy violations (empty when the code is allowed)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"SyntaxError: {exc.msg} (line {exc.lineno})"]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"import not allowed: {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"import not allowed: from {node.module}")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") or node.id in BANNED_NAMES:
                problems.append(f"name not allowed: {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr in BANNED_ATTRS:
                problems.append(f"attribute not allowed: .{node.attr}")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            problems.append("global/nonlocal not allowed")
    return sorted(set(problems))


# ----------------------------------------------------------------------------- worker only
def _install_limits() -> None:
    import resource

    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)  # writes fail with EFBIG instead of killing us
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    except (ValueError, OSError):  # pragma: no cover
        pass
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ValueError, OSError):  # pragma: no cover
        pass


class _JobTimeout(Exception):
    pass


def _on_timeout(signum, frame):  # noqa: ARG001
    raise _JobTimeout("time limit exceeded")


def _set_cpu_budget(seconds: float) -> None:
    import resource

    used = resource.getrusage(resource.RUSAGE_SELF)
    spent = used.ru_utime + used.ru_stime
    soft = int(spent + seconds) + 1
    _, hard = resource.getrlimit(resource.RLIMIT_CPU)
    if hard != resource.RLIM_INFINITY:
        soft = min(soft, hard)
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (soft, hard))
    except (ValueError, OSError):  # pragma: no cover
        pass


def _safe_builtins() -> dict:
    safe = {k: v for k, v in vars(builtins).items() if k not in BANNED_NAMES and not k.startswith("__")}
    safe["__build_class__"] = builtins.__build_class__
    safe["__name__"] = "__fincode_task__"

    real_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002
        if level or name.split(".")[0] not in ALLOWED_IMPORTS:
            raise ImportError(f"import not allowed: {name}")
        return real_import(name, globals, locals, fromlist, level)

    safe["__import__"] = guarded_import
    return safe


_FRAME_CACHE: dict[tuple, object] = {}
_EMPTY_CWD = ""  # created in main() before RLIMIT_FSIZE is applied


def _load_table(pd, fixture_dir: Path, spec: dict):
    path = (fixture_dir / spec["file"]).resolve()
    key = (str(path), json.dumps(spec, sort_keys=True))
    if key not in _FRAME_CACHE:
        types = spec.get("types") or {}
        dtype, parse_dates = {}, []
        for col, t in types.items():
            t = (t or "").lower()
            if t in {"date", "datetime", "timestamp"}:
                parse_dates.append(col)
            elif t in {"int", "integer", "bigint"}:
                dtype[col] = "Int64"
            elif t in {"decimal", "real", "float", "numeric", "money"}:
                dtype[col] = "float64"
            elif t in {"bool", "boolean"}:
                dtype[col] = "boolean"
            else:
                dtype[col] = "str"
        reader = getattr(pd.read_csv, "__wrapped__", pd.read_csv)  # bypass the user-facing guard
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
        else:
            df = reader(path, dtype=dtype or None, parse_dates=parse_dates or False, keep_default_na=True)
        _FRAME_CACHE[key] = df
    return _FRAME_CACHE[key].copy(deep=True)


def _confine_read_csv(pd, root: Path):
    original = pd.read_csv.__wrapped__ if hasattr(pd.read_csv, "__wrapped__") else pd.read_csv

    def read_csv(filepath_or_buffer, *args, **kwargs):
        p = Path(str(filepath_or_buffer))
        target = (Path.cwd() / p).resolve() if not p.is_absolute() else p.resolve()
        if root is None or not str(target).startswith(str(root) + os.sep):
            raise PermissionError(f"reading {filepath_or_buffer!r} is not allowed")
        return original(target, *args, **kwargs)

    read_csv.__wrapped__ = original
    pd.read_csv = read_csv


def _run_job(job: dict, pd, to_result) -> dict:
    t0 = time.monotonic()
    code = job["code"]
    problems = check_policy(code)
    if problems:
        etype = "SyntaxError" if problems[0].startswith("SyntaxError") else "PolicyViolation"
        return {"ok": False, "error": "; ".join(problems), "error_type": etype}
    mode = job.get("mode", "frames")
    fixture_dir = Path(job["fixture_dir"]).resolve() if job.get("fixture_dir") else None
    namespace = {"__builtins__": _safe_builtins(), "pd": pd}
    import numpy as np

    namespace["np"] = np
    sandbox_cwd = _EMPTY_CWD if mode == "frames" else str(fixture_dir)
    _confine_read_csv(pd, fixture_dir if mode == "v1_files" else None)
    for name, spec in (job.get("tables") or {}).items():
        namespace[name] = _load_table(pd, fixture_dir, spec)
    os.chdir(sandbox_cwd)
    captured = io.StringIO()
    real_stdout = sys.stdout
    timeout_s = float(job.get("timeout_s", 20.0))
    _set_cpu_budget(timeout_s)
    signal.setitimer(signal.ITIMER_REAL, timeout_s)
    try:
        sys.stdout = captured
        exec(compile(code, "<task>", "exec"), namespace)  # noqa: S102 - policy-checked, sandboxed
    except _JobTimeout as exc:
        return {"ok": False, "error": str(exc), "error_type": "Timeout", "elapsed_s": round(time.monotonic() - t0, 6)}
    except BaseException as exc:  # noqa: BLE001 - report every failure as data
        tb = traceback.format_exception_only(type(exc), exc)[-1].strip()
        return {"ok": False, "error": tb[:2000], "error_type": type(exc).__name__,
                "elapsed_s": round(time.monotonic() - t0, 6)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        sys.stdout = real_stdout
        _set_cpu_budget(3600)
    var = job.get("result_variable", "result")
    if var not in namespace:
        return {"ok": False, "error": f"variable {var!r} not defined", "error_type": "NoResult",
                "elapsed_s": round(time.monotonic() - t0, 6)}
    try:
        res = to_result(namespace[var], max_rows=int(job.get("max_rows", 200_000)))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"result conversion failed: {exc}", "error_type": "ResultError"}
    return {"ok": True, "result": res, "elapsed_s": round(time.monotonic() - t0, 6),
            "stdout_tail": captured.getvalue()[-500:]}


def main() -> int:
    # Our own trusted package (for the result converter); user code cannot import it.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from fincode_synth.execution.results import to_result

    import pandas as pd

    global _EMPTY_CWD
    _EMPTY_CWD = tempfile.mkdtemp(prefix="fcs_sandbox_")  # must precede RLIMIT_FSIZE = 0
    proto = sys.stdout
    _install_limits()
    signal.signal(signal.SIGALRM, _on_timeout)
    signal.signal(signal.SIGXCPU, _on_timeout)
    proto.write(json.dumps({"ready": True, "pandas": pd.__version__}) + "\n")
    proto.flush()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            job = json.loads(line)
        except json.JSONDecodeError as exc:
            out = {"ok": False, "error": f"bad job: {exc}", "error_type": "ProtocolError"}
        else:
            try:
                out = _run_job(job, pd, to_result)
            except BaseException as exc:  # noqa: BLE001
                out = {"ok": False, "error": str(exc)[:2000], "error_type": type(exc).__name__}
            out["id"] = job.get("id")
        proto.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
        proto.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
