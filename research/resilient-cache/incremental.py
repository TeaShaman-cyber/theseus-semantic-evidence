"""Append-only evidence archive + incremental sufficient statistics for fixed rule."""
from collections import Counter
from dataclasses import asdict
import json
from decision import ACTIONS,canonical
from regime import Case,Memory,vote

def majority(counts):
    if not counts:return None
    a=max(ACTIONS,key=lambda a:counts[a])
    return a if 3*counts[a]>=2*sum(counts.values()) else None

class Incremental:
    def __init__(self,scope):
        if not isinstance(scope,str) or not scope:raise ValueError('bad scope')
        self.scope=scope
        self.events={}
        self.by_seed={}
        self.seed_count=Counter()
        self.totals={}
        self.majorities={}
        self._rules={'strict':{},'consensus':{}}

    def add(self,c,scope):
        if scope!=self.scope:raise ValueError('scope mismatch')
        # Reuse the existing single-case validator. Never rescan historical cases.
        Memory.fit([c],scope)
        data=canonical(asdict(c))
        if c.ident in self.events:
            if self.events[c.ident]!=data:raise ValueError('conflicting evidence identity')
            return False
        v=vote(c)
        self.events[c.ident]=data
        if v is None:return True
        key=c.key
        pair=(key,c.seed)
        if pair not in self.by_seed:
            self.by_seed[pair]=Counter()
            self.seed_count[key]+=1
        counts=self.by_seed[pair]
        prev=majority(counts)
        counts[v]+=1
        nxt=majority(counts)
        total=self.totals.setdefault(key,Counter())
        total[v]+=1
        winners=self.majorities.setdefault(key,Counter())
        if prev is not None:winners[prev]-=1
        if nxt is not None:winners[nxt]+=1
        for rules in self._rules.values():rules.pop(key,None)
        n=self.seed_count[key]
        if n>=2 and len(total)==1:self._rules['strict'][key]=v
        for a in ACTIONS:
            if winners[a]>=3 and 5*winners[a]>=4*n:
                self._rules['consensus'][key]=a
        return True

    def rules(self,mode):
        return dict(self._rules[mode])

    def choose(self,key,scope,mode):
        if scope!=self.scope or key not in self._rules[mode]:return 'UNKNOWN','journal'
        return 'CANDIDATE',self._rules[mode][key]

    def dumps(self):
        return canonical({'version':'incremental-v1','authority':False,'scope':self.scope,
                          'events':[json.loads(v) for _,v in sorted(self.events.items())]})

    @classmethod
    def loads(cls,s,scope):
        x=json.loads(s)
        if x['version']!='incremental-v1' or x['authority'] is not False or x['scope']!=scope:
            raise ValueError('bad evidence archive')
        a=cls(scope)
        for c in x['events']:
            if not a.add(Case(c['ident'],c['seed'],tuple(c['key']),c['exact'],c['lower']),scope):
                raise ValueError('duplicate archived identity')
        return a
