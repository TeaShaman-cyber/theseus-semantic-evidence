"""Research-only explanations for finite laboratory measurement claims.

Reuse the existing same-scope fusion semantics. No evidence certification,
source selection, repair, inference of feasibility, or automatic action.
"""
from dataclasses import dataclass
from theseus_semantic_evidence.fusion import combine, Result


@dataclass(frozen=True)
class Explanation:
    aggregate: Result
    witness_conflicts: tuple[tuple[str,str,tuple[int,...]],...]
    empty_bound_support: tuple[str,...] | None


def explain(scope,rows):
    """Return direct witness/constraint discrepancies and one empty support.

    An empty intersection alone is not a contradiction: the actual result
    set may be empty. Support is inclusion-minimal, not necessarily minimum
    cardinality. The original aggregate preserves every claim and reason.
    """
    aggregate=combine(scope,rows)
    bounds=[(r['id'],set(r['values'])) for r in aggregate['evidence'] if r['kind']=='bound']
    witnesses=[(r['id'],set(r['values'])) for r in aggregate['evidence'] if r['kind']=='witness']
    conflicts=tuple((w,b,tuple(sorted(v-s))) for w,v in witnesses for b,s in bounds if v-s)
    support=None
    if aggregate['bound']==[]:
        core=bounds.copy()
        for item in bounds:
            trial=[r for r in core if r[0]!=item[0]]
            if trial and not set.intersection(*(v for _,v in trial)):
                core=trial
        support=tuple(k for k,_ in core)
    return Explanation(aggregate,conflicts,support)
