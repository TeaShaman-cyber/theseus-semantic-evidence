"""Dormant history and bounded approximate economic admission."""
from array import array
from struct import pack,unpack_from
from admission import Admission

class Dormant(Admission):
    def replace(self,source,targets):
        if self.cache:
            return super().replace(source,targets)
        if source not in self.ids:raise ValueError('unknown node')
        u=self.ids[source];m=self.mask(targets)
        if self.graph[u]!=m:
            self.graph[u]=m;self.revision+=1
            self.stats['dormant_edits']+=1

    def query(self,source,deleted=()):
        if source not in self.ids:raise ValueError('unknown node')
        s=self.ids[source];d=self.mask(deleted)
        if not (self.retained>>s)&1 or (d>>s)&1:raise ValueError('invalid query')
        key=(s,d)
        if self.cache:
            data,floor=self._checked_bytes()
            entry=self.cache.get(key)
        else:
            entry=None
        if entry is not None:
            kb=pack('<I',s)+self.bytes(d)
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
            if not self.cache:
                self._write_history(self.revision,())
                self.stats['activations']+=1
            kb=pack('<I',s)+self.bytes(d)
            self._store(key,kb,seen)
            self.stats['admitted']+=1
            if len(self.cache)>self.capacity:
                self.cache.popitem(last=False);self.stats['evicted']+=1
        return self.result(seen)


class FingerprintAdmission(Dormant):
    def __init__(self,*args,slots=64,bits=64,**kwargs):
        super().__init__(*args,**kwargs)
        if type(slots) is not int or slots<1 or type(bits) is not int or not 1<=bits<=64:
            raise ValueError('bad fingerprint configuration')
        self.tags=array('Q',[0])*slots
        self.tag_mask=(1<<bits)-1

    def admit(self,key,work):
        h=hash(key)&self.tag_mask
        tag=h or 1
        i=h%len(self.tags)
        repeated=self.tags[i]==tag
        self.tags[i]=tag
        yes=repeated or (self.threshold is not None and work>=self.threshold)
        if not yes:self.stats['bypassed']+=1
        return yes
