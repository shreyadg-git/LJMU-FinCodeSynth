"""Evaluation metrics for FinCodeSynth predictions."""
from __future__ import annotations

import ast
import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple


def normalise_code(code: str) -> str:
    """Normalise code for exact-match comparison."""
    code = code.strip()
    code = re.sub(r"\s+", " ", code)
    code = code.replace(" ;", ";")
    return code.lower()


def exact_match(prediction: str, reference: str) -> int:
    return int(normalise_code(prediction) == normalise_code(reference))


def tokenise(code: str) -> List[str]:
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+\.\d+|\d+|==|!=|<=|>=|[()\[\]{}.,;:+\-*/%=<>]", code)


def sentence_bleu(reference: str, prediction: str, max_n: int = 4) -> float:
    """Small dependency-free BLEU implementation for code-token sequences."""
    ref = tokenise(reference)
    pred = tokenise(prediction)
    if not pred:
        return 0.0
    precisions = []
    for n in range(1, max_n + 1):
        ref_ngrams = Counter(tuple(ref[i:i+n]) for i in range(max(len(ref) - n + 1, 0)))
        pred_ngrams = Counter(tuple(pred[i:i+n]) for i in range(max(len(pred) - n + 1, 0)))
        overlap = sum((pred_ngrams & ref_ngrams).values())
        total = max(sum(pred_ngrams.values()), 1)
        precisions.append((overlap + 1) / (total + 1))
    brevity_penalty = 1.0 if len(pred) > len(ref) else math.exp(1 - len(ref) / max(len(pred), 1))
    return float(brevity_penalty * math.exp(sum(math.log(p) for p in precisions) / max_n))


def syntax_ok_python(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def syntax_ok_sql(code: str) -> bool:
    stripped = code.strip().lower()
    if not stripped:
        return False
    return stripped.startswith("select") and stripped.endswith(";") and " from " in stripped


def execute_sql(sql: str, sqlite_db: str | Path) -> Tuple[bool, List[Tuple[Any, ...]] | str]:
    try:
        con = sqlite3.connect(str(sqlite_db))
        cur = con.execute(sql)
        rows = cur.fetchall()
        con.close()
        return True, rows
    except Exception as exc:
        return False, str(exc)


def sql_execution_match(prediction: str, reference: str, sqlite_db: str | Path) -> int:
    ok_pred, rows_pred = execute_sql(prediction, sqlite_db)
    ok_ref, rows_ref = execute_sql(reference, sqlite_db)
    return int(ok_pred and ok_ref and rows_pred == rows_ref)


def language_syntax_ok(language: str, code: str) -> bool:
    if language == "python":
        return syntax_ok_python(code)
    if language == "sql":
        return syntax_ok_sql(code)
    return False


def load_jsonl(path: str | Path) -> List[Dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
