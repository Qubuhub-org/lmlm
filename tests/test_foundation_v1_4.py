"""Tests for LMLM Foundation v1.4 training and checkpoint lifecycle."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

try:
    import torch
except ImportError:
    torch = None

from lmlm_core.config import LMLMConfig


@unittest.skipIf(torch is None, "PyTorch runtime is optional")
class TrainingLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.corpus = self.root / "train.txt"
        self.corpus.write_text("LMLM is a local model. Training must be reproducible. " * 30, encoding="utf-8")
        self.validation = self.root / "validation.txt"
        self.validation.write_text("LMLM local model validation corpus. " * 10, encoding="utf-8")
        self.config = LMLMConfig(
            vocab_size=260, context_length=8, hidden_size=16,
            num_layers=1, num_heads=4, dropout=0.0, device="cpu",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def _train(self, output: Path, **kwargs):
        from lmlm_core.training import train_from_text

        return train_from_text(
            self.corpus, output, config=self.config, steps=4,
            batch_size=2, learning_rate=3e-4, seed=17, **kwargs,
        )

    def test_checkpoint_binds_tokenizer_and_exports_bundle(self):
        from lmlm_core.runtime import LMLMRuntime

        output = self.root / "model.pt"
        self._train(
            output, validation_path=self.validation,
            history_path=self.root / "history.jsonl",
            save_every=2, checkpoint_dir=self.root / "checkpoints",
            eval_every=2,
        )
        checkpoint = torch.load(output, map_location="cpu", weights_only=True)
        self.assertEqual(checkpoint["format"], "lmlm-core-v3")
        self.assertEqual(checkpoint["training_state"]["global_step"], 4)
        bundle = output.parent / "model.tokenizer"
        metadata = json.loads((bundle / "tokenizer.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["model_sha256"], checkpoint["tokenizer_sha256"])
        self.assertTrue((bundle / "tokenizer.model").is_file())
        self.assertTrue((self.root / "checkpoints" / "step-000002.pt").is_file())
        rows = [json.loads(line) for line in (self.root / "history.jsonl").read_text().splitlines()]
        self.assertEqual([row["step"] for row in rows], [2, 4])
        runtime = LMLMRuntime.from_checkpoint(output, device="cpu")
        self.assertTrue(runtime.generate("LMLM", max_new_tokens=1, top_k=8).startswith("LMLM"))

    def test_resume_matches_uninterrupted_training(self):
        from lmlm_core.training import train_from_text

        uninterrupted = self.root / "uninterrupted.pt"
        self._train(
            uninterrupted, save_every=2,
            checkpoint_dir=self.root / "continuous-checkpoints",
        )
        resume_checkpoint = self.root / "continuous-checkpoints" / "step-000002.pt"
        resumed = self.root / "resumed.pt"
        train_from_text(
            self.corpus, resumed, steps=4, batch_size=2,
            learning_rate=3e-4, seed=17, resume_from=resume_checkpoint,
        )
        expected = torch.load(uninterrupted, map_location="cpu", weights_only=True)
        actual = torch.load(resumed, map_location="cpu", weights_only=True)
        self.assertEqual(actual["training_state"]["global_step"], 4)
        self.assertEqual(expected["tokenizer_sha256"], actual["tokenizer_sha256"])
        for name, tensor in expected["model_state"].items():
            self.assertTrue(torch.equal(tensor, actual["model_state"][name]), name)

    def test_resume_rejects_changed_corpus(self):
        from lmlm_core.training import train_from_text

        first = self.root / "first.pt"
        self._train(first)
        changed = self.root / "changed.txt"
        changed.write_text(self.corpus.read_text() + "changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "corpus SHA-256"):
            train_from_text(
                changed, self.root / "resumed.pt", steps=8,
                batch_size=2, learning_rate=3e-4, seed=17,
                resume_from=first,
            )

    def test_resume_rejects_changed_validation_corpus(self):
        from lmlm_core.training import train_from_text

        first = self.root / "with-validation.pt"
        self._train(first, validation_path=self.validation)
        changed = self.root / "changed-validation.txt"
        changed.write_text(self.validation.read_text() + "changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "validation corpus SHA-256"):
            train_from_text(
                self.corpus, self.root / "resumed.pt", steps=8,
                batch_size=2, learning_rate=3e-4, seed=17,
                validation_path=changed, resume_from=first,
            )

    def test_runtime_rejects_tokenizer_digest_mismatch(self):
        from lmlm_core.runtime import LMLMRuntime

        output = self.root / "model.pt"
        self._train(output)
        checkpoint = torch.load(output, map_location="cpu", weights_only=True)
        checkpoint["tokenizer_sha256"] = "0" * 64
        tampered = self.root / "tampered.pt"
        torch.save(checkpoint, tampered)
        with self.assertRaisesRegex(ValueError, "tokenizer SHA-256"):
            LMLMRuntime.from_checkpoint(tampered, device="cpu")

    def test_resume_requires_v3_training_checkpoint(self):
        from lmlm_core.runtime import LMLMRuntime
        from lmlm_core.training import train_from_text

        legacy = self.root / "legacy.pt"
        LMLMRuntime.create_untrained(self.config).save_checkpoint(legacy)
        with self.assertRaisesRegex(ValueError, "lmlm-core-v3"):
            train_from_text(
                self.corpus, self.root / "out.pt", config=self.config,
                steps=4, resume_from=legacy,
            )



class TrainingCliTests(unittest.TestCase):
    def test_train_command_exposes_resume_and_checkpoint_controls(self):
        from lmlm_core.__main__ import build_parser

        args = build_parser().parse_args([
            "train", "data/train.txt",
            "--output", "artifacts/model.pt",
            "--steps", "120",
            "--save-every", "20",
            "--checkpoint-dir", "artifacts/checkpoints",
            "--validation-corpus", "data/validation.txt",
            "--history", "artifacts/history.jsonl",
            "--resume-from", "artifacts/checkpoints/step-000040.pt",
        ])
        self.assertEqual(args.steps, 120)
        self.assertEqual(args.save_every, 20)
        self.assertEqual(args.checkpoint_dir.as_posix(), "artifacts/checkpoints")
        self.assertEqual(args.validation_corpus.as_posix(), "data/validation.txt")
        self.assertEqual(args.history.as_posix(), "artifacts/history.jsonl")
        self.assertEqual(args.resume_from.as_posix(), "artifacts/checkpoints/step-000040.pt")

    def test_train_tokenizer_selection_is_deferred_until_new_training(self):
        from lmlm_core.__main__ import build_parser

        args = build_parser().parse_args(["train", "data/train.txt"])
        self.assertIsNone(args.tokenizer)


if __name__ == "__main__":
    unittest.main()
