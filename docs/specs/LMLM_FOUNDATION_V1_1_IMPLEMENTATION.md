# LMLM Foundation v1.1 — Executable Foundation

This milestone adds an executable tokenizer bundle and explicit model-family
target profiles to the native Python core.

## Tokenizer bundle

A portable bundle contains exactly these required artifacts:

- `tokenizer.model`: LMLM-owned binary envelope. Bytes are
  `LMLMTOK1` + an unsigned 64-bit big-endian payload length + canonical UTF-8
  JSON describing the existing byte or BPE tokenizer.
- `tokenizer.json`: format/version, model filename, SHA-256, model type,
  vocabulary size and reserved base vocabulary size.
- `tokenizer_config.json`: runtime tokenizer class and explicit BOS/EOS
  insertion behavior.
- `special_tokens_map.json`: reserved PAD/BOS/EOS/UNK token strings and IDs.

The loader checks required files, binary framing, SHA-256, payload length,
tokenizer type, vocabulary size, tokenizer class and exact special-token map.
It fails closed on disagreement. This is an LMLM-owned format, not a
SentencePiece model and not a claim of Hugging Face tokenizer compatibility.

The existing IDs remain unchanged: PAD=0, BOS=1, EOS=2, UNK=3 and byte
payload IDs 4–259. BPE merges continue after that reserved range.

## Model family profiles

The seven names and parameter targets are exposed in
`lmlm_core.model_profiles`:

| Profile | Target parameters |
|---|---:|
| Nano | 300M |
| Mini | 1B |
| Small | 3B |
| Base | 8B |
| Pro | 14B |
| Ultra | 32B |
| Titan | 70B |

Each profile is marked `target_only`; architecture is unset and no checkpoint
is claimed to exist. Parameter targets alone do not specify hidden size,
layer count, attention design, context length, precision, or memory budget.
The existing compact decoder is still a research baseline, not Nano.

## API

```python
from lmlm_core.tokenizer import BPETokenizer
from lmlm_core.tokenizer_bundle import export_tokenizer_bundle, load_tokenizer_bundle
from lmlm_core.model_profiles import get_model_profile

tokenizer = BPETokenizer.train("local corpus " * 20, vocab_size=280)
export_tokenizer_bundle(tokenizer, "artifacts/tokenizer")
restored = load_tokenizer_bundle("artifacts/tokenizer")
print(get_model_profile("nano").target_parameters)
```

## Verification

Run:

```bash
python -m compileall -q lmlm_core tests
python -m unittest discover -s tests -v
```

This implementation does not yet add the conversation-protocol parser,
multimodal encoders, model architecture presets, or production checkpoints.
