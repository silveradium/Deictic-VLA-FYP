# Mid-review slide table: open-loop results on recorded test frames

| | A all-data LoRA | B BiD-VLN r1 | C original StreamVLN | D pointing rule |
|---|---|---|---|---|
| Real: first move correct | 69/73 (95%) | 68/73 (93%) | 20/73 (27%) | 66/73 (90%) |
| Real: first turn within 15° | 45/73 (62%) | 63/73 (86%) | 11/73 (15%) | 52/73 (71%) |
| Real, target out of view: turn within 15° | 19/36 (53%) | 30/36 (83%) | 0/36 (0%) | 19/36 (53%) |
| Synthetic: first move correct | 282/332 (85%) | 287/332 (86%) | 210/332 (63%) | 253/332 (76%) |
| Synthetic: first turn within 15° | 171/332 (52%) | 280/332 (84%) | 121/332 (36%) | 218/332 (66%) |
| Real, person hidden: first move correct | 45/73 (62%) | 46/73 (63%) | – | – |
| Real: every action, whole route | 723/899 (80%) | 761/899 (85%) | 509/899 (57%) | – |
| Real: stops on time | 28/54 (52%) | 36/54 (67%) | 3/54 (6%) | – |

Real = 73 pointing episodes from S1-S3 (74 for whole-route rows). Synthetic = 332 pointing episodes (Syn1 + Syn2 multistep). "Within 15°" counts a model as wrong when it keeps turning after the recording goes forward. D has no whole-route or person-hidden result (it only gives a direction).
