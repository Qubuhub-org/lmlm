"""LMLM model-family targets and the concrete Nano architecture profile."""
from __future__ import annotations

from dataclasses import dataclass

from .config import LMLMConfig

NANO_TARGET_PARAMETERS = 300_000_000
NANO_CONFIG = LMLMConfig(
    vocab_size=32_768,
    context_length=2_048,
    hidden_size=1_024,
    num_layers=21,
    num_heads=16,
    dropout=0.1,
    device="auto",
)


@dataclass(frozen=True, slots=True)
class ModelProfile:
    """A family tier, its implementation state, and optional concrete config."""

    name: str
    target_parameters: int
    status: str = "target_only"
    architecture: str | None = None
    checkpoint_available: bool = False
    config: LMLMConfig | None = None


_PROFILES = (
    ModelProfile(
        "nano", NANO_TARGET_PARAMETERS, status="configured",
        architecture="lmlm-decoder-v1", config=NANO_CONFIG,
    ),
    ModelProfile("mini", 1_000_000_000),
    ModelProfile("small", 3_000_000_000),
    ModelProfile("base", 8_000_000_000),
    ModelProfile("pro", 14_000_000_000),
    ModelProfile("ultra", 32_000_000_000),
    ModelProfile("titan", 70_000_000_000),
)
MODEL_PROFILES = {profile.name: profile for profile in _PROFILES}


def get_model_profile(name: str) -> ModelProfile:
    """Return a named target profile; reject unknown tiers."""
    try:
        return MODEL_PROFILES[name.strip().lower()]
    except (AttributeError, KeyError):
        raise ValueError(f"Unknown LMLM model profile: {name!r}") from None


def list_model_profiles() -> tuple[ModelProfile, ...]:
    """Return all family profiles in Nano-to-Titan order."""
    return _PROFILES


def count_parameters(config: LMLMConfig, *, tied_embeddings: bool = True) -> int:
    """Calculate parameter count for the current LMLMModel implementation.

    A TransformerEncoderLayer contributes 12*d^2 + 13*d parameters:
    attention projections (4*d^2 + 4*d), 4x GELU MLP (8*d^2 + 5*d),
    and two LayerNorms (4*d). Add token/position embeddings and final norm.
    The current model ties output projection weights to token embeddings.
    """
    d = config.hidden_size
    per_layer = 12 * d * d + 13 * d
    total = (
        config.vocab_size * d
        + config.context_length * d
        + config.num_layers * per_layer
        + 2 * d
    )
    if not tied_embeddings:
        total += config.vocab_size * d
    return total


def count_instantiated_parameters(config: LMLMConfig) -> int:
    """Count actual parameter shapes on the PyTorch meta device.

    Meta tensors allocate no weight storage, allowing the 300M profile to be
    checked without allocating hundreds of millions of parameter values.
    """
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError(
            "Module parameter validation requires PyTorch; install "
            "'lmlm-core[runtime]'."
        ) from exc

    from .model import LMLMModel

    with torch.device("meta"):
        model = LMLMModel(config)
    return sum(parameter.numel() for parameter in model.parameters())
