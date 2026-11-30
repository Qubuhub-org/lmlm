# LMLM — Large Multimodal Local Model

LMLM is an in-built model family designed to run inside the user's own device,
environment, or local playground. The model and its runtime are the product;
external model registries are not the core architecture.

This repository contains historical experiments and multiple language stacks.
The `lmlm-core` package establishes a native, local-first foundation without
depending on a hosted model provider.

## Current implementation

The native core currently provides:

- A reversible UTF-8 byte tokenizer.
- A deterministic byte-pair (BPE) tokenizer trained from local text.
- A validated decoder-only transformer with tokenizer-sized vocabularies.
- Local checkpoint save/load, including tokenizer metadata.
- Small-corpus training with resumable v3 checkpoints, optimizer/RNG state, corpus digests, and tokenizer SHA-256 binding.
- Four-file tokenizer bundle export beside each v3 training checkpoint.
- Periodic checkpointing, validation history, and strict resume-input verification.
- Deterministic next-token evaluation with cross-entropy and perplexity.
- CPU execution, with optional CUDA and Apple MPS acceleration through PyTorch.

**Status:** experimental text-only baseline. This is not yet a complete
multimodal model, and no production-trained checkpoint is included. The
existing Node `/api/chat` endpoint remains a mock and is not connected to this
neural runtime.

## Requirements and installation

- Python 3.10 or newer.
- PyTorch 2.2 or newer for training, inference, and evaluation.

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[runtime]"
```

## Quick start

Create a local UTF-8 corpus with enough content for the configured context:

```bash
mkdir -p data
printf 'LMLM is a local model. It learns from local text.\n' > data/sample.txt
```

Train a byte-tokenized model:

```bash
lmlm train data/sample.txt --output artifacts/lmlm-byte.pt --steps 100
```

Or train a BPE vocabulary from the same local corpus:

```bash
lmlm train data/sample.txt --output artifacts/lmlm-bpe.pt --steps 100 \
  --tokenizer bpe --vocab-size 512 --min-frequency 2
```

Generate locally:

```bash
lmlm generate artifacts/lmlm-bpe.pt "LMLM is"
```

Evaluate on a held-out UTF-8 text file:

```bash
lmlm evaluate artifacts/lmlm-bpe.pt data/validation.txt
```

Evaluation reports mean next-token cross-entropy loss, perplexity, the number
of scored target tokens, and the number of evaluation windows. The evaluator
uses fixed contiguous windows, scores every next-token target exactly once,
and does not shuffle or upload the corpus. Use a validation corpus that was
not used for training; otherwise the result is not a meaningful generalization
estimate. Perplexity is only comparable across models evaluated on the same
tokenization and dataset.

## Reproducible benchmark pipeline

Run a local byte/BPE comparison from one UTF-8 corpus:

```bash
lmlm benchmark data/corpus.txt --output-dir artifacts/benchmark \
  --steps 500 --eval-every 50 --seed 17 --device cpu
```

The command makes deterministic, contiguous, non-overlapping train/validation/test
character splits (80/10/10 by default). The BPE vocabulary is fitted on the
training split only. Validation data is used for periodic monitoring; the test
split is evaluated only after training and is not used for model selection.
The split manifest records character counts and SHA-256 hashes without copying
the source corpus into the output directory.

Each tokenizer run writes:

- `final.pt` — final model checkpoint.
- `checkpoints/step-*.pt` — periodic model checkpoints at validation intervals.
- `history.jsonl` — interval training loss and validation loss/perplexity.
- Validation and held-out test metrics in the top-level `benchmark.json`.

The report includes cross-entropy, perplexity, scored token counts, and
**bits-per-byte**. Bits-per-byte normalizes next-token negative log likelihood
by the UTF-8 bytes represented by scored target tokens, making byte/BPE
comparisons more meaningful. Perplexity and token counts remain tokenizer-
dependent and should not be compared directly across different tokenizers.
Use the same corpus, split ratios, model dimensions, training steps, and seed
when comparing runs. The default split is a simple contiguous character split;
for multi-document datasets, prepare document-level splits yourself to prevent
near-duplicate or related documents crossing split boundaries.

All source text and outputs stay local. The benchmark does not upload corpora
or call remote inference providers.

## Reproducibility

Training uses a configurable random seed (default `17`):

```bash
lmlm train data/train.txt --output artifacts/model.pt --seed 17
```

This seeds PyTorch's random generator. Exact bit-for-bit reproducibility across
different devices, PyTorch versions, and accelerator kernels is not guaranteed.

## Python API

```python
from lmlm_core.evaluate import evaluate_file
from lmlm_core.runtime import LMLMRuntime

runtime = LMLMRuntime.from_checkpoint("artifacts/model.pt", device="cpu")
metrics = evaluate_file(runtime, "data/validation.txt")
print(metrics)
```

An untrained model produces random output. Train it before using it for a task.
The current BPE trainer is a simple deterministic implementation intended for
small local corpora, not a high-throughput production tokenizer trainer.

## Tests

```bash
python -m unittest discover -s tests -v
```

GitHub Actions also runs CPU PyTorch training, checkpoint, generation, and
evaluation tests, plus the existing Node API checks and Docker build.

The new Python core and legacy Python experiments have separate dependency
sets. Do not install the root legacy `requirements.txt` into the core
environment; many pins are from older Python ecosystems.

## Security and repository map

The core model does not require a hosted provider key. Legacy provider
adapters remain separate. Never commit populated environment files or
credentials; see [SECURITY.md](SECURITY.md).

- `lmlm_core/` — native tokenizer, model, runtime, trainer, and evaluator.
- `tests/` — core tests.
- `docs/RECONSTRUCTION_STATUS.md` — reconstruction status and limitations.
- `docs/REPOSITORY_AUDIT.md` — legacy asset and provenance inventory.
- `server.js` — existing Node API; its chat route is a mock.

Historical assets remain pending provenance and licensing review.

## Tokenizer and dataset readiness

Foundation v1.5 adds strict exact-size BPE training and local dataset manifests:

- `lmlm tokenizer-train data/train.txt --output artifacts/tokenizer --vocab-size 32768` fails unless the real learned vocabulary reaches the exact target; it never pads token IDs.
- `lmlm dataset-manifest --train data/train/*.txt --validation data/validation/*.txt --test data/test/*.txt --output artifacts/dataset-manifest.json` validates UTF-8, normalization, provenance hashes, and exact-content split disjointness.
- Tokenizer fitting is performed on training text only. Exact hashes do not detect semantic or near-duplicate leakage.

See [Foundation v1.5](docs/specs/LMLM_FOUNDATION_V1_5_DATA_TOKENIZER.md). These readiness tools do not train or release a Nano checkpoint.


## Nano preflight (Foundation v1.6)

Run a strict data/tokenizer preflight before allocating resources for Nano:

```bash
lmlm nano-preflight \
  --train data/train/*.txt \
  --validation data/validation/*.txt \
  --test data/test/*.txt \
  --output-dir artifacts/nano-preflight
```

This fits the exact 32,768-token BPE vocabulary on training files only, validates normalized split hashes and tokenizer bundle round-trip, checks minimum token counts, and writes `nano-preflight.json`. It also reports transparent FP32/AdamW memory lower bounds. It **does not train Nano**, assess target hardware capacity, detect semantic dataset leakage, or create a checkpoint. A successful preflight is not a model-readiness or quality certification.

See [Nano preflight specification](docs/specs/LMLM_FOUNDATION_V1_6_NANO_PREFLIGHT.md) for gate definitions, resource formulas, exclusions, and limitations.

## LMLM Foundation v1 specifications

The proposed family and protocol contracts are documented separately from the current experimental text-only implementation:

- [Model family specification](docs/specs/LMLM_MODEL_FAMILY_V1.md) — Nano through Titan target tiers, configuration contract and release lifecycle.
- [Tokenizer bundle specification](docs/specs/LMLM_TOKENIZER_BUNDLE_V1.md) — four coordinated tokenizer artifacts and validation requirements.
- [Conversation protocol specification](docs/specs/LMLM_CONVERSATION_PROTOCOL_V1.md) — message boundaries, multimodal markers, handoff semantics and tool security.
- [Model-family JSON Schema](docs/specs/lmlm-model-family.schema.json).
- [Tokenizer-config JSON Schema](docs/specs/lmlm-tokenizer-config.schema.json).
- [Nano architecture and parameter budget](docs/specs/LMLM_FOUNDATION_V1_3_NANO.md) — concrete dimensions, parameter-count derivation and validation status.
- [Tokenizer bundle implementation](lmlm_core/tokenizer_bundle.py) — integrity-checked four-file LMLM bundle.
- [Conversation protocol parser](lmlm_core/protocol.py) — strict textual message parser and serializer.
- [Model profiles](lmlm_core/model_profiles.py) — Nano configured; Mini through Titan target-only.
- [Training lifecycle](docs/specs/LMLM_FOUNDATION_V1_4_TRAINING.md) — v3 resumable checkpoints, corpus/tokenizer integrity binding, and CPU validation.

The tokenizer bundle, textual protocol parser, Nano architecture profile, and resumable training/checkpoint lifecycle are implemented in the native core. v3 training checkpoints bind the exact tokenizer.model digest, model/optimizer state, RNG state, and training/validation corpus hashes. These foundations do not provide binary multimodal transport, media decoding, tool execution, or tool authorization. Nano is configured as a 300,174,336-parameter architecture target (within 0.1% of the nominal 300M tier), but no Nano checkpoint is released. The current byte tokenizer has 260 tokens; the BPE trainer may stop below 32,768 tokens, so a compatible full-size tokenizer and appropriately sized training corpus remain prerequisites for Nano training.
