"""Research variants sharing JournalCache's packed graph and query path."""
from struct import pack_into, unpack_from
from journal import JournalCache

class EagerPacked(JournalCache):
    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]==m:return
        self.graph[u]=m;self.revision+=1
        for key,(data,tag) in tuple(self.cache.items()):
            s,d=key
            from struct import pack
            kb=pack('<I',s)+self.bytes(d)
            if len(data)!=8+self.width or self.digest(kb+data)!=tag:
                self.stats['corrupt']+=1;del self.cache[key];continue
            seen=int.from_bytes(data[8:],'little')
            if seen & (1<<u):
                self.stats['invalidated']+=1;del self.cache[key]
            else:self._store(key,kb,seen)
        self._write_journal(self.revision,b'')

class RevisionPacked(JournalCache):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.table=bytearray(8*len(self.names))
        self.table_digest=self.digest(self.table)
    def _check_table(self):
        if len(self.table)==8*len(self.names) and self.digest(self.table)==self.table_digest:
            return
        self.stats['table_corrupt']+=1
        self.stats['invalidated']+=len(self.cache)
        self.cache.clear()
        self.table=bytearray(8*len(self.names))
        self.table_digest=self.digest(self.table)
    def replace(self,source,targets):
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]==m:return
        self._check_table()
        self.graph[u]=m;self.revision+=1
        pack_into('<Q',self.table,8*u,self.revision)
        self.table_digest=self.digest(self.table)
    def _read_journal(self):
        # Base class query uses a contiguous journal. Here implement equivalent
        # validation separately without pretending the sparse table is a log.
        raise NotImplementedError
    def query(self,source,deleted=()):
        from struct import pack
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d);kb=pack('<I',s)+self.bytes(d)
        self._check_table()
        entry=self.cache.get(key)
        if entry is not None:
            data,tag=entry
            if len(data)!=8+self.width or self.digest(kb+data)!=tag:
                self.stats['corrupt']+=1
            else:
                r=unpack_from('<Q',data)[0]
                seen=int.from_bytes(data[8:],'little')
                if r>self.revision:self.stats['corrupt']+=1
                elif r!=self.revision and self.changed(seen,r):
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
    def changed(self,seen,r):
        while seen:
            bit=seen&-seen;seen^=bit
            if unpack_from('<Q',self.table,8*(bit.bit_length()-1))[0]>r:return True
        return False
    def inject_table(self):
        self.table[0]^=1
