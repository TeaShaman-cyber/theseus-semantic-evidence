# Cost-aware tree pilot — DecisionOps iteration 3

Related: #159 comment 7526351191, typed-decision-lab #39. User authorized using DataCamp learning materials or wider research. Course details and actual exercise text retrieved through native DataCamp get_course/get_exercise, not assumed from titles. Sources:
- https://campus.datacamp.com/courses/machine-learning-with-tree-based-models-in-python/classification-and-regression-trees?ex=10 — regression-tree depth/minimum leaf size and train/test separation.
- https://campus.datacamp.com/courses/machine-learning-with-tree-based-models-in-python/the-bias-variance-tradeoff?ex=6 — cross-validated regression error; adapt to group-disjoint validation rather than random folds.
- https://scikit-learn.org/stable/modules/tree.html and https://scikit-learn.org/stable/modules/cross_validation.html — tree overfitting and grouped validation.
- https://arxiv.org/abs/1111.2249 — SATzilla, Xu et al., JAIR 32 (2008), per-instance algorithm selection via past performance and inexpensive features. Abstract inspected, not entire paper. Related precedent, not claim of novelty or implementation equivalence.
- Repo Search evidence query decision tree regret algorithm selection: UNKNOWN, 55 corpora checked, none unavailable, request cbf444a9eace4efcbda6af4dbee6a356. No formal theorem imported.

Implement small dependency-free tree (sklearn unavailable in current Python, no package install), max depth2, min leaf3 for splits, greedy threshold search. Conventional variant minimizes misclassified fastest-action labels; economic variant minimizes sum of absolute regret (chosen duration minus minimum measured duration). Both retain full costs and evidence hashes; neither uses LLM in working selector. Same graph features and declared future workload contract; no actual future edit/query keys used. Declared query count, edit ratio, hot fraction and distinct-edit-source count (chain only) supplied by controlled workload generator, not inferred from unknown production input. Marginal bounds checked; outside => UNKNOWN/direct. Inside bounds is not evidence of calibration or joint support. No automatic promotion. Frozen protocol/source checksums verified after reveal. Model artifact SHA256 304d2f243361c224baa11f2bb51c07cd16d65c23d241bb95db0a8dfec16858af. Inference uses in-memory frozen tree; serialized artifact not yet a production validated loader, scope metadata not enforced at each inference. Prior full fixed costs reused, no synthetic fabricated timing. 29 historical rows, not independent samples (same graph/config repeated). Three-family leave-one-group-out diagnostic on prior observations: all 29 UNKNOWN for both variants due to marginal range guard. This tests abstention under family shift, not predictive quality on new families; detailed range failure in tree_coverage.json.

Training regret of fitted leaf rules (ms): classification 57.930, cost 38.807. Leaves 3 versus 2. In-sample only. 14 fresh profiles: 8 new seeded streams/rates on same 4 captured graph projections, 6 synthetic new chain sizes/localities. Five interleaved repetitions, actual execution with independent deque oracle (154950 checked query instances). Includes constructor and graph feature calculation in adaptive timing; excludes startup policy load, offline training/validation, oracle, and most assertions. Median feature+selector time 53.676/50.562 us. Same 400-byte history cap and previous engines. No CPU pinning; timings noisy. All 52 tests PASS; 5 new tests incl accuracy-vs-cost counterexample, threshold split, OOD fallback, deterministic fit, invalid data and minimum split leaf support.

| Strategy | Sum of per-profile median ms |
|---|---:|
| Direct |369.785|
| Journal |382.602|
| Compact |321.009|
| Classification tree |362.967|
| Cost-aware tree |344.948|
| Best fixed per profile (retrospective oracle) |287.955|

Both trees 8 CANDIDATE/6 UNKNOWN. Cost tree chooses journal on REP5/full/new9 (fixed direct 140.573, journal125.993, adaptive cost124.856 ms), direct elsewhere. Classification tree chooses journal on same case, compact on two chain3072 cases. Cost tree avoids one expensive compact choice on chain3072/k24; misses profitable cache on chain3072/k1. Conservative guard misses REP5/full/new20: journal60.612 vs direct122.557 ms. Cost tree total below direct by ~6.7% in this run, below classification by ~5%, but worse than best fixed compact. Not statistically established, not proof of economic benefit after offline costs. Same chosen strategies timing differences are noise. KEEP-AS-RESEARCH. All negative costs preserved; no permanent ban.

Next useful experiment: bounded observation and explicit revalidation of a single known condition; record only actual chosen-cost observations in operation, run independent counterfactual comparison offline on suspected drift. Compare with simple fixed and static registry, include amortized acquisition/revalidation costs. No promotion or full hosted production QA.

Reproduction in scratch copy (scripts overwrite own result artifacts):
    python3.11 -m unittest discover -p 'test_*.py'
    python3.11 tree_benchmark.py
