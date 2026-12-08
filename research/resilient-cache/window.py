"""Bounded incremental signature over the last N completed queries."""
from collections import Counter,deque

class Window:
    def __init__(self,width=32):
        if type(width) is not int or width<1:raise ValueError('bad window')
        self.width=width;self.rows=deque();self.keys=Counter()
        self.pending=0;self.gaps=0;self.deleted=0;self.result_sum=0
    def edit(self):
        self.pending+=1
    def query(self,u,d,size):
        key=(u,d);gap=self.pending;self.pending=0
        if len(self.rows)==self.width:
            old,n,g=self.rows.popleft()
            self.keys[old]-=1
            if not self.keys[old]:del self.keys[old]
            self.deleted-=bool(old[1]);self.result_sum-=n;self.gaps-=g
        self.rows.append((key,size,gap));self.keys[key]+=1
        self.deleted+=bool(d);self.result_sum+=size;self.gaps+=gap
    def key(self):
        if len(self.rows)!=self.width:return None
        n=self.width
        def bucket(x):return 0 if 4*x<=n else 2 if 4*x>=3*n else 1
        # Edits before the oldest query are outside this window.
        e=self.gaps-self.rows[0][2]
        return (bucket(self.deleted),bucket(len(self.keys)),0 if 8*e<=n else 2 if 4*e>=n else 1)

def decision(status,action,result_sum,ceiling):
    if status!='CANDIDATE' or action!='direct':return 'journal'
    if ceiling is not None and result_sum>ceiling:return 'journal'
    return 'direct'
