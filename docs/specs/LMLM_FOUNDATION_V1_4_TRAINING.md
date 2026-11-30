# LMLM Foundation v1.4 — Training and checkpoint lifecycle

Status: **implemented training lifecycle; smoke-tested on small CPU models**.
This milestone does not train the 300M Nano model or claim a released Nano
checkpoint.

## Checkpoint format v3

A training checkpoint contains:

- Architecture configuration.
- Tokenizer definition and SHA-256 of the exact LMLM tokenizer.model envelope.
- Model parameters.
- AdamW optimizer state.
- Global step and target step count.
- Seed, batch size, learning rate, weight decay and gradient clipping.
- SHA-256 digests of the training and optional validation corpora.
- PyTorch RNG state, plus CUDA RNG state when training on CUDA.

The runtime accepts legacy v1/v2 inference checkpoints and validates the
tokenizer digest on v3 checkpoints. Resume requires v3 because v1/v2 do not
contain optimizer state, data provenance or RNG state.

Every saved v3 checkpoint also exports a matching four-file tokenizer bundle
beside it in a directory named from the checkpoint stem plus `.tokenizer`.
The `tokenizer.json:model_sha256` value must equal the checkpoint's
`tokenizer_sha256`.

## Resume contract

The `steps` argument is the desired total global step, not the number of
additional steps. Resume validates:

- Exact training corpus digest.
- Exact validation corpus digest (including whether validation was configured).
- Model configuration and tokenizer definition.
- Seed, batch size, learning rate, weight decay and gradient clipping.

A changed corpus or training setup is rejected instead of silently resuming a
different experiment. The target total step count may be increased, but must be
greater than the checkpoint's saved global step.

Checkpoint writes use a temporary file and atomic replacement. Periodic
checkpoints are opt-in. History is appended as JSON Lines so resumed runs can
continue the same history file.

## Example

Train a small local model with validation and periodic resumable checkpoints:

```bash
lmlm train data/train.txt \
  --output artifacts/lmlm.pt \
  --steps 1000 --batch-size 8 --seed 17 \
  --validation-corpus data/validation.txt \
  --history artifacts/history.jsonl \
  --checkpoint-dir artifacts/checkpoints \
  --save-every 100 --eval-every 100
```

Resume from global step 500 and train to total step 1500:

```bash
lmlm train data/train.txt \
  --output artifacts/lmlm-resumed.pt \
  --steps 1500 --batch-size 8 --seed 17 \
  --validation-corpus data/validation.txt \
  --history artifacts/history.jsonl \
  --resume-from artifacts/checkpoints/step-000500.pt
```

Resume uses the model configuration and tokenizer stored in the checkpoint.
Keep the same training hyperparameters and the same data files. Change the
target total step count only when extending a run.

## Validation

CI runs small CPU tests covering:

- Training checkpoint creation and v3 runtime loading.
- Exact tokenizer model digest binding to the exported bundle.
- Periodic checkpoint creation and JSONL validation history.
- Resume from an intermediate checkpoint.
- Exact model-weight equivalence between uninterrupted and resumed CPU runs.
- Rejection of changed training/validation corpora and altered tokenizer digests.
- Rejection of legacy inference-only checkpoints as resume sources.

## Nano-specific constraint

The configured Nano profile has a 32,768-token vocabulary, while the current
byte tokenizer has 260 tokens and BPE training may stop below its requested
vocabulary when corpus pair frequencies are exhausted. Training Nano requires
a tokenizer whose actual vocabulary is exactly 32,768 and a corpus/data plan
sized for the architecture. This milestone does not pad token IDs, silently
change the Nano profile, or claim that a small smoke corpus can train Nano.
