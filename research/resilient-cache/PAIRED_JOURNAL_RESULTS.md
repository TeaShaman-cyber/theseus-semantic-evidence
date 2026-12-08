# DecisionOps iteration 12 — paired measurement and logical work audit

Continuation of #159 comment7530754336. No engine implementation changed. Prior Repo Search structural potential evidence #159 comment7530251432 sufficient for empirical comparison; no new formal theorem. DataCamp search "paired t test paired samples" returned descriptions of https://www.datacamp.com/tutorial/an-introduction-to-python-t-tests and https://campus.datacamp.com/courses/29887/99339?ex=13 ; did not read full tutorial or watch lesson. Descriptive paired ratios rather than inappropriate independent-sample inference.

Frozen protocol/source checksums verified. 22 workloads (16 previously measured,6 new same captured graph/synthetic generator sessions from seeds1592054/55), seven strategies, five randomized blocks plus reversed order = ten rounds each. Process affinity pinned to CPU0, not exclusive core; CPU quota file /sys/fs/cgroup/cpu.max absent, no quota claim. No frequency control. Constructor plus complete operation loop timed via thread CPU and wall clocks; result list retained and compared outside timing, unlike prior per-op clock accounting. One warmup and one independent audit per strategy/workload, total496860 checked query answers, of which414050 timed. No separate memory measurement or production QA; previous allocation data not remeasured. All raw paired samples and actual execution order preserved. No statistical significance or production population claim.

| Strategy | Sum medians CPU ms | Sum medians wall ms |
|---|---:|---:|
| Set direct |485.652|486.386|
| Packed direct |464.792|465.386|
| Journal |331.201|331.398|
| Dormant compact16 |335.328|336.011|
| Hit always |317.552|317.865|
| Lazy repeat16 |316.091|317.817|
| Hit repeat16 |314.163|314.424|

Hit-repeat16 ~5.14% lower aggregate CPU than journal, not same panel as previous 10.7% result. Median across workloads of within-workload paired CPU ratios hit-repeat16/journal 0.891443, wins17/22, range0.419413..1.509601. Hit-repeat16/lazy-repeat16 median1.006083, wins10/22, range0.865515..1.206293. Hit-always/journal median0.981884, wins14/22, range0.857561..1.083236. Thus independent benefit of hit-only validation at fixed repeat admission remains unestablished. Most observed improvement relative to baseline comes with changed admission/dormancy, but no clean causal attribution between bundled changes, no guarantee.

Separate deterministic audit, excludes initialization, bytes count serialized history payload handed to read/write methods, not all hash/copy operations or allocated memory. Counter parity on all22 workloads for journal/hit_always and lazy_repeat16/hit_repeat16 (hits/misses/stale/rollover/evicted/bypassed). 
| Strategy | Query reads | Edit reads | Edit writes | Query writes | Read bytes (query+edit) | Write bytes (query+edit) |
|---|---:|---:|---:|---:|---:|---:|
| Journal |5915|3647|3647|0|2125648|1089848|
| Hit always |1806|3645|3645|22|1388904|1089224|
| Lazy repeat16 |2255|1883|1883|166|758768|552492|
| Hit repeat16 |1744|1883|1883|166|701056|552492|

Hit-repeat16 reduces journal read count by62.07% vs journal, but only12.35% vs same admission lazy repeat16 (511 reads). Serialized bytes not proportional to elapsed time. No timed instrumentation; audits independent. Fault detection delay remains explicit prior tradeoff.

Stratified sums of CPU medians (ms); categories defined from generator labels before interpretation: idle2, chain3, REP mixed2, cold7 (includes shape/hidden session0), shape4, hidden4.
| Group | Set direct | Packed direct | Journal | Dormant compact16 | Hit always | Lazy repeat16 | Hit repeat16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Idle |1.832|2.148|8.543|4.309|7.917|3.872|4.075|
| Chain |28.975|75.139|17.391|42.250|17.195|23.314|25.930|
| REP mixed |115.950|89.035|78.125|80.223|78.840|78.559|80.943|
| Cold |17.237|16.330|24.221|17.598|22.861|16.960|18.207|
| Shape |146.284|128.819|37.345|35.725|37.529|40.278|35.764|
| Hidden |175.375|153.321|165.576|155.224|153.211|153.109|149.244|

Direct best on idle/cold, ordinary journal competitive on chain/REP, no universal winner. Same-family correlated workloads and unweighted sums. KEEP-AS-RESEARCH. No additional inference machinery justified from this evidence. Next focus: cost of losing first reuse under repeat admission (especially long expensive traversal and rare queries), test cheap bounded work credit vs unconditional repeat, charge admission metadata and validation, preserve strongest fixed controls. 
Reproduce in scratch copy: python3.11 paired_journal.py. No package install.
