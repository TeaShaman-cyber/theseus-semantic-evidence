"""Small cost-sensitive tree; fit offline, stdlib-only bounded inference."""
from dataclasses import dataclass
from decision import ACTIONS

@dataclass(frozen=True)
class Sample:
    ident:str
    group:str
    x:tuple
    costs:tuple

def decision_cost(row,action,loss):
    i=ACTIONS.index(action)
    if loss=='classification':
        return int(i!=min(range(len(ACTIONS)),key=lambda j:row.costs[j]))
    return row.costs[i]-min(row.costs)

def best(rows,loss):
    return min((sum(decision_cost(r,a,loss) for r in rows),i,a)
               for i,a in enumerate(ACTIONS))

def fit(rows,loss,depth=2,min_leaf=3):
    rows=tuple(sorted(rows,key=lambda r:r.ident))
    if (loss not in ('classification','cost') or not rows or depth<0 or min_leaf<1
        or len({r.ident for r in rows})!=len(rows)
        or any(len(r.x)!=len(rows[0].x) or not r.x or
               any(type(x) is not int for x in r.x) or
               len(r.costs)!=len(ACTIONS) or
               any(type(c) is not int or c<=0 for c in r.costs) for r in rows)):
        raise ValueError('invalid training rows')
    def build(rs,d):
        baseline,_,action=best(rs,loss)
        node={'action':action,'support':[r.ident for r in rs],
              'regret_ns':sum(decision_cost(r,action,'cost') for r in rs)}
        if not d or len(rs)<2*min_leaf:return node
        candidates=[]
        for i in range(len(rs[0].x)):
            for cut in sorted({r.x[i] for r in rs})[:-1]:
                a=tuple(r for r in rs if r.x[i]<=cut)
                b=tuple(r for r in rs if r.x[i]>cut)
                if min(len(a),len(b))<min_leaf:continue
                score=best(a,loss)[0]+best(b,loss)[0]
                candidates.append((score,i,cut,a,b))
        if not candidates:return node
        score,i,cut,a,b=min(candidates,key=lambda x:x[:3])
        if score>=baseline:return node
        node.update(feature=i,cut=cut,left=build(a,d-1),right=build(b,d-1))
        return node
    return {'loss':loss,'bounds':[[min(r.x[i] for r in rows),max(r.x[i] for r in rows)]
                                 for i in range(len(rows[0].x))],
            'root':build(rows,depth)}

def choose(tree,x):
    if (len(x)!=len(tree['bounds']) or any(type(v) is not int or not a<=v<=b
                                         for v,(a,b) in zip(x,tree['bounds']))):
        return 'UNKNOWN','direct'
    node=tree['root']
    while 'feature' in node:
        node=node['left'] if x[node['feature']]<=node['cut'] else node['right']
    return 'CANDIDATE',node['action']
