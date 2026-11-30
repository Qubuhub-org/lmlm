# LMLM Tokenizer Bundle v1

Status: proposed canonical LMLM artifact contract.

The bundle contains tokenizer.model, tokenizer.json, tokenizer_config.json and special_tokens_map.json. All four MUST describe the same tokenizer, vocabulary, token-ID assignments and normalization behavior.

## Artifact responsibilities

### tokenizer.model

Runtime-oriented serialized tokenizer model. For v1 this is an LMLM-owned, versioned binary container; the filename does not imply SentencePiece compatibility. Its header MUST identify magic bytes, container version, tokenizer algorithm/version, vocabulary size, reserved-token count, payload length and payload checksum. The payload contains the complete deterministic tokenizer state, including vocabulary/token byte representations and ordered merge rules where applicable. The exact byte-level layout must be implemented and tested before artifacts are emitted.

### tokenizer.json

Inspectable portable JSON representation. It MUST declare format=lmlm-tokenizer, format_version=1, algorithm (byte or byte_bpe), vocabulary entries with stable integer IDs, ordered BPE merges where applicable, normalization and pre-tokenization settings, decoder behavior, and special-token IDs. This is an LMLM schema; do not claim Hugging Face Tokenizers or SentencePiece compatibility without a separate compatibility test suite.

### tokenizer_config.json

Runtime behavior and defaults: tokenizer class and algorithm version, vocabulary size, normalization and pre-tokenization policy, BOS/EOS/PAD/UNK strings and IDs, byte fallback policy, padding/truncation defaults and bundle version.

### special_tokens_map.json

Maps semantic roles to exact token strings and IDs. At minimum: PAD, BOS, EOS and UNK. Conversation protocol tokens are registered as additional special tokens with stable IDs. Semantic roles MUST NOT accidentally alias.

## Baseline ID compatibility

The current experimental byte tokenizer reserves PAD=0, BOS=1, EOS=2, UNK=3 and byte payload IDs 4 through 259. This describes the current baseline, not an immutable promise for every future tokenizer major version. Every bundle MUST declare its own ID map. Existing checkpoints retain their original tokenizer metadata.

## Validation requirements

A bundle validator MUST parse all four files; reject unknown major versions; check vocabulary size and unique IDs; verify merge references; check special-token agreement; reconstruct the runtime tokenizer from tokenizer.model; compare binary and JSON encode/decode behavior; verify payload length and checksum; test UTF-8 round trips, empty strings, Unicode, malformed IDs and BPE edge cases; and emit a machine-readable report.

## Bundle identity

A checkpoint MUST record the tokenizer bundle identifier and SHA-256 digest. Changing vocabulary or token IDs requires a new tokenizer version and normally a new model checkpoint. Silently swapping tokenizer files is forbidden.

## Current implementation gap

The repository currently has a byte tokenizer and a small deterministic BPE implementation with tokenizer metadata stored in checkpoints. The four-file bundle, binary container, canonical JSON schema and cross-artifact validator are not yet implemented.