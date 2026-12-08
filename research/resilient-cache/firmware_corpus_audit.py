"""Private EC artifact audit: aggregate counts only, no firmware export."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from collections import Counter
from random import Random
from practical_criteria import oracle, measure
from practical_overlap import summary
from theseus_semantic_evidence.cfg import verify_capture

E490_TARGET='7bf4af3ce2ad9b99280cefe07e35ef60781055bf66fd1e82f7448aabcad8e3c7'
def sql(db,q):
    return json.loads(subprocess.check_output(['duckdb','-readonly','-json',str(db),'-c',q]))
def warehouse(root):
    r={}
    for path,tables in [
        ('r17/firmware.duckdb',('instructions','pcode_ops','edges')),
        ('r17-graph/graph.duckdb',('graph_nodes','graph_edges','graph_roots')),
        ('r17-transfer/transfer.duckdb',('transfer_scenarios','transfer_states','transfer_memory','transfer_boundaries'))]:
        r.update({t:sql(root/path,'select count(*) as n from '+t)[0]['n'] for t in tables})
    db=root/'r17-graph/graph.duckdb'
    r['edge_classes']=sql(db,'select kind,status,count(*) as n from graph_edges group by kind,status order by kind,status')
    r['membership']=sql(db,'select count(*) as memberships,count(distinct (root,pc)) as distinct_pairs,count(distinct pc) as distinct_members,count(distinct root) as roots from graph_membership')[0]
    r['shared']=sql(db,'select count(*) as shared_nodes,sum(n) as shared_memberships from (select pc,count(distinct root) as n from graph_membership group by pc having n>1)')[0]
    return r
def e490(root):
    items=[];c=Counter();overlap=Counter();codes=Counter()
    for f in sorted(root.glob('*.packet.json')):
        raw=f.read_bytes();x=json.loads(raw)
        assert x['target_sha256']==E490_TARGET and x['language']=='NDS32:LE:32:default'
        # This verifies structure, not independent capture-byte integrity.
        identity={k:x[k] for k in ('capture','target_sha256','language','compiler','procedure')}
        p=verify_capture(raw,{'sha256':hashlib.sha256(raw).hexdigest(),'identity':identity})
        ops=[op for b in p['blocks'] for op in b['ops']]
        g={op['id']:set() for op in ops}
        unresolved=[]
        for op in ops:
            for i,v in enumerate(op['inputs']):
                if 'def' in v:g[op['id']].add(v['def'])
                elif v['space']=='unique' and 'param' not in v:
                    marker='unresolved:'+op['id']+':'+str(i)
                    g[marker]=set();g[op['id']].add(marker);unresolved.append(marker)
        roots=[(op['code'],[op['id']]) for op in ops
               if op['code'] in ('RETURN','CBRANCH','LOAD','STORE','CALL','CALLIND','BRANCHIND','CALLOTHER')]
        want=[oracle(g,ss) for _,ss in roots]
        items.append((g,roots,want))
        c.update(packets=1,blocks=len(p['blocks']),operations=len(ops),
                 unresolved_unique_markers=len(unresolved),
                 criteria_reaching_marker=sum(any(u.startswith('unresolved:') for u in w) for w in want))
        codes.update(k for k,_ in roots)
        overlap.update(summary(g,roots))
    assert items
    return dict(inventory=dict(c),criteria_by_opcode=dict(codes),overlap=dict(overlap),
                measured=measure('e490-nds32-explicit-def-use',items,Random(15963)))
def main():
    root=Path(sys.argv[1]);packets=Path(sys.argv[2])
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    result=dict(l14=warehouse(root),e490=e490(packets))
    Path('firmware_corpus_audit_result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v if k=='l14' else {a:b for a,b in v.items() if a!='measured'} for k,v in result.items()},indent=2))
if __name__=='__main__':main()
