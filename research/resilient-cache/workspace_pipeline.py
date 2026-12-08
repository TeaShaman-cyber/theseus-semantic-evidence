"""Conservative value-only dependency slices on exact completed research captures.

Addresses and control path are fixed assumptions, not sliced. No execution
equivalence claim. The graph records raw IR dependencies, not architectural
event normalization, and does not infer a dependency from equal values.
"""
from workspace_replay import run
from byte_origin import origins

def analyze_typed(ins,regs,words,limit=16,*,workspace=False):
    result=run(ins,regs,words,limit=limit,workspace=workspace)
    output={'status':result['status'],'raw':result['raw'],'slices':{},'graph':{}}
    if result['status']!='COMPLETE':
        return output,result
    initial={a+j:b for a,v in words.items() for j,b in enumerate(v.to_bytes(4,'little'))}
    raw=result['raw']
    origin=origins(initial,raw)
    sources={x['event']:x['sources'] for x in origin['reads']}
    ids={(e['occurrence'],e['op_index']):k for k,e in enumerate(raw)}
    assert len(ids)==len(raw)
    storage={}
    graph={}
    # Nodes: register and initial-memory roots, and one node per output byte.
    # Initial register defaults are the same as the concrete interpreter.
    for a,w in [(0,8),(0x38,8),(0x30,8),(8,8),*((f,1) for f in (0x200,0x20b,0x207,0x206,0x202,0x20a))]:
        for j in range(w):
            n=('register',a+j)
            graph[n]=set()
            storage['register',a+j]={n}
    def read(v):
        s=v['space'];a=int(v['offset'],16)
        if s=='const':return [set() for _ in range(v['size'])]
        return [storage[s,a+j] for j in range(v['size'])]
    def write(v,parts):
        assert len(parts)==v['size']
        s=v['space'];a=int(v['offset'],16)
        for j,x in enumerate(parts):storage[s,a+j]=x
    def node(n,parents):
        assert n not in graph
        assert all(p in graph for p in parents)
        graph[n]=set(parents)
        return {n}
    def union(parts):
        return set().union(*parts)
    old=-1
    for occ,j in result['executed']:
        if occ!=old:
            # Temporaries must be defined in this occurrence; do not rely on
            # stale unique bytes from another iteration.
            storage={k:v for k,v in storage.items() if k[0]!='unique'}
            old=occ
        o=ins['ops'][j];c=o['code'];vs=o['inputs'];out=o.get('output')
        if c in ('CBRANCH','BRANCH'):continue
        if c=='LOAD':
            k=ids[occ,j];e=raw[k]
            parts=[]
            for b,source in enumerate(sources[k]):
                address=e['address']+b
                if source=='INITIAL':
                    p=('initial',address)
                    graph.setdefault(p,set())
                else:
                    p=('write',source,address-raw[source]['address'])
                parts.append(node(('read',k,b),{p}))
            write(out,parts)
        elif c=='STORE':
            k=ids[occ,j];parts=read(vs[2])
            for b,p in enumerate(parts):node(('write',k,b),p)
        else:
            assert out is not None
            args=[read(v) for v in vs]
            if c=='COPY':
                parts=args[0]
            elif c=='INT_ZEXT':
                parts=args[0]+[set() for _ in range(out['size']-len(args[0]))]
            elif c in ('INT_ADD','INT_SUB','INT_MULT','INT_AND','INT_EQUAL','INT_LESS','INT_SLESS','INT_CARRY','INT_SCARRY','INT_SBORROW','POPCOUNT'):
                # Sound structural overapproximation, not minimal bit influence.
                parts=[union([p for arg in args for p in arg]) for _ in range(out['size'])]
            else:raise ValueError('unsupported value-flow opcode '+c)
            write(out,[node(('op',occ,j,b),p) for b,p in enumerate(parts)])
    def closure(seeds):
        pending=list(seeds);seen=set()
        while pending:
            n=pending.pop()
            if n in seen:continue
            seen.add(n);pending.extend(graph[n]-seen)
        return {'reads':sorted({n[1] for n in seen if n[0]=='read'}),
                'writes':sorted({n[1] for n in seen if n[0]=='write'}),
                'initial_bytes':sorted(n[1] for n in seen if n[0]=='initial'),
                'register_bytes':sorted(n[1] for n in seen if n[0]=='register'),
                'nodes':len(seen)}
    for k,e in enumerate(raw):
        kind='read' if e['kind']=='R' else 'write'
        output['slices'][f'event:{k}']=closure((kind,k,b) for b in range(e['width']))
    output['slices']['eax']=closure(union(storage['register',j] for j in range(4)))
    for f in (0x200,0x20b,0x207,0x206,0x202):
        output['slices'][f'flag:{f:x}']=closure(storage['register',f])
    output['graph']=graph
    output['concrete']={k:v for k,v in result.items() if k!='executed'}
    return output,result

def analyze_path(ins,regs,words,limit=16,*,workspace=False,repeat_replay=False):
    v,r=analyze_typed(ins,regs,words,limit,workspace=workspace)
    if repeat_replay:r=run(ins,regs,words,limit,workspace=workspace)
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
