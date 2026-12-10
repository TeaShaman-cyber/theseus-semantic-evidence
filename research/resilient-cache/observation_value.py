"""Finite toy-table observation comparison; no acquisition or action selection.

Only conditional information about a caller-declared complete table. Unknown
entries are not evidence of impossibility. No probabilities or cost model.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ObservationReport:
    status: str
    before: int | None
    worst: int | None
    best: int | None
    branch_sizes: tuple[int,...]


def assess(rows,columns):
    """Count distinct target values before and after each hypothetical answer.

    Each row is (unique toy hypothesis ID, target value, observation tuple).
    None means unresolved, never an ordinary answer. No external actions.
    """
    if type(columns) is not tuple or any(type(c) is not int or c<0 for c in columns) or len(set(columns))!=len(columns):
        raise ValueError('invalid columns')
    if not rows:return ObservationReport('INSUFFICIENT_EVIDENCE',None,None,None,())
    width=len(rows[0][2]);seen=set();groups={};targets=set();unknown=False
    if any(c>=width for c in columns):raise ValueError('column outside table')
    for identity,target,obs in rows:
        if type(identity) is not int or identity in seen or len(obs)!=width:raise ValueError('invalid table')
        if any(v is not None and type(v) is not int for v in (target,*obs)):raise ValueError('invalid value')
        seen.add(identity)
        key=tuple(obs[c] for c in columns)
        if target is None or None in key:unknown=True;continue
        targets.add(target);bucket=groups.setdefault(key,[]);bucket.append(target)
    if unknown:return ObservationReport('INSUFFICIENT_EVIDENCE',None,None,None,())
    before=len(targets);counts=[len(set(v)) for v in groups.values()];worst=max(counts);best=min(counts)
    if before==1:status='ALREADY_UNIFORM'
    elif worst==1:status='RESOLVES'
    elif worst<before:status='GUARANTEED_REDUCTION'
    elif best<before:status='OUTCOME_DEPENDENT'
    else:status='NO_TARGET_REDUCTION'
    return ObservationReport(status,before,worst,best,tuple(sorted(len(v) for v in groups.values())))
