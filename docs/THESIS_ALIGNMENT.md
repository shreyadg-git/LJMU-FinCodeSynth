# Alignment with the FinCodeSynth Thesis

| Thesis objective | Package support |
|---|---|
| Conduct domain-specific NL-to-code research | README, dataset card and thesis-aligned folder structure |
| Curate or construct finance-specific corpora | `fincode_sql.jsonl`, `fincode_python.jsonl`, train/validation/test splits |
| Implement a CodeT5-based transformer model | `train_codet5.py` and `infer_codet5.py` |
| Compare with baseline models | `baseline_retrieval.py` implements a reproducible TF-IDF retrieval baseline |
| Evaluate using BLEU, exact match, functional correctness and syntax validity | `metrics.py` and `evaluate.py` |
| Analyse robustness and generalisation | split files include schema context and template-level variation; users can hold out schema families for further work |
| Support auditability and reproducibility | deterministic dataset generation, SQLite fixture, documented commands and JSONL schemas |

## Suggested experiment table for thesis Chapter 4/5

| Experiment | Training data | Model | Metric focus | Expected insight |
|---|---|---|---|---|
| Baseline retrieval | Train split | TF-IDF nearest neighbour | Exact match, BLEU | Shows how far lexical similarity can go |
| General CodeT5 fine-tuning | Combined train split | CodeT5-small/base | Syntax and exact match | Establishes generation baseline |
| Finance-only ablation | Finance examples by task type | CodeT5 | Functional correctness | Measures domain adaptation value |
| Constrained decoding review | SQL subset | CodeT5 + SQL parsing filter | SQL syntax validity | Tests whether validity filters reduce unusable outputs |
| Unseen schema evaluation | Held-out schema family | Best model | Functional correctness | Tests schema generalisation |
