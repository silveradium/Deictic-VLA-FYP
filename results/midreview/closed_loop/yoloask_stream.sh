#!/usr/bin/env bash
# Method 6, one of two simulators on the same server (aberdeen GPU 2): yoloask_stream.sh <A|B>
# Order: two objects (unclear + clear), SYN-v4 (unclear + clear), then core, long horizon, multistep, no pointing mixed.
# One Isaac run per (house, person) serves all its episodes of a stage: that halves the start-ups.
cd "$(dirname "$0")"
S=$1; [[ $S == A ]] && export SESSION=0 || export SESSION=1
export PORT=5811 GPU=2 POLL=5
D=runs/parts-yoloask; mkdir -p $D
python3 - "$S" <<'P'
import json,sys
from collections import defaultdict
S=sys.argv[1]
main=json.load(open('eval_set.json'))['episodes']; v4=json.load(open('eval_v4.json'))['episodes']
for name,eps in (('1pair',[e for e in main if e['group'].startswith('pair')]),('2v4',v4),
                 ('3rest',[e for e in main if not e['group'].startswith('pair')])):
    by=defaultdict(list)
    for e in eps: by[(e['env'],e['person'])].append(e['episode_id'])
    load={'A':0,'B':0}; out={'A':[],'B':[]}
    for k in sorted(by,key=lambda k:(-len(by[k]),k)):
        s=min(load,key=lambda x:(load[x],x)); load[s]+=len(by[k])+2; out[s]+=by[k]
    open(f'runs/parts-yoloask/{name}-{S}.txt','w').write('\n'.join(out[S])+'\n')
P
./run_method.sh everything-yolo-ask $D/1pair-$S.txt parts-yoloask/$S
SET=eval_v4.json ./run_method.sh everything-yolo-ask $D/2v4-$S.txt parts-yoloask/v4-$S
./run_method.sh everything-yolo-ask $D/3rest-$S.txt parts-yoloask/$S
