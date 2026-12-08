"""Experimental compiled rules for declared recurring workload profiles."""
from dataclasses import dataclass,asdict
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
import json
from decision import ACTIONS,Choice,canonical,scope

def runtime_scope():
    return sha256((scope()+sha256(Path(__file__).read_bytes()).hexdigest()).encode()).hexdigest()

def graph_id(g,p):
    return sha256(canonical([[(u,sorted(v)) for u,v in sorted(g.items())],sorted(p)]).encode()).hexdigest()

@dataclass(frozen=True)
class Rule:
    profile:str
    scope:str
    graph:str
    costs:tuple
    evidence:str
    action:str
    status:str

def compile_rule(profile,context,graph,costs,evidence):
    if (set(costs)!=set(ACTIONS) or any(type(v) is not int or v<=0 for v in costs.values())
        or not all(isinstance(s,str) and s for s in (profile,context,graph,evidence))):
        raise ValueError('invalid evidence')
    best=min(ACTIONS,key=lambda a:costs[a])
    eligible=best=='direct' or 10*costs[best]<=9*costs['direct']
    return Rule(profile,context,graph,tuple(sorted(costs.items())),evidence,
                best if eligible else 'direct','CANDIDATE' if eligible else 'UNKNOWN')

class Registry:
    def __init__(self,rules):
        self.rules=tuple(sorted(rules,key=lambda r:r.profile))
        index={r.profile:r for r in self.rules}
        if len(index)!=len(self.rules):raise ValueError('duplicate profile')
        self.index=MappingProxyType(index)
        self.digest=sha256(self.dumps().encode()).hexdigest()
    def choose(self,profile,context,graph):
        r=self.index.get(profile)
        if r is None or r.scope!=context or r.graph!=graph:
            return Choice('UNKNOWN','direct',(),'profile/scope/graph mismatch')
        return Choice(r.status,r.action,(r.evidence,),'frozen historical comparison')
    def dumps(self):
        return canonical({'version':'recurring-v1','authority':False,'rules':[asdict(r) for r in self.rules]})
    @classmethod
    def loads(cls,s):
        x=json.loads(s)
        if x['version']!='recurring-v1' or x['authority'] is not False:raise ValueError('wrong registry')
        rules=[]
        for r in x['rules']:
            item=compile_rule(r['profile'],r['scope'],r['graph'],dict(r['costs']),r['evidence'])
            if item.action!=r['action'] or item.status!=r['status']:raise ValueError('rule mismatch')
            rules.append(item)
        return cls(rules)
