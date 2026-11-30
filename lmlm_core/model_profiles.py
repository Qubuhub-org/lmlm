"""Declared LMLM model-family parameter targets.

These are capacity targets, not architecture prescriptions or available checkpoints.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelProfile:
    name: str
    target_parameters: int
    status: str = "target_only"
    architecture: str | None = None
    checkpoint_available: bool = False


_PROFILES = (
    ModelProfile("nano", 300_000_000),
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
    return _PROFILES
