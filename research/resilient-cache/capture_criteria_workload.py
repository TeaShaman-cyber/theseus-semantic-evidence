"""Export the previous byte-slice analysis workload, not invented requests."""
import sys,json,gzip,hashlib
from pathlib import Path
from ast import literal_eval

def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def main():
    source=Path(sys.argv[1]).resolve()
    sys.path.insert(0,str(source))
    sys.path.insert(0,str(source/'suppression'))
    from criteria_capture import analyze_path
    from slice_control import cases
    from test_epoch_replay import ins
    unique={};rows=[]
    for i,(name,regs,words) in enumerate(cases()):
        instr=ins(name)
        r=analyze_path(instr,regs,words)
        assert r['status']=='COMPLETE'
        # Preserve native report order and seed order, not a random sequence.
        for policy in ('value','full'):
            graph={u:sorted({v for label,vs in fields.items() if policy=='full' or label=='value' for v in vs})
                   for u,fields in r['graph'].items()}
            criteria=[[k,seeds,r['slices'][k][policy]] for k,seeds in r['criteria'].items()]
            payload={'graph':graph,'criteria':criteria}
            key=sha(canonical(payload));unique.setdefault(key,payload)
            rows.append(dict(case=i,instruction=name,policy=policy,regs=regs,words=words,
                             instruction_sha256=sha(canonical(instr)),payload=key))
    files=['suppression/criteria_capture.py','slice_control.py','test_epoch_replay.py','test_qualify.py','value_slice.py','slice_replay.py','byte_origin.py','epoch_replay.py','qualify_effects.py']
    data={'source_hashes':{f:sha((source/f).read_bytes()) for f in files},
          'raw_hashes':{f.name:sha(f.read_bytes()) for f in sorted((source/'raw').glob('*.json'))},
          'rows':rows,'payloads':unique}
    encoded=canonical(data)
    Path('capture_criteria.json.gz').write_bytes(gzip.compress(encoded,mtime=0))
    print('cases',len(rows),'unique payloads',len(unique),'criteria',sum(len(unique[r['payload']]['criteria']) for r in rows),
          'gzip bytes',Path('capture_criteria.json.gz').stat().st_size)
if __name__=='__main__':main()
