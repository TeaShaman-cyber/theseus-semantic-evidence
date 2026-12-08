"""Bounded latest-change journal; shared packed traversal, key and payload."""
from collections import OrderedDict
from struct import pack, unpack_from, iter_unpack
from journal import JournalCache

class CoalescedCache(JournalCache):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._write_history(0,())

    @property
    def floor(self):
        return unpack_from('<Q',self.history)[0]

    def _write_history(self,floor,records):
        self.history=pack('<QQ',floor,self.revision)+b''.join(
            pack('<IQ',u,r) for u,r in records)
        self.history_digest=self.digest(self.history)

    def _read_history(self):
        data=self.history
        if len(data)>=16 and (len(data)-16)%12==0 and self.digest(data)==self.history_digest:
            floor,rev=unpack_from('<QQ',data)
            records=list(iter_unpack('<IQ',data[16:]))
            if (floor<=rev==self.revision and len(records)<=self.limit
                and len({u for u,r in records})==len(records)
                and all(u<len(self.names) and floor<r<=rev for u,r in records)
                and all(a[1]<b[1] for a,b in zip(records,records[1:]))
                and (records[-1][1] if records else floor)==rev):
                return floor,records
        self.stats['journal_corrupt']+=1
        self.stats['invalidated']+=len(self.cache)
        self.cache.clear()
        self._write_history(self.revision,())
        return self.revision,[]

    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]==m:return
        floor,records=self._read_history()
        self.graph[u]=m;self.revision+=1
        history=OrderedDict(records)
        if u in history:
            del history[u];self.stats['coalesced']+=1
        history[u]=self.revision
        if len(history)>self.limit:
            _,floor=history.popitem(last=False)
            self.stats['history_evicted']+=1
        self._write_history(floor,history.items())

    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d);kb=pack('<I',s)+self.bytes(d)
        floor,records=self._read_history()
        entry=self.cache.get(key)
        if entry is not None:
            data,tag=entry
            if len(data)!=8+self.width or self.digest(kb+data)!=tag:
                self.stats['corrupt']+=1
            else:
                r=unpack_from('<Q',data)[0]
                seen=int.from_bytes(data[8:],'little')
                if r<floor:self.stats['rollover']+=1
                elif r>self.revision:self.stats['corrupt']+=1
                elif any(t>r and seen&(1<<u) for u,t in records):
                    self.stats['stale']+=1
                else:
                    self.stats['hits']+=1
                    if r!=self.revision:self._store(key,kb,seen)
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
            self._store(key,kb,seen)
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)

    def inject_journal(self):
        self.history=self.history[:-1]+bytes([self.history[-1]^1])
