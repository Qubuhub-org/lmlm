# LMLM Foundation v1.3 — Nano architecture

Status: **configured architecture target; not yet trained or released**.

## Concrete Nano configuration

| Field | Value |
|---|---:|
| Profile | LMLM Nano |
| Nominal target | 300,000,000 parameters |
| Measured parameter count | 300,174,336 |
| Relative deviation from target | +0.0581% |
| Architecture | Decoder-only Transformer, current native implementation |
| Vocabulary | 32,768 |
| Context length | 2,048 tokens |
| Hidden size | 1,024 |
| Transformer layers | 21 |
| Attention heads | 16 |
| Head dimension | 64 |
| Feed-forward dimension | 4,096 (4 × hidden size) |
| Activation | GELU |
| Normalization | Pre-norm LayerNorm + final LayerNorm |
| Embeddings | Learned token and absolute position embeddings |
| Output projection | Tied to token embeddings |
| Default dtype | PyTorch default (normally FP32) |

The 300M label is a nominal tier target. The measured architecture is
300,174,336 parameters, within 0.1% of that target. The count includes all
model parameters in the current PyTorch module and counts tied embedding
weights once.

## Parameter-count derivation

Let vocabulary size be V, context length C, hidden width d, and layer count L.
For the current TransformerEncoderLayer configuration with 4× feed-forward
width, biases enabled, two per-layer LayerNorms, a final LayerNorm, and tied
input/output embeddings:

    P = Vd + Cd + L(12d² + 13d) + 2d

For V=32768, C=2048, d=1024, and L=21:

    P = 300,174,336

This formula is implementation-specific. If attention, feed-forward width,
biases, normalization, positional encoding, or weight tying changes, update
the formula and validate it against the instantiated module.

## Implementation and validation

- `lmlm_core/model_profiles.py` defines the seven family tiers and the concrete
  Nano configuration. Mini through Titan remain `target_only`.
- `count_parameters` calculates the expected count without allocating weights.
- `count_instantiated_parameters` builds the module on PyTorch's `meta` device
  and counts actual parameter shapes without allocating 300M weights.
- Tests compare formula-derived and module-derived counts and validate profile
  status. A small real forward pass checks model execution independently.
- Nano remains `configured`, not `trainable`, until a real training smoke test
  is completed. It remains `trained` only after checkpoint, provenance, and
  evaluation evidence exist.

## Memory implications

Approximate raw parameter storage, excluding optimizer state, activations,
temporary buffers, and runtime overhead:

| Weight format | Approximate storage |
|---|---:|
| FP32 | 1.20 GB |
| BF16 / FP16 | 0.60 GB |
| INT8 | 0.30 GB |
| 4-bit | 0.15 GB |

These are arithmetic estimates, not measured peak-memory requirements.
Training generally needs substantially more memory than inference.

## Deliberate limits

This milestone does not train Nano, create a checkpoint, promise a benchmark
score, add multimodal encoders, implement grouped-query attention, or claim
phone-class deployment. It configures and verifies the current architecture
only. The existing compact baseline and its defaults remain unchanged.
