# FinCodeSynth Phase 1 – Engineering Design and Data Contract

Status: working contract for Phase 1 (dataset selection, curation, validation and partitioning).
Scope: Option A – SQL **and** Python/Pandas.
Branch: `shreyadg56/phase1-dataset-curation`.

This document is the single source of truth for how Phase 1 artefacts are built. Every
definition here (keys, normalisation, execution, comparison, splitting) is implemented in code
under `src/fincode_synth/` and is cited by the reports, so the thesis can quote one definition.

## 1. Phase 1 deliverables

| ID | Deliverable | Code | Outputs |
|---|---|---|---|
| 1A | Existing dataset audit (v1) | `fincode_synth.audit` | `reports/phase1a/*`, `notebooks/01_existing_dataset_audit.ipynb` |
| 1B | Public dataset ingestion + manifests | `fincode_synth.ingest` | `data/raw/<source>/` (git-ignored), `data/manifests/<source>.json`, `reports/phase1b/*` |
| 1C | Synthetic v2 generator | `fincode_synth.synthetic_v2` | `data/synthetic/v2/*`, schema catalogue, business-rule dictionary |
| 1D | Paired SQL/Pandas financial benchmark | `fincode_synth.paired` | `data/paired/*`, task contracts, independent expected outputs |
| 1E | Validation, dedup, leakage-safe partitioning, freeze | `fincode_synth.curation` | `data/curated/v2.0/*`, `FROZEN_MANIFEST.json` |
| 1F | EDA + research documentation | `fincode_synth.eda` | `reports/phase1f/*`, notebooks, dataset cards, methodology |

The v1 corpus (`data/processed`, `data/splits`, `data/raw/csv`, `data/raw/finance_fixture.db`) is kept
unchanged as **FinCodeSynth Synthetic Dataset v1**: a reproducible development and in-template
baseline fixture. It is not the headline benchmark.

## 2. Environment

* Interpreter: Python 3.13 with pandas 3.0, numpy 2.x, pyarrow, openpyxl, PyYAML, nbformat,
  nbclient, ipykernel, pytest 8.3, sqlparse (see `requirements-phase1.txt`).
* matplotlib / scikit-learn / scipy are **not** required by Phase 1. Charts are written as SVG by
  `fincode_synth.eda.svgchart` (stdlib only), which keeps figures diff-able and dependency-free.
* SQLite is the execution dialect (Python's bundled SQLite, version recorded in every artefact).
* Every generated artefact records `fincode_synth.common.env.environment()`: Python, pandas,
  numpy, SQLite versions, platform, git commit, dirty flag, UTC timestamp, seed.

## 3. Conventions for code

* Modules are runnable as `python -m fincode_synth.<pkg>.<module> --help` (argparse).
* Deterministic: every random choice takes an explicit seed; outputs are sorted before writing;
  JSON is written with `sort_keys=True, ensure_ascii=False` and a trailing newline.
* No network access inside library code except `fincode_synth.ingest`.
* Tests are `unittest.TestCase` classes (runnable by pytest and by `python -m unittest`).
* Never lowercase identifiers, string literals, currency codes or account codes during
  normalisation. Case folding is applied only to SQL keywords.

## 4. Record keys and normalisation (used by 1A, 1E)

Implemented in `fincode_synth.common.normalize` and `fincode_synth.common.keys`.

| Key | Definition |
|---|---|
| `record_id` | the record identifier (`id` in v1, `task_id` in v2) |
| `content_without_id` | canonical JSON of the record minus its identifier |
| `code_exact` | the reference code string, byte for byte |
| `code_norm` | SQL: `sqlparse.format(code, keyword_case="upper", strip_comments=True, reindent=False)`, function names (identifier followed by `(`) upper-cased, whitespace collapsed and trailing `;` removed. Python: `ast.dump(ast.parse(code))` (formatting and comments removed) |
| `code_shape` | `code_exact` with ISO dates `\d{4}-\d{2}-\d{2}` → `<DATE>`, then numbers `(?<![A-Za-z_])\d+(?:\.\d+)?` → `<NUM>`, then whitespace collapsed. (Matches the Phase 1A definition: masks numeric and ISO-date literals, preserves everything else.) |
| `code_skeleton` | `code_shape` with string literals also masked (`'…'`/`"…"` → `<STR>`) |
| `code_struct` | operation skeleton: SQL – keywords/operators kept, identifiers → `<ID>`, literals masked; Python – AST node-type sequence with identifiers and constants masked |
| `intent_exact` | the natural-language request string |
| `intent_norm` | NFKC, lowercased **for NL only**, punctuation stripped, whitespace collapsed |
| `intent_template` | `intent_norm` with dates, numbers, quarter/month names and quoted values masked |
| `prompt_schema` | `intent_exact` + canonical JSON of the schema context (what a model actually sees) |
| `schema_id` | declared schema identifier |
| `generator_family` | v1: exact generator template recovered by replaying the seed-42 generator with a recording RNG (`fincode_synth.audit.v1_lineage`); v2: `template_family_id` |

Near-duplicates: character 5-gram MinHash (128 permutations: `hashlib.blake2b` base hash, then
`(a·h + b) mod (2³¹−1)` universal permutations vectorised with numpy) with LSH banding, every
candidate pair confirmed by exact shingle Jaccard ≥ 0.9 on intents and ≥ 0.9 on `code_norm`.

## 5. Sandboxed execution (used by 1A, 1C, 1D, 1E)

Implemented in `fincode_synth.execution`.

### 5.1 SQL – `sql_runner.run_sql(code, db_path, *, timeout_s=5.0, max_rows=200_000)`
* Connection: `sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True)`.
* `set_authorizer`: allow only `SQLITE_SELECT`, `SQLITE_READ`, `SQLITE_FUNCTION`,
  `SQLITE_RECURSIVE`; deny everything else (writes, ATTACH, PRAGMA, DDL, transactions).
* `set_progress_handler` every 1,000 VM instructions aborts after `timeout_s` wall-clock.
* Single statement only (a trailing `;` is allowed); results fetched up to `max_rows + 1` to set a
  `truncated` flag.

### 5.2 Python/Pandas – `py_runner.PythonSandbox`
* A persistent worker process started as `python -I -m fincode_synth.execution._py_worker`
  (isolated mode), restarted after any crash or timeout. Jobs are JSON lines over stdin/stdout.
* Per job: fresh namespace; fixtures loaded as DataFrames bound to their table names (mode
  `frames`), or, for v1 code that calls `pd.read_csv("data/raw/csv/<t>.csv")`, `pd.read_csv` is
  wrapped so it may only read files under the job's fixture directory (mode `v1_files`).
* Static policy (AST) before execution: imports limited to `pandas, numpy, math, datetime,
  decimal, re, statistics, collections, itertools, functools`; no names/attributes starting with
  `__`; no `exec, eval, compile, open, input, globals, locals, vars, getattr, setattr, delattr,
  breakpoint, __import__`; no writer/IO attributes (`to_csv, to_parquet, to_excel, to_pickle,
  to_sql, to_json, to_html, read_pickle, read_sql, system, popen`).
* Limits: `resource.RLIMIT_CPU`, `RLIMIT_FSIZE`=0, wall-clock watchdog (default 20 s).
* The program's answer is the variable `result` (DataFrame, Series or scalar).

### 5.3 Canonical result form – `results.Result`
```json
{"kind": "frame" | "scalar", "columns": ["..."], "rows": [[...]], "truncated": false}
```
* DataFrame: a non-default index is reset into columns (so `groupby` keys become columns).
* Series: converted to a two-column frame (index, values) unless it has a default index.
* Values: NaN/None/NaT → `null`; numpy scalars → Python; `Decimal` → float; timestamps at
  midnight → `YYYY-MM-DD`, else `YYYY-MM-DD HH:MM:SS` (SQLite's text form); booleans kept as booleans.

### 5.4 Comparison – `compare.compare_results(pred, gold, rules)`
Defaults (documented per task when overridden):
* Column **names ignored**, column **order significant** unless `allow_column_permutation`; the
  number of columns must match.
* Row order ignored (multiset comparison) unless `order_matters` (tasks with explicit ORDER BY
  semantics such as top-N rankings).
* Duplicates are significant (multiset, not set).
* Numbers: `|a-b| <= abs_tol + rel_tol*|b|` with `abs_tol=1e-6`, `rel_tol=1e-9`; money in minor
  units compares exactly; per-task `round_dp` may be set.
* `null` equals `null`; booleans equal SQLite 0/1.
* A scalar equals a 1×1 frame holding the same value.
* Execution errors, timeouts and truncated results never match.

## 6. Unified record schema v2

JSON Schema: `configs/record_schema_v2.json`; validator: `fincode_synth.common.records`.

```json
{
  "task_id": "FCS2-<SRC>-<DOMAIN>-<n>-<variant:02d>-<SQL|PY>",
  "task_family_id": "FCS2-<SRC>-<DOMAIN>-<n>",
  "template_family_id": "<source-or-generator template>",
  "dataset_version": "2.0.0",
  "corpus": "general_sql | general_python | finance_sql | finance_python | paired_financial | external_eval",
  "language": "sql | python",
  "dialect": "sqlite | pandas",
  "domain": "retail | banking | accounting | trading | risk | regulatory | corporate_reporting | general",
  "task_type": "<fine-grained label>",
  "task_category": "loading | filtering | cleaning | joining | aggregation | validation | reconciliation | reshaping | calculation",
  "difficulty": "basic | intermediate | advanced",
  "source": {"dataset": "", "source_record_id": "", "data_origin": "synthetic | real | derived | benchmark",
             "license": "", "source_version": "", "url": ""},
  "intent": {"text": "", "style": "formal | conversational | abbreviated | business_terminology | ambiguous | compound",
             "canonical": "", "ambiguity_status": "unambiguous | resolved_by_context | requires_clarification"},
  "schema": {"schema_id": "", "db_id": "", "tables": [{"name": "", "description": "",
             "columns": [{"name": "", "type": "", "description": "", "unit": "", "nullable": true,
                          "primary_key": false, "foreign_key": null, "allowed_values": null,
                          "additivity": "additive | semi_additive | non_additive | identifier | attribute"}]}],
             "joins": [{"left": "t.c", "right": "u.d", "cardinality": "many_to_one"}],
             "business_context": {"reporting_currency": null, "as_of_date": null, "fiscal_year_start_month": null, "rule_ids": []}},
  "reference": {"code": "", "result_variable": "result"},
  "contract": {"output_grain": [], "measures": [], "units": null, "currency_basis": null, "revenue_basis": null, "order_matters": false},
  "tests": [{"fixture_id": "", "expected": {"kind": "frame", "columns": [], "rows": []},
             "ground_truth": "independent_oracle | hand_derived | gold_execution"}],
  "lineage": {"generator": "", "generator_version": "", "seed": null, "template_id": "", "transformations": []},
  "keys": {"code_shape": "", "intent_template": "", "prompt_schema_sha256": ""},
  "validation": {"syntax_ok": null, "exec_ok": null, "matches_expected": null, "gates": {}},
  "split": null,
  "eval_slices": []
}
```
Task framework: `fincode_synth.tasks` (`fixtures.py` typed fixtures → CSV + SQLite with PK/FK/CHECK;
`spec.py` `TaskSpec` = one task family; `build.py` validates every reference against an
independent oracle on every fixture and emits one record per language × intent variant).

Model inputs may contain only `intent.text`, `schema` and `schema.business_context`.
`reference`, `tests`, `contract` and `validation` must never enter a prompt.

`ground_truth` makes the strength of each expected output explicit: `independent_oracle` (computed by
a separate pure-Python implementation of the business rule), `hand_derived` (small fixture worked
by hand and asserted in tests), `gold_execution` (executing a benchmark's own gold query – weakest;
used for external benchmarks only).

## 7. Quality gates (1E, `configs/quality_rules.yaml`)

| Gate | Pass condition |
|---|---|
| provenance | `source.dataset`, `source.license`, `source.url`/generator recorded |
| schema_validity | every table/column referenced by the reference exists in the declared schema and fixture |
| syntax | SQL compiles in SQLite (`EXPLAIN`), Python parses (`ast`) |
| execution | reference runs in the sandbox without error, non-truncated |
| financial_correctness | reference output equals the independent expected output on every fixture |
| ground_truth | at least one test with `ground_truth` ≠ `gold_execution` for curated finance records |
| non_degenerate | expected output is not empty / all-null / all-zero unless the task contract says so |
| duplicate_control | not an exact duplicate (`prompt_schema`, `code_norm`) of a kept record |
| leakage_control | no prohibited overlap across partitions (section 8) |
| metadata_completeness | all mandatory fields populated |
| reproducibility | dataset version, seed and transformation list recorded |

## 8. Leakage-safe partitioning (1E, `configs/dataset_splits.yaml`)

* Grouping unit: `task_family_id` (all paraphrases and both language variants of a task stay
  together). Families are additionally merged when they share `code_norm` or `prompt_schema`
  (union-find), so no exact target or exact prompt can cross a partition boundary.
* Held-out evaluation slices are carved **before** the train/validation split:
  * `unseen_schema` – whole schemas (databases) never seen in training;
  * `unseen_template` – whole template families never seen in training;
  * `paraphrase` – alternative request styles of held-out families;
  * `financial_edge_case` – nulls, cancellations, duplicates, FX, sign conventions;
  * `paired_real_world` – UCI Online Retail II and SEC tasks (never used for training);
  * `external` – DS-1000 Pandas and reserved finance-SQL databases (evaluation only);
  * `in_distribution` – new families from seen templates and schemas.
* Acceptance (verified by `fincode_synth.curation.leakage`): validation and every test slice share
  **zero** exact `prompt_schema`, `code_exact` and `code_norm` keys with training; each slice is
  disjoint from training at the level it claims (schema, template, family).
* Frozen test manifests list `task_id` + SHA-256 of each record; any change fails the freeze check.

## 9. Directory layout

```
configs/                      dataset_sources.yaml, dataset_splits.yaml, quality_rules.yaml, record_schema_v2.json
data/raw/csv, finance_fixture.db   v1 fixture (tracked)
data/raw/<source>/            downloaded public data (git-ignored)
data/manifests/<source>.json  provenance: URLs, version, licence, sha256, sizes, counts (tracked)
data/synthetic/v2/            synthetic v2 fixtures + tasks
data/paired/                  paired real-world benchmark (tasks, fixtures, expected outputs)
data/interim/                 scratch (git-ignored)
data/curated/v2.0/            frozen corpora, splits, evaluation slices, FROZEN_MANIFEST.json
reports/phase1a … phase1f/    machine-readable evidence (JSON/CSV) + SVG figures + Markdown reports
notebooks/                    executed notebooks (outputs stored)
docs/phase1/                  this design, methodology, business rules, schema catalogue, dataset cards
```
