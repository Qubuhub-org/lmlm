"""Tests for Nano preflight resource accounting and data isolation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lmlm_core.model_profiles import NANO_CONFIG, count_parameters
from lmlm_core.nano_preflight import run_nano_preflight


class NanoPreflightTests(unittest.TestCase):
    def test_resource_lower_bounds_are_transparent_and_consistent(self):
        parameters = count_parameters(NANO_CONFIG)
        self.assertEqual(parameters, 300_174_336)
        self.assertEqual(parameters * 4, 1_200_697_344)
        self.assertEqual(parameters * 16, 4_802_789_376)
        self.assertEqual(parameters * 12, 3_602_092_032)

    def test_rejects_non_nano_vocabulary_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "exactly 32768"):
                run_nano_preflight(
                    train=[], validation=[], test=[], output_dir=directory,
                    vocab_size=32000,
                )
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_report_marks_preflight_not_training(self):
        # Exercise the report path without running a 32k BPE training operation.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = []
            for name, value in (
                ("train", "train corpus"),
                ("validation", "validation corpus"),
                ("test", "held out test corpus"),
            ):
                path = root / f"{name}.txt"
                path.write_text(value, encoding="utf-8")
                files.append(path)
            fake_tokenizer = mock.Mock()
            fake_tokenizer.vocab_size = 32768
            fake_tokenizer.to_dict.return_value = {"type": "bpe", "merges": []}
            fake_tokenizer.encode.side_effect = lambda value: list(range(2049 if value.startswith("train corpus") else 2))
            fake_tokenizer_model_hash = "a" * 64
            with (
                mock.patch("lmlm_core.nano_preflight.BPETokenizer.train_exact", return_value=fake_tokenizer),
                mock.patch("lmlm_core.nano_preflight.export_tokenizer_bundle", return_value=root / "tokenizer"),
                mock.patch("lmlm_core.nano_preflight.load_tokenizer_bundle", return_value=fake_tokenizer),
                mock.patch("lmlm_core.nano_preflight.tokenizer_model_sha256", return_value=fake_tokenizer_model_hash),
            ):
                report = run_nano_preflight(
                    train=[files[0]], validation=[files[1]], test=[files[2]],
                    output_dir=root / "out",
                )
            self.assertEqual(report["status"], "data_tokenizer_preflight_passed")
            self.assertFalse(report["training_started"])
            self.assertFalse(report["checkpoint_created"])
            self.assertEqual(report["tokenizer"]["vocab_size"], 32768)
            self.assertFalse(report["dataset"]["semantic_duplicate_detection"])
            persisted = json.loads((root / "out" / "nano-preflight.json").read_text())
            self.assertFalse(persisted["training_started"])
            self.assertIn("activations", persisted["resource_estimates"]["excluded"])


if __name__ == "__main__":
    unittest.main()
