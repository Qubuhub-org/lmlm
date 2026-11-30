"""Tests for LMLM Foundation v1.3 Nano parameter budgeting."""
from __future__ import annotations

import unittest

from lmlm_core.config import LMLMConfig
from lmlm_core.model_profiles import (
    NANO_CONFIG,
    NANO_TARGET_PARAMETERS,
    count_parameters,
)


class NanoParameterBudgetTests(unittest.TestCase):
    def test_nano_count_is_within_point_one_percent_of_nominal_target(self):
        measured = count_parameters(NANO_CONFIG)
        self.assertEqual(measured, 300_174_336)
        self.assertLessEqual(
            abs(measured - NANO_TARGET_PARAMETERS) / NANO_TARGET_PARAMETERS,
            0.001,
        )

    def test_nano_architecture_dimensions(self):
        self.assertEqual(NANO_CONFIG.vocab_size, 32_768)
        self.assertEqual(NANO_CONFIG.context_length, 2_048)
        self.assertEqual(NANO_CONFIG.hidden_size, 1_024)
        self.assertEqual(NANO_CONFIG.num_layers, 21)
        self.assertEqual(NANO_CONFIG.num_heads, 16)
        self.assertEqual(NANO_CONFIG.hidden_size // NANO_CONFIG.num_heads, 64)

    def test_tied_and_untied_embedding_budgets(self):
        tied = count_parameters(NANO_CONFIG)
        untied = count_parameters(NANO_CONFIG, tied_embeddings=False)
        self.assertEqual(untied - tied, NANO_CONFIG.vocab_size * NANO_CONFIG.hidden_size)

    def test_formula_for_small_configuration(self):
        config = LMLMConfig(
            vocab_size=512, context_length=64, hidden_size=64,
            num_layers=2, num_heads=4, device="cpu",
        )
        self.assertEqual(count_parameters(config), 136_960)


try:
    import torch  # noqa: F401
except ImportError:
    TORCH_AVAILABLE = False
else:
    TORCH_AVAILABLE = True


@unittest.skipUnless(TORCH_AVAILABLE, "PyTorch runtime is not installed")
class NanoModuleShapeTests(unittest.TestCase):
    def test_formula_matches_actual_module_parameter_shapes(self):
        from lmlm_core.model_profiles import count_instantiated_parameters

        self.assertEqual(count_instantiated_parameters(NANO_CONFIG), 300_174_336)

    def test_small_model_forward_pass(self):
        import torch
        from lmlm_core.model import LMLMModel

        config = LMLMConfig(
            vocab_size=260, context_length=16, hidden_size=32,
            num_layers=1, num_heads=4, dropout=0.0, device="cpu",
        )
        model = LMLMModel(config)
        logits, loss = model(torch.randint(0, 260, (2, 8)))
        self.assertEqual(tuple(logits.shape), (2, 8, 260))
        self.assertIsNone(loss)


if __name__ == "__main__":
    unittest.main()
