# DecisionOps iteration 8 — rolling perception and result-size support

Continuation of #159 comment 7529356067. Related Typed Decision Lab #39. DataCamp course46604, chapter146691 exercise10 inspected: https://campus.datacamp.com/courses/data-transformation-with-polars/working-with-time-series-and-window-functions?ex=10 . Rolling sum motivates incremental add/remove instead of rescanning. No new dependency. Repo Search query Multiset.count_cons count_sub, UNKNOWN, 55 corpora checked, zero unavailable, request 8232a92fe994479ca1af512c7320d6b2. Prior alphaXiv ECR work arXiv:2610.10340v1 motivates checking compatibility before reuse; no new paper read or mathematical theorem imported.

Window32 maintains exact key multiplicity, deleted query count, result-size sum and edit count between oldest and newest completed queries. Exclude gap before oldest query. Each new query adds one and evicts at most one; no scan of window. O(window) keys/records (individual key sizes still depend on query size), expected constant count update under fixed key sizes and hash-map assumptions. Test against original Sensor recomputed over independent rolling suffixes on 512 observations; 481 full-window comparisons, result sum and key-count bound checked. Additional tests repeated key eviction and refusal to invent competence from unknown status. 82 total research tests PASS. No formal certification.

Historical cold-direct rule remains unchanged with verified scope, default journal. Three variants: block checks every32, rolling every8, output guard additionally requires current result-size sum <=476 across 32 completed queries. All three use same rolling data structure (not independent block implementation). Threshold = largest observed cold sum over 464 qualifying calibration windows from separate seeds1592046/47, 4096 actual direct queries checked against independent oracle. Not a calibrated confidence interval, not a proof of economic benefit. Calibration including workload generation/oracle took 1.905610797s; excluded from reveal timings. No claim that projected result size measures all traversed vertices. Observe only completed useful work, not future requests. Previous terminal window decides initial strategy; switching rebuilds from already maintained current adjacency and discards derived cache. Mirror updates/constructors/switch costs charged. No replay or re-learning during reveal.

Frozen protocol and source checksums verified. 54 trials: 3 seeds x 3 scenarios x 6 strategies, each16 sessions x256 queries. 221184 reveal query answers checked, plus4096 calibration =225280. Cold stable; shape alias uses repeated expensive root with no deletion after32 queries in middle8 sessions; hidden alias uses expensive root with varied deleted keys preserving old structural signature. Same fixed captured graph/projection and synthetic workloads; phase metadata never input. Timings include useful operations, sensor and mirror work, rule lookup, reconstruction and receipt serialization; exclude startup loading, independent oracle/assertions, persistent flush, initial evidence acquisition. Single VM, no CPU pinning; substantial variation.

| Mode | Cold median ms | Shape alias median ms | Hidden alias median ms |
|---|---:|---:|---:|
| Direct |37.408|368.485|386.973|
| Journal |58.363|120.161|321.818|
| Compact |55.285|117.829|383.582|
| Block |52.527|161.846|552.052|
| Rolling |46.467|134.508|461.318|
| Output guard |54.021|142.754|394.592|

Shape alias: all24 changed sessions switch to journal at completed query64 for block,48 for rolling. Change starts at query33: delay32 vs16 queries including first changed query. Total direct queries in these sessions 864/6144 block,480/6144 rolling. Hidden alias: structure-only never switches in any of24 sessions, runs6144/6144 direct queries. Output guard switches all24 (23 at48, one at40), reduces direct queries to472/6144. On cold output guard has7 within-session switches versus3 for structural modes, slight reduction of direct use12128/12288 vs12192/12288. It is an empirical support guard, not a learned optimal journal rule. In hidden alias output improves observed median relative to rolling but remains slower than fixed journal and even fixed direct; do not claim statistical significance. Shape rolling better than block but worse than best fixed compact. Cold rolling slower than direct. No policy wins over all fixed baselines. No durable production deployment.

Key negative evidence: improved perception helps detect previously invisible shift, but does not make cache worthwhile when expensive results are associated with distinct keys. A session-level binary choice cannot exploit per-key repetition economically without rebuild cost. Next hypothesis: a single representation with cheap per-key cache admission/retention, use observed reuse and traversal work, separate semantic validity from economic policy. Compare against same-representation direct and fixed cache; account for full lifecycle acquisition and memory. No promotion/full hosted QA.

Reproduce in scratch copy (outputs overwritten):
    python3.11 -m unittest discover -p 'test_*.py'
    python3.11 window_benchmark.py
