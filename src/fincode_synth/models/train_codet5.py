"""Fine-tune CodeT5 for FinCodeSynth.

This script requires the optional Hugging Face training stack and a suitable GPU
for larger models. Use Salesforce/codet5-small for a quick smoke test.
"""
from __future__ import annotations

import argparse
from typing import Any, Dict

from datasets import Dataset
from transformers import (
    AutoModelForSeq2SeqLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
)

from fincode_synth.evaluation.metrics import load_jsonl


def to_dataset(path: str) -> Dataset:
    records = load_jsonl(path)
    return Dataset.from_list([
        {
            "input_text": f"Generate {rec['language']} code for finance task. Schema: {rec.get('schema_context', {})}. Request: {rec['intent']}",
            "target_text": rec["code"],
        }
        for rec in records
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune CodeT5 on FinCodeSynth.")
    parser.add_argument("--train", required=True)
    parser.add_argument("--validation", required=True)
    parser.add_argument("--model-name", default="Salesforce/codet5-small")
    parser.add_argument("--output-dir", default="outputs/codet5-fincode")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--max-source-length", type=int, default=384)
    parser.add_argument("--max-target-length", type=int, default=256)
    args = parser.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)
    model = AutoModelForSeq2SeqLM.from_pretrained(args.model_name)
    train_ds = to_dataset(args.train)
    val_ds = to_dataset(args.validation)

    def preprocess(batch: Dict[str, Any]) -> Dict[str, Any]:
        model_inputs = tokenizer(batch["input_text"], max_length=args.max_source_length, truncation=True)
        labels = tokenizer(text_target=batch["target_text"], max_length=args.max_target_length, truncation=True)
        model_inputs["labels"] = labels["input_ids"]
        return model_inputs

    train_ds = train_ds.map(preprocess, batched=True, remove_columns=train_ds.column_names)
    val_ds = val_ds.map(preprocess, batched=True, remove_columns=val_ds.column_names)

    training_args = Seq2SeqTrainingArguments(
        output_dir=args.output_dir,
        evaluation_strategy="epoch",
        save_strategy="epoch",
        learning_rate=args.learning_rate,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        num_train_epochs=args.epochs,
        predict_with_generate=True,
        logging_steps=50,
        save_total_limit=2,
        fp16=False,
        report_to=[],
    )
    trainer = Seq2SeqTrainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        data_collator=DataCollatorForSeq2Seq(tokenizer, model=model),
    )
    trainer.train()
    trainer.save_model(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    print(f"Saved fine-tuned model to {args.output_dir}")


if __name__ == "__main__":
    main()
