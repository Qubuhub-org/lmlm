# LMLM Nano preflight — Foundation v1.6

## Purpose

The `nano-preflight` command creates a reproducible readiness report for the configured Nano architecture. It does not train the model, allocate Nano weights, or create a checkpoint.

## Command

Prepare three disjoint sets of UTF-8 text files, grouped by document rather than by arbitrary chunks:

```bash
lmlm nano-preflight \
  --train data/train/*.txt \
  --validation data/validation/*.txt \
  --test data/test/*.txt \
  --output-dir artifacts/nano-preflight
```

The shell expands each glob before invoking the command. All three splits are required.

## Gates

1. Read every input as strict UTF-8 and normalize Unicode to NFC, line endings to LF, remove trailing line whitespace, and trim outer whitespace.
2. Build a provenance-only dataset manifest with source and normalized SHA-256 hashes.
3. Reject exact normalized-file duplicates within or across splits.
4. Fit deterministic BPE using training text only, with an exact vocabulary target of 32,768 IDs. If the corpus cannot produce enough eligible merges, preflight fails rather than padding IDs.
5. Export and reload the four-file LMLM tokenizer bundle and verify its definition is unchanged.
6. Encode all splits and require at least 2,049 training tokens, plus at least two validation and test tokens.
7. Verify the configured Nano parameter count remains 300,174,336.

Exact-file hashes do not detect semantic duplicates, overlapping passages, paraphrases, document-family leakage, or contamination from external pretraining. Those require a separate dataset audit.

## Resource accounting

The report calculates transparent lower bounds for the current FP32 + AdamW training implementation:

| Quantity | Formula | Approximate size |
|---|---:|---:|
| FP32 model parameters | 4 bytes/parameter | 1.12 GiB |
| Parameters + gradients + two AdamW moments | 16 bytes/parameter | 4.47 GiB |
| Resumable checkpoint state (parameters + AdamW moments) | 12 bytes/parameter | 3.35 GiB |

These are accounting floors, not complete peak-memory predictions. They exclude activations, attention intermediates, temporary tensors, allocator fragmentation, framework workspaces, data-loader buffers, and filesystem overhead. The report therefore marks hardware capacity as **not assessed**. Before training, measure peak memory and throughput on the actual target device with a staged, smaller configuration.

## Outputs

- `dataset-manifest.json`: source paths, source/normalized hashes, byte and character counts, and split counts. It does not contain corpus text.
- `tokenizer/`: `tokenizer.model`, `tokenizer.json`, `tokenizer_config.json`, and `special_tokens_map.json`.
- `nano-preflight.json`: architecture, tokenizer digest, token counts, resource floors, explicit exclusions, and status flags.

A successful report has status `data_tokenizer_preflight_passed`, with `training_started=false` and `checkpoint_created=false`.

## Limitations

- The current deterministic BPE trainer is not optimized for very large corpora; throughput and memory use must be benchmarked.
- Minimum token counts only prove that the training loop can form a sequence window. They do not establish adequate dataset scale, diversity, quality, or model convergence.
- No training is started automatically. Human review of the corpus, licensing/provenance, leakage audit, hardware measurements, and training plan remains mandatory.
