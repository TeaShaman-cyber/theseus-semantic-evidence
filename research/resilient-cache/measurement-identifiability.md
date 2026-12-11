# Educational measurement control: disagreement is not attribution

Research #159, 2026-12-11. Continuation of the finite-set disagreement
experiment at 5cb7890; the research branch incorporated accepted QA-only
main 0d516b9 at merge 6f1d65a. No experimental files changed in that merge.

## Scope

Three idealized thermometer readings, not an experiment on physical
instruments. A single common integer temperature t in {19,20,21} and
three net reading errors in {-1,0,1}. A world is (t,e1,e2,e3).
The observation is the labelled triple (t+e1,t+e2,t+e3). No distribution,
independence, fault frequency, trusted majority, or causal model is
assumed. This is a standalone educational control, not an implementation
of conflict repair, source ranking, or an automated decision policy.

## Finite result

81 worlds produce 65 distinct reading triples. The numbers of distinct
triples compatible with one, two, and three temperatures are respectively
50, 14, and 1. Thus 15 triples and 31 worlds belong to ambiguous groups.
These counts are not frequencies or probabilities for actual instruments.

Independent count: each of the three temperatures permits 27 triples.
Adjacent temperature sets intersect in 8 triples each, the extreme
temperature sets in 1, and all three sets in 1. Inclusion-exclusion
gives 81 - 8 - 8 - 1 + 1 = 65. For any recorded triple, the compatible
temperatures are exactly the allowed t for which every reading differs
from t by at most 1.

Example: observed (20,21,21) is compatible with t=20, residuals (0,1,1),
and t=21, residuals (-1,0,0). Neither truth follows solely from the
observation. Majority correctness would require another assumption,
such as at most one nonzero error, which is not part of this model.

A known exact reference at the same time and scope fixes each net
residual, but not its mechanism. Even in the artificial decomposition
residual = offset + noise with each component in {-1,0,1}, the two
reference cases admit respectively 12 and 18 distinct decompositions.
A zero residual admits three decompositions; residual +1 or -1 admits
two. These are counts of possible assignments, not evidence that an
offset or noise mechanism actually occurred. Reference uncertainty,
calibration drift, and time alignment are outside this model.

## Reproduce the finite check

Python standard library only. Equivalent to the executed finite
enumeration; no additional runtime dependencies.

```python
from itertools import product
from collections import defaultdict, Counter

T = (19, 20, 21)
E = (-1, 0, 1)
groups = defaultdict(set)
for t in T:
    for errors in product(E, repeat=3):
        groups[tuple(t + e for e in errors)].add(t)
hist = Counter(map(len, groups.values()))
assert hist == {1: 50, 2: 14, 3: 1}
assert len(groups) == 3 * 27 - 2 * 8 - 1 + 1
assert sum(k * n for k, n in hist.items()) == 81
for readings, truths in groups.items():
    assert truths == {
        t for t in T if all(abs(r - t) <= 1 for r in readings)
    }
r = (20, 21, 21)
assert groups[r] == {20, 21}
for t, expected in ((20, 12), (21, 18)):
    residual = tuple(x - t for x in r)
    count = sum(
        tuple(b + n for b, n in zip(bs, ns)) == residual
        for bs in product(E, repeat=3)
        for ns in product(E, repeat=3)
    )
    assert count == expected
```

## Mathematical context

Repo Search RS_USAGE_V3; structural discovery LeftInverse.injective
request cea571f4ca2b4d46aa0b77624c10dd63, status DEGRADED,
53 corpora searched, 3 unavailable (connection/circuit open).
Catalog 29cd27ac02c263c328c719aecdbfe7aaf8fa6b3813745dbd95fb0c80bc48d67c.
An exact context was returned for CLRS.Matchings.reverseArc_injective
(clrs-lean, declaration lean:CLRS.Matchings.reverseArc_injective,
source revision 9352a92ba9b1d44ad1349f9e57ac31c858ec81b8,
artifact 330a626b36463b97354271588e49dbbae28659b8e48e410f74a8a621e1f44034,
ResidualSupport.lean lines 65-76). It uses the elementary principle that
a left inverse implies injectivity. This is only an analogy for the
notion of unique recovery, not a proof of the measurement model.
Our two distinct temperatures with identical readings directly show
that a universally correct recovery of temperature from readings alone
is impossible over this particular allowed world set. No formal theorem
was imported, no Lean proof was executed.

## Disposition

KEEP-AS-RESEARCH. Distinguish reported disagreement, reference-relative
net deviation, and causal explanation. Preserve the assumptions of a
measurement model; a known reference is not universal source
certification. No new module, production behavior, hardware measurement,
or target qualification. The finite enumeration and independent counts
passed; unrelated existing suites were not rerun for this note.
