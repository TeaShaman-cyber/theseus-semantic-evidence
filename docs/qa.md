# QA contract and scope

Bootstrap: #1; research: Theseus Research #153. Reuse shared project-family QA rather than duplicate CI implementation. Python 3.11, locked dependencies, SHA-pinned actions. No runtime third-party dependencies in the initial core.

| Profile | Entry point / evidence | Boundary |
| --- | --- | --- |
| Canonical QA | `tools/dev/check` | Offline unit + review/receipt contract tests; committed, staged, working-tree and untracked whitespace; base ref required |
| Heavy Python | `tools/ci/heavy-python` | Ruff, strict mypy on core; tests linted; engineering helper tests separate |
| Property | `tools/ci/property-test` | Hypothesis, deterministic 200 examples/property, scope and bound invariants |
| Mutation | `tools/ci/mutation-test` | mutmut 3.8.0, exact clean head, fusion, access, CFG, evaluator and memory modules with their respective unit tests; explicit CLEAN/SURVIVORS/INCOMPLETE/RUNTIME_FAILED; receipts are not coverage claims |
| CRAP | `qa/crap/run.sh` | pinned crapper revision and branch-first per-function LCOV; missing data UNKNOWN; advisory threshold 30, no artificial complexity refactors |
| Sonar | CRAP workflow second job | same-head coverage inventory; explicit unmeasured coverage exclusions, static analysis retained; OIDC, real quality gate |
| Dependency security | shared reusable dependency workflow | hash locks and source-identity receipt |
| Workflow security | shared reusable workflow-security workflow | digest-pinned actionlint and zizmor, no broad permissions |
| CodeQL | GitHub default setup | Python/actions; observe actual result, not config alone |
| CodeRabbit | versioned v3 files, #150 recipe | advisory; warning custom check; no auto approvals, no paid overages; actual app access and exact-head review must be separately observed; preserve the active review through completion before routine merge (#22) |
| Greptile | repository-scoped advisory trial, #1 | require an observed review run for the exact PR head before claiming reviewer availability; disposition findings; no new mandatory gate, paid overages or substitute for deterministic QA |
| Codex | risk-based review workflow, exact-head CLI | base-owned path classifier, bounded wait, clean exact-head receipt; findings require disposition; alternative only under existing trusted owner receipt contract when provider unavailable/timed out, never to bypass findings |

Bootstrap review: the base branch does not yet contain the review workflow or helpers. Do not count that as a successful review. Before merging this first PR inspect exact-head Codex/CI receipts natively and use normal acceptance rules. Subsequent protected changes include source, tests, QA/config and review infrastructure. Reviewer availability is distinct from deterministic QA and promotion authority.

### CodeRabbit review lifecycle (#22)

CodeRabbit remains advisory in GitHub branch protection. Before routine merge, inspect the review for the current PR head. If it is running, keep the PR open until it completes; neither other green checks nor elapsed time justify cancelling it or merging underneath it. Recheck the head after new commits and disposition actionable findings; unresolved blockers still prevent promotion. A completed check is not sufficient if its conclusion or review evidence is incomplete. If review is unavailable, cancelled, or otherwise incomplete, record the actual status and leave the PR open for an explicit owner decision on that PR. Do not equate an exception with a successful review. Do not duplicate an active request, incur paid overages, or change required checks, app permissions, or automatic approval settings under this rule.

Provider-specific Java/Ghidra, PyPcode, angr, SMT, CR16C and firmware-data integration checks are not present in the first core; add separately scoped real fixture profiles when corresponding adapters are transferred. No synthetic tests claim to cover future providers. Add mutation shards when scope grows; record survivors rather than lowering acceptance quietly. CRAP measures core only; QA helpers have their own tests. Review quality metrics diagnostically, not as targets to game.

## Donors and exact provenance

- Shared reusable canonical/workflow-security workflows: marcopolo-cookbook `32e3be06c1e06ab7e08ae0d1c2c064e7879d1e7d`; other shared workflow pins recorded in callers and inherited from Repo Search.
- Repo Search `c0c5b2aaa3b8f906e546d24c918fae68f13daff3`: pinned requirements, mutation endpoint and receipt classifier, CRAP report, sonar_scope and tests. Adapted measurement scope to core. crapper `fdd0c01387e4211c74b23c2cdd11c06d90883838`.
- Session Search `d62175898021e06f60c3c5d70f636d19b2302fec`: exact-head Codex/alternative receipt readers, tests, strict review terminal policy. Dreaming Worker `a560da66d43cf384cc02c2d5a6cb5eec836a45be`: base-owned changed-path classifier and pull_request_target workflow. Adapted protected paths; base-owned code only.
- Theseus Research #47 canonical whitespace checks, #129 exact-head review, #150 CodeRabbit rollout. Core and tests originated in #153 evidence fusion experiments; public project-owned code, Apache-2.0 aligned with Session Search donor license. Third-party inputs retain their own terms.

This policy describes intended checks. Actual first PR and service enrollment receipts are tracked in #1; skipped, unavailable, incomplete, failed, and successful checks remain distinct.

### Bootstrap findings and security boundary

The initial baseline uses ordinary `pull_request`, read-only job permissions,
and base-owned review helpers. Only PRs against the exact initial README commit
from this repository may use the proposed review helpers for bootstrap. The
operator independently checks exact-head review before merging. Explicit
unresolved Codex findings block even when the provider subsequently fails;
provider failure alone does not erase findings. Error reasons emitted by the
fusion core are stable diagnostics, and evidence must retain scope provenance.

### Access projection (#3)

The adapter takes a caller-established nonempty scope string, like the fusion
core. For the historical structured-scope replay we use canonical JSON, without
claiming the old scope captures every provider configuration. Each tuple is a
byte-addressed access (space, READ/WRITE, unsigned address, positive width),
with a nonwrapping 64-bit range. The original source sequence and multiplicity
remain separate from the sorted distinct projection; they are not physical bus
transactions. The archived synthetic replay checks 21 aggregate cases and one
explicit empty-run control; it does not rerun providers. Mutation v2 records both
source files and test selection from the exact committed mutmut configuration.

### Explicit address geometry (Research #159)

AddressSpaceSpec describes a caller-established nonwrapping space using positive
address bits and bytes per addressable unit; capacity is capped at the existing
64-bit byte projection limit. normalize takes an explicitly raw word pointer,
positive byte width and pointer size in bytes (ceil(address_bits / 8)).
It scales first and checks the resulting entire footprint, rejecting invalid
geometry, pointer widths and out-of-model ranges. contains_byte_range checks
already normalized byte offsets without scaling. Existing Access tuples remain
byte-addressed and retain their original scope contract; the caller must include
geometry and normalization provenance in that scope when used.

The CP1600 Ghidra 12.2 boundary experiment in Research #159 demonstrated that
the provider accepts a quantized 4-byte LOAD/STORE at the final 2-byte word,
although direct byte access rejects that range. The conservative contract
rejects this case; it does not assert target wrap or rollback behavior.
The Lean model in docs/formal/AddressGeometry.lean is checked separately using
Lean 4.28.0 (lean docs/formal/AddressGeometry.lean). It proves footprint bounds,
last-word behavior and unit-one compatibility; it is not a proof of Python
implementation equivalence. Unit and property tests check the implementation.
No new mandatory QA gate or runtime dependency. HighFunction evaluator offsets
remain under the existing caller-established byte-space assumptions; this
change does not infer that they are raw pointers or add STORE semantics.

### Atomic CFG/SSA capture (#5)

The v0 importer verifies the original bytes against a separately trusted
manifest, then checks the target/capture/language/compiler/procedure identity
and selected graph invariants: block and operation identity, dense incoming
and outgoing slots, phi predecessor correspondence and arity, explicit
two-way guard destinations, terminator position, operation ordering and
def-use storage identity. It preserves unknown definitions, raw operation
order and dead flags. This narrow importer is not a full schema checker,
dominance verifier or decompiler correctness proof; unresolved or unsupported
operations remain evidence, not execution authority. No interpreter or
provider runtime added yet. Mutation scope includes cfg.py and test_cfg.py;
property tests exercise byte integrity and broken slot identities.

### Bounded SSA evaluator (#7)

Evaluate the exact verified v0 capture under explicit caller-supplied seed,
ordinary byte-addressed memory and numeric space-to-name mapping. The initial
subset supports same-width COPY/CAST, integer add/multiply, pointer addition,
one-byte inequality result, LOAD, simultaneous MULTIEQUAL and explicit
CFG branches/return. It is not a general P-code emulator, dominance checker,
or proof of the capture's semantics. Invalid or absent values remain unknown;
unsupported operations or shapes and exhausted block budgets are explicit.
The result is a candidate conditional on these inputs and the graph's valid
SSA semantics, not an observed hardware effect. Memory reads are logical
accesses, not physical transactions. No external runtime execution in core QA.

Each result exposes path_outcome independently of status: RETURN_REACHED
means the evaluator dispatched a RETURN operation, even if its operand shape
is unsupported or its return value is unavailable; INCOMPLETE means evaluation
stopped before dispatching RETURN. Thus a malformed RETURN may retain the
detailed status UNSUPPORTED_SHAPE while path_outcome is RETURN_REACHED. The
detailed status remains the value-knowledge or stop-reason channel. history
and reads on an incomplete result describe only the evaluated prefix and
remain evidence of that prefix, not a completed path.
The evaluator currently models no writes, trap delivery, handler entry,
rollback, or other side effects. INCOMPLETE is an evaluator boundary, not
evidence that the target raised an exception or reverted state.
Mutation scope includes evaluator.py/test_evaluator.py and all earlier modules.

Each evaluation result, including an incomplete or unknown result, carries
an immutable scope: the exact verified packet SHA-256, five capture identity
fields, canonical JSON row snapshots of seeds, memory and space mapping, and
the block budget. Evaluation uses the same copied mappings. Snapshot rows
are sorted independently of insertion order and preserve JSON scalar types.
Inputs must be JSON-serializable finite scalar values in the declared mapping
schema. Scope equality is not a proof of semantic equivalence.

### Greptile trial acceptance (#1)

Repository enrollment, enabled settings, and queued GitHub check suites are not
completed reviews. For an ordinary open PR, observe the Greptile run and its
reviewed commit, retrieve its findings or explicit clean result, and compare
with GitHub comments/checks and independent QA. Record unavailable, skipped,
failed, pending and completed states separately. An absent review is not clean.
Keep the repository-specific provenance, CFG/SSA and QA-evidence rules advisory;
no reviewer changes promotion authority or permits paid overages.


### Scoped abstract byte memory (Research #159)

ByteMemory is a standalone immutable ordinary-RAM model, not an evaluator
extension. Its scope is caller-established; space geometry and language-wide
byte order are copied into each snapshot. Its sparse known-byte map omits
unknown bytes. All addresses are already normalized byte offsets and checked
against AddressSpaceSpec before access. Exact writes replace only their byte
footprint, including forgetting known values overwritten with unknown bytes.
Finite nonempty may_write targets are alternatives for one write; each starts
from the same input snapshot. The pointwise join retains only equal known
bytes and rejects mismatched scope, geometry or endian. It loses correlations
between bytes; it is not the exact set of possible concrete states.
Integer reads return unknown if any requested byte is unknown. Integer writes
require a fitting unsigned value or explicit unknown, and use the declared
byte order. Byte reads/writes do not perform endian conversion.

The 18 theorems in docs/formal/ByteMemory.lean establish footprint, ordered
overwrite, isolation, disjoint commutation, refinement and least-upper-bound
properties of the abstract model (Lean 4.28.0). Run lean on that file separately;
this is not a proof of Python equivalence. Unit regressions and independent
concrete-oracle property tests check the implementation. Mutation QA includes
memory.py and test_memory.py. No new dependency or required gate.
No SSA STORE integration, access-witness promotion, hardware, MMIO, automatic
pointer normalization, unbounded alias modeling or exception delivery.

### Exact-target memory evaluator pilot (Research #159)

The separate evaluate_memory entry point accepts verified single-block v0
captures and immutable ByteMemory ordinary-RAM snapshots. It admits scalar
COPY, CAST, INT_EQUAL, INT_NOTEQUAL, INT_LESS, INT_ADD, INT_MULT, INT_ZEXT,
PTRADD, LOAD, STORE and two-operand RETURN. LOAD/STORE space ID is an
explicit four-byte constant; the caller qualifies the mapping and geometry.
Pointers are word offsets, normalized once. Direct RAM varnodes, dead ops,
forward definitions and unsupported shapes/control flow stop explicitly.
No physical access witnesses, no exception delivery, no general CFG or phi
semantics. The legacy evaluate entry point retains its byte-addressed contract.

MemoryBudget bounds admitted capture bytes (default 65536), dispatched
operations (256), live known cells (4096) and assumption rows (4096).
The existing v0 importer bounds operand width to eight bytes. Known-cell
growth is checked before STORE. The counters bound logical work under
caller-qualified inputs, not wall time, process memory or arbitrary
untrusted objects; defaults are provisional engineering limits, not
performance certification. On a stop, the immutable result retains the
completed prefix, ordered logical events and the memory snapshot. It also
records dispatch count and RETURN reachability independently of status.
The scope retains initial memory, identity, exact packet digest, copied
seeds/mapping and budget. No inference of rollback. Mutation scope includes
memory_evaluator.py and test_memory_evaluator.py.

### Opt-in exact-path CFG memory replay (Research #159)

evaluate_memory(..., follow_cfg=True) additionally admits direct BRANCH,
CBRANCH with a known one-byte guard, ordered fallthrough and leading
scalar MULTIEQUAL groups. Default mode still rejects multi-block and
self-edge captures. Mode and block-visit budget (default 256) are part of
the result scope. Edge identities come from the verified capture, not
inference from code-target varnode offsets. Direct RAM/constant branch
destination metadata is not a data memory read. Correct CFG address
mapping and SSA validity/dominance remain caller qualifications, not
properties established by the structural importer.

A phi group reads only the selected incoming-slot operands from one
predecessor snapshot. Shape checks cover every member; definition
availability checks use the selected operands. Reject before committing
any phi if the group is invalid or exceeds the remaining dispatch budget.
On admitted block entry, previous same-block definitions are invalidated
after phi reads, before executing ordinary operations. Nonselected
definition availability is not required. The result retains immutable
block-entry history, chosen edges (source, outgoing slot, destination,
incoming slot), and the available scalar definition map (only with follow_cfg=True). A chosen edge
may lead to a block not yet entered when the visit limit is reached.
Dispatch counts include admitted phi groups and attempted ordinary ops,
not a rejected phi group. Memory and logical events retain the executed
prefix. Unknown guard stops without selecting an edge or joining paths.
Block limit bounds even empty-block cycles. No
unknown-guard forking, direct RAM SSA effects, memory phi, machine
execution or new authority. The separate Lean PhiSnapshot model proves
eight snapshot/edge/budget properties, not Python equivalence.

### Width-qualified scalar replay (Research #159)

Both memory replay modes accept same-width CAST, equal-width unsigned
INT_ADD/INT_MULT modulo the output bit width, INT_EQUAL/INT_NOTEQUAL/INT_LESS
with equal input widths and one-byte Boolean result, and strictly widening
INT_ZEXT. PTRADD is intentionally restricted to equal-width base, index,
scale and result; scale is a positive literal without definition/parameter
metadata. A known result outside the pointer width stops with
POINTER_OVERFLOW rather than silently wrapping. Unknown operands propagate
unknown after shape validation; no extra memory event is generated.
Existing scope and SSA validation remain unchanged, including rejection of
stack varnodes and conflicting definition/parameter metadata. No prototype
inference, general pointer provenance, or physical access witness.
Legacy evaluate is unchanged. Existing cache classification uses exact
values for arithmetic inputs, tested against all replay modes.

Research evidence: #159 comments 7496057609, 7496208735, 7496898672.
Only the scalar subset is promoted here; provider-specific capture qualification
and full corpus conditional coverage are not claims of this core increment.

### Finite seed partition pilot (Research #159)

evaluate_partition enumerates the caller-declared Cartesian product of exact
finite initial parameter values, in the supplied domain/value order. Domains
are immutable tuples, distinct parameter IDs, nonempty distinct uint64 value
tuples, disjoint from fixed seeds. No automatic domain inference or claim of
coverage of actual target inputs. One verified capture and one original
immutable memory snapshot are shared; each assignment gets separate values,
memory, trace, scope and effective per-replay budgets. In particular, nonzero
values are not collapsed to 1. This preserves repeated initial-parameter
identity without a general symbolic solver. The empty domain tuple means one
assignment of the fixed seeds.

PartitionBudget limits attempted cases, aggregate dispatched operations and
aggregate entered blocks. Replay limits are capped by the remaining aggregate
budgets. The per-replay cell limit remains independent. Admission counts fixed
seeds, space mappings, geometry, domain IDs and domain values against the
replay assumption budget. Product enumeration is lazy; no product-size
allocation. These are logical work limits for ordinary caller inputs, not
hard runtime or aggregate memory guarantees. Stops with incomplete attempted
cases retain their prefix evidence; unvisited counts all unattempted
assignments. common_return is only a conditional common result when every
declared assignment returned the same concrete value and none are unvisited.
It does not qualify machine behavior, feasibility, actual input-domain
coverage or physical evidence. Unknown guards outside the supplied finite
domain still stop. No path merging or new dependencies. PathPartition.lean
checks the generic split/union/projection properties, not Python equivalence.

### Opt-in observation-key replay reuse (Research #159)

evaluate_partition(..., cache_replays=True) uses a per-invocation cache.
Default is unchanged. For each domain parameter, scan all verified CFG input
occurrences. Only parameters used exclusively as direct one-byte scalar
CBRANCH guards (not definition references) are classified into zero, valid
nonzero byte, and out-of-range/unknown. Every other observed parameter is
keyed by its exact value. Unused parameters need not enter the key.
The effective MemoryBudget is part of every cache key. The capture, initial
memory, fixed seeds and space mappings are fixed within an invocation.
Cache hits reattach the exact current assignment scope, never replace
assumptions by a representative. All returned evidence fields, order,
logical work charges, incomplete results, and unvisited count are unchanged.
The cache has at most one entry per attempted case, no persistence or
cross-call reuse. This saves physical replay work, not logical budget.
No automatic default or hard runtime/memory guarantee. The seven checked
ObservationKey.lean theorems establish an abstract observation-machine
congruence, conditional on complete observation classification, not a
machine-checked equivalence of the Python evaluator. Differential tests
and independent benchmark controls qualify the implementation.

### Opt-in automatic replay cache admission (Research #159)

cache_replays="auto" reuses the already prepared CFG and validated finite
domains. It checks whether the prefix admitted by the case limit can contain
two equal projected keys. Scan coordinates from right to left, using the
product of later domain lengths as the stride. Exact coordinates are already
distinct; unused coordinates repeat after one stride if they contain multiple
values. Guard-only coordinates are scanned up to the reachable prefix bound.
If no possible repeated key exists, use ordinary exact replay without cache
lookups. Effective operation and block budgets may prevent a predicted hit,
but cannot create one. This is a conservative admission decision, not a
guarantee of profitability or runtime improvement. The default False and
explicit True modes remain unchanged. No repeated capture preparation,
Cartesian-product preflight, or change in logical charges or returned
evidence. CacheAdmission.lean states the conditional mathematical lemmas;
the implementation is qualified by differential and finite oracle controls.

### Opt-in bounded segmented prefix replay (Research #159)

cache_replays="prefix" shares deterministic block transitions under the
same parent identity, block-local conservative observation classes and full
effective replay budget. The immutable parent chain retains only local
trace segments plus full memory and SSA snapshots. Materialization restores
ordered events, block history and selected edges, with the original exact
assignment scope. The prior trace does not influence block transitions in
this evaluator. Exact values remain exact whenever observed as data.

With zero retention or at most one admitted case, prefix mode uses direct
replay without preparing the prefix cache.

prefix_nodes (default 4096) limits retained cache entries, not all allocated
nodes or bytes. The local expiry heap uses the last potentially matching
Cartesian rank, computed from compatible coordinate maxima. Entries with
no later compatible rank within the case cap are not admitted; expired
entries are removed before the next assignment. When the unrestricted
last rank crosses the case cap, recover prefix constraints and compute
the greatest compatible mixed-radix rank below the cap without enumerating
the Cartesian product. Effective operation and block budgets may still
prevent a potential reuse. Descendant expiry cannot exceed ancestor expiry.
Uncached parents have no reusable identity; their descendants are not
retained. Parent links are one-way, without parent-child reference cycles.
The case order, effective limits, logical charges and unvisited count are
unchanged. No guaranteed performance win, byte cap or default change.
PrefixReplay, TraceSegments and PrefixLiveness are conditional mathematical
models, not formal proofs of Python equivalence. Differential tests exercise
the actual public interface.
