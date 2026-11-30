"""Nano data/tokenizer preflight with explicit resource lower bounds.

This command prepares and validates inputs; it never starts model training.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Iterable

from .datasets import build_dataset_manifest, read_corpus_file
from .model_profiles import NANO_CONFIG, NANO_TARGET_PARAMETERS, count_parameters
from .tokenizer import BPETokenizer
from .tokenizer_bundle import export_tokenizer_bundle, load_tokenizer_bundle, tokenizer_model_sha256


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _read_split(paths: Iterable[str | Path], split_name: str) -> tuple[list[str], list[dict]]:
    texts: list[str] = []
    metadata: list[dict] = []
    for path in sorted((Path(item) for item in paths), key=lambda item: item.as_posix()):
        text, record = read_corpus_file(path)
        texts.append(text)
        metadata.append(record)
    if not texts:
        raise ValueError(f"The {split_name} split must contain at least one corpus file")
    return texts, metadata


def run_nano_preflight(
    *,
    train: Iterable[str | Path],
    validation: Iterable[str | Path],
    test: Iterable[str | Path],
    output_dir: str | Path,
    vocab_size: int = 32_768,
    min_frequency: int = 2,
) -> dict:
    """Validate Nano data/tokenizer inputs and emit a reproducible readiness report.

    The BPE tokenizer is fitted on normalized training files only. Validation
    and test text are encoded only for minimum-length checks. The report makes
    clear that exact-file deduplication is not semantic leakage detection.
    """
    if vocab_size != NANO_CONFIG.vocab_size:
        raise ValueError(
            f"Nano requires exactly {NANO_CONFIG.vocab_size} tokenizer IDs; received {vocab_size}"
        )
    if min_frequency < 1:
        raise ValueError("min_frequency must be at least 1")

    train_paths = list(train)
    validation_paths = list(validation)
    test_paths = list(test)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    manifest_path = destination / "dataset-manifest.json"
    manifest = build_dataset_manifest(
        train=train_paths,
        validation=validation_paths,
        test=test_paths,
        output=manifest_path,
    )
    train_texts, _ = _read_split(train_paths, "train")
    validation_texts, _ = _read_split(validation_paths, "validation")
    test_texts, _ = _read_split(test_paths, "test")

    # A separator prevents accidental concatenation across document boundaries.
    training_text = "\n\n".join(train_texts)
    tokenizer = BPETokenizer.train_exact(
        training_text, vocab_size=vocab_size, min_frequency=min_frequency
    )
    if tokenizer.vocab_size != NANO_CONFIG.vocab_size:
        raise ValueError("Tokenizer vocabulary does not match Nano architecture")

    tokenizer_dir = export_tokenizer_bundle(tokenizer, destination / "tokenizer")
    reloaded = load_tokenizer_bundle(tokenizer_dir)
    if reloaded.to_dict() != tokenizer.to_dict():
        raise ValueError("Tokenizer bundle round-trip changed tokenizer definition")

    train_tokens = len(reloaded.encode(training_text))
    validation_tokens = sum(len(reloaded.encode(text)) for text in validation_texts)
    test_tokens = sum(len(reloaded.encode(text)) for text in test_texts)
    if train_tokens < NANO_CONFIG.context_length + 1:
        raise ValueError(
            f"Training split needs at least {NANO_CONFIG.context_length + 1} tokens; got {train_tokens}"
        )
    if validation_tokens < 2 or test_tokens < 2:
        raise ValueError("Validation and test splits each need at least two tokens")

    parameter_count = count_parameters(NANO_CONFIG)
    if parameter_count != 300_174_336 or abs(parameter_count - NANO_TARGET_PARAMETERS) / NANO_TARGET_PARAMETERS > 0.001:
        raise ValueError("Nano parameter budget does not match the validated architecture target")

    fp32_parameter_bytes = parameter_count * 4
    # FP32 parameters + gradients + AdamW first/second moments. Excludes activations,
    # temporary attention tensors, allocator fragmentation and framework workspaces.
    training_state_floor_bytes = parameter_count * 16
    # Model weights + AdamW moments; gradients are not persisted in checkpoints.
    resumable_checkpoint_floor_bytes = parameter_count * 12

    report = {
        "format": "lmlm-nano-preflight-v1",
        "status": "data_tokenizer_preflight_passed",
        "training_started": False,
        "checkpoint_created": False,
        "architecture": {
            "name": "nano",
            "config": NANO_CONFIG.to_dict(),
            "parameter_count": parameter_count,
            "nominal_target_parameters": NANO_TARGET_PARAMETERS,
            "parameter_count_within_target_fraction": abs(parameter_count - NANO_TARGET_PARAMETERS) / NANO_TARGET_PARAMETERS,
            "tied_embeddings": True,
        },
        "tokenizer": {
            "type": "bpe",
            "vocab_size": reloaded.vocab_size,
            "required_vocab_size": NANO_CONFIG.vocab_size,
            "model_sha256": tokenizer_model_sha256(reloaded),
            "bundle_directory": str(tokenizer_dir),
            "bundle_files": [
                "tokenizer.model", "tokenizer.json",
                "tokenizer_config.json", "special_tokens_map.json",
            ],
            "fit_scope": "training split only",
            "round_trip_verified": True,
        },
        "dataset": {
            "manifest": str(manifest_path),
            "manifest_sha256": _sha256_file(manifest_path),
            "file_counts": manifest["counts"],
            "token_counts": {
                "train": train_tokens,
                "validation": validation_tokens,
                "test": test_tokens,
            },
            "deduplication_scope": "exact normalized file SHA-256 only",
            "semantic_duplicate_detection": False,
            "document_family_leakage_audit": "required separately",
        },
        "resource_estimates": {
            "parameter_storage_fp32_bytes": fp32_parameter_bytes,
            "parameter_storage_fp32_gib": fp32_parameter_bytes / (1024 ** 3),
            "training_state_resident_floor_bytes": training_state_floor_bytes,
            "training_state_resident_floor_gib": training_state_floor_bytes / (1024 ** 3),
            "resumable_checkpoint_state_floor_bytes": resumable_checkpoint_floor_bytes,
            "resumable_checkpoint_state_floor_gib": resumable_checkpoint_floor_bytes / (1024 ** 3),
            "assumptions": (
                "FP32 parameters, FP32 gradients, and two FP32 AdamW moments; "
                "checkpoint floor includes parameters and AdamW moments only."
            ),
            "excluded": [
                "activations", "attention intermediates", "temporary tensors",
                "CUDA or CPU allocator overhead", "framework workspaces",
                "data-loader buffers", "filesystem overhead",
            ],
            "capacity_decision": "not_assessed_requires_target_hardware_measurement",
        },
        "warnings": [
            "Passing this report proves data/tokenizer preflight only, not corpus quality or model capability.",
            "Exact-file hashes do not detect paraphrases, overlapping passages, or document-family leakage.",
            "The memory figures are theoretical lower bounds, not a hardware compatibility guarantee.",
            "No Nano training run or Nano checkpoint was created.",
        ],
    }
    report_path = destination / "nano-preflight.json"
    _atomic_json(report_path, report)
    report["report_path"] = str(report_path)
    return report
