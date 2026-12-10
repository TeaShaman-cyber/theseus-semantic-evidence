"""Research-only projection of conditional model results, not evidence promotion."""
from collections import Counter
from dataclasses import dataclass
from theseus_semantic_evidence.memory_partition import PartitionEvaluation


@dataclass(frozen=True)
class PartitionReport:
    source: PartitionEvaluation
    outcome: str
    candidate_values: tuple[int,...]
    attempted: int
    concrete: int
    return_reached: int
    unknown_return: int
    not_reached: int
    unvisited: int
    status_counts: tuple[tuple[str,int],...]

    @property
    def unknown_attempted(self):
        return self.attempted-self.concrete


def summarize(source: PartitionEvaluation) -> PartitionReport:
    """Retain the original case records and distinguish coverage from agreement.

    All values remain model candidates conditional on the supplied domain,
    capture, memory and budgets. This projection does not establish feasibility
    or promote any result to a witness or certified bound.
    """
    statuses=Counter();values=set();concrete=unknown_return=not_reached=0
    for case in source.cases:
        statuses[case.status]+=1
        if case.status=='RETURN' and case.return_reached and case.return_value is not None:
            concrete+=1;values.add(case.return_value)
        elif case.return_reached:unknown_return+=1
        else:not_reached+=1
    attempted=len(source.cases)
    if attempted and concrete==attempted and source.unvisited==0:
        outcome='COMPLETE_UNIFORM' if len(values)==1 else 'COMPLETE_VARIANT'
    else:outcome='INCOMPLETE_WITH_VALUES' if values else 'INCOMPLETE_NO_VALUES'
    return PartitionReport(source,outcome,tuple(sorted(values)),attempted,concrete,concrete+unknown_return,unknown_return,not_reached,source.unvisited,tuple(sorted(statuses.items())))
