"""Deterministic local corpus ingestion and leakage-checked split manifests."""
from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path
from typing import Iterable


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_corpus_file(path: str | Path) -> tuple[str, dict]:
    """Read one regular UTF-8 file, normalize line endings, and report provenance."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Corpus input must be a regular, non-symlink file: {source}")
    raw = source.read_bytes()
    try:
        decoded = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Corpus is not valid UTF-8: {source}") from exc
    normalized = unicodedata.normalize("NFC", decoded.replace("\r\n", "\n").replace("\r", "\n"))
    cleaned = "\n".join(line.rstrip() for line in normalized.split("\n")).strip()
    if not cleaned:
        raise ValueError(f"Corpus is empty after normalization: {source}")
    encoded = cleaned.encode("utf-8")
    return cleaned, {
        "path": source.as_posix(),
        "source_sha256": _sha256(raw),
        "normalized_sha256": _sha256(encoded),
        "source_bytes": len(raw),
        "normalized_bytes": len(encoded),
        "characters": len(cleaned),
    }


def _collect(paths: Iterable[str | Path], split: str) -> list[dict]:
    entries = []
    for path in sorted((Path(item) for item in paths), key=lambda item: item.as_posix()):
        _, metadata = read_corpus_file(path)
        entries.append(metadata)
    if not entries:
        raise ValueError(f"The {split} split must contain at least one corpus file")
    return entries


def build_dataset_manifest(
    *,
    train: Iterable[str | Path],
    validation: Iterable[str | Path],
    test: Iterable[str | Path],
    output: str | Path,
) -> dict:
    """Write a provenance-only manifest and reject exact-content split leakage.

    Files are referenced by path and digest; corpus contents are never copied.
    Duplicate normalized documents are rejected both within and across splits.
    """
    splits = {
        "train": _collect(train, "train"),
        "validation": _collect(validation, "validation"),
        "test": _collect(test, "test"),
    }
    seen: dict[str, str] = {}
    for split_name, entries in splits.items():
        for entry in entries:
            digest = entry["normalized_sha256"]
            if digest in seen:
                raise ValueError(
                    f"Duplicate normalized corpus content across/within splits: "
                    f"{seen[digest]} and {split_name}:{entry['path']}"
                )
            seen[digest] = f"{split_name}:{entry['path']}"
    manifest = {
        "format": "lmlm-dataset-manifest",
        "format_version": 1,
        "encoding": "UTF-8",
        "normalization": "Unicode NFC; CRLF/CR to LF; trailing line whitespace removed; outer whitespace stripped",
        "deduplication": "exact normalized-file SHA-256",
        "splits": splits,
        "counts": {name: len(entries) for name, entries in splits.items()},
    }
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(destination)
    return manifest
