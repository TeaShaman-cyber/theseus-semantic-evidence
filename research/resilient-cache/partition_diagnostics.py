"""Read-only explanation of conditional result gaps; no automatic retry or inference."""
from dataclasses import dataclass
from partition_report import PartitionReport,summarize
from theseus_semantic_evidence.memory_partition import PartitionEvaluation


@dataclass(frozen=True)
class CaseDiagnostic:
    rank:int
    reason:str
    action:str
    limits:tuple[str,...]


@dataclass(frozen=True)
class Diagnostics:
    report:PartitionReport
    cases:tuple[CaseDiagnostic,...]
    unvisited_limits:tuple[str,...]


def binding_limits(dimension,remaining,per_case):
    out=[]
    if remaining<=per_case:out.append('partition.'+dimension)
    if per_case<=remaining:out.append('replay.'+dimension)
    return tuple(out)


def diagnose(source:PartitionEvaluation)->Diagnostics:
    """Explain recorded stopping conditions without promising their resolution.

    Assumes a genuine existing evaluator result. Limits are binding at the
    recorded case entry, including ties. Unknown value status does not identify
    a missing input uniquely: inspect scope, widths and derivation first.
    A changed seed or model is a new conditional scope, not a proof of the old one.
    """
    report=summarize(source);out=[];operations=blocks=0
    for rank,case in enumerate(source.cases):
        reason=case.status;limits=()
        if reason=='OP_LIMIT':
            action='REVIEW_BUDGET';limits=binding_limits('operations',source.budget.operations-operations,source.scope.budget.operations)
        elif reason=='BLOCK_LIMIT':
            action='REVIEW_BUDGET';limits=binding_limits('blocks',source.budget.blocks-blocks,source.scope.budget.blocks)
        elif reason=='CELL_LIMIT':action='REVIEW_BUDGET';limits=('replay.cells',)
        elif reason in ('UNKNOWN_RETURN','UNKNOWN_GUARD','UNKNOWN_ADDRESS'):action='INSPECT_VALUE_EVIDENCE'
        elif reason in ('UNKNOWN_SPACE','POINTER_WIDTH','ADDRESS_RANGE'):action='REVIEW_SCOPE'
        elif reason in ('UNKNOWN_PHI_EDGE','MISSING_RETURN') or reason.startswith('UNSUPPORTED_'):action='REVIEW_MODEL'
        else:action='REVIEW_UNCLASSIFIED'
        if reason!='RETURN' or not case.return_reached or case.return_value is None:
            out.append(CaseDiagnostic(rank,reason,action,limits))
        operations+=case.dispatched;blocks+=len(case.history)
    unvisited=tuple(name for name,used,cap in (
        ('partition.cases',len(source.cases),source.budget.cases),
        ('partition.operations',operations,source.budget.operations),
        ('partition.blocks',blocks,source.budget.blocks),
    ) if source.unvisited and used==cap)
    return Diagnostics(report,tuple(out),unvisited)
