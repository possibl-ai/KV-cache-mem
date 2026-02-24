#!/usr/bin/env python3
"""Model comparison with port-forward management."""
import subprocess, httpx, json, time, random, uuid, sys, os, signal
from pathlib import Path

random.seed(42)
NUM_PASSAGES = 100
NUM_QUERIES = 25

MODELS = [
    {"name": "Qwen3-4B", "hf": "Qwen/Qwen3-4B-AWQ", "quant": "awq_marlin"},
    {"name": "Qwen3-8B", "hf": "Qwen/Qwen3-8B-AWQ", "quant": "awq_marlin"},
    {"name": "Qwen3-14B", "hf": "Qwen/Qwen3-14B-AWQ", "quant": "awq_marlin"},
    {"name": "Llama-3.1-8B", "hf": "hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4", "quant": "awq_marlin"},
    {"name": "Mistral-7B-v0.3", "hf": "solidrust/Mistral-7B-Instruct-v0.3-AWQ", "quant": "awq"},
]

with open("tests/datasets/squad-dev.json") as f:
    data = json.load(f)
passages = []
for article in data["data"]:
    for para in article["paragraphs"]:
        answerable = [qa for qa in para["qas"] if not qa.get("is_impossible", False)]
        if not answerable: continue
        passages.append({"title": article["title"], "context": para["context"],
            "questions": [{"q": qa["question"], "answer": qa["answers"][0]["text"]} for qa in answerable[:3]]})
        if len(passages) >= NUM_PASSAGES: break
    if len(passages) >= NUM_PASSAGES: break

all_qs = []
for p in passages:
    for qa in p["questions"]:
        all_qs.append({"topic": p["title"], "q": qa["q"], "answer": qa["answer"]})
test_qs = random.sample(all_qs, NUM_QUERIES)

pf_proc = None

def start_port_forward():
    global pf_proc
    if pf_proc: 
        pf_proc.kill()
        pf_proc.wait()
    subprocess.run("pkill -f 'port-forward.*9090'", shell=True, capture_output=True)
    time.sleep(2)
    pf_proc = subprocess.Popen(
        "kubectl port-forward -n kv-engine svc/kv-engine-api 9090:8000",
        shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(5)

def swap_model(hf_name, quant):
    print(f"  Swapping to {hf_name}...", flush=True)
    patch = json.dumps({"spec":{"template":{"spec":{"containers":[{"name":"vllm","args":[
        "--model", hf_name, "--quantization", quant, "--enable-prefix-caching",
        "--max-model-len", "16384", "--gpu-memory-utilization", "0.92",
        "--port", "8000", "--trust-remote-code"]}]}}}})
    subprocess.run(f"kubectl patch deployment vllm-tier2 -n kv-engine -p '{patch}'", shell=True, capture_output=True)
    subprocess.run(f"kubectl set env deployment/kv-engine-api -n kv-engine BALANCED_MODEL={hf_name} FAST_MODEL={hf_name}",
                  shell=True, capture_output=True)
    print("  Waiting for vLLM...", flush=True)
    r = subprocess.run("kubectl rollout status deployment/vllm-tier2 -n kv-engine --timeout=600s",
                      shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ROLLOUT FAILED", flush=True)
        return False
    subprocess.run("kubectl rollout status deployment/kv-engine-api -n kv-engine --timeout=120s",
                  shell=True, capture_output=True)
    time.sleep(5)
    start_port_forward()
    return True

def run_test(model_name):
    client = httpx.Client(base_url="http://localhost:9090", timeout=120.0)
    scope_id = f"cmp-{uuid.uuid4().hex[:6]}"
    agent_id = "cmp-test"
    
    # Warmup
    for attempt in range(3):
        try:
            r = client.post("/v1/generate", json={
                "scope": {"platform": True, "org_id": "t", "tenant_id": scope_id, "user_id": "t"},
                "agent_id": agent_id, "query": "Hello /no_think", "conversation_turns": [],
                "agent_config": {"agent_id": agent_id, "personality_seed": "Hi.",
                    "tool_definitions_json": "[]", "lod_config": {}},
                "goal_topic_ids": [], "task_topic_ids": [], "model_tier": "balanced",
                "max_tokens": 5, "temperature": 0, "position_budget": 100})
            if r.status_code == 200: break
            print(f"  Warmup attempt {attempt+1}: status {r.status_code}", flush=True)
        except Exception as e:
            print(f"  Warmup attempt {attempt+1}: {e}", flush=True)
            time.sleep(5)
            start_port_forward()
    else:
        return None
    
    # Write
    mem_ids = []
    t0 = time.time()
    for i, p in enumerate(passages):
        r = client.post("/v1/memories", json={"scope": "tenant", "scope_id": scope_id, "agent_id": agent_id,
            "topic_id": f"sq-{i}", "topic_label": p["title"], "content": p["context"]})
        if r.status_code == 201: mem_ids.append(r.json()["memory_id"])
    write_time = time.time() - t0
    print(f"  Written {len(mem_ids)} in {write_time:.0f}s", flush=True)
    
    # Query
    exact = partial = 0; overlaps = []; times = []
    for j, sq in enumerate(test_qs):
        r = client.post("/v1/generate", json={
            "scope": {"platform": True, "org_id": "test", "tenant_id": scope_id, "user_id": "test"},
            "agent_id": agent_id, "query": sq["q"] + " /no_think", "conversation_turns": [],
            "agent_config": {"agent_id": agent_id,
                "personality_seed": "Answer based ONLY on the memory context. Be specific. Quote exact facts.",
                "tool_definitions_json": "[]",
                "lod_config": {"relevance_threshold": 0.6, "decay_factor": 3.0, "max_positions_per_node": 500}},
            "goal_topic_ids": [], "task_topic_ids": [], "model_tier": "balanced",
            "max_tokens": 40, "temperature": 0, "position_budget": 4096})
        if r.status_code != 200: continue
        d = r.json(); text = d.get("text", "")
        if "</think>" in text: text = text.split("</think>")[-1].strip()
        trace = d.get("trace", {})
        times.append(trace.get("elapsed_ms", 0))
        ans = sq["answer"].lower(); resp = text.lower()
        if ans in resp: exact += 1
        words = set(ans.split()); matched = len({w for w in words if w in resp})
        ov = matched / max(len(words), 1); overlaps.append(ov)
        if ov >= 0.5: partial += 1
    
    for mid in mem_ids:
        try: client.delete(f"/v1/memories/{mid}")
        except: pass
    client.close()
    
    n = len(test_qs)
    return {"model": model_name, "exact": exact, "partial": partial, "total": n,
            "overlap": sum(overlaps)/max(len(overlaps),1),
            "avg_ms": sum(times)/max(len(times),1), "write_s": write_time}

print("=" * 85)
print(f"  MODEL COMPARISON: {NUM_PASSAGES} passages, {NUM_QUERIES} questions, L4 GPU")
print("=" * 85)

all_results = []
for model in MODELS:
    print(f"\n>>> {model['name']}", flush=True)
    if not swap_model(model["hf"], model["quant"]):
        print("  SKIPPED", flush=True); continue
    result = run_test(model["name"])
    if result is None:
        print("  SKIPPED (warmup failed)", flush=True); continue
    all_results.append(result)
    n = result["total"]
    print(f"  RESULT: {result['exact']}/{n} exact, {result['partial']}/{n} partial, {result['overlap']:.0%} overlap, {result['avg_ms']:.0f}ms avg", flush=True)

print("\n" + "=" * 85)
print(f"{'Model':25s} | Exact  | Part>50 | Overlap | AvgMs  | Write")
print("-" * 85)
for r in all_results:
    n = r["total"]
    print(f"  {r['model']:23s} | {r['exact']:2d}/{n}  | {r['partial']:2d}/{n}   | {r['overlap']:5.0%}   | {r['avg_ms']:6.0f} | {r['write_s']:.0f}s")

out = Path("tests/results") / f"model_comparison_{time.strftime('%Y%m%d-%H%M%S')}.json"
out.parent.mkdir(exist_ok=True)
with open(out, "w") as f: json.dump(all_results, f, indent=2)
print(f"\nSaved to {out}")
if pf_proc: pf_proc.kill()
