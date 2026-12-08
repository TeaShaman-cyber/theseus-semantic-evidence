# Packed-cache ablation: eager versus bounded journal versus last-change table

Continuation of #159 comment 7522512510. Code and measurement variants isolated from previous experiments; no changes to original JournalCache or ReachCache. Research only; production main untouched. Repo Search evidence query "List foldl update lookup": UNKNOWN, 55 corpora checked, zero unavailable, request 6aa96a5f071f4fcd9d0786dda7a8285f. No imported theorem or formal proof claimed.

EagerPacked shares packed graph, cache payload, SHA and query traversal of JournalCache. On changed row it verifies every entry, invalidates affected entries, refreshes surviving stamps, resets empty journal. RevisionPacked shares graph and encoding but stores per-vertex 64-bit last-change revisions in checked packed table. Fresh iff every previously reachable vertex has last-change <= entry revision; since revisions strictly increase, this is equivalent to no edit touching the old reachable set after creation (not necessary for equality of actual answers, since edits can cancel). Corrupt table clears cache before rebuilding from authoritative graph and resets all per-vertex stamps; safe because no earlier entry survives. Fixed node universe, monotone revisions without wrap, single thread, immutable policy/projection, authoritative graph and mapping intact. Not arbitrary RAM protection. Table checksum covers entire array every query/actual edit; eager scans all entries per edit; journal verifies bounded byte history. Packed eager versus JSON eager includes bitset traversal/graph representation, binary encoding and different implementation details; not a pure serialization-only causal ablation. Packed eager and journal share query path and encoding, but differ in stamp refresh and eviction behavior. Revision variant duplicates query loop for this experiment, not yet refactored for production.

TDD RED missing module, 6 added tests; 25 total PASS (existing 19 plus new). Controls: irrelevant edit beyond 200 revisions, relevant edit, deleted-node scope, capacity, entry corruption before edit, table corruption and recovery. No new hardware faults. Existing tested fault boundary retained.

Benchmark: saved four graph/policy pairs x four streams x six implementations = 96 profiles. Original 512-query deterministic hot/novel streams with 0/15/127 edits reused for matched comparison. New deliberately favorable dormant stress: append 64 isolated vertices, 256 edits confined to disjoint component, five queries to same original retained root. Five shuffled timing repeats plus separate tracemalloc run, 221904 oracle-checked query instances, deterministic counters equal in all six runs. Median total operation time, excluding construction and oracle, includes actual edits, verification and conversion of result. Not pinned, one VM. No universal crossover or statistical significance claimed. Memory traced Python allocations, initialized baseline plus peak growth, not RSS.

REP5 full, ms:
| edits | JSON eager SHA | packed eager SHA | journal8 SHA | journal32 SHA | revision SHA | direct |
|---:|---:|---:|---:|---:|---:|---:|
|0|18.108|6.666|7.446|6.779|11.540|16.737|
|15|55.999|11.042|12.328|10.433|13.642|22.420|
|127|187.021|75.561|71.090|67.524|97.004|70.026|
|256 dormant|2.511|1.026|0.597|0.598|2.088|0.188|

At moderate edits all checked caches have 353 hits/159 misses. At dormant, eager/revision retain 4 hits/1 miss, journal8/32 have 4 rollover misses plus initial miss; direct fastest nonetheless because edits dominate and queried root has cheap reachability. Therefore exact freshness retention is not by itself a performance objective. The 64-bit revision table removes rollover but verification cost grows with graph size, and validating outdated entries may visit all reachable bits; current journal generally cheaper. No selection by best noisy single measurement. At moderate edits initialized bytes/peak growth: JSON eager 291904/364694, packed eager 63170/39851, journal32 63170/32085, revision 67860/31852. Compare actual initialized + growth for total traced peak. Absolute values depend on allocator/fixture.

Reproduce:
    python3.11 -m unittest -v test_ablation test_journal test_cache
    python3.11 ablation_benchmark.py

Next research candidate: compact coalesced latest-change history with bounded distinct edited sources, or hierarchical revision block summaries, not automatically preferable. Examine cold expensive query, novel keys, larger graphs and variable mutation locality; measure metadata validation cost, hit benefit and resource bounds. A cheap dormant query should not require maintaining a high-cost history. No production merge or full hosted core QA.
