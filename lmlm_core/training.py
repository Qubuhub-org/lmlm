"""Reproducible local training with resumable, integrity-bound checkpoints."""
from __future__ import annotations
import hashlib, json, os, tempfile
from pathlib import Path
from typing import Any
from .config import LMLMConfig
from .model import LMLMModel
from .runtime import LMLMRuntime, Tokenizer, resolve_device
from .tokenizer import ByteTokenizer, tokenizer_from_dict
from .tokenizer_bundle import export_tokenizer_bundle, tokenizer_model_sha256

def _read_corpus(path: str | Path) -> tuple[str, str]:
    raw = Path(path).read_bytes()
    try: text = raw.decode("utf-8")
    except UnicodeDecodeError as exc: raise ValueError(f"corpus must be valid UTF-8: {path}") from exc
    if not text: raise ValueError(f"corpus must not be empty: {path}")
    return text, hashlib.sha256(raw).hexdigest()

def _atomic_torch_save(payload: dict[str, Any], destination: Path, torch_module) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", dir=str(destination.parent))
    os.close(fd)
    try:
        torch_module.save(payload, temporary)
        with open(temporary, "rb+") as stream: os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except BaseException:
        try: os.unlink(temporary)
        except FileNotFoundError: pass
        raise

def _load_resume_checkpoint(path: str | Path, torch_module) -> dict[str, Any]:
    checkpoint = torch_module.load(Path(path), map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict) or checkpoint.get("format") != "lmlm-core-v3":
        raise ValueError("resume requires a resumable lmlm-core-v3 training checkpoint")
    required = ("config", "tokenizer", "tokenizer_sha256", "model_state", "optimizer_state", "training_state")
    missing = [key for key in required if key not in checkpoint]
    if missing: raise ValueError("resume checkpoint is incomplete: " + ", ".join(missing))
    return checkpoint

def train_from_text(
    corpus_path: str | Path, output_path: str | Path, *,
    config: LMLMConfig | None = None, tokenizer: Tokenizer | None = None,
    steps: int = 100, batch_size: int = 8, learning_rate: float = 3e-4,
    weight_decay: float = 0.01, gradient_clip: float = 1.0, seed: int = 17,
    validation_path: str | Path | None = None, history_path: str | Path | None = None,
    checkpoint_dir: str | Path | None = None, eval_every: int = 25,
    save_every: int = 0, resume_from: str | Path | None = None,
) -> Path:
    """Train locally; steps is the target total step, not an increment.

    A v3 checkpoint stores model/optimizer state, corpus and tokenizer digests,
    hyperparameters, global step, and RNG state. Resume validates these inputs.
    """
    try: import torch
    except ImportError as exc:
        raise RuntimeError("Training requires PyTorch. Install it with: pip install 'lmlm-core[runtime]'") from exc
    if steps <= 0 or batch_size <= 0 or learning_rate <= 0: raise ValueError("steps, batch_size, and learning_rate must be positive")
    if weight_decay < 0 or gradient_clip <= 0: raise ValueError("weight_decay must be non-negative and gradient_clip positive")
    if eval_every <= 0 or save_every < 0: raise ValueError("eval_every must be positive and save_every non-negative")
    text, corpus_sha256 = _read_corpus(corpus_path)
    validation_text, validation_sha256 = (None, None)
    if validation_path is not None: validation_text, validation_sha256 = _read_corpus(validation_path)
    resume_checkpoint = _load_resume_checkpoint(resume_from, torch) if resume_from is not None else None
    if resume_checkpoint is not None:
        stored_config = LMLMConfig.from_dict(resume_checkpoint["config"])
        stored_tokenizer = tokenizer_from_dict(resume_checkpoint["tokenizer"])
        if config is not None and config.to_dict() != stored_config.to_dict():
            raise ValueError("resume configuration does not match checkpoint configuration")
        if tokenizer is not None and tokenizer.to_dict() != stored_tokenizer.to_dict():
            raise ValueError("resume tokenizer does not match checkpoint tokenizer")
        config, tokenizer = stored_config, stored_tokenizer
    selected_tokenizer = tokenizer or ByteTokenizer()
    selected = config or LMLMConfig(vocab_size=selected_tokenizer.vocab_size)
    if selected.vocab_size != selected_tokenizer.vocab_size:
        raise ValueError("model vocab_size must match the active tokenizer vocabulary")
    tokenizer_sha256 = tokenizer_model_sha256(selected_tokenizer)
    tokens = selected_tokenizer.encode(text)
    if len(tokens) < selected.context_length + 1:
        raise ValueError(f"Corpus needs at least {selected.context_length + 1} tokens; received {len(tokens)}")
    if validation_text is not None and len(selected_tokenizer.encode(validation_text)) < 2:
        raise ValueError("validation corpus needs at least two tokens")
    torch.manual_seed(seed)
    device = resolve_device(selected.device)
    model = LMLMModel(selected).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    start_step = 0
    if resume_checkpoint is not None:
        state = resume_checkpoint["training_state"]
        if resume_checkpoint["tokenizer_sha256"] != tokenizer_sha256:
            raise ValueError("resume checkpoint tokenizer SHA-256 binding mismatch")
        if state.get("corpus_sha256") != corpus_sha256: raise ValueError("resume corpus SHA-256 does not match checkpoint")
        if state.get("validation_sha256") != validation_sha256: raise ValueError("resume validation corpus SHA-256 does not match checkpoint")
        for key, value in {"seed": seed, "batch_size": batch_size, "learning_rate": learning_rate,
                           "weight_decay": weight_decay, "gradient_clip": gradient_clip}.items():
            if state.get(key) != value: raise ValueError(f"resume {key} does not match checkpoint")
        start_step = int(state.get("global_step", -1))
        if start_step < 0 or steps <= start_step: raise ValueError("target steps must be greater than checkpoint global_step")
        model.load_state_dict(resume_checkpoint["model_state"], strict=True)
        optimizer.load_state_dict(resume_checkpoint["optimizer_state"])
        rng_state = state.get("torch_rng_state")
        if not isinstance(rng_state, torch.Tensor): raise ValueError("resume checkpoint is missing PyTorch RNG state")
        torch.set_rng_state(rng_state.cpu())
        cuda_rng = state.get("cuda_rng_state")
        if device.startswith("cuda") and cuda_rng: torch.cuda.set_rng_state_all(cuda_rng)
    model.train()
    token_tensor = torch.tensor(tokens, dtype=torch.long, device=device)
    last_start = len(tokens) - selected.context_length - 1
    destination = Path(output_path)
    history_file = Path(history_path) if history_path is not None else None
    if history_file is not None: history_file.parent.mkdir(parents=True, exist_ok=True)
    interval_losses: list[float] = []
    def save_training_checkpoint(path: Path, global_step: int) -> None:
        runtime = LMLMRuntime(model, selected, device, selected_tokenizer)
        model.train()
        state = {
            "global_step": global_step, "target_steps": steps, "seed": seed,
            "batch_size": batch_size, "learning_rate": learning_rate,
            "weight_decay": weight_decay, "gradient_clip": gradient_clip,
            "corpus_sha256": corpus_sha256, "validation_sha256": validation_sha256,
            "torch_rng_state": torch.get_rng_state(),
            "cuda_rng_state": torch.cuda.get_rng_state_all() if device.startswith("cuda") else [],
        }
        payload = {
            "format": "lmlm-core-v3", "config": selected.to_dict(),
            "tokenizer": selected_tokenizer.to_dict(), "tokenizer_sha256": tokenizer_sha256,
            "model_state": model.state_dict(), "optimizer_state": optimizer.state_dict(),
            "training_state": state,
        }
        _atomic_torch_save(payload, path, torch)
        export_tokenizer_bundle(selected_tokenizer, path.parent / f"{path.stem}.tokenizer")
    def record(step: int) -> None:
        row: dict[str, float | int] = {"step": step, "train_loss": sum(interval_losses) / len(interval_losses)}
        if validation_text is not None:
            runtime = LMLMRuntime(model, selected, device, selected_tokenizer)
            from .evaluate import evaluate_text
            metrics = evaluate_text(runtime, validation_text)
            row.update({"validation_loss": metrics["loss"], "validation_perplexity": metrics["perplexity"],
                        "validation_tokens": metrics["token_count"]})
        if history_file is not None:
            with history_file.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row, sort_keys=True) + "\n"); stream.flush(); os.fsync(stream.fileno())
        interval_losses.clear(); model.train()
    for step in range(start_step + 1, steps + 1):
        starts = torch.randint(0, last_start + 1, (batch_size,), device=device)
        offsets = starts.tolist()
        inputs = torch.stack([token_tensor[i:i + selected.context_length] for i in offsets])
        targets = torch.stack([token_tensor[i + 1:i + selected.context_length + 1] for i in offsets])
        _, loss = model(inputs, targets)
        optimizer.zero_grad(set_to_none=True); loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), gradient_clip); optimizer.step()
        interval_losses.append(float(loss.detach().item()))
        should_evaluate = validation_text is not None and (step % eval_every == 0 or step == steps)
        if should_evaluate: record(step)
        should_save = (save_every > 0 and step % save_every == 0) or (checkpoint_dir is not None and should_evaluate)
        if should_save:
            periodic = Path(checkpoint_dir) / f"step-{step:06d}.pt" if checkpoint_dir is not None else destination.with_name(f"{destination.stem}.step-{step:06d}.pt")
            save_training_checkpoint(periodic, step)
    if interval_losses: record(steps)
    model.eval(); save_training_checkpoint(destination, steps)
    return destination
