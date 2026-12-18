# Step 1: does BiD-VLN r1 know when to ask? (open loop)

Source: runs/bidvln-r1-eval/per_episode.jsonl (r1's evaluation of 17 Dec 21:56-22:29, same code as training/bidvln/evaluate.py).
"Asks" = the model's own top choice at the decision point (the first action after the opening turn) is "?".
No threshold is used. AUROC uses p(ask) and needs no threshold; 95% range from resampling pairs.

| test | pairs | AUROC (95% range) | asks when unclear | asks when clear (wrong) |
|---|---|---|---|---|
| Syn2 pairs, both scenes face the same way | 67 | 0.78 (0.71-0.84) | 24/67 (36%) | 4/67 (6%) |
| Syn2 pairs, all | 150 | 0.63 (0.58-0.68) | 36/150 (24%) | 6/150 (4%) |
| v4 test: confirm pairs | 40 | 0.87 (0.79-0.93) | 24/40 (60%) | 1/40 (2%) |
| v4 test: mixed pairs | 15 | 0.94 (0.86-1.00) | 5/15 (33%) | 0/15 (0%) |
| v4 test: colour named (should never ask) | - | - | - | 2/20 (10%) |
| Real test episodes (should never ask) | - | - | - | 0/62 (0%) at the decision; 12 S1 recordings end before a decision |

First version (r0) for comparison: Syn2 same-facing AUROC 0.65; all Syn2 pairs: asked in 47% of unclear and 10% of clear
scenes, but that was with a tuned threshold (0.84), not the model's own top choice, so it is not like-for-like.
