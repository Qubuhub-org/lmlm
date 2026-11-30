# LMLM Foundation v1.5 — tokenizer and dataset readiness

## Scope

v1.5 adds strict vocabulary-target training and local corpus readiness manifests. It does not train Nano or create a Nano checkpoint.

## Exact vocabulary contract

`BPETokenizer.train_exact(text, vocab_size=32768, min_frequency=2)` wraps the existing deterministic BPE merge trainer and fails unless the actual vocabulary reaches the requested size. It never pads the vocabulary with fake IDs. The base vocabulary remains 260 IDs (PAD=0, BOS=1, EOS=2, UNK=3, byte IDs 4–259); each learned merge creates exactly one subsequent ID. The resulting tokenizer can be exported through the existing four-file bundle and reloaded with stable IDs.

A corpus may not contain enough eligible pair merges. This is an explicit readiness failure, not a reason to claim the target was reached. The initial implementation uses the repository's simple deterministic BPE trainer; throughput, large-corpus memory use, multilingual quality, and tokenizer quality still require separate evaluation.

## Dataset ingestion and manifest

`lmlm_core.datasets` provides:
- strict UTF-8 decoding (invalid byte sequences fail);
- Unicode NFC normalization;
- CRLF/CR to LF normalization;
- trailing line-whitespace removal and outer whitespace trimming;
- source and normalized SHA-256 digests, byte counts, and character counts;
- deterministic path ordering;
- regular-file and symlink checks;
- exact normalized-file deduplication within and across train/validation/test splits;
- an atomic, provenance-only JSON manifest that records paths and hashes, not corpus text.

The split assignment is supplied explicitly by the dataset owner. The manifest does not claim semantic or near-duplicate detection; exact-file hashes cannot detect paraphrases, overlapping passages, document-family leakage, or contamination in external pretraining data. Use document-level grouping and semantic/near-duplicate audits for those cases.

## CLI

```bash
lmlm tokenizer-train data/train.txt --output artifacts/tokenizer --vocab-size 32768
lmlm dataset-manifest --train data/train/*.txt --validation data/validation/*.txt --test data/test/*.txt --output artifacts/dataset-manifest.json
```

Tokenizer fitting must use training data only. Do not fit on validation or test data. The manifest command validates the supplied splits but does not copy or upload source files.

## Nano readiness gate

Nano requires a model-compatible tokenizer with exactly 32,768 IDs. Before training:
1. Build the manifest with disjoint train/validation/test files.
2. Audit document-level grouping and near duplicates.
3. Train the tokenizer using training files only.
4. Confirm exact vocabulary size and successful four-file bundle reload.
5. Confirm `NANO_CONFIG.vocab_size == tokenizer.vocab_size`.
6. Record tokenizer bundle digest and dataset manifest digest alongside the run configuration.
7. Verify storage, memory, compute budget, and sequence packing before attempting 300M-parameter training.

Passing these checks establishes data/tokenizer readiness only. It does not establish corpus suitability, model quality, or a trained Nano checkpoint.
