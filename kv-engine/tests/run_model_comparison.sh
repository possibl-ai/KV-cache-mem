#!/bin/bash
# Model comparison: swap vLLM models via YAML, run tests on each.
# Usage: bash tests/run_model_comparison.sh

set -e
export USE_GKE_GCLOUD_AUTH_PLUGIN=True
cd /Users/davidmcdonald/Documents/GitHub/KV-cache-mem/kv-engine

NAMESPACE="kv-engine"
RESULTS_FILE="tests/results/model_comparison_$(date +%Y%m%d-%H%M%S).txt"
mkdir -p tests/results

declare -a MODEL_NAMES=("Qwen3-4B" "Qwen3-8B" "Qwen3-14B" "Llama-3.1-8B" "Mistral-7B")
declare -a MODEL_HF=("Qwen/Qwen3-4B-AWQ" "Qwen/Qwen3-8B-AWQ" "Qwen/Qwen3-14B-AWQ" "hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4" "solidrust/Mistral-7B-Instruct-v0.3-AWQ")
declare -a MODEL_QUANT=("awq_marlin" "awq_marlin" "awq_marlin" "awq_marlin" "awq")

echo "================================================================" | tee $RESULTS_FILE
echo "  MODEL COMPARISON — $(date)" | tee -a $RESULTS_FILE
echo "  100 passages, 25 questions, L4 GPU, threshold=0.6" | tee -a $RESULTS_FILE
echo "================================================================" | tee -a $RESULTS_FILE

for i in "${!MODEL_NAMES[@]}"; do
    NAME="${MODEL_NAMES[$i]}"
    HF="${MODEL_HF[$i]}"
    QUANT="${MODEL_QUANT[$i]}"
    
    echo "" | tee -a $RESULTS_FILE
    echo ">>> $NAME ($HF)" | tee -a $RESULTS_FILE
    
    # Generate vLLM YAML
    cat > /tmp/vllm-swap.yaml << EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vllm-tier2
  namespace: $NAMESPACE
spec:
  replicas: 1
  selector:
    matchLabels:
      app: vllm-tier2
  template:
    metadata:
      labels:
        app: vllm-tier2
        model-tier: balanced
    spec:
      nodeSelector:
        pool: tier2-gpu
      tolerations:
        - key: "nvidia.com/gpu"
          operator: "Exists"
          effect: "NoSchedule"
      containers:
        - name: vllm
          image: vllm/vllm-openai:latest
          args:
            - "--model"
            - "$HF"
            - "--quantization"
            - "$QUANT"
            - "--enable-prefix-caching"
            - "--max-model-len"
            - "16384"
            - "--gpu-memory-utilization"
            - "0.92"
            - "--port"
            - "8000"
            - "--trust-remote-code"
          ports:
            - containerPort: 8000
          env:
            - name: HUGGING_FACE_HUB_TOKEN
              valueFrom:
                secretKeyRef:
                  name: hf-token
                  key: token
          resources:
            requests:
              cpu: "4"
              memory: "16Gi"
              nvidia.com/gpu: "1"
            limits:
              cpu: "8"
              memory: "24Gi"
              nvidia.com/gpu: "1"
          volumeMounts:
            - name: model-cache
              mountPath: /root/.cache/huggingface
          readinessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 180
            periodSeconds: 15
            failureThreshold: 20
          livenessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 300
            periodSeconds: 30
            failureThreshold: 10
      volumes:
        - name: model-cache
          emptyDir:
            sizeLimit: 50Gi
EOF

    # Apply vLLM deployment
    echo "  Deploying vLLM..." | tee -a $RESULTS_FILE
    kubectl apply -f /tmp/vllm-swap.yaml -n $NAMESPACE > /dev/null 2>&1
    
    # Update API model name
    kubectl set env deployment/kv-engine-api -n $NAMESPACE \
        BALANCED_MODEL="$HF" FAST_MODEL="$HF" > /dev/null 2>&1
    
    # Wait for vLLM
    echo "  Waiting for vLLM rollout..." | tee -a $RESULTS_FILE
    if ! kubectl rollout status deployment/vllm-tier2 -n $NAMESPACE --timeout=600s 2>/dev/null; then
        echo "  FAILED — skipping" | tee -a $RESULTS_FILE
        continue
    fi
    
    # Wait for API
    kubectl rollout status deployment/kv-engine-api -n $NAMESPACE --timeout=120s 2>/dev/null || true
    sleep 10
    
    # Start port forward
    pkill -f "port-forward.*9090" 2>/dev/null || true
    sleep 2
    kubectl port-forward -n $NAMESPACE svc/kv-engine-api 9090:8000 > /dev/null 2>&1 &
    PF_PID=$!
    sleep 5
    
    # Run test
    echo "  Running test..." | tee -a $RESULTS_FILE
    RESULT=$(python3 -c "
import httpx, json, time, random, uuid

random.seed(42)
with open('tests/datasets/squad-dev.json') as f:
    data = json.load(f)
passages = []
for a in data['data']:
    for p in a['paragraphs']:
        qs = [q for q in p['qas'] if not q.get('is_impossible')]
        if qs:
            passages.append({'title':a['title'],'ctx':p['context'],'qs':[{'q':q['question'],'a':q['answers'][0]['text']} for q in qs[:3]]})
        if len(passages)>=100: break
    if len(passages)>=100: break

all_qs = [{'t':p['title'],'q':q['q'],'a':q['a']} for p in passages for q in p['qs']]
test_qs = random.sample(all_qs, 25)

c = httpx.Client(base_url='http://localhost:9090', timeout=120.0)
sid = f'cmp-{uuid.uuid4().hex[:6]}'
aid = 'cmp'

# Write
ids = []
for i,p in enumerate(passages):
    r = c.post('/v1/memories', json={'scope':'tenant','scope_id':sid,'agent_id':aid,'topic_id':f's{i}','topic_label':p['title'],'content':p['ctx']})
    if r.status_code==201: ids.append(r.json()['memory_id'])

# Query
exact=partial=0; overlaps=[]; times=[]
for sq in test_qs:
    r = c.post('/v1/generate', json={'scope':{'platform':True,'org_id':'t','tenant_id':sid,'user_id':'t'},
        'agent_id':aid,'query':sq['q']+' /no_think','conversation_turns':[],
        'agent_config':{'agent_id':aid,'personality_seed':'Answer ONLY from memory context. Be specific. Quote exact facts.','tool_definitions_json':'[]',
            'lod_config':{'relevance_threshold':0.6,'decay_factor':3.0,'max_positions_per_node':500}},
        'goal_topic_ids':[],'task_topic_ids':[],'model_tier':'balanced','max_tokens':40,'temperature':0,'position_budget':4096})
    if r.status_code!=200: continue
    d=r.json(); txt=d.get('text','')
    if '</think>' in txt: txt=txt.split('</think>')[-1].strip()
    tr=d.get('trace',{})
    times.append(tr.get('elapsed_ms',0))
    al=sq['a'].lower(); rl=txt.lower()
    if al in rl: exact+=1
    ws=set(al.split()); m=len({w for w in ws if w in rl})
    ov=m/max(len(ws),1); overlaps.append(ov)
    if ov>=0.5: partial+=1

for mid in ids:
    try: c.delete(f'/v1/memories/{mid}')
    except: pass

n=len(test_qs)
avgms=sum(times)/max(len(times),1)
avov=sum(overlaps)/max(len(overlaps),1)
print(f'{exact}/{n} exact | {partial}/{n} partial | {avov:.0%} overlap | {avgms:.0f}ms avg | {len(ids)} mems')
" 2>&1)
    
    echo "  $NAME: $RESULT" | tee -a $RESULTS_FILE
    
    # Kill port forward
    kill $PF_PID 2>/dev/null || true
done

echo "" | tee -a $RESULTS_FILE
echo "================================================================" | tee -a $RESULTS_FILE
echo "  COMPLETE — $(date)" | tee -a $RESULTS_FILE
echo "================================================================" | tee -a $RESULTS_FILE
echo "Results in: $RESULTS_FILE"
