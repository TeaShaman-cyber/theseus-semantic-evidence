"""Lazy exact freshness with bounded edit history; accidental byte faults only."""
from collections import Counter, OrderedDict
from hashlib import sha256
from struct import pack, unpack_from
from zlib import crc32

class JournalCache:
    def __init__(self, graph, capacity, limit=32, checksum='crc', retained=None):
        if type(capacity) is not int or capacity<0 or type(limit) is not int or limit<1 or checksum not in ('crc','sha'):
            raise ValueError('invalid configuration')
        self.names=tuple(sorted(graph))
        self.ids={u:i for i,u in enumerate(self.names)}
        self.width=max(1,(len(self.names)+7)//8)
        self.graph=[self.mask(graph[u]) for u in self.names]
        self.retained=self.mask(self.names if retained is None else retained)
        self.capacity=capacity;self.limit=limit;self.checksum=checksum
        self.revision=0;self.stats=Counter();self.cache=OrderedDict()
        self._write_journal(0,b'')

    def mask(self,names):
        m=0
        for u in names:
            if u not in self.ids:raise ValueError('unknown node')
            m|=1<<self.ids[u]
        return m

    def bytes(self,m):return m.to_bytes(self.width,'little')
    def digest(self,b):
        return crc32(b) if self.checksum=='crc' else sha256(b).digest()

    def _write_journal(self,base,body):
        self.journal=pack('<Q',base)+body
        self.journal_digest=self.digest(self.journal)

    def _read_journal(self):
        j=self.journal
        if len(j)>=8 and (len(j)-8)%4==0 and self.digest(j)==self.journal_digest:
            base=unpack_from('<Q',j)[0]
            count=(len(j)-8)//4
            if count<=self.limit and base+count==self.revision:
                return base,j[8:]
        self.stats['journal_corrupt']+=1
        self.stats['invalidated']+=len(self.cache)
        self.cache.clear()
        self._write_journal(self.revision,b'')
        return self.revision,b''

    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]==m:return
        base,body=self._read_journal()
        self.graph[u]=m;self.revision+=1
        body+=pack('<I',u)
        if len(body)>4*self.limit:base+=1;body=body[4:]
        self._write_journal(base,body)

    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d);keybytes=pack('<I',s)+self.bytes(d)
        base,body=self._read_journal()
        entry=self.cache.get(key)
        if entry is not None:
            data,tag=entry
            if len(data)!=8+self.width or self.digest(keybytes+data)!=tag:
                self.stats['corrupt']+=1
            else:
                r=unpack_from('<Q',data)[0]
                seen=int.from_bytes(data[8:],'little')
                if r<base:self.stats['rollover']+=1
                elif r>self.revision:self.stats['corrupt']+=1
                elif any(seen & (1<<unpack_from('<I',body,off)[0])
                         for off in range((r-base)*4,len(body),4)):
                    self.stats['stale']+=1
                else:
                    self.stats['hits']+=1
                    if r!=self.revision:self._store(key,keybytes,seen)
                    self.cache.move_to_end(key)
                    return self.result(seen)
            del self.cache[key]
        self.stats['misses']+=1
        seen=front=1<<s
        while front:
            bit=front&-front;front^=bit
            new=self.graph[bit.bit_length()-1]&~(seen|d)
            seen|=new;front|=new
        if self.capacity:
            self._store(key,keybytes,seen)
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)

    def _store(self,key,keybytes,seen):
        data=pack('<Q',self.revision)+self.bytes(seen)
        self.cache[key]=(data,self.digest(keybytes+data))

    def result(self,seen):
        seen&=self.retained;out=[]
        while seen:
            bit=seen&-seen;seen^=bit;out.append(self.names[bit.bit_length()-1])
        return frozenset(out)

    def inject(self,source,deleted,field):
        key=(self.ids[source],self.mask(deleted));data,tag=self.cache[key]
        if field=='revision':data=bytes([data[0]^1])+data[1:]
        elif field=='dependency':data=data[:8]+bytes([data[8]^1])+data[9:]
        elif field=='checksum':tag=None
        else:raise ValueError('unknown fault')
        self.cache[key]=(data,tag)

    def inject_journal(self):
        self.journal=self.journal[:-1]+bytes([self.journal[-1]^1])
