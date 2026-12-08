# DecisionOps iteration 4 — bounded feedback and early rejection

Continuation of #159 comment 7527291196, typed-decision-lab #39. Starting choice is the previously learned journal rule on the REP5/full captured graph; exact runtime/graph admission checked. New session lengths and workload distributions differ from original evidence, so the initial action is a hypothesis, not a validated current condition. Single fixed initial graph reset for every session. All query streams synthetic; no production traffic claims. No canonical Typed Decision taxonomy or authority change.

## Full comparison loop

feedback.py implements observation of only the chosen strategy (session cost, query count, hit count), fixed-size local baseline, two consecutive deviations before drift-triggered review, periodic review for otherwise invisible alternative improvement, finite review budget. No inference of counterfactual cost from unobserved data. Two separate completed session comparisons must nominate the same alternative with >=15% improvement over incumbent before simulated supersession, which applies only to the next session. All actual and replayed costs, failed candidates and version transitions retained. Thresholds (two observations, factor 1.5, 25pp hit deviation, six-session period, eight-review cap, 15% savings) are provisional engineering choices, not calibrated statistical guarantees. Review samples on one session can be noisy, and two independent workloads need not be statistically independent runtime observations. A stopped/saturated loop does not establish policy freshness.

Frozen source/protocol SHA checks passed. Three fresh seeds, 24 sessions of 256 queries, stable warm or warm/cold/warm with boundaries at session 8 and 16 (zero-indexed). Full replay control vs periodic-only vs drift+periodic. Constructor, chosen cost, replay costs, control computation, summary and final receipt serialization included; not startup scope/hash verification, historical acquisition, production replay-log capture/storage, durable flush or oracle and assertions. No CPU pinning; medians across three runs. All full and replay query answers compared with independent deque oracle. 30 trials, 217600 checked queries. Observations:
| Mode | Stable total ms | Shift total ms |
|---|---:|---:|
| Direct |873.771|635.057|
| Journal |117.355|161.230|
| Compact |126.632|111.326|
| Periodic review |391.117|433.295|
| Drift+periodic review |294.298|388.701|

Drift+periodic switched journal -> direct after session 10 in all three shifted trials; returned to journal after session 20/20/22. Full loop expensive; stable trial 1 switched unnecessarily to compact (not proof of semantic failure, timing noise is plausible). No robust economic gain over static cache. KEEP-AS-RESEARCH, not production.

## Bounded racing comparison

Separate racing.py, frozen RACING_PROTOCOL.md and source hashes. Reject an alternative early once measured accumulated nonnegative constructor/operation cost exceeds 85% of observed incumbent. This proves it cannot meet the specified savings target within that measured partial replay; it is not an exact full runtime, prediction for other sessions, or hard wall deadline. Single operation may overshoot. Preserve censored observation as lower bound and completed query count; cannot nominate incomplete candidate. A completed alternative must meet target on two distinct reviewed sessions. Budget is still a review-count cap, not global time budget. Replay wall time in racing includes cutoff checks and oracle assertions, unlike old full replay's operation-only cost; conservative comparison. Negative evidence retained with scope. New seeds, all prior variants rerun in shuffled order; 42 trials, 307470 oracle-checked queries. Prior full experiment unchanged.

| Mode | Stable total ms | Shift total ms |
|---|---:|---:|
| Direct |855.469|601.289|
| Journal |153.855|109.864|
| Compact |137.035|113.091|
| Periodic review |314.639|326.237|
| Drift+periodic review |288.309|295.954|
| Racing periodic |192.247|282.894|
| Racing drift+periodic |164.794|292.026|

Stable median replay cost 168.402 -> 39.450 ms (~4.27x reduction), total 288.309 -> 164.794 ms (~1.75x). Shift median replay 84.739 -> 65.165 ms, total 295.954 -> 292.026 ms, essentially little observed gain relative to variability. Individual component medians not additive. Racing drift+periodic switched to direct after session 10/13/10, then journal/compact/journal after 20/18/18. No switches in stable racing drift+periodic. Phase duration is only eight sessions; local profit criterion ignores remaining regime duration and total acquisition/maintenance cost. Fixed compact/journal outperform adaptive loops on the tested streams. Not a statistical significance claim. Key negative lesson: faster System 2 doesn't necessarily make learning profitable; shorter regime than payback horizon can make correct local choices economically bad.

TDD 9 added tests (5 feedback, 4 racing); 61 total research tests PASS, existing exhaustive history checks 4539 still pass. No production integration/full hosted QA, no automatic promotion. Source and experimental evidence stored in research branch. Actual data files contain no external user content. Both protocols frozen before their respective reveals and verified after. 

Next: economically gate revalidation itself, avoid repeated full probes, compare contextual memory reuse of previously observed warm/cold regimes against from-scratch repeated learning. Measure context observation cost, reuse of negative/censored evidence, amortized net savings and delayed/unknown outcomes. Do not equate time-based cost drift with model/condition semantic validity. A cheap fixed cache is an essential negative control.

Reproduce in scratch copy (output files overwritten):
    python3.11 -m unittest discover -p 'test_*.py'
    python3.11 feedback_benchmark.py
    python3.11 racing_benchmark.py

Censored probe accounting (three runs per row):
- stable/racing_periodic: 23/24 censored, 2697 completed replay query checks.
- stable/racing_feedback: 24/26 censored, 2955 completed replay query checks.
- shift/racing_periodic: 15/34 censored, 6885 completed replay query checks.
- shift/racing_feedback: 17/42 censored, 8213 completed replay query checks.
