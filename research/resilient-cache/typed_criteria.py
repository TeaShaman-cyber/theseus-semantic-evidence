"""Research sidecar: separate value, address, and executed guard edges.

Conservative dependencies conditional on this observed replay; no untaken-path
analysis, counterfactual execution equivalence or minimal-influence claim.
"""
from typed_value_slice import analyze_typed
from slice_replay import run

def analyze_path(ins,regs,words,limit=16,*,repeat_replay=False):
    v,r=analyze_typed(ins,regs,words,limit)
    if repeat_replay:r=run(ins,regs,words,limit)
    out={'status':r['status'],'raw':r['raw'],'slices':{},'graph':{},'criteria':{}}
    if r['status']!='COMPLETE':return out
    assert {k:x for k,x in r.items() if k!='executed'}==v['concrete']
    value=v['graph']
    address={};control={};extra={}
    storage={('register',n[1]):n for n in value if n[0]=='register'}
    ids={(e['occurrence'],e['op_index']):k for k,e in enumerate(r['raw'])}
    guards=[];old=-1
    def read(x):
        if x['space']=='const':return set()
        return {storage[x['space'],int(x['offset'],16)+j] for j in range(x['size'])}
    def write(x,nodes):
        for j,n in enumerate(nodes):storage[x['space'],int(x['offset'],16)+j]=n
    for occ,j in r['executed']:
        if occ!=old:
            storage={k:n for k,n in storage.items() if k[0]!='unique'}
            old=occ
        o=ins['ops'][j];c=o['code'];vs=o['inputs'];result=o.get('output')
        if c=='CBRANCH':
            n=('guard',occ,j);extra[n]=read(vs[1])
            control[n]=set(guards[-1:])
            guards.append(n)
            continue
        if c=='BRANCH':continue
        if c in ('LOAD','STORE'):
            k=ids[occ,j];e=r['raw'][k]
            a=('address',k);extra[a]=read(vs[1])
            control[a]=set(guards[-1:])
            nodes=[('read' if c=='LOAD' else 'write',k,b) for b in range(e['width'])]
            for n in nodes:address[n]={a}
        else:nodes=[('op',occ,j,b) for b in range(result['size'])]
        for n in nodes:
            assert n in value
            control[n]=set(guards[-1:])
        if result is not None:write(result,nodes)
    all_nodes=set(value)|set(extra)
    assert all(p in all_nodes for g in (value,extra,address,control) for ps in g.values() for p in ps)
    def closure(seeds,full):
        pending=list(seeds);seen=set()
        while pending:
            n=pending.pop()
            if n in seen:continue
            seen.add(n)
            pending.extend(value.get(n,set())-seen)
            if full:pending.extend((extra.get(n,set())|address.get(n,set())|control.get(n,set()))-seen)
        return {'reads':sorted({n[1] for n in seen if n[0]=='read'}),
                'writes':sorted({n[1] for n in seen if n[0]=='write'}),
                'initial_bytes':sorted(n[1] for n in seen if n[0]=='initial'),
                'register_bytes':sorted(n[1] for n in seen if n[0]=='register'),
                'guards':sorted([n[1],n[2]] for n in seen if n[0]=='guard'),
                'addresses':sorted(n[1] for n in seen if n[0]=='address'),
                'nodes':len(seen)}
    def record(key,seeds):
        seeds=list(seeds)
        out['criteria'][key]=[str(n) for n in seeds]
        out['slices'][key]={'value':closure(seeds,False),'full':closure(seeds,True)}
        if key in v['slices']:
            assert all(out['slices'][key]['value'][k]==x for k,x in v['slices'][key].items())
    for k,e in enumerate(r['raw']):
        record(f'event:{k}',(('read' if e['kind']=='R' else 'write',k,b) for b in range(e['width'])))
    record('eax',(storage['register',j] for j in range(4)))
    for f in (0x200,0x20b,0x207,0x206,0x202):record(f'flag:{f:x}',[storage['register',f]])
    record('termination',guards[-1:])
    out['graph']={str(n):{'value':[str(p) for p in sorted(value.get(n,set()))],
                         'address':[str(p) for p in sorted(address.get(n,set()))],
                         'guard_control':[str(p) for p in sorted(control.get(n,set()))],
                         'address_or_guard_input':[str(p) for p in sorted(extra.get(n,set()))]} for n in sorted(all_nodes)}
    return out
