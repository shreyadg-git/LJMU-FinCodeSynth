# FinCodeSynth Code and Dataset Package

This package accompanies the Master's thesis **FinCodeSynth - Natural Language-Driven Code Generation for Financial Data Pipelines**. It contains a reproducible synthetic finance dataset, model training scripts, baseline models, and an evaluation harness for natural-language-to-code generation over Python/Pandas and SQL financial data pipeline tasks.

The dataset is synthetic and public-safe. It does not contain customer data, proprietary financial records, or confidential institutional data. It is designed for thesis experimentation, reproducibility demonstrations, and academic prototyping.

## Contents

```text
FinCodeSynth_Code_Dataset_20260510/
|-- data/
|   |-- raw/csv/                         # Synthetic financial tables for execution tests
|   |-- raw/finance_fixture.db            # SQLite database built from synthetic CSVs
|   |-- processed/fincode_sql.jsonl       # 5,000 NL-to-SQL examples
|   |-- processed/fincode_python.jsonl    # 3,000 NL-to-Pandas examples
|   |-- processed/fincode_all.jsonl       # 8,000 combined examples
|   `-- splits/                           # 70/15/15 train, validation and test splits
|-- src/fincode_synth/
|   |-- data/generate_synthetic_dataset.py
|   |-- evaluation/metrics.py
|   |-- evaluation/evaluate.py
|   `-- models/
|       |-- baseline_retrieval.py
|       |-- train_codet5.py
|       `-- infer_codet5.py
|-- docs/
|-- notebooks/
`-- tests/
```

## Quick start

Create an environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Regenerate the dataset if needed:

```bash
python -m fincode_synth.data.generate_synthetic_dataset --output-dir . --sql-count 5000 --python-count 3000 --seed 42
```

Run the TF-IDF retrieval baseline:

```bash
python -m fincode_synth.models.baseline_retrieval \
  --train data/splits/train.jsonl \
  --test data/splits/test.jsonl \
  --output outputs/retrieval_predictions.jsonl
```

Evaluate predictions:

```bash
python -m fincode_synth.evaluation.evaluate \
  --gold data/splits/test.jsonl \
  --predictions outputs/retrieval_predictions.jsonl \
  --sqlite-db data/raw/finance_fixture.db \
  --output outputs/evaluation_report.json
```

Fine-tune CodeT5, optional and GPU recommended:

```bash
python -m fincode_synth.models.train_codet5 \
  --train data/splits/train.jsonl \
  --validation data/splits/validation.jsonl \
  --model-name Salesforce/codet5-small \
  --output-dir outputs/codet5-fincode \
  --epochs 3 \
  --batch-size 8
```

Generate predictions from a fine-tuned model:

```bash
python -m fincode_synth.models.infer_codet5 \
  --model-dir outputs/codet5-fincode \
  --input data/splits/test.jsonl \
  --output outputs/codet5_predictions.jsonl
```

## Dataset fields

Each JSONL record includes:

- `id`: stable example identifier.
- `language`: `sql` or `python`.
- `intent`: natural-language analyst request.
- `rewritten_intent`: normalised or clarified intent.
- `code`: target SQL query or Python/Pandas snippet.
- `domain`: finance.
- `task_type`: aggregation, cleaning, validation, joining, risk, reporting, and similar pipeline classes.
- `difficulty`: basic, intermediate, or advanced.
- `schema_context`: table and column context needed by schema-aware models.
- `tags`: searchable metadata tags.

## Academic note

The thesis proposal refers to public data collection from sources such as CoNaLa, MBPP, Spider, Stack Overflow, GitHub and Kaggle. This package provides a synthetic thesis-ready dataset and reproducible code scaffold. Before making claims based on real-world institutional performance, replace or augment these synthetic examples with supervisor-approved public datasets or institution-approved datasets, then rerun the training and evaluation pipeline.
