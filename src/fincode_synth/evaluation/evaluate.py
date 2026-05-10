"""Evaluate FinCodeSynth predictions against gold JSONL records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from fincode_synth.evaluation.metrics import (
    exact_match,
    language_syntax_ok,
    load_jsonl,
    sentence_bleu,
    sql_execution_match,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate predictions for FinCodeSynth.")
    parser.add_argument("--gold", required=True, help="Gold JSONL with id and code fields")
    parser.add_argument("--predictions", required=True, help="Prediction JSONL with id and prediction fields")
    parser.add_argument("--sqlite-db", default=None, help="SQLite DB for SQL execution matching")
    parser.add_argument("--output", default="outputs/evaluation_report.json")
    args = parser.parse_args()

    gold_records = {rec["id"]: rec for rec in load_jsonl(args.gold)}
    pred_records = {rec["id"]: rec for rec in load_jsonl(args.predictions)}

    rows = []
    for rec_id, gold in gold_records.items():
        pred = pred_records.get(rec_id, {}).get("prediction", "")
        reference = gold["code"]
        lang = gold["language"]
        row: Dict[str, Any] = {
            "id": rec_id,
            "language": lang,
            "exact_match": exact_match(pred, reference),
            "bleu": sentence_bleu(reference, pred),
            "syntax_ok": int(language_syntax_ok(lang, pred)),
        }
        if args.sqlite_db and lang == "sql":
            row["sql_execution_match"] = sql_execution_match(pred, reference, args.sqlite_db)
        rows.append(row)

    def avg(key: str) -> float:
        vals = [r[key] for r in rows if key in r]
        return sum(vals) / len(vals) if vals else 0.0

    report = {
        "n_gold": len(gold_records),
        "n_predictions": len(pred_records),
        "overall": {
            "exact_match": avg("exact_match"),
            "bleu": avg("bleu"),
            "syntax_ok": avg("syntax_ok"),
            "sql_execution_match": avg("sql_execution_match") if args.sqlite_db else None,
        },
        "by_language": {},
        "records": rows[:200],
    }
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        report["by_language"][lang] = {
            "count": len(subset),
            "exact_match": sum(r["exact_match"] for r in subset) / len(subset),
            "bleu": sum(r["bleu"] for r in subset) / len(subset),
            "syntax_ok": sum(r["syntax_ok"] for r in subset) / len(subset),
        }
        exec_vals = [r["sql_execution_match"] for r in subset if "sql_execution_match" in r]
        if exec_vals:
            report["by_language"][lang]["sql_execution_match"] = sum(exec_vals) / len(exec_vals)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["overall"], indent=2))
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
