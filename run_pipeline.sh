#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="${PYTHONPATH:-}:$(pwd)/src"
python -m fincode_synth.data.generate_synthetic_dataset --output-dir . --sql-count 5000 --python-count 3000 --seed 42
python -m fincode_synth.models.baseline_retrieval --train data/splits/train.jsonl --test data/splits/test.jsonl --output outputs/retrieval_predictions.jsonl
python -m fincode_synth.evaluation.evaluate --gold data/splits/test.jsonl --predictions outputs/retrieval_predictions.jsonl --sqlite-db data/raw/finance_fixture.db --output outputs/evaluation_report.json
