"""Checked immutable history bytes, without materializing a map on each edit."""
from struct import pack, unpack_from
from journal import JournalCache
from coalesced import CoalescedCache

class CompactHistory(CoalescedCache):
    def _checked_bytes(self):
        data=self.history
        if (len(data)>=16 and (len(data)-16)%12==0
            and len(data)<=16+12*self.limit
            and self.digest(data)==self.history_digest):
            floor,rev=unpack_from('<QQ',data)
            latest=unpack_from('<Q',data,len(data)-8)[0] if len(data)>16 else floor
            if floor<=rev==self.revision==latest:
                return data,floor
        self.stats['journal_corrupt']+=1
        self.stats['invalidated']+=len(self.cache)
        self.cache.clear()
        self._write_history(self.revision,())
        return self.history,self.revision

    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]==m:return
        data,floor=self._checked_bytes()
        for off in range(len(data)-12,15,-12):
            if unpack_from('<I',data,off)[0]==u:
                data=data[:off]+data[off+12:]
                self.stats['coalesced']+=1
                break
        if len(data)==16+12*self.limit:
            floor=unpack_from('<Q',data,20)[0]
            data=data[:16]+data[28:]
            self.stats['history_evicted']+=1
        self.graph[u]=m;self.revision+=1
        self.history=pack('<QQ',floor,self.revision)+data[16:]+pack('<IQ',u,self.revision)
        self.history_digest=self.digest(self.history)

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
        if self.capacity:
            self._store(key,kb,seen)
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)

    @staticmethod
    def _changed(data,seen,r):
        for off in range(len(data)-12,15,-12):
            u,t=unpack_from('<IQ',data,off)
            if t<=r:break
            if seen&(1<<u):return True
        return False

class PackedDirect(JournalCache):
    """Same bitset adjacency/traversal, no cache or history work."""
    def __init__(self,graph,retained=None):
        super().__init__(graph,0,1,'sha',retained)
    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        self.graph[self.ids[source]]=self.mask(targets)
    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        self.stats['misses']+=1
        seen=front=1<<s
        while front:
            bit=front&-front;front^=bit
            new=self.graph[bit.bit_length()-1]&~(seen|d)
            seen|=new;front|=new
        return self.result(seen)
