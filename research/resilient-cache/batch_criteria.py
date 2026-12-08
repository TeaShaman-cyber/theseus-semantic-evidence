"""Finite immutable reachability: carry criterion membership, not whole root answers."""
from collections import deque

def seeds(roots):
    marks={}
    for i,(_,ss) in enumerate(roots):
        for u in ss:marks[u]=marks.get(u,0)|(1<<i)
    return marks

def unpack(marks,n):
    out=[set() for _ in range(n)]
    for u,b in marks.items():
        while b:
            bit=b&-b;b^=bit;out[bit.bit_length()-1].add(u)
    return [frozenset(s) for s in out]

def delta(g,roots):
    marks=seeds(roots);pending=dict(marks);q=deque(marks)
    scans=pops=0
    while q:
        u=q.popleft();b=pending.pop(u);pops+=1
        for v in g[u]:
            scans+=1;new=b&~marks.get(v,0)
            if new:
                marks[v]=marks.get(v,0)|new
                if v not in pending:q.append(v);pending[v]=new
                else:pending[v]|=new
    return unpack(marks,len(roots)),dict(edge_scans=scans,pops=pops,marked=len(marks))

def condense(g,roots):
    # Kosaraju on the reachable union; iterative DFS avoids recursion limit.
    initial=seeds(roots);seen=set();finish=[];rev={}
    scanned=0
    for root in initial:
        if root in seen:continue
        seen.add(root);rev.setdefault(root,[])
        stack=[(root,iter(g[root]))]
        while stack:
            u,it=stack[-1]
            v=next(it,None)
            if v is None:
                finish.append(u);stack.pop();continue
            scanned+=1;rev.setdefault(v,[]).append(u)
            if v not in seen:
                seen.add(v);stack.append((v,iter(g[v])))
    component={};members=[]
    for root in reversed(finish):
        if root in component:continue
        cid=len(members);group=[];members.append(group)
        component[root]=cid;stack=[root]
        while stack:
            u=stack.pop();group.append(u)
            for v in rev[u]:
                scanned+=1
                if v not in component:component[v]=cid;stack.append(v)
    # Component IDs are topological in the original edge direction.
    labels=[0]*len(members)
    for u,b in initial.items():labels[component[u]]|=b
    for cid,group in enumerate(members):
        b=labels[cid]
        for u in group:
            for v in g[u]:
                scanned+=1;j=component[v]
                if j!=cid:
                    assert cid<j
                    labels[j]|=b
    marks={u:labels[cid] for u,cid in component.items()}
    return unpack(marks,len(roots)),dict(edge_scans=scanned,components=len(members),marked=len(marks))
