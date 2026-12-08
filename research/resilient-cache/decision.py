"""Experimental deterministic selector. Evidence is not promotion authority."""
from dataclasses import dataclass,asdict
from hashlib import sha256
from pathlib import Path
import json,platform

ACTIONS=('direct','journal','compact')
VERSION='decisionops-cache-v1'

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)

def scope():
    root=Path(__file__).resolve().parent
    h=sha256()
    for name in ('decision.py','cache.py','journal.py','coalesced.py','compact.py'):
        h.update(name.encode());h.update((root/name).read_bytes())
    # Environment identity, not proof of unchanged load or available CPU.
    return sha256(canonical([VERSION,h.hexdigest(),platform.python_version(),
        platform.machine(),platform.node(),platform.release()]).encode()).hexdigest()

def features(n,e,queries,edits):
    # All features from initial shape and completed useful prefix, no graph probes.
    return (
        0 if n<128 else 1 if n<1024 else 2 if n<4096 else 3,
        0 if e<2*n else 1 if e<8*n else 2,
        0 if not edits else 1 if len(edits)<=len(queries) else 2,
        0 if not edits else 1 if len(set(edits))*4<=len(edits) else 2,
        0 if not queries else 1 if len(set(queries))*2<=len(queries) else 2,
    )

@dataclass(frozen=True)
class Experience:
    ident:str
    scope:str
    features:tuple
    costs:dict

@dataclass(frozen=True)
class Choice:
    status:str
    action:str
    evidence:tuple
    reason:str

class Policy:
    def __init__(self,rows):
        self.rows=tuple(rows)
        self.index={}
        for r in self.rows:
            self.index.setdefault((r.scope,r.features),[]).append(r)
        self.digest=sha256(self.dumps().encode()).hexdigest()

    @classmethod
    def fit(cls,rows):
        ids=set();copy=[]
        for r in rows:
            if (r.ident in ids or not r.scope or len(r.features)!=5
                or set(r.costs)!=set(ACTIONS)
                or any(type(v) is not int or v<=0 for v in r.costs.values())):
                raise ValueError('invalid evidence')
            ids.add(r.ident)
            copy.append(Experience(r.ident,r.scope,tuple(r.features),dict(r.costs)))
        return cls(sorted(copy,key=lambda r:r.ident))

    def dumps(self):
        return canonical({'version':VERSION,'authority':False,'rows':[asdict(r) for r in self.rows]})

    @classmethod
    def loads(cls,s):
        x=json.loads(s)
        if x['version']!=VERSION or x['authority'] is not False:raise ValueError('unknown policy')
        return cls.fit(Experience(r['ident'],r['scope'],tuple(r['features']),r['costs']) for r in x['rows'])

    def choose(self,f,context):
        rs=self.index.get((context,f),())
        if not rs:return Choice('UNKNOWN','direct',(),'no matching evidence')
        winners=[]
        for r in rs:
            order=sorted(ACTIONS,key=lambda a:r.costs[a])
            # Provisional economic margin, NOT a calibrated probability or semantic threshold.
            if 10*r.costs[order[0]]>9*r.costs[order[1]]:
                return Choice('UNKNOWN','direct',tuple(x.ident for x in rs),'insufficient margin')
            winners.append(order[0])
        if len(set(winners))!=1:
            return Choice('UNKNOWN','direct',tuple(x.ident for x in rs),'conflicting evidence')
        return Choice('CANDIDATE',winners[0],tuple(x.ident for x in rs),'matching experimental evidence')
