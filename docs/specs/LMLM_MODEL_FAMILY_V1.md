# LMLM Model Family Specification v1

Status: proposed engineering specification. These are target configurations, not claims that checkpoints have been trained or released.

## Family

| Profile | Target parameters | Intended deployment class |
|---|---:|---|
| Nano | 300M | Small-memory local inference and experimentation |
| Mini | 1B | Lightweight local inference |
| Small | 3B | General local workloads |
| Base | 8B | General-purpose baseline |
| Pro | 14B | Higher-capacity reasoning and generation |
| Ultra | 32B | High-capacity local/server deployment |
| Titan | 70B | Largest family configuration |

Parameter counts are nominal targets. A profile is not implemented merely because it appears in configuration.

## Configuration contract

Every concrete model configuration MUST specify a stable model ID and semantic version; target and measured parameter counts; architecture family and revision; hidden size, layer count, attention-head count and key/value-head count; feed-forward dimension and activation; context length and positional encoding; vocabulary size and tokenizer bundle identifier/hash; normalization and weight-tying policies; supported dtypes and quantization formats; training recipe and data provenance; checkpoint format/version and shard metadata; supported device backends and minimum runtime versions.

Exact dimensions are deliberately not prescribed here. They must be selected by parameter-budget calculations and benchmarked configurations, not guessed from parameter labels.

## Compatibility invariants

1. A checkpoint MUST bind to an exact tokenizer bundle hash and vocabulary size.
2. Token IDs MUST remain stable within a tokenizer major version.
3. A checkpoint MUST reject an incompatible tokenizer unless an explicit, validated conversion is used.
4. Profile names MUST NOT substitute for architecture metadata.
5. Training, inference, evaluation and export MUST load the same versioned configuration.
6. Quantized checkpoints MUST record quantization method and calibration provenance where applicable.

## Status lifecycle

proposed -> configured -> trainable -> trained -> evaluated -> releasable

Each transition requires evidence. Configured requires schema validation and parameter-count calculation. Trainable requires a minimal training smoke test. Trained requires a checkpoint and provenance. Evaluated requires a declared evaluation suite. Releasable requires security, licensing, quality and packaging gates.

## Initial implementation target

Nano is the first end-to-end target. The current compact decoder is an experimental text-only baseline, not a 300M Nano checkpoint. Keep it available while Nano is separately configured, sized, trained and evaluated.

## Non-goals

This specification does not claim production training, multimodal capability, distributed training, a particular architecture family, or any benchmark score.