"""Count shared visited vertices of actual criterion closures, not speedup."""
import gzip,json,sys
from collections import Counter,defaultdict
from pathlib import Path
from practical_criteria import oracle,rea_case

def summary(g,roots):
    closures=[oracle(g,ss) for _,ss in roots]
    total=sum(map(len,closures));union=len(set().union(*closures))
    return dict(visited_sum=total,union=union,revisited=total-union,criteria=len(closures))

def main():
    data=json.loads(gzip.decompress(Path('capture_criteria.json.gz').read_bytes()))
    groups=defaultdict(Counter);decoded={}
    for row in data['rows']:
        k=row['payload']
        if k not in decoded:
            p=data['payloads'][k]
            g={u:set(vs) for u,vs in p['graph'].items()}
            decoded[k]=summary(g,[(name,ss) for name,ss,_ in p['criteria']])
        groups[row['instruction']+':'+row['policy']].update(decoded[k])
    out={k:dict(v) for k,v in groups.items()}
    if len(sys.argv)>1:
        name,g,roots,_=rea_case(sys.argv[1])
        out[name]=summary(g,roots)
    Path('practical_overlap_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
