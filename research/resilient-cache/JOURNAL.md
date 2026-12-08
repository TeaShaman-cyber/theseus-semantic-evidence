# Packed lazy journal — research continuation of #159

## Independent consultation
Native OpenRouter send_message, anthropic/claude-haiku-5.5.
- gen-1796744960-1lwMs42q20spTKdIPkXv: max_output_tokens, 827 input, 2200 output all reasoning; no message text.
- gen-1796744982-thuFlCVpVdkdknDW7qxx: max_output_tokens, 582 input, 1500 output, 0 reasoning. Substantive visible response, ending truncated. No claim of full reviewer completion.
- Model compared reverse index (posting memory and consistency hazard) with lazy bounded edit journal plus exact reachable-set bitsets, suggested binary canonical encoding and checksums, explicit rollover base and conservative invalidation, key/revision binding and tests for missing dependency bits. Recommended journal first; reverse index if profiling warrants. Suggested CRC64; implementation instead uses standard-library CRC32 and SHA-256 on identical packed data, to separate representation from digest choice. Reviewer is advisory, not proof.

Related primary references: [Salsa source documentation](https://docs.rs/salsa/latest/src/salsa/lib.rs.html), [Salsa source](https://github.com/salsa-rs/salsa/blob/master/src/lib.rs) (revision and demand-driven query semantics), [Python 3.11 zlib documentation](https://docs.python.org/3.11/library/zlib.html) (CRC32 is a checksum, not authentication). Related mechanisms, not claims that Salsa implements this specific graph algorithm.

## Implementation and invariant
Fixed node universe, directed adjacency replacement, single thread, immutable graph scope and projection. Dense sorted vertex IDs; graph rows and reached sets represented as Python integer bitsets. Entry stores only packed verified revision and full reachable mask; answer derives from mask intersect retained projection. SHA-256 or CRC32 binds query key and payload. Bounded journal packed as base revision plus 32-bit vertex IDs, checksummed before query/edit. Base is last revision no longer represented; entries at base are still valid candidates. For verified revision r, if r<base, recompute. Otherwise check every edit after r for intersection with old full reachable set. First affected source triggers conservative recomputation. No affected source means no outgoing edge of reachable nodes changed; reachability remains equal by the first-changed-edge prefix argument. Refresh verified revision only after validation. Corrupt journal triggers cache clear and journal reset at current revision, then recomputation from authoritative graph. No global scanning at edit except exceptional recovery. Copy/check bounded history, not asymptotic O(1) independent of journal size; no reverse index. Missing or corrupt authoritative graph, ID mapping, revision counter, retained mask, arbitrary interpreter state, malicious coordinated checksum forgery, concurrency and counter overflow not covered. No ECC equivalence. Journal checksum checked on every query/edit (except no-op edits); key encoding and output conversion included in time. Packed entry derives result, eliminating duplicate payload consistency risk.

## Reproduction
    python3.11 -m unittest -v test_cache test_journal
    python3.11 journal_benchmark.py
    python3.11 journal_repeat.py

19 tests PASS including all 144 single-bit packed payload flips across two checksum variants, key transplant, journal corruption before edit/read, boundary rollover, stale dependency, projection, eviction. 132 benchmark profiles on same saved fixtures and noncyclic streams, 512 queries, 3 timing runs plus separate tracemalloc run = 270336 verified query instances. Journal limits 8,32,128 and both checksums; same oracle for all strategies. Interleaved 7-repetition timing control for REP5/full, 6 variants x3 rates x7x512 = 64512 additional checked queries. No CPU pinning; timings vary. No production promotion/full hosted QA. First benchmark shows large timing noise, report interleaved medians instead of selecting best. Memory results from separate original benchmark only, traced allocation growth above each initialized graph baseline, not total RSS or byte budget. Packed direct baseline separates graph representation partially, but still includes journal bookkeeping.

REP5 full interleaved medians, milliseconds:
| edits | direct | selective JSON SHA | selective unchecked | packed direct | journal32 CRC | journal32 SHA |
|---:|---:|---:|---:|---:|---:|---:|
|0|16.240|16.661|5.279|17.105|6.764|6.910|
|15|23.782|39.191|9.600|26.631|9.316|9.403|
|127|69.669|170.976|60.700|64.234|60.340|57.493|

Moderate edits journal32 SHA 353 hits/159 misses (same as eager selective), 72 LRU evictions and 23 stale accesses vs eager 86 invalidations/9 evictions. Different accounting; no claim identical entry lifetimes. Peak traced growth at 15 edits: eager checked 364694, journal32 SHA 32085 bytes, CRC 29881, direct 42768; initial graph baseline varies. No universal CRC speed advantage; SHA packed almost identical in moderate workload. Observed gains conflate packed representation, lazy checking and reduced serialization; causal ablation remains pending. Next compare packed eager vs packed lazy and per-vertex last-change revision vs bounded history, with independently injected fault fields and longer/new workload sequences. Record worst-case history scan and exact memory budget before promotion.
