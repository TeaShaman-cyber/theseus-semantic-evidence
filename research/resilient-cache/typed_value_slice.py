"""Conservative value-only dependency slices on exact completed research captures.

Addresses and control path are fixed assumptions, not sliced. No execution
equivalence claim. The graph records raw IR dependencies, not architectural
event normalization, and does not infer a dependency from equal values.
"""
from slice_replay import run
from byte_origin import origins

def analyze_typed(ins,regs,words,limit=16):
    result=run(ins,regs,words,limit=limit)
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
