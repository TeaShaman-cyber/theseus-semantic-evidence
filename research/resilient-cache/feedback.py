"""Experimental, bounded DecisionOps feedback; no production authority."""
from dataclasses import dataclass,asdict
from decision import ACTIONS

@dataclass(frozen=True)
class Observation:
    session:int
    action:str
    cost:int
    queries:int
    hits:int

class Loop:
    def __init__(self,action,period=6,budget=8,drift=True):
        if action not in ACTIONS or period<1 or budget<0:raise ValueError('invalid configuration')
        self.action=action;self.period=period;self.budget=budget;self.drift=drift
        self.version=1;self.state='OBSERVE';self.pending=None;self.baseline=[]
        self.observations=[];self.reviews=[];self.bad=0;self.last_review=-1
        self.due=False;self.reason=None

    def observe(self,o):
        if (self.due or o.session!=len(self.observations) or o.action!=self.action
            or any(type(v) is not int for v in (o.cost,o.queries,o.hits))
            or o.cost<=0 or o.queries<=0 or not 0<=o.hits<=o.queries):
            raise ValueError('invalid observation')
        self.observations.append(asdict(o)|{'version':self.version})
        if len(self.baseline)<2:self.baseline.append(o)
        else:
            a,b=self.baseline
            # Fixed-sized baseline; rational ratios, no floating point thresholds.
            old_cost=a.cost+b.cost;old_q=a.queries+b.queries
            old_hits=a.hits+b.hits
            shift=(2*o.cost*old_q>3*old_cost*o.queries or
                   3*o.cost*old_q<2*old_cost*o.queries)
            hit_shift=(o.action!='direct' and
                       4*abs(o.hits*old_q-old_hits*o.queries)>=old_q*o.queries)
            self.bad=self.bad+1 if self.drift and (shift or hit_shift) else 0
        self.reason=('confirmation' if self.pending else
                     'drift' if self.bad>=2 else
                     'periodic' if o.session-self.last_review>=self.period else None)
        if self.reason and len(self.reviews)>=self.budget:
            self.state='BUDGET_EXHAUSTED';return False
        self.due=self.reason is not None
        self.state='REVIEW_REQUIRED' if self.due else 'OBSERVE'
        return self.due

    def review(self,costs):
        if not self.due or set(costs)!=set(ACTIONS) or any(type(v) is not int or v<=0 for v in costs.values()):
            raise ValueError('invalid review')
        o=self.observations[-1]
        if costs[self.action]!=o['cost']:raise ValueError('incumbent cost not observed')
        winner=min(ACTIONS,key=lambda a:costs[a])
        candidate=winner if winner!=self.action and 100*costs[winner]<=85*costs[self.action] else None
        record={'session':o['session'],'reason':self.reason,'version_before':self.version,
                'incumbent':self.action,'costs':dict(costs),'candidate':candidate,'previous_candidate':self.pending}
        if candidate is not None and candidate==self.pending:
            self.action=candidate;self.version+=1;self.pending=None
            self.baseline=[];record['disposition']='EXPERIMENTAL_SUPERSESSION'
        else:
            self.pending=candidate;record['disposition']='CANDIDATE' if candidate else 'RETAIN'
            self.baseline=[Observation(**{k:o[k] for k in ('session','action','cost','queries','hits')})]
        self.bad=0;self.last_review=o['session'];self.due=False;self.state='OBSERVE'
        record.update(version_after=self.version,action_after=self.action)
        self.reviews.append(record)
