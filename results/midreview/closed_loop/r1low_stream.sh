#!/usr/bin/env bash
# r1 asking with the lower ask threshold (0.15, picked on the SYN-v4 calibration pairs): the same 180 + 40 episodes.
# Two-object scenes first, then SYN-v4, then the rest (groups mixed). No videos (workstation disk almost full).
cd "$(dirname "$0")"
export PORT=5811 GPU=2 POLL=5 VIDEO_FLAG=""
D=runs/parts-r1low; mkdir -p $D
python3 - <<'P'
import json
e=json.load(open('eval_set.json'))['episodes']
for n,f in (('1pair',lambda x:x['group'].startswith('pair')),('3rest',lambda x:not x['group'].startswith('pair'))):
    open(f'runs/parts-r1low/{n}.txt','w').write('\n'.join(x['episode_id'] for x in e if f(x))+'\n')
P
./run_method.sh r1ask-low $D/1pair.txt r1ask-low
SET=eval_v4.json ./run_method.sh r1ask-low "" v4-r1ask-low
./run_method.sh r1ask-low $D/3rest.txt r1ask-low
