"""Portable, integrity-checked LMLM tokenizer bundle format."""
from __future__ import annotations
import hashlib, json, os, tempfile
from pathlib import Path
from typing import Any
from .tokenizer import BOS_TOKEN_ID, EOS_TOKEN_ID, PAD_TOKEN_ID, UNK_TOKEN_ID, BASE_VOCAB_SIZE, BPETokenizer, ByteTokenizer, tokenizer_from_dict
MAGIC = b"LMLMTOK1"
FORMAT_VERSION = 1
SPECIAL_TOKENS = {
    "pad_token": {"content": "<|lmlm_pad|>", "id": PAD_TOKEN_ID},
    "bos_token": {"content": "<|lmlm_bos|>", "id": BOS_TOKEN_ID},
    "eos_token": {"content": "<|lmlm_eos|>", "id": EOS_TOKEN_ID},
    "unk_token": {"content": "<|lmlm_unk|>", "id": UNK_TOKEN_ID},
}
def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
def tokenizer_model_bytes(tokenizer: ByteTokenizer | BPETokenizer) -> bytes:
    """Return the exact LMLM tokenizer.model envelope for a tokenizer."""
    payload = _canonical_json(tokenizer.to_dict())
    return MAGIC + len(payload).to_bytes(8, "big") + payload
def tokenizer_model_sha256(tokenizer: ByteTokenizer | BPETokenizer) -> str:
    """Hash the exact tokenizer.model bytes, for checkpoint binding."""
    return hashlib.sha256(tokenizer_model_bytes(tokenizer)).hexdigest()
def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try: os.unlink(temporary)
        except FileNotFoundError: pass
        raise
def export_tokenizer_bundle(tokenizer: ByteTokenizer | BPETokenizer, directory: str | Path) -> Path:
    """Write the four-file LMLM tokenizer bundle and return its directory."""
    root = Path(directory)
    model_bytes = tokenizer_model_bytes(tokenizer)
    model_data = tokenizer.to_dict()
    tokenizer_json = {
        "format": "lmlm-tokenizer", "format_version": FORMAT_VERSION,
        "model_file": "tokenizer.model",
        "model_sha256": hashlib.sha256(model_bytes).hexdigest(),
        "model_type": model_data["type"], "vocab_size": tokenizer.vocab_size,
        "base_vocab_size": BASE_VOCAB_SIZE,
    }
    tokenizer_config = {
        "tokenizer_class": "LMLMByteTokenizer" if isinstance(tokenizer, ByteTokenizer) and not isinstance(tokenizer, BPETokenizer) else "LMLMBPETokenizer",
        "model_max_length": 2048, "padding_side": "right", "truncation_side": "right",
        "add_bos_token": False, "add_eos_token": False,
        "clean_up_tokenization_spaces": False,
    }
    _write(root / "tokenizer.model", model_bytes)
    _write(root / "tokenizer.json", _canonical_json(tokenizer_json) + b"\n")
    _write(root / "tokenizer_config.json", _canonical_json(tokenizer_config) + b"\n")
    _write(root / "special_tokens_map.json", _canonical_json(SPECIAL_TOKENS) + b"\n")
    return root
def load_tokenizer_bundle(directory: str | Path) -> ByteTokenizer | BPETokenizer:
    """Load and cross-validate all four bundle artifacts before returning."""
    root = Path(directory)
    required = ("tokenizer.model", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json")
    missing = [name for name in required if not (root / name).is_file()]
    if missing: raise ValueError("Incomplete tokenizer bundle; missing: " + ", ".join(missing))
    model_bytes = (root / "tokenizer.model").read_bytes()
    metadata = json.loads((root / "tokenizer.json").read_text(encoding="utf-8"))
    config = json.loads((root / "tokenizer_config.json").read_text(encoding="utf-8"))
    special = json.loads((root / "special_tokens_map.json").read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or metadata.get("format") != "lmlm-tokenizer":
        raise ValueError("Unsupported tokenizer bundle format")
    if metadata.get("format_version") != FORMAT_VERSION: raise ValueError("Unsupported tokenizer bundle version")
    if metadata.get("model_file") != "tokenizer.model": raise ValueError("Unexpected tokenizer model filename")
    if metadata.get("model_sha256") != hashlib.sha256(model_bytes).hexdigest():
        raise ValueError("tokenizer.model SHA-256 mismatch")
    if not model_bytes.startswith(MAGIC) or len(model_bytes) < len(MAGIC) + 8:
        raise ValueError("Invalid LMLM tokenizer.model header")
    payload_length = int.from_bytes(model_bytes[len(MAGIC):len(MAGIC) + 8], "big")
    payload = model_bytes[len(MAGIC) + 8:]
    if payload_length != len(payload): raise ValueError("tokenizer.model payload length mismatch")
    model_data = json.loads(payload.decode("utf-8"))
    tokenizer = tokenizer_from_dict(model_data)
    if metadata.get("model_type") != model_data.get("type"):
        raise ValueError("tokenizer.json model_type disagrees with tokenizer.model")
    if metadata.get("vocab_size") != tokenizer.vocab_size:
        raise ValueError("tokenizer.json vocab_size disagrees with tokenizer.model")
    if metadata.get("base_vocab_size") != BASE_VOCAB_SIZE: raise ValueError("Unsupported base vocabulary size")
    expected_class = "LMLMBPETokenizer" if isinstance(tokenizer, BPETokenizer) else "LMLMByteTokenizer"
    if not isinstance(config, dict) or config.get("tokenizer_class") != expected_class:
        raise ValueError("tokenizer_config.json tokenizer_class mismatch")
    if config.get("add_bos_token") is not False or config.get("add_eos_token") is not False:
        raise ValueError("Implicit BOS/EOS insertion is not supported by this bundle version")
    if special != SPECIAL_TOKENS:
        raise ValueError("special_tokens_map.json does not match the reserved token IDs")
    return tokenizer
