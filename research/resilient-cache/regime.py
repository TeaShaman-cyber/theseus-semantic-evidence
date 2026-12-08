"""Small bounded regime recognizer, offline evidence, no automatic promotion."""
from dataclasses import dataclass,asdict
from collections import defaultdict,Counter
from decision import ACTIONS,canonical
import json

class Sensor:
    def __init__(self,limit=32):
        self.limit=limit;self.queries=0;self.edits=0;self.deleted=0;self.keys=set()
    def observe(self,kind,u,v):
        if self.queries>=self.limit:return
        if kind=='edit':self.edits+=1
        else:
            self.queries+=1;self.deleted+=bool(v);self.keys.add((u,v))
    def key(self):
        if self.queries!=self.limit:return None
        def bucket(x):
            return 0 if 4*x<=self.limit else 2 if 4*x>=3*self.limit else 1
        # Fraction deleted, fraction distinct query keys, edits per query.
        return (bucket(self.deleted),bucket(len(self.keys)),
                0 if 8*self.edits<=self.limit else 2 if 4*self.edits>=self.limit else 1)

@dataclass(frozen=True)
class Case:
    ident:str
    seed:str
    key:tuple
    exact:dict
    lower:dict

def vote(c):
    # A complete candidate must beat every other measured exact or lower
    # bound by 15%. Censoring can exclude but never nominate an alternative.
    for a in ACTIONS:
        if a in c.exact and all(100*c.exact[a]<=85*(c.exact|c.lower)[b]
                              for b in ACTIONS if b!=a):
            return a
    return None

class Memory:
    def __init__(self,rows,scope,mode):
        self.rows=tuple(rows);self.scope=scope;self.mode=mode
        grouped=defaultdict(lambda:defaultdict(Counter))
        for c in rows:
            v=vote(c)
            if v:grouped[c.key][c.seed][v]+=1
        self.rules={}
        for key,seeds in grouped.items():
            values=set().union(*seeds.values())
            if mode=='strict':
                if len(seeds)>=2 and len(values)==1:self.rules[key]=next(iter(values))
            else:
                winners=Counter()
                for counts in seeds.values():
                    a,n=counts.most_common(1)[0]
                    if 3*n>=2*sum(counts.values()):winners[a]+=1
                for a,n in winners.items():
                    if n>=3 and 5*n>=4*len(seeds):self.rules[key]=a
    @classmethod
    def fit(cls,rows,scope,mode="strict"):
        rows=tuple(sorted(rows,key=lambda c:c.ident))
        if mode not in ("strict","consensus") or not scope or len({c.ident for c in rows})!=len(rows):raise ValueError('bad identity')
        for c in rows:
            if (not c.ident or not c.seed or len(c.key)!=3 or any(v not in (0,1,2) for v in c.key)
                or set(c.exact)&set(c.lower) or set(c.exact)|set(c.lower)!=set(ACTIONS)
                or any(type(v) is not int or v<=0 for v in (c.exact|c.lower).values())):
                raise ValueError('invalid evidence')
        return cls(rows,scope,mode)
    def choose(self,key,scope):
        if scope!=self.scope or key not in self.rules:return 'UNKNOWN','journal'
        return 'CANDIDATE',self.rules[key]
    def dumps(self):
        return canonical({'version':'regime-v1','authority':False,'scope':self.scope,'mode':self.mode,
            'rows':[asdict(c) for c in self.rows]})
    @classmethod
    def loads(cls,s):
        x=json.loads(s)
        if x['version']!='regime-v1' or x['authority'] is not False:raise ValueError('bad version')
        return cls.fit([Case(c['ident'],c['seed'],tuple(c['key']),c['exact'],c['lower']) for c in x['rows']],x['scope'],x['mode'])
