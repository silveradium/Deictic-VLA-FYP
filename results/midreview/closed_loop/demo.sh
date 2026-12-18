#!/usr/bin/env bash
# r1 asking demo on 2 unclear scenes where r1 asks open-loop (after retest.sh)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
until grep -q "retest done" retest.log; do sleep 15; done
./run_method.sh r1ask SYN2-train-ambiguity_pairs-00861@1-TXA-far-00293 test-r1ask-demo
SET=eval_v4.json ./run_method.sh r1ask SYN4-test-confirm_pairs-mp3d@0-TXC-far-00071 test-v4-r1ask-demo
echo "[demo] done $(date)"
