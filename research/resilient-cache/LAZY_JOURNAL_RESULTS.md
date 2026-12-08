# DecisionOps iteration 11 — validate when needed
Continuation of #159 comment7530592916. Reuse earlier Repo Search structural results #159 comment7530251432, including Kusto, Layerbase, local DuckDB and symbolic helper. Prior DataCamp material and cache admission literature reused; no new course/paper retrieval or formal theorem this turn.

LazyJournal inherits ordinary checked packed journal. With empty cache, update authoritative graph and revision only, reset history at first admission. Candidate-only validation variant skips history validation for absent keys; direct traversal of current authoritative graph supplies the result. A stored entry is never returned before history and payload validation. Nonempty-cache edits still validate history. A damaged history may persist through misses, and eventual detection may discard newly computed valid entries as well. This intentionally changes diagnostic latency; not acceptable where immediate detection on every query is required. Fault model unchanged: accidental history/payload corruption, trusted current graph/mapping/revision and constructed state, sequential operations, fixed projection, nonwrapping representable revisions. No claim about arbitrary memory corruption, concurrency or crash consistency. Deferred key serialization and dormancy are bundled in lazy_always, so cannot attribute all change to dormancy alone. Repeat admission exact 16 miss keys, unchanged economic heuristic.

Five new tests (RED missing module, GREEN): idle activation, corrupt history survives miss then detected before candidate hit, valid old-history transplant, payload corruption, all1024 length5 sequences x four configurations =4096 traces. 98 total research tests PASS; 4539 existing history checks. Fault-free per-workload counter parity verified for journal/lazy_always/hit_always and lazy_repeat16/hit_repeat16 on all37 workloads (hits/misses/stale/rollover/evicted/bypassed). Source/protocol SHA checks passed. No new Lean certification.

28 prior workload profiles plus9 new synthetic sessions on same captured graph, seed1592053; not independent production populations. Nine variants, five shuffled timings including constructors/operations, separate tracemalloc run, independent oracle checked every query:333 profiles,529686 checked answers. Same entry cap64/history payload400 bytes, metadata budget unequal. Medians per profile summed, not median of overall runtime. Median traced peak includes constructor, not RSS. Single VM, no pinning, substantial timing variation.

| Mode | Sum profile medians ms | Hits | Dormant edits | Median traced total peak bytes |
|---|---:|---:|---:|---:|
| Set direct |516.553|0|0|313584|
| Packed direct |468.320|0|0|70166|
| Journal |391.760|3242|0|96232|
| Compact |444.618|3218|0|96249|
| Dormant compact16 |372.819|3123|2354|74416|
| Lazy always |373.186|3242|2|96248|
| Hit always |371.935|3242|2|96275|
| Lazy repeat16 |382.891|3144|2354|74302|
| Hit repeat16 |349.981|3144|2354|74302|

Hit-repeat16 lowest observed aggregate, ~10.7% lower than ordinary journal and ~22.8% lower median traced total peak; 98 fewer hits. Same representation comparison avoids confounding packed vs set direct. Timing noise large: e.g. lazy_repeat16 97.291ms vs hit_repeat16 65.014ms on REP full mixed4 despite identical fault-free counters; differences not all attributable to validation. Hit-only always vs lazy always aggregate almost identical. No statistical significance or production workload advantage established. Diagnostic delay is explicit tradeoff. No new automatic policy promotion, full hosted QA or merge.

Next: replicate matched comparisons with tighter paired timings and stratified workloads, quantify history validation count and costs without instrumentation in main timing, investigate bypassing history scan for current-revision hits without losing fault detection contract. Keep direct and journal negative controls. Reproduce in scratch copy: python3.11 -m unittest discover -p 'test_*.py'; python3.11 lazy_journal_benchmark.py.
