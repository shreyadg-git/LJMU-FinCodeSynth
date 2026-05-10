"""Generate FinCodeSynth predictions from a fine-tuned CodeT5 model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from fincode_synth.evaluation.metrics import load_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CodeT5 inference.")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="outputs/codet5_predictions.jsonl")
    parser.add_argument("--max-source-length", type=int, default=384)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--num-beams", type=int, default=4)
    args = parser.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.model_dir)
    model = AutoModelForSeq2SeqLM.from_pretrained(args.model_dir)
    records = load_jsonl(args.input)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as f:
        for rec in records:
            prompt = f"Generate {rec['language']} code for finance task. Schema: {rec.get('schema_context', {})}. Request: {rec['intent']}"
            encoded = tokenizer(prompt, return_tensors="pt", max_length=args.max_source_length, truncation=True)
            generated = model.generate(**encoded, max_new_tokens=args.max_new_tokens, num_beams=args.num_beams)
            prediction = tokenizer.decode(generated[0], skip_special_tokens=True)
            f.write(json.dumps({"id": rec["id"], "prediction": prediction}, ensure_ascii=False) + "\n")
    print(f"Wrote predictions to {output}")


if __name__ == "__main__":
    main()
