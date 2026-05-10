# Model Card Template: FinCodeSynth Code Generation Model

## Model details
- Base model:
- Fine-tuning dataset:
- Training date:
- Training hardware:
- Number of epochs:
- Learning rate:
- Batch size:

## Intended use
Generate draft Python/Pandas or SQL for financial data pipeline tasks from natural-language analyst requests.

## Limitations
The model output must be reviewed by a qualified analyst or engineer before execution in any production or regulated environment.

## Evaluation
Report at least:
- Exact-match accuracy.
- BLEU or token-level similarity.
- Syntax validity.
- SQL execution correctness on the fixture database.
- Human review scores for a sampled subset.

## Risk controls
- Schema grounding required.
- No direct execution in production.
- Logging of prompt, schema context, generated code, reviewer and approval status.
- Unit tests for generated code when feasible.
