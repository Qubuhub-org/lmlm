"""Command-line interface for the LMLM core."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .benchmark import run_benchmark
from .config import LMLMConfig
from .evaluate import evaluate_file
from .runtime import LMLMRuntime
from .tokenizer import BPETokenizer, ByteTokenizer
from .training import train_from_text
from .datasets import build_dataset_manifest, read_corpus_file
from .tokenizer_bundle import export_tokenizer_bundle
from .nano_preflight import run_nano_preflight


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lmlm", description="Train and run the in-built LMLM model locally."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init-config", help="write a starter model config")
    init.add_argument("path", type=Path)
    init.add_argument("--context-length", type=int, default=128)
    init.add_argument("--hidden-size", type=int, default=128)
    init.add_argument("--layers", type=int, default=2)
    init.add_argument("--heads", type=int, default=4)

    tokenize = commands.add_parser("tokenize", help="encode text as UTF-8 byte tokens")
    tokenize.add_argument("text")

    train = commands.add_parser("train", help="train from a local UTF-8 corpus")
    train.add_argument("corpus", type=Path)
    train.add_argument("--output", type=Path, default=Path("artifacts/lmlm.pt"))
    train.add_argument("--steps", type=int, default=100)
    train.add_argument("--batch-size", type=int, default=8)
    train.add_argument("--learning-rate", type=float, default=3e-4)
    train.add_argument("--context-length", type=int, default=128)
    train.add_argument("--hidden-size", type=int, default=128)
    train.add_argument("--layers", type=int, default=2)
    train.add_argument("--heads", type=int, default=4)
    train.add_argument("--device", default="auto")
    train.add_argument("--seed", type=int, default=17)
    train.add_argument("--tokenizer", choices=("byte", "bpe"), default=None)
    train.add_argument("--vocab-size", type=int, default=512)
    train.add_argument("--min-frequency", type=int, default=2)
    train.add_argument("--weight-decay", type=float, default=0.01)
    train.add_argument("--gradient-clip", type=float, default=1.0)
    train.add_argument("--validation-corpus", type=Path)
    train.add_argument("--history", type=Path)
    train.add_argument("--checkpoint-dir", type=Path)
    train.add_argument("--eval-every", type=int, default=25)
    train.add_argument("--save-every", type=int, default=0)
    train.add_argument("--resume-from", type=Path)

    tokenizer_train = commands.add_parser("tokenizer-train", help="train and export an exact-size local BPE tokenizer")
    tokenizer_train.add_argument("corpus", type=Path)
    tokenizer_train.add_argument("--output", type=Path, required=True)
    tokenizer_train.add_argument("--vocab-size", type=int, default=32_768)
    tokenizer_train.add_argument("--min-frequency", type=int, default=2)

    manifest = commands.add_parser("dataset-manifest", help="validate train/validation/test corpus splits")
    manifest.add_argument("--train", nargs="+", type=Path, required=True)
    manifest.add_argument("--validation", nargs="+", type=Path, required=True)
    manifest.add_argument("--test", nargs="+", type=Path, required=True)
    manifest.add_argument("--output", type=Path, required=True)

    nano_preflight = commands.add_parser("nano-preflight", help="validate Nano dataset/tokenizer readiness without training")
    nano_preflight.add_argument("--train", nargs="+", type=Path, required=True)
    nano_preflight.add_argument("--validation", nargs="+", type=Path, required=True)
    nano_preflight.add_argument("--test", nargs="+", type=Path, required=True)
    nano_preflight.add_argument("--output-dir", type=Path, default=Path("artifacts/nano-preflight"))
    nano_preflight.add_argument("--vocab-size", type=int, default=32_768)
    nano_preflight.add_argument("--min-frequency", type=int, default=2)

    generate = commands.add_parser("generate", help="generate from a local checkpoint")
    generate.add_argument("checkpoint", type=Path)
    generate.add_argument("prompt")
    generate.add_argument("--max-new-tokens", type=int, default=80)
    generate.add_argument("--temperature", type=float, default=0.8)
    generate.add_argument("--top-k", type=int, default=40)
    generate.add_argument("--device", default="auto")

    evaluate = commands.add_parser(
        "evaluate", help="measure next-token loss and perplexity on local text"
    )
    evaluate.add_argument("checkpoint", type=Path)
    evaluate.add_argument("corpus", type=Path)
    evaluate.add_argument("--device", default="auto")

    benchmark = commands.add_parser(
        "benchmark", help="train and compare local byte/BPE models on held-out text"
    )
    benchmark.add_argument("corpus", type=Path)
    benchmark.add_argument("--output-dir", type=Path, default=Path("artifacts/benchmark"))
    benchmark.add_argument("--tokenizer", choices=("both", "byte", "bpe"), default="both")
    benchmark.add_argument("--train-ratio", type=float, default=0.8)
    benchmark.add_argument("--validation-ratio", type=float, default=0.1)
    benchmark.add_argument("--test-ratio", type=float, default=0.1)
    benchmark.add_argument("--steps", type=int, default=100)
    benchmark.add_argument("--batch-size", type=int, default=8)
    benchmark.add_argument("--learning-rate", type=float, default=3e-4)
    benchmark.add_argument("--eval-every", type=int, default=25)
    benchmark.add_argument("--seed", type=int, default=17)
    benchmark.add_argument("--context-length", type=int, default=128)
    benchmark.add_argument("--hidden-size", type=int, default=128)
    benchmark.add_argument("--layers", type=int, default=2)
    benchmark.add_argument("--heads", type=int, default=4)
    benchmark.add_argument("--device", default="auto")
    benchmark.add_argument("--vocab-size", type=int, default=512)
    benchmark.add_argument("--min-frequency", type=int, default=2)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "init-config":
        config = LMLMConfig(
            context_length=args.context_length,
            hidden_size=args.hidden_size,
            num_layers=args.layers,
            num_heads=args.heads,
        )
        args.path.parent.mkdir(parents=True, exist_ok=True)
        args.path.write_text(
            json.dumps(config.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        print(f"Wrote {args.path}")
    elif args.command == "tokenize":
        print(json.dumps(ByteTokenizer().encode(args.text), ensure_ascii=False))
    elif args.command == "train":
        if args.resume_from is not None:
            if args.tokenizer is not None:
                raise SystemExit("--tokenizer cannot be overridden when resuming; tokenizer is restored from the checkpoint")
            tokenizer = None
            config = None
        else:
            tokenizer_kind = args.tokenizer or "byte"
            if tokenizer_kind == "bpe":
                corpus = args.corpus.read_text(encoding="utf-8")
                tokenizer = BPETokenizer.train(
                    corpus,
                    vocab_size=args.vocab_size,
                    min_frequency=args.min_frequency,
                )
            else:
                tokenizer = ByteTokenizer()
            config = LMLMConfig(
                vocab_size=tokenizer.vocab_size,
                context_length=args.context_length,
                hidden_size=args.hidden_size,
                num_layers=args.layers,
                num_heads=args.heads,
                device=args.device,
            )
        path = train_from_text(
            args.corpus,
            args.output,
            config=config,
            tokenizer=tokenizer,
            steps=args.steps,
            batch_size=args.batch_size,
            learning_rate=args.learning_rate,
            weight_decay=args.weight_decay,
            gradient_clip=args.gradient_clip,
            seed=args.seed,
            validation_path=args.validation_corpus,
            history_path=args.history,
            checkpoint_dir=args.checkpoint_dir,
            eval_every=args.eval_every,
            save_every=args.save_every,
            resume_from=args.resume_from,
        )
        print(f"Saved resumable local LMLM checkpoint: {path}")
    elif args.command == "tokenizer-train":
        corpus, _metadata = read_corpus_file(args.corpus)
        tokenizer = BPETokenizer.train_exact(
            corpus, vocab_size=args.vocab_size, min_frequency=args.min_frequency
        )
        export_tokenizer_bundle(tokenizer, args.output)
        print(json.dumps({"output": str(args.output), "vocab_size": tokenizer.vocab_size}, indent=2))
    elif args.command == "dataset-manifest":
        manifest = build_dataset_manifest(
            train=args.train, validation=args.validation, test=args.test, output=args.output
        )
        print(json.dumps({"output": str(args.output), "counts": manifest["counts"]}, indent=2))
    elif args.command == "nano-preflight":
        report = run_nano_preflight(
            train=args.train,
            validation=args.validation,
            test=args.test,
            output_dir=args.output_dir,
            vocab_size=args.vocab_size,
            min_frequency=args.min_frequency,
        )
        print(json.dumps({
            "status": report["status"],
            "training_started": report["training_started"],
            "parameter_count": report["architecture"]["parameter_count"],
            "tokenizer_vocab_size": report["tokenizer"]["vocab_size"],
            "train_tokens": report["dataset"]["token_counts"]["train"],
            "training_state_resident_floor_gib": report["resource_estimates"]["training_state_resident_floor_gib"],
            "report": str(args.output_dir / "nano-preflight.json"),
        }, indent=2, sort_keys=True))
    elif args.command == "generate":
        runtime = LMLMRuntime.from_checkpoint(args.checkpoint, device=args.device)
        print(
            runtime.generate(
                args.prompt,
                max_new_tokens=args.max_new_tokens,
                temperature=args.temperature,
                top_k=args.top_k,
            )
        )
    elif args.command == "evaluate":
        runtime = LMLMRuntime.from_checkpoint(args.checkpoint, device=args.device)
        result = evaluate_file(runtime, args.corpus)
        print(json.dumps(result, indent=2, sort_keys=True))
    elif args.command == "benchmark":
        tokenizer_types = (
            ("byte", "bpe") if args.tokenizer == "both" else (args.tokenizer,)
        )
        report = run_benchmark(
            args.corpus,
            args.output_dir,
            tokenizer_types=tokenizer_types,
            train_ratio=args.train_ratio,
            validation_ratio=args.validation_ratio,
            test_ratio=args.test_ratio,
            steps=args.steps,
            batch_size=args.batch_size,
            learning_rate=args.learning_rate,
            eval_every=args.eval_every,
            seed=args.seed,
            context_length=args.context_length,
            hidden_size=args.hidden_size,
            layers=args.layers,
            heads=args.heads,
            device=args.device,
            vocab_size=args.vocab_size,
            min_frequency=args.min_frequency,
        )
        print(json.dumps({
            "report": str(args.output_dir / "benchmark.json"),
            "runs": {
                name: {
                    "validation_perplexity": result["validation"]["perplexity"],
                    "test_perplexity": result["test"]["perplexity"],
                    "vocab_size": result["vocab_size"],
                }
                for name, result in report["runs"].items()
            },
        }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
