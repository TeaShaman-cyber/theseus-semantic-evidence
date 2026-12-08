# DecisionOps iteration 7 — limited reuse and observed-cost suspension

Continuation of #159 comment 7529202610. DataCamp Monitoring Machine Learning Concepts, course31224 chapter104221 exercise2 (actual question/feedback read), https://campus.datacamp.com/courses/monitoring-machine-learning-concepts/theoretical-concepts-of-monitoring?ex=2, motivates performance-first monitoring. Exercise4 only metadata retrieved. Prior alphaXiv ECR work arXiv:2610.10340v1 inspires bounding reuse; this experiment is a simple use-count lease, not ECR or its theorem. No new formal theorem; prior Repo Search evidence remains applicable to the incremental archive only.

Same initial REP5/full graph and first32 sensor signature (2,2,1) in all generated sessions. Cold queries select relatively cheap roots; alias changes suffix after first32 to repeated expensive root. This is a counterexample to identifying economic competence by that signature alone, not proof about actual production traffic. Prior rule and scope checked; phase label never input. Initial unknown chooses journal. Lag recall consumes prior signature. A lease permits 2 or 8 known uses, then falls back to journal and replays direct on the completed session with 85% cost cutoff. Two eligible reviews renew; negative evidence persists, with cooldown of two compatible sessions before retry. Unknown does not spend lease. No assertion that expiration proves inferiority. Censored measurements lower bounds, never exact. Lease is local to run, not durable production authority, and caps count rather than elapsed time/financial loss.

Frozen protocol and source checksums verified. 36 trials, three seeds x two scenarios x six strategies, each 24 sessions of256 queries, 241181 oracle checks including partial replays.
| Mode | Cold median ms | Alias median ms |
|---|---:|---:|
| Direct |55.189|286.697|
| Journal |73.007|127.945|
| Compact |74.708|136.841|
| Unlimited recall |54.716|298.393|
| Lease2 |115.468|165.553|
| Lease8 |62.726|153.763|

Unlimited recall is costly under alias; cap8 reduces median total about1.94x vs unlimited, not better than fixed journal. On stable cold lease costs extra. Boundary alignment matters: first alias begins after8 sessions, coinciding approximately with initial cap8 expiry. Separate extension varies offset rather than treating this as robust.

Alarm extension, separate frozen protocol after first reveal: direct cost greater than twice historical median exact direct cost for cold signature suspends lease after completed session; does not prove journal better, does not automatically validate any candidate. Next compatible session fallback+bounded review. Threshold arbitrary engineering choice, no statistical calibration. Same graph, new seeds, alias at4..11 or12..19. 54 trials,357778 checked queries. 
| Mode | Cold median ms | Alias4 median ms | Alias12 median ms |
|---|---:|---:|---:|
| Direct |59.636|380.964|612.673|
| Journal |126.250|170.059|264.627|
| Compact |109.764|187.360|235.472|
| Unlimited |64.385|405.615|600.323|
| Lease8 |81.968|340.542|578.786|
| Alarm8 |100.066|199.668|407.107|

Alarm reduces exposure losses vs lease8 on both shifted panels but adds cost on stable cold; still worse than best fixed policy on both aliases. No claim of statistical significance; substantial runtime variation (single VM, no CPU pinning). Alarm checks only observed direct latency, cannot discover cheaper alternatives without observable shift. Can falsely suspend under host noise; reacts after full session, not mid-session. Threshold computation/initial policy load excluded as startup. Constructor, operation, sensor, review wall time, bookkeeping, receipt serialization included; durable flush, generation/oracle (except replay wall), log retention, initial acquisition excluded. No end-to-end payback proof. 6 added tests; 79 total research tests PASS. All frozen sources verified. Prior observations unchanged. KEEP-AS-RESEARCH, no hosted production QA or merge.

Next: improve observability from actual work, rather than only adding expiry policies. Cheap rolling query/deletion/repetition signatures beyond the initial prefix, possibly output-size signal already computed by useful execution; compare detection latency, switching cost, false positives and fixed cache. Preserve negative evidence and only learn on completed comparisons. No universal claims.

Historical direct median ns: 1679384
- exposure_result.json/alias/unlimited: per seed (alias direct sessions, reviews, alarms) [(8, 0, 0), (8, 0, 0), (8, 0, 0)]
- exposure_result.json/alias/lease2: per seed (alias direct sessions, reviews, alarms) [(0, 10, 0), (0, 10, 0), (0, 9, 0)]
- exposure_result.json/alias/lease8: per seed (alias direct sessions, reviews, alarms) [(1, 6, 0), (1, 5, 0), (1, 5, 0)]
- exposure_result.json/cold/unlimited: per seed (alias direct sessions, reviews, alarms) [(0, 0, 0), (0, 0, 0), (0, 0, 0)]
- exposure_result.json/cold/lease2: per seed (alias direct sessions, reviews, alarms) [(0, 11, 0), (0, 11, 0), (0, 11, 0)]
- exposure_result.json/cold/lease8: per seed (alias direct sessions, reviews, alarms) [(0, 4, 0), (0, 4, 0), (0, 4, 0)]
- alarm_result.json/alias12/unlimited: per seed (alias direct sessions, reviews, alarms) [(8, 0, 0), (8, 0, 0), (8, 0, 0)]
- alarm_result.json/alias12/lease8: per seed (alias direct sessions, reviews, alarms) [(7, 4, 0), (7, 5, 0), (7, 5, 0)]
- alarm_result.json/alias12/alarm8: per seed (alias direct sessions, reviews, alarms) [(0, 11, 2), (0, 9, 2), (0, 10, 4)]
- alarm_result.json/alias4/unlimited: per seed (alias direct sessions, reviews, alarms) [(8, 0, 0), (8, 0, 0), (8, 0, 0)]
- alarm_result.json/alias4/lease8: per seed (alias direct sessions, reviews, alarms) [(5, 7, 0), (5, 5, 0), (5, 5, 0)]
- alarm_result.json/alias4/alarm8: per seed (alias direct sessions, reviews, alarms) [(1, 8, 2), (0, 7, 1), (1, 7, 2)]
- alarm_result.json/cold/unlimited: per seed (alias direct sessions, reviews, alarms) [(0, 0, 0), (0, 0, 0), (0, 0, 0)]
- alarm_result.json/cold/lease8: per seed (alias direct sessions, reviews, alarms) [(0, 4, 0), (0, 5, 0), (0, 4, 0)]
- alarm_result.json/cold/alarm8: per seed (alias direct sessions, reviews, alarms) [(0, 6, 3), (0, 9, 5), (0, 8, 3)]

Reproduce in scratch copy: python3.11 -m unittest discover -p "test_*.py"; python3.11 exposure_benchmark.py; python3.11 alarm_benchmark.py
