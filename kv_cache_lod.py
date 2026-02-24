"""
KV-Cache LOD Memory System — Core Module

Provides cache writing, reading, partial-layer injection, and generation
utilities for the KV-Cache Level-of-Detail proof of concept.
"""

import json
import os
import time
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
from mlx_lm import load as _load_model
from mlx_lm.generate import generate_step
from mlx_lm.models.cache import (
    KVCache,
    make_prompt_cache,
    save_prompt_cache,
    load_prompt_cache,
)

MODEL_ID = "mlx-community/Qwen2.5-3B-Instruct-4bit"
MEMORIES_DIR = Path("memories")


# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------

def load_model(model_id=MODEL_ID):
    print(f"Loading model: {model_id} ...")
    t0 = time.time()
    model, tokenizer = _load_model(model_id)
    num_layers = len(model.layers)
    print(f"  Loaded in {time.time()-t0:.1f}s — {num_layers} transformer layers")
    return model, tokenizer, num_layers


# ---------------------------------------------------------------------------
# Chat-template helpers
# ---------------------------------------------------------------------------

def _system_prompt(knowledge_text):
    return f"Remember this information: {knowledge_text}"


def _prefix_tokens(tokenizer, knowledge_text):
    """Tokenize just the system message (the part we cache)."""
    system = _system_prompt(knowledge_text)
    return tokenizer.apply_chat_template(
        [{"role": "system", "content": system}],
        tokenize=True,
        add_generation_prompt=False,
    )


def _full_tokens(tokenizer, knowledge_text, query_text):
    """Tokenize the full conversation (system + user + generation prompt)."""
    system = _system_prompt(knowledge_text)
    return tokenizer.apply_chat_template(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": query_text},
        ],
        tokenize=True,
        add_generation_prompt=True,
    )


def _suffix_tokens(tokenizer, knowledge_text, query_text):
    """Return the tokens that come AFTER the cached prefix."""
    prefix = _prefix_tokens(tokenizer, knowledge_text)
    full = _full_tokens(tokenizer, knowledge_text, query_text)
    n = len(prefix)
    if full[:n] != prefix:
        raise RuntimeError(
            "Chat-template prefix/full mismatch — "
            "BPE tokenisation boundary differs. "
            f"prefix[-3:]={prefix[-3:]}, full[{n-3}:{n+3}]={full[n-3:n+3]}"
        )
    return full[n:]


# ---------------------------------------------------------------------------
# Cache writing
# ---------------------------------------------------------------------------

def write_cache(model, tokenizer, knowledge_text):
    """Run knowledge text through the model and return the populated KV cache.

    Returns (cache, prefix_token_count).
    """
    tokens = _prefix_tokens(tokenizer, knowledge_text)
    cache = make_prompt_cache(model)
    for _ in generate_step(
        mx.array(tokens), model, max_tokens=0, prompt_cache=cache
    ):
        pass
    mx.eval([c.state for c in cache])
    return cache, len(tokens)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_memory(cache, path, metadata):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    str_meta = {k: str(v) for k, v in metadata.items()}
    save_prompt_cache(str(path / "cache.safetensors"), cache, str_meta)


def load_memory(path):
    path = Path(path)
    return load_prompt_cache(
        str(path / "cache.safetensors"), return_metadata=True
    )


def memory_file_size(path):
    return (Path(path) / "cache.safetensors").stat().st_size


# ---------------------------------------------------------------------------
# Partial-layer injection
# ---------------------------------------------------------------------------

def make_partial_cache(cache, layers_to_inject, num_layers):
    """Modify *cache* in-place: zero out K/V for layers NOT in *layers_to_inject*.

    Keeps the offset (and therefore RoPE positioning + attention mask)
    consistent across all layers.
    """
    layers_to_inject = set(layers_to_inject)
    for i in range(num_layers):
        if i not in layers_to_inject:
            k, v = cache[i].state
            mx.eval(k, v)
            cache[i].state = (mx.zeros_like(k), mx.zeros_like(v))
    return cache


def get_layer_indices(num_layers, resolution):
    """Return layer indices for the top *resolution*% of layers (late/output end).

    resolution: float in (0, 1].  1.0 → all layers, 0.25 → top quarter.
    """
    if resolution >= 1.0:
        return set(range(num_layers))
    start = int(num_layers * (1.0 - resolution))
    return set(range(start, num_layers))


CUSTOM_MODES = ("early", "late", "even", "odd", "middle")


def get_layer_indices_custom(num_layers, mode):
    """Return ~50 % of layers selected by *mode* for Experiment 7."""
    half = num_layers // 2
    if mode == "early":
        return set(range(0, half))
    elif mode == "late":
        return set(range(half, num_layers))
    elif mode == "even":
        return set(range(0, num_layers, 2))
    elif mode == "odd":
        return set(range(1, num_layers, 2))
    elif mode == "middle":
        quarter = num_layers // 4
        return set(range(quarter, quarter + half))
    raise ValueError(f"Unknown mode: {mode}")


# ---------------------------------------------------------------------------
# Generation helpers
# ---------------------------------------------------------------------------

def _eos_ids(tokenizer):
    if hasattr(tokenizer, "eos_token_ids"):
        return tokenizer.eos_token_ids
    eos_id = tokenizer.eos_token_id
    return {eos_id} if eos_id is not None else set()


def _generate(model, tokenizer, prompt_tokens, cache, max_tokens=200):
    """Low-level generate: feed *prompt_tokens* into *model* using *cache*
    and return decoded text."""
    eos = _eos_ids(tokenizer)
    token_ids = []
    for tok, _ in generate_step(
        mx.array(prompt_tokens), model,
        max_tokens=max_tokens, prompt_cache=cache,
    ):
        if tok in eos:
            break
        token_ids.append(tok)
    return tokenizer.decode(token_ids).strip()


# ---------------------------------------------------------------------------
# High-level query functions
# ---------------------------------------------------------------------------

def query_with_cache(
    model, tokenizer, cache_path, knowledge_text, query_text,
    layers_to_inject=None, num_layers=None, max_tokens=200,
):
    """Load a saved cache, optionally select layers, then generate a response."""
    cache, _ = load_memory(cache_path)

    if layers_to_inject is not None and num_layers is not None:
        make_partial_cache(cache, layers_to_inject, num_layers)

    suffix = _suffix_tokens(tokenizer, knowledge_text, query_text)
    return _generate(model, tokenizer, suffix, cache, max_tokens)


def query_text_in_prompt(model, tokenizer, knowledge_text, query_text, max_tokens=200):
    """Baseline: knowledge as text in the prompt (no pre-computed cache)."""
    tokens = _full_tokens(tokenizer, knowledge_text, query_text)
    cache = make_prompt_cache(model)
    response = _generate(model, tokenizer, tokens, cache, max_tokens)
    return response, len(tokens)


def query_no_knowledge(model, tokenizer, query_text, max_tokens=200):
    """Control: generate with no knowledge context at all."""
    tokens = tokenizer.apply_chat_template(
        [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": query_text},
        ],
        tokenize=True,
        add_generation_prompt=True,
    )
    cache = make_prompt_cache(model)
    return _generate(model, tokenizer, tokens, cache, max_tokens)
