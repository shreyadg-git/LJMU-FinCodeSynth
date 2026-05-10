"""TF-IDF nearest-neighbour baseline for NL-to-code generation."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from fincode_synth.evaluation.metrics import load_jsonl


def simple_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


def fallback_predict(train: List[Dict[str, Any]], test: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    train_tokens = [simple_tokens(rec["intent"]) for rec in train]
    preds = []
    for item in test:
        q = simple_tokens(item["intent"])
        best_idx, best_score = 0, -1.0
        for i, toks in enumerate(train_tokens):
            score = len(q & toks) / max(len(q | toks), 1)
            if train[i].get("language") == item.get("language"):
                score += 0.01
            if score > best_score:
                best_idx, best_score = i, score
        preds.append({"id": item["id"], "prediction": train[best_idx]["code"], "nearest_train_id": train[best_idx]["id"], "score": best_score})
    return preds


def sklearn_predict(train: List[Dict[str, Any]], test: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    train_texts = [f"{rec['language']} {rec['task_type']} {rec['intent']}" for rec in train]
    test_texts = [f"{rec['language']} {rec['task_type']} {rec['intent']}" for rec in test]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
    x_train = vectorizer.fit_transform(train_texts)
    x_test = vectorizer.transform(test_texts)
    sims = cosine_similarity(x_test, x_train)
    preds = []
    for row_idx, item in enumerate(test):
        row = sims[row_idx].copy()
        for col_idx, train_rec in enumerate(train):
            if train_rec["language"] == item["language"]:
                row[col_idx] += 0.05
        best_idx = int(row.argmax())
        preds.append({"id": item["id"], "prediction": train[best_idx]["code"], "nearest_train_id": train[best_idx]["id"], "score": float(row[best_idx])})
    return preds


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TF-IDF retrieval baseline.")
    parser.add_argument("--train", required=True)
    parser.add_argument("--test", required=True)
    parser.add_argument("--output", default="outputs/retrieval_predictions.jsonl")
    args = parser.parse_args()

    train = load_jsonl(args.train)
    test = load_jsonl(args.test)
    try:
        preds = sklearn_predict(train, test)
    except Exception as exc:
        print(f"scikit-learn baseline failed; falling back to token overlap: {exc}")
        preds = fallback_predict(train, test)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as f:
        for pred in preds:
            f.write(json.dumps(pred, ensure_ascii=False) + "\n")
    print(f"Wrote {len(preds)} predictions to {output}")


if __name__ == "__main__":
    main()
