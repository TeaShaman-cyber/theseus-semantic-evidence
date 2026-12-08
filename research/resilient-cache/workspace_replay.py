"""Bounded research replay of exact owned arithmetic/string instruction captures."""
from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from working_memory import WorkingMemory
from hashlib import sha256
import json

class Stop(Exception): pass
# Separate trusted capture boundary for this pilot. No generic decoder.
def digest(i):
    return sha256(json.dumps(i,sort_keys=True,separators=(',',':')).encode()).hexdigest()
PINNED={'b59e787e32bc9a70a5754cd3d69f2e48ad5519b3f7cc22b120e63a0de684101a': 'add-src', '24f90ccdbd1ae456f9578646b8baf650e3e336cccc4d5890faa264ab27e8cdaf': 'sub-src', 'de4ea3ac0968b52d4ed66961d258ba5595c1867c2a51ed952bc365a921edae35': 'add-dst', '3bd72418a3af280337f5bec36aaabd0afb8e6ff763725536345822451bed4cde': 'sub-dst', 'f84da2f4e4db232577af208add500fe36dec3ae8dd1a691b9d1d543f212d4efb': 'inc', '37aa3c4cf9b728cdb1efe996bbae96a35516e7e38519f344193894a51ac2a834': 'cmps', '8085efaed19e69f8075087bea2517c24d1a922e6933a5685764c73007f73fb50': 'movs', 'de7758b182ed828472698492f9f78bc81f9acc6449c8f7b11b35b951835633e0': 'rep-movs'}
# Digests derived from receipt-verified original and repeated captures.

def run(ins,regs,words,limit=16,*,workspace=False):
    name=PINNED.get(digest(ins))
    mem=ByteMemory('owned synthetic instruction model','little',
        {s:AddressSpaceSpec(64,1) for s in ('register','unique','ram')},{})
    if workspace:mem=WorkingMemory(mem)
    events=[];executed=[];epoch=0;iteration=0;steps=0
    def put(s,a,w,v):
        nonlocal mem
        mem=mem.write_int(s,a,w,v%(1<<(8*w)))
    def get(s,a,w):
        v=mem.read_int(s,a,w)
        if v is None:raise Stop('UNKNOWN_READ')
        return v
    def read(v):
        s=v['space'];a=int(v['offset'],16);w=v['size']
        if s=='const':return a%(1<<(8*w))
        if s not in ('register','unique'):raise Stop('UNSUPPORTED_SPACE')
        return get(s,a,w)
    def write(v,x):
        if v['space'] not in ('register','unique'):raise Stop('UNSUPPORTED_SPACE')
        put(v['space'],int(v['offset'],16),v['size'],x)
    def result(status):
        return {'status':status,'raw':events,'executed':executed,'epochs':epoch,'iterations':iteration,'steps':steps,
          'eax':mem.read_int('register',0,4),'rdi':mem.read_int('register',0x38,8),
          'rsi':mem.read_int('register',0x30,8),'rcx':mem.read_int('register',8,8),
          'flags':{f:mem.read_int('register',f,1) for f in (0x200,0x20b,0x207,0x206,0x202)},
          'words':{a:mem.read_int('ram',a,4) for a in words}}
    def signed(x,w):
        n=8*w;return x-(1<<n) if x&(1<<(n-1)) else x
    for a in (0,0x38,0x30,8):put('register',a,8,regs.get(a,0))
    for a in (0x200,0x20b,0x207,0x206,0x202,0x20a):put('register',a,1,regs.get(a,1 if a==0x200 else 0))
    for a,v in words.items():put('ram',a,4,v)
    if name is None:return result('UNQUALIFIED_CAPTURE')
    if limit<1:return result('STEP_LIMIT')
    if regs.get(0x20a,0) not in (0,1):return result('UNKNOWN_DF')
    start=int(ins['address'],16);end=start+len(bytes.fromhex(ins['bytes']))
    try:
        while True:
            if steps==limit:raise Stop('STEP_LIMIT')
            steps+=1
            again=False
            for j,o in enumerate(ins['ops']):
                c=o['code'];vs=o['inputs'];out=o.get('output')
                executed.append((iteration,j))
                if c in ('CBRANCH','BRANCH'):
                    if name!='rep-movs' or vs[0]['space']!='ram':raise Stop('CONTROL_BOUNDARY')
                    if c=='CBRANCH' and read(vs[1])==0:continue
                    target=int(vs[0]['offset'],16)
                    if target==end:return result('COMPLETE')
                    if target==start:again=True;break
                    raise Stop('UNKNOWN_TARGET')
                a=[read(v) for v in vs];w=out['size'] if out else None
                if c in ('LOAD','STORE'):
                    if vs[0]['space']!='const' or a[0]!=0x1b1:raise Stop('UNSUPPORTED_SPACE')
                    addr=a[1];width=w if c=='LOAD' else vs[2]['size']
                    if width!=4:raise Stop('UNSUPPORTED_WIDTH')
                    if c=='LOAD':
                        v=get('ram',addr,width);write(out,v)
                    else:
                        # Keep the pilot inside caller-declared word addresses.
                        if addr not in words:raise Stop('ADDRESS_BOUNDARY')
                        v=a[2];put('ram',addr,width,v)
                    role='memory'
                    if name in ('cmps','movs','rep-movs'):
                        role={'22e00':'dst','21600':'src'}.get(vs[1]['offset'])
                        if role is None:raise Stop('OPERAND_BOUNDARY')
                    events.append({'occurrence':iteration,'op_index':j,'kind':'R' if c=='LOAD' else 'W','operand':role,'address':addr,'width':width,'epoch':epoch,'value':v})
                    if c=='STORE':epoch+=1
                    continue
                if c in ('COPY','INT_ZEXT'):v=a[0]
                elif c=='INT_ADD':v=a[0]+a[1]
                elif c=='INT_SUB':v=a[0]-a[1]
                elif c=='INT_MULT':v=a[0]*a[1]
                elif c=='INT_AND':v=a[0]&a[1]
                elif c=='INT_EQUAL':v=int(a[0]==a[1])
                elif c=='INT_LESS':v=int(a[0]<a[1])
                elif c=='INT_SLESS':v=int(signed(a[0],vs[0]['size'])<signed(a[1],vs[1]['size']))
                elif c=='INT_CARRY':v=int(a[0]+a[1]>=1<<(8*vs[0]['size']))
                elif c in ('INT_SCARRY','INT_SBORROW'):
                    n=8*vs[0]['size'];s,t=(signed(x,vs[0]['size']) for x in a)
                    z=s+t if c=='INT_SCARRY' else s-t
                    v=int(not -(1<<(n-1))<=z<(1<<(n-1)))
                elif c=='POPCOUNT':v=a[0].bit_count()
                else:raise Stop('UNSUPPORTED_OP')
                write(out,v)
            iteration+=1
            if not again:return result('COMPLETE')
    except Stop as e:return result(str(e))
