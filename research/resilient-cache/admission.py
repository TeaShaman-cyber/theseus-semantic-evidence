"""Experimental bounded admission on the existing checked packed cache."""
from collections import OrderedDict
from struct import pack,unpack_from
from compact import CompactHistory

class Admission(CompactHistory):
    def __init__(self,graph,capacity,limit,checksum='sha',retained=None,*,ghost=128,threshold=None):
        super().__init__(graph,capacity,limit,checksum,retained)
        if type(ghost) is not int or ghost<1 or (threshold is not None and (type(threshold) is not int or threshold<1)):
            raise ValueError('bad admission configuration')
        self.ghost=OrderedDict()
        self.ghost_limit=ghost
        self.threshold=threshold

    def admit(self,key,work):
        repeated=key in self.ghost
        self.ghost[key]=None
        self.ghost.move_to_end(key)
        if len(self.ghost)>self.ghost_limit:self.ghost.popitem(last=False)
        yes=repeated or (self.threshold is not None and work>=self.threshold)
        if not yes:self.stats['bypassed']+=1
        return yes

    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d);kb=pack('<I',s)+self.bytes(d)
        data,floor=self._checked_bytes()
        entry=self.cache.get(key)
        if entry is not None:
            payload,tag=entry
            if len(payload)!=8+self.width or self.digest(kb+payload)!=tag:
                self.stats['corrupt']+=1
            else:
                r=unpack_from('<Q',payload)[0]
                seen=int.from_bytes(payload[8:],'little')
                if r<floor:self.stats['rollover']+=1
                elif r>self.revision:self.stats['corrupt']+=1
                elif self._changed(data,seen,r):self.stats['stale']+=1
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
        if self.capacity and self.admit(key,seen.bit_count()):
            self._store(key,kb,seen)
            self.stats['admitted']+=1
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)

