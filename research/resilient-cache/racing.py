"""Bounded comparisons. A censored measurement is not a full cost."""
from dataclasses import dataclass,asdict
from time import perf_counter_ns
from feedback import Loop,Observation
from decision import ACTIONS

@dataclass(frozen=True)
class Probe:
    cost:int
    complete:bool
    queries:int

def run_probe(make,ops,want,limit,clock=perf_counter_ns):
    t=clock();c=make();cost=clock()-t;queries=0
    if cost>limit:return Probe(cost,False,0)
    for i,((kind,u,v),answer) in enumerate(zip(ops,want)):
        t=clock()
        if kind=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v)
        cost+=clock()-t
        assert got==answer
        queries+=kind=='query'
        if cost>limit and i+1<len(ops):return Probe(cost,False,queries)
    return Probe(cost,True,queries)

class RacingLoop(Loop):
    def review_bounded(self,probes):
        if not self.due or set(probes)!=set(ACTIONS)-{self.action}:
            raise ValueError('invalid review')
        o=self.observations[-1];limit=85*o['cost']//100
        for p in probes.values():
            if (type(p.cost) is not int or p.cost<=0 or type(p.complete) is not bool
                or type(p.queries) is not int or not 0<=p.queries<=o['queries']
                or (p.complete and p.queries!=o['queries'])
                or (not p.complete and p.cost<=limit)):
                raise ValueError('invalid bounded evidence')
        costs={self.action:o['cost']}|{a:p.cost for a,p in probes.items() if p.complete}
        winner=min(costs,key=lambda a:(costs[a],ACTIONS.index(a)))
        candidate=winner if winner!=self.action and costs[winner]<=limit else None
        record={'session':o['session'],'reason':self.reason,'version_before':self.version,
                'incumbent':self.action,'costs':costs,'probes':{a:asdict(p) for a,p in probes.items()},
                'cutoff_ns':limit,'candidate':candidate,'previous_candidate':self.pending}
        if candidate is not None and candidate==self.pending:
            self.action=candidate;self.version+=1;self.pending=None;self.baseline=[]
            record['disposition']='EXPERIMENTAL_SUPERSESSION'
        else:
            self.pending=candidate
            record['disposition']='CANDIDATE' if candidate else 'RETAIN'
            self.baseline=[Observation(**{k:o[k] for k in ('session','action','cost','queries','hits')})]
        self.bad=0;self.last_review=o['session'];self.due=False;self.state='OBSERVE'
        record.update(version_after=self.version,action_after=self.action)
        self.reviews.append(record)
