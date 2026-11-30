import json
import tempfile
import unittest
from pathlib import Path

from lmlm_core.model_profiles import get_model_profile, list_model_profiles
from lmlm_core.tokenizer import BPETokenizer, ByteTokenizer
from lmlm_core.tokenizer_bundle import export_tokenizer_bundle, load_tokenizer_bundle


class TokenizerBundleTests(unittest.TestCase):
    def _round_trip(self, tokenizer):
        with tempfile.TemporaryDirectory() as directory:
            root = export_tokenizer_bundle(tokenizer, directory)
            self.assertEqual(
                {p.name for p in Path(root).iterdir()},
                {"tokenizer.model", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"},
            )
            restored = load_tokenizer_bundle(root)
            sample = "LMLM — local multimodal model 🇳🇬"
            self.assertEqual(restored.encode(sample), tokenizer.encode(sample))
            self.assertEqual(restored.decode(restored.encode(sample)), sample)

    def test_byte_bundle_round_trip(self):
        self._round_trip(ByteTokenizer())

    def test_bpe_bundle_round_trip(self):
        self._round_trip(BPETokenizer.train("banana banana LMLM " * 8, vocab_size=280))

    def test_model_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = export_tokenizer_bundle(ByteTokenizer(), directory)
            path = Path(root) / "tokenizer.model"
            path.write_bytes(path.read_bytes() + b"tamper")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                load_tokenizer_bundle(root)

    def test_metadata_vocab_disagreement_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = export_tokenizer_bundle(ByteTokenizer(), directory)
            path = Path(root) / "tokenizer.json"
            metadata = json.loads(path.read_text())
            metadata["vocab_size"] += 1
            path.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "vocab_size"):
                load_tokenizer_bundle(root)

    def test_missing_artifact_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = export_tokenizer_bundle(ByteTokenizer(), directory)
            (Path(root) / "special_tokens_map.json").unlink()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                load_tokenizer_bundle(root)


class ModelProfileTests(unittest.TestCase):
    def test_seven_targets_are_declared(self):
        self.assertEqual(
            [p.target_parameters for p in list_model_profiles()],
            [300_000_000, 1_000_000_000, 3_000_000_000, 8_000_000_000,
             14_000_000_000, 32_000_000_000, 70_000_000_000],
        )

    def test_nano_is_configured_but_not_a_checkpoint(self):
        nano = get_model_profile("NANO")
        self.assertEqual(nano.status, "configured")
        self.assertEqual(nano.architecture, "lmlm-decoder-v1")
        self.assertFalse(nano.checkpoint_available)
        self.assertIsNotNone(nano.config)

    def test_larger_profiles_remain_targets_only(self):
        for profile in list_model_profiles()[1:]:
            self.assertEqual(profile.status, "target_only")
            self.assertFalse(profile.checkpoint_available)
            self.assertIsNone(profile.architecture)
            self.assertIsNone(profile.config)

    def test_unknown_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            get_model_profile("galaxy")


if __name__ == "__main__":
    unittest.main()
