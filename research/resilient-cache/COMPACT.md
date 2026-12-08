# Compact history, equal metadata budgets, and traversal control

Continuation of #159 comment 7524697879. Isolated research variants; previous code and datasets preserved. CompactHistory reuses packed graph/payload and coalesced latest-change invariant. It keeps immutable canonical bytes; on edit removes the previous record by a stride-aligned backwards scan, drops oldest record when necessary, appends latest edit, updates checksum. Query checks header/length/revision/digest and scans latest records backwards, stopping at t<=entry revision. It avoids per-access dict/list construction and repeated full semantic shape checks. It trusts construction of correctly checksummed history (uniqueness/order/node bounds); not equivalent to CoalescedCache's defense against malformed records with recomputed valid digest. Accidental byte corruption and stale whole-history transplant covered, arbitrary process/graph/revision/ID faults and coordinated corruption excluded. PackedDirect performs same packed traversal with no ongoing history or cache work; inherits unused initialization fields. No claim of ECC.

TDD red missing module, five additional tests, total 38 PASS. 1092 sequence/capacity cases compare byte-exact compact vs original coalesced history, result and counters; original coverage test still verifies 4539 edit-suffix cases. 224 individual single-bit history payload corruptions, stale valid history transplant, corruption before edit, direct traversal oracle. No new formal theorem; reuse established changed-source suffix invariant.

Equal history PAYLOAD ceilings (not whole cache/process byte budgets): ordinary 8+4L bytes, coalesced/compact 16+12K. For 112 bytes L=26,K=8; for 400 bytes L=98,K=32. All use SHA256, max64 cache entries, same packed graph except set-direct baseline, same query keys and retained projection. Digest bytes same size, Python overhead not necessarily same. 4 graph/policy pairs x2 mixed streams plus 9 synthetic chains/localities x9 variants =153 profiles, five shuffled timing repeats plus separate tracemalloc run, 225558 oracle-checked query instances. Median operation time excludes graph initialization and independent oracle. Additional gap control: chain4096, 2048 unrelated edits, 9 queries spaced 256 edits apart, 3 edit localities x6 variants =18 profiles, 972 additional query checks. Deterministic counters agree in repeats and memory run. Synthetic workloads intentionally favorable to retaining unaffected expensive queries, not representative of actual captures. Single VM, no pinning, broad timing spread.

Chain4096/local1, 512 edits and 9 queries, median ms: set-direct 5.789, packed-direct 16.404, packed-eager 4.877, ordinary112 18.550, original coalesced112 4.145, compact112 3.583, ordinary400 3.332, original coalesced400 4.059, compact400 3.128. Ordinary400 accommodates 64-edit gaps, ordinary112 cannot; compact does not improve hit rate over ordinary400 in this case. Long sparse chain favors set traversal over packed traversal. At 400 bytes and 64 distinct edited sources, ordinary 3.173 vs compact 18.928: coalesced history capacity is exceeded and compression loses.

Additional gap control, same chain4096/400-byte payload ceiling, 2048 edits:
| distinct sources | set direct | packed direct | packed eager | ordinary | original coalesced | compact |
|---:|---:|---:|---:|---:|---:|---:|
|1|6.630|16.406|13.347|23.504|9.733|6.515|
|8|7.089|22.172|14.859|24.849|18.899|7.952|
|64|6.961|17.367|13.864|22.029|50.633|27.682|

Compact400 retains 8 hits when D<=32, all misses at D=64. Ordinary400 all misses due to 256>98. Yet direct set traversal competitive or best; with one source compact6.515 vs direct6.630 not a meaningful statistically established advantage. Dense bitset representation has overhead on sparse long chains: in long-gap local1 initialized traced bytes+peak growth set-direct 989672+164352 vs compact400 1503300+5296. No universal memory saving. Mixed REP5 full moderate edits ordinary400 10.297ms, compact400 12.888ms; no blanket replacement justified.

Next: actual adaptive admission/representation decision with useful-query timing, observed edit gap and distinct edit sources, include switching costs and protected correctness; use prospective disjoint workload, compare oracle/fixed policies and simple direct. Do not equate heuristic prediction with proven optimality. No production merge or full hosted core QA.

Reproduce:
    python3.11 -m unittest -v test_compact test_coalesced test_ablation test_journal test_cache
    python3.11 compact_benchmark.py
    python3.11 compact_gap.py
