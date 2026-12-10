"""Read-only count projection for the historical educational report contract.

Counts describe recorded checks, not new certification or per-case evidence.
The archived loader pins the exact original receipt. Generic count arithmetic
assumes the caller establishes the same population and meanings for both checks.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

ARCHIVE_SHA256='de5975442b0f124061c3994b3e4f8d24bd1bae236ab8d8aae0a1898b38399fb9'


def summarize_quality(rows):
    seen=set();reasons=Counter();n_total=f_total=e_total=lo=hi=full_reports=0
    for row in rows:
        name=row['packet'];n=row['cases'];f=row['source_complete'];e=row['source_effects'];status=row['status']
        if not isinstance(name,str) or not name or name in seen:raise ValueError('report identity')
        if any(type(x) is not int or x<0 for x in (n,f,e)) or not n or f>n or e>n:raise ValueError('count')
        if not isinstance(status,dict) or any(not isinstance(k,str) or not k or type(v) is not int or v<0 for k,v in status.items()):raise ValueError('status')
        if sum(status.values())!=n or status.get('RETURN',0)!=f:raise ValueError('historical full-check contract')
        seen.add(name);n_total+=n;f_total+=f;e_total+=e;full_reports+=int(f==n)
        reasons.update({k:v for k,v in status.items() if k!='RETURN' and v})
        lo+=max(0,e-f);hi+=min(e,n-f)
    return dict(reports=len(seen),cases=n_total,full_checked=f_total,effect_checked=e_total,
                full_checked_reports=full_reports,unresolved_reasons=dict(sorted(reasons.items())),
                effect_only_interval=(lo,hi),any_checked_interval=(f_total+lo,f_total+hi),
                neither_checked_interval=(n_total-f_total-hi,n_total-f_total-lo),candidate_values=None)


def load_archived_quality(path):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=ARCHIVE_SHA256:raise ValueError('archive identity mismatch')
    report=summarize_quality(json.loads(raw)['rows'])
    return dict(source_sha256=ARCHIVE_SHA256,**report)


if __name__=='__main__':
    print(json.dumps(load_archived_quality(Path(__file__).with_name('cfg_workspace_result.json')),indent=2,sort_keys=True))
