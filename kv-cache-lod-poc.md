# KV-Cache LOD Memory System — Proof of Concept

## What We're Proving

An LLM can be used as a storage system where knowledge is stored as KV-cache segments rather than text. Resolution (detail level) is controlled by which transformer layers are injected — not by how many tokens of text you include. This is the optimum endpoint of a Level-of-Detail memory architecture where the context window is empty and all memory exists as pre-computed cache geometry.

## The Core Concept

When a model processes text like "David's birthday is 10th October," every transformer layer produces key-value pairs for every token. These KV pairs ARE the model's internal representation of having read that fact. If you capture those pairs and inject them into a fresh context, the model "remembers" the fact without any input tokens.

The LOD insight: the KV-cache has layers. Early layers encode surface patterns. Middle layers encode semantic facts. Late layers encode task-relevant reasoning. Injecting all layers = full detail. Injecting only late layers = vague awareness. Resolution is controlled by how many layers of cache you inject.

## Hardware

Mac Mini (Apple Silicon). The model and all inference runs locally. No API calls. We need direct access to the model's internal KV-cache, which means using a framework that exposes it.

## Framework: MLX

Use Apple's MLX framework (https://github.com/ml-explore/mlx-examples). It runs natively on Apple Silicon, is Python-based, and gives direct access to model internals including the KV-cache as MLX arrays. This is critical — we need to read, slice, store, and inject cache tensors programmatically. Neither OpenRouter nor llama.cpp server mode gives us this level of access. MLX does.

Install: `pip install mlx-lm`

## Model

Use a small model that fits comfortably in memory with room for cache manipulation:

**Primary choice: Qwen2.5-3B-Instruct** (`mlx-community/Qwen2.5-3B-Instruct-4bit`)
- 4-bit quantized, ~2GB memory
- 36 transformer layers (good granularity for layer experiments)
- Strong instruction following for reconstruction tests
- Available pre-converted for MLX on HuggingFace

**Fallback if memory is tight: Qwen2.5-1.5B-Instruct** (`mlx-community/Qwen2.5-1.5B-Instruct-4bit`)
- ~1GB memory
- 28 layers
- Less capable but sufficient for the POC

## Architecture

The POC has four components:

### 1. Cache Writer

Takes a piece of knowledge (a string), runs it through the model, and captures the full KV-cache produced. Saves it to disk as a binary file.

**How it works:**

- Load the model via `mlx_lm`
- Tokenize the input text
- Run a forward pass through the model (generate 1 token just to trigger cache creation — we don't care about output)
- After the forward pass, the model's KV-cache contains key and value tensors for every layer
- In MLX, the cache is accessible after generation — it's a list of per-layer cache objects
- Each layer's cache has keys and values as MLX arrays
- Shape is typically `(num_heads, seq_len, head_dim)` or similar
- Save the full cache as numpy arrays to disk
- Also save metadata: original text, token count, number of layers, tensor shapes

**Storage format on disk:**

```
memories/
  david-birthday/
    cache.npz              # The KV-cache tensors, all layers
    metadata.json          # Original text, token count, layer count, shapes
  rcrt-definition/
    cache.npz
    metadata.json
  l18-system/
    cache.npz
    metadata.json
```

Each memory is a directory containing its full KV-cache and metadata.

### 2. Cache Reader (with Layer Selection)

Loads a stored KV-cache from disk, optionally selects a subset of layers, and injects it into the model's context before running a query. This is where LOD resolution happens.

**How it works:**

- Load the saved cache tensors from disk
- Select which layers to inject based on requested resolution:
  - **Full:** All layers (0 through N)
  - **High:** Top 75% of layers (drop earliest)
  - **Medium:** Top 50% of layers (middle and late only)
  - **Low:** Top 25% of layers (late only)
  - **Custom:** Any arbitrary layer range or set
- For layers NOT being injected, leave them empty (model has no cache entry for those layers and will compute from scratch)
- Set the model's KV-cache to the loaded (possibly partial) cache
- Tokenize and run the query
- The model attends to injected cache entries during generation as if it had previously read the original text
- Return the generated response

**The critical test:** Full layer injection should behave identically to having the text in the prompt. Partial injection should show graceful degradation.

### 3. Test Harness

Runs systematic experiments to measure reconstruction quality at different layer depths.

---

#### Experiment 1: Basic Storage and Retrieval

Write simple facts into cache, query them with full layer injection.

```
Facts to store (each as separate cache entry):
- "David's birthday is the 10th of October"
- "Sam goes to school in Melbourne"  
- "RCRT stands for Right Context Right Time"
- "The L18 system uses a Taguchi orthogonal array"
- "Possibl.ai is an AI agent coordination platform"

For each fact, query:
- Direct question: "When is David's birthday?"
- Indirect question: "What do you know about David?"
- Control: "What is the capital of France?" (should NOT be affected by cache)
```

Success = correct answers with full injection, no cross-contamination.

---

#### Experiment 2: Resolution Gradient

For each stored fact, test reconstruction at different layer depths.

```
For each fact:
  For each resolution in [100%, 75%, 50%, 25%, 10%] of layers:
    Inject that percentage of layers (from the top/late end)
    Ask the direct question
    Record: answer text, accuracy, hallucination
```

Produces a resolution curve per fact. Key question: smooth degradation or sudden cliff?

---

#### Experiment 3: Multi-Memory Injection

Store 5 facts as separate cache entries. Inject all 5 simultaneously and query.

```
Inject all 5 caches combined
Query: "What does RCRT stand for and when is David's birthday?"
```

Success = correct retrieval from multiple injected memories.

---

#### Experiment 4: Compression Ratio

Compare text-in-prompt vs cache injection.

```
Text approach: 
  All 5 facts as text in prompt (~100 tokens)
  Ask question, record input token count and quality

Cache approach:
  All 5 as KV-cache (0 prompt tokens beyond the question)
  Ask same question, record input tokens, quality, cache bytes
```

Report: bytes of cache vs tokens of text for equivalent quality.

---

#### Experiment 5: Dense Knowledge

Store a complex paragraph (~200 tokens) as a single cache entry. Test reconstruction at different depths.

```
Text to store:
"The L18 context system in RCRT uses a Taguchi L18 orthogonal array to manage 
which context items are included in an AI agent's context window. It evolved 
from a simple chunk-selection mechanism into a resolution controller that 
determines how much detail to show for each memory node. The system scores 
items across 8 weighted factors: goal alignment at 35%, task relevance at 30%, 
conversation match at 15%, semantic similarity at 20%, plus content type, 
recency, source type, and interaction type. The mixed-level variant 
L18(2^1 x 3^7) was chosen over L27 to avoid 50% latency increase while 
supporting binary flags like superseded status. A streak mechanism provides 
temporal continuity preventing context flickering between turns."

At each layer depth [100%, 75%, 50%, 25%]:
  Inject partial cache
  Prompt: "Explain the L18 context system in RCRT in detail"
  Record full response, score against ground truth
```

---

#### Experiment 6: Persistence

Store facts, save to disk, restart Python process entirely, reload model fresh, load caches from disk, inject, query. Verify identical results.

Proves caches are truly portable and persistent.

---

#### Experiment 7: Which Layers Matter Most

Test whether WHICH layers you inject matters as much as HOW MANY.

```
For a stored fact, compare (all using same total number of layers):
  A) Early layers only (0 to N/2)
  B) Late layers only (N/2 to N)
  C) Even layers only (0, 2, 4, 6...)
  D) Odd layers only (1, 3, 5, 7...)
  E) Middle layers only (N/4 to 3N/4)
  
Compare reconstruction quality across A-E.
```

Reveals which layers carry the most retrieval information. Critical for LOD: if you can only afford 50% of layers, which 50%?

---

### 4. Results Output

Terminal output and a summary markdown file. For each experiment:

- Inputs (what stored, what queried, which layers)
- Raw model output
- Pass/fail
- For gradient experiments: table of accuracy at each depth
- For compression: the numbers
- For layer position: ranking of which positions matter most

No web UI. No charts library. Print statements and a markdown summary.

## Implementation Notes

### KV-Cache Access in MLX

The exact API depends on the model implementation. Key things to figure out:

- After calling `mlx_lm.generate()` or stepping through `generate_step()`, how is the cache structured?
- The cache is typically a list of per-layer objects with key and value tensors
- Look at the model's `__call__` method — it accepts a `cache` parameter and returns updated cache
- Look at `mlx_lm/utils.py` for `generate_step()` — it manages cache between steps
- MLX source reference: https://github.com/ml-explore/mlx-examples/tree/main/llms/mlx_lm
- For Qwen2.5 specifically: `mlx_lm/models/qwen2.py`

**To capture cache:** Run forward pass with knowledge text. Save the resulting cache.

**To inject cache:** Construct cache objects from saved tensors, pass as initial cache to generate.

**For partial layer injection:** Create cache where some layers have data and others are empty/default. If the framework doesn't support this natively, fill missing layers with zero-length cache entries (no cached tokens for those layers, model computes from scratch).

### Layer Numbering

- Layer 0 = first transformer block (input-side, surface patterns)
- Layer N-1 = last transformer block (output-side, abstract reasoning)
- "Top 50%" means layers N/2 through N-1 (late layers)
- "Bottom 50%" means layers 0 through N/2-1 (early layers)

### Keep It Simple

Single Python file or 2-3 small files maximum. Direct MLX calls. Hardcoded test data. Print results. Write summary markdown. No frameworks, no abstractions. If the MLX cache API is awkward, work around it pragmatically. Scientific results matter more than clean code.

## Success Criteria

**Minimum viable:** Experiment 1 passes and Experiment 2 shows any gradient. Concept proven.

**Strong:** Experiments 1-4 pass, smooth degradation curve, meaningful compression. Concept is practical.

**Home run:** Complex knowledge (Exp 5) degrades gracefully, layer position analysis (Exp 7) reveals clear pattern, compression >50% at equivalent quality. KV-cache LOD is the right storage format.

## Failure Documentation

**All-or-nothing:** No gradient, partial injection either works or doesn't. Means LOD via layers doesn't work — fall back to text-seed truncation.

**Cache ≠ text:** Different behavior from cache vs text input. Framework issue, worth debugging before abandoning.

**Multi-memory interference:** Combined caches worse than individual. Limits approach to single-topic injection.

Document all failures clearly with exact reproduction steps. A clean negative result tells us where the boundary is.
