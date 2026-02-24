#!/bin/bash
# Tuning rounds: test multiple prompt/config variations on the same model
set -e
export USE_GKE_GCLOUD_AUTH_PLUGIN=True
cd /Users/davidmcdonald/Documents/GitHub/KV-cache-mem/kv-engine

NAMESPACE="kv-engine"
RESULTS="tests/results/tuning_$(date +%Y%m%d-%H%M%S).txt"
mkdir -p tests/results

# Wait for vLLM to be ready
echo "Checking vLLM..." | tee $RESULTS
kubectl rollout status deployment/vllm-tier2 -n $NAMESPACE --timeout=60s 2>/dev/null || true

# Port forward
pkill -f "port-forward.*9090" 2>/dev/null || true
sleep 2
kubectl port-forward -n $NAMESPACE svc/kv-engine-api 9090:8000 > /dev/null 2>&1 &
sleep 5

# Speed test first
echo "=== Speed check ===" | tee -a $RESULTS
python3 -c "
import httpx, time
c = httpx.Client(base_url='http://localhost:9090', timeout=30)
for i in range(3):
    t0=time.time()
    r=c.post('/v1/generate', json={'scope':{'platform':True,'org_id':'t','tenant_id':'speed','user_id':'t'},
        'agent_id':'speed','query':'Hello /no_think','conversation_turns':[],
        'agent_config':{'agent_id':'speed','personality_seed':'Hi.','tool_definitions_json':'[]','lod_config':{}},
        'goal_topic_ids':[],'task_topic_ids':[],'model_tier':'balanced','max_tokens':5,'temperature':0,'position_budget':100})
    dt=time.time()-t0
    if r.status_code==200:
        d=r.json()
        comp=d.get('tokens_processed',{}).get('completion_tokens',0)
        print(f'  Request {i+1}: {dt*1000:.0f}ms, {comp} tokens')
    else:
        print(f'  Request {i+1}: ERROR {r.status_code}')
" 2>&1 | tee -a $RESULTS

# Write 100 passages once
echo "" | tee -a $RESULTS
echo "=== Writing 100 passages ===" | tee -a $RESULTS
SCOPE_ID=$(python3 -c "import uuid; print(f'tune-{uuid.uuid4().hex[:6]}')")
echo "Scope: $SCOPE_ID" | tee -a $RESULTS

python3 -c "
import httpx, json, time
with open('tests/datasets/squad-dev.json') as f: data=json.load(f)
passages=[]
for a in data['data']:
    for p in a['paragraphs']:
        qs=[q for q in p['qas'] if not q.get('is_impossible')]
        if qs:
            passages.append({'t':a['title'],'c':p['context']})
        if len(passages)>=100: break
    if len(passages)>=100: break
c=httpx.Client(base_url='http://localhost:9090',timeout=120)
ids=[]
for i,p in enumerate(passages):
    r=c.post('/v1/memories',json={'scope':'tenant','scope_id':'$SCOPE_ID','agent_id':'tune',
        'topic_id':f's{i}','topic_label':p['t'],'content':p['c']})
    if r.status_code==201: ids.append(r.json()['memory_id'])
print(f'Written: {len(ids)}')
with open('/tmp/tune_mem_ids.json','w') as f: json.dump(ids,f)
" 2>&1 | tee -a $RESULTS

# Define test configs
echo "" | tee -a $RESULTS
echo "================================================================" | tee -a $RESULTS
echo "  TUNING ROUNDS — Qwen3-8B, 100 passages, 25 questions" | tee -a $RESULTS
echo "================================================================" | tee -a $RESULTS

run_round() {
    local ROUND_NAME="$1"
    local PROMPT="$2"
    local MAX_TOKENS="$3"
    local THRESHOLD="$4"
    local BUDGET="$5"
    
    echo "" | tee -a $RESULTS
    echo "--- Round: $ROUND_NAME ---" | tee -a $RESULTS
    
    python3 -c "
import httpx, json, time, random
random.seed(42)
with open('tests/datasets/squad-dev.json') as f: data=json.load(f)
all_qs=[]
for a in data['data']:
    for p in a['paragraphs']:
        for q in p['qas']:
            if not q.get('is_impossible'):
                all_qs.append({'q':q['question'],'a':q['answers'][0]['text']})
        if len(all_qs)>=300: break
    if len(all_qs)>=300: break
test_qs=random.sample(all_qs,25)
c=httpx.Client(base_url='http://localhost:9090',timeout=120)
exact=partial=0;overlaps=[];times=[]
for sq in test_qs:
    r=c.post('/v1/generate',json={
        'scope':{'platform':True,'org_id':'t','tenant_id':'$SCOPE_ID','user_id':'t'},
        'agent_id':'tune','query':sq['q']+' /no_think','conversation_turns':[],
        'agent_config':{'agent_id':'tune',
            'personality_seed':'''$PROMPT''',
            'tool_definitions_json':'[]',
            'lod_config':{'relevance_threshold':$THRESHOLD,'decay_factor':3.0,'max_positions_per_node':500}},
        'goal_topic_ids':[],'task_topic_ids':[],'model_tier':'balanced',
        'max_tokens':$MAX_TOKENS,'temperature':0,'position_budget':$BUDGET})
    if r.status_code!=200: continue
    d=r.json();txt=d.get('text','')
    if '</think>' in txt: txt=txt.split('</think>')[-1].strip()
    tr=d.get('trace',{})
    times.append(tr.get('elapsed_ms',0))
    al=sq['a'].lower();rl=txt.lower()
    if al in rl: exact+=1
    ws=set(al.split());m=len({w for w in ws if w in rl})
    ov=m/max(len(ws),1);overlaps.append(ov)
    if ov>=0.5: partial+=1
n=25
avgms=sum(times)/max(len(times),1)
avov=sum(overlaps)/max(len(overlaps),1)
print(f'  {exact}/{n} exact | {partial}/{n} partial | {avov:.0%} overlap | {avgms:.0f}ms')
" 2>&1 | tee -a $RESULTS
}

# Round 1: Baseline (current config)
run_round "Baseline" \
    "Answer based ONLY on the memory context. Be specific. Quote exact facts." \
    40 0.6 4096

# Round 2: Better extractive prompt
run_round "Extractive prompt" \
    "Extract the precise answer from the context below. Use the exact words and numbers from the context. One sentence maximum." \
    40 0.6 4096

# Round 3: Even more direct prompt
run_round "Direct extraction" \
    "You are a fact extraction engine. Given context and a question, output ONLY the exact answer span from the context. No explanation, no elaboration." \
    25 0.6 4096

# Round 4: Direct + lower threshold (tighter)
run_round "Direct + tight threshold" \
    "You are a fact extraction engine. Given context and a question, output ONLY the exact answer span from the context. No explanation." \
    25 0.5 4096

# Round 5: Direct + higher budget
run_round "Direct + budget 8192" \
    "You are a fact extraction engine. Given context and a question, output ONLY the exact answer span from the context. No explanation." \
    25 0.6 8192

# Round 6: Direct + wider threshold
run_round "Direct + wide threshold" \
    "You are a fact extraction engine. Given context and a question, output ONLY the exact answer span from the context. No explanation." \
    25 0.7 4096

# Round 7: Extractive + max_tokens 50
run_round "Extractive + 50 tokens" \
    "Extract the precise answer from the context below. Use the exact words and numbers from the context. One sentence maximum." \
    50 0.6 4096

# Round 8: Minimal prompt + very tight
run_round "Minimal + threshold 0.4" \
    "Answer from context only." \
    25 0.4 4096

# Cleanup
echo "" | tee -a $RESULTS
echo "Cleaning up..." | tee -a $RESULTS
python3 -c "
import httpx,json
c=httpx.Client(base_url='http://localhost:9090',timeout=30)
with open('/tmp/tune_mem_ids.json') as f: ids=json.load(f)
for mid in ids:
    try: c.delete(f'/v1/memories/{mid}')
    except: pass
print(f'Cleaned {len(ids)} memories')
" 2>&1 | tee -a $RESULTS

pkill -f "port-forward.*9090" 2>/dev/null || true
echo "" | tee -a $RESULTS
echo "================================================================" | tee -a $RESULTS
echo "  COMPLETE — $(date)" | tee -a $RESULTS
echo "================================================================" | tee -a $RESULTS
echo "Results: $RESULTS"
