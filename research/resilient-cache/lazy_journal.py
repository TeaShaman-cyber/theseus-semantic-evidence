"""Research journal: demand-driven validation and optional repeat admission."""
from collections import OrderedDict
from struct import pack,unpack_from
from journal import JournalCache

class LazyJournal(JournalCache):
    def __init__(self,*args,ghost=0,hit_only=False,**kwargs):
        super().__init__(*args,**kwargs)
        if type(ghost) is not int or ghost<0 or type(hit_only) is not bool:
            raise ValueError('bad admission configuration')
        self.ghost=OrderedDict();self.ghost_limit=ghost;self.hit_only=hit_only

    def replace(self,source,targets):
        if self.cache:
            return super().replace(source,targets)
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]!=m:
            self.graph[u]=m;self.revision+=1
            self.stats['dormant_edits']+=1

    def admit(self,key):
        if not self.ghost_limit:return True
        repeated=key in self.ghost
        self.ghost[key]=None;self.ghost.move_to_end(key)
        if len(self.ghost)>self.ghost_limit:self.ghost.popitem(last=False)
        if not repeated:self.stats['bypassed']+=1
        return repeated

    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d);entry=self.cache.get(key)
        if self.cache and (entry is not None or not self.hit_only):
            base,body=self._read_journal()
            entry=self.cache.get(key) # validation may have cleared every entry
        if entry is not None:
            kb=pack('<I',s)+self.bytes(d)
            data,tag=entry
            if len(data)!=8+self.width or self.digest(kb+data)!=tag:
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
        if self.capacity and self.admit(key):
            if not self.cache:
                self._write_journal(self.revision,b'')
                self.stats['activations']+=1
            self._store(key,pack('<I',s)+self.bytes(d),seen)
            self.stats['admitted']+=1
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)
