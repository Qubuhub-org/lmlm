"""Foundation v1.5 tokenizer and dataset readiness tests."""
import json
import tempfile
import unittest
from pathlib import Path

from lmlm_core.datasets import build_dataset_manifest, read_corpus_file
from lmlm_core.tokenizer import BPETokenizer
from lmlm_core.tokenizer_bundle import export_tokenizer_bundle, load_tokenizer_bundle


class FoundationV15Tests(unittest.TestCase):
    def test_exact_vocab_succeeds_only_when_reached(self):
        corpus = ("lmlm tokenizer training corpus " * 1000) + ("multimodal local model " * 1000)
        tokenizer = BPETokenizer.train_exact(corpus, vocab_size=300, min_frequency=2)
        self.assertEqual(tokenizer.vocab_size, 300)
        with self.assertRaisesRegex(ValueError, "Unable to reach requested vocabulary"):
            BPETokenizer.train_exact("tiny", vocab_size=32768, min_frequency=2)

    def test_exact_vocab_bundle_round_trip_preserves_ids(self):
        corpus = "alpha beta gamma delta " * 100
        tokenizer = BPETokenizer.train_exact(corpus, vocab_size=280, min_frequency=2)
        with tempfile.TemporaryDirectory() as directory:
            export_tokenizer_bundle(tokenizer, directory)
            restored = load_tokenizer_bundle(directory)
            self.assertEqual(restored.to_dict(), tokenizer.to_dict())
            sample = "LMLM café 🧠"
            self.assertEqual(restored.encode(sample), tokenizer.encode(sample))
            self.assertEqual(restored.decode(restored.encode(sample)), sample)

    def test_utf8_validation_and_normalization(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "valid.txt"
            path.write_bytes("cafe\u0301\r\nline  \r".encode("utf-8"))
            text, metadata = read_corpus_file(path)
            self.assertEqual(text, "café\nline")
            self.assertEqual(metadata["normalized_sha256"], __import__("hashlib").sha256(text.encode()).hexdigest())
            bad = Path(directory) / "bad.txt"
            bad.write_bytes(b"\xff")
            with self.assertRaisesRegex(ValueError, "valid UTF-8"):
                read_corpus_file(bad)

    def test_manifest_rejects_duplicate_content_across_splits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train, validation, test = root / "train.txt", root / "val.txt", root / "test.txt"
            train.write_text("training corpus A", encoding="utf-8")
            validation.write_text("training corpus A\n", encoding="utf-8")
            test.write_text("independent test corpus", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate normalized corpus"):
                build_dataset_manifest(train=[train], validation=[validation], test=[test], output=root / "manifest.json")

    def test_manifest_records_hashes_without_copying_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for name, value in (("train", "training"), ("val", "validation"), ("test", "testing")):
                path = root / f"{name}.txt"
                path.write_text(value, encoding="utf-8")
                paths.append(path)
            output = root / "nested" / "manifest.json"
            manifest = build_dataset_manifest(train=[paths[0]], validation=[paths[1]], test=[paths[2]], output=output)
            loaded = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(loaded, manifest)
            self.assertEqual(manifest["counts"], {"train": 1, "validation": 1, "test": 1})
            self.assertNotIn("training", output.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
