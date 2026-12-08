"""Research cache for finite mutable directed graphs, single-threaded.

All edge mutations pass through replace; fixed node universe and projection.
Checksum detects modeled accidental entry corruption, not arbitrary RAM faults.
"""
from collections import OrderedDict, Counter
from dataclasses import dataclass, replace
from hashlib import sha256
import json

@dataclass(frozen=True)
class Entry:
    result: frozenset
    dependencies: frozenset
    revision: int
    digest: str

def fingerprint(key, entry):
    source, deleted = key
    data = [source, sorted(deleted), sorted(entry.result),
            sorted(entry.dependencies), entry.revision]
    return sha256(json.dumps(data, separators=(',', ':')).encode()).hexdigest()

class ReachCache:
    def __init__(self, graph, capacity, mode='selective', integrity=True, retained=None):
        if type(capacity) is not int or capacity < 0 or mode not in ('global','selective'):
            raise ValueError('invalid cache configuration')
        self._graph = {u:frozenset(vs) for u,vs in graph.items()}
        if any(not isinstance(u,str) for u in self._graph):
            raise ValueError('vertices must be strings')
        if any(not vs <= self._graph.keys() for vs in self._graph.values()):
            raise ValueError('unknown vertex')
        self._retained = frozenset(self._graph if retained is None else retained)
        if not self._retained <= self._graph.keys():
            raise ValueError('unknown retained vertex')
        self.capacity=capacity
        self.mode=mode
        self.integrity=integrity
        self.revision=0
        self.stats=Counter()
        self._cache=OrderedDict()

    def keys(self):
        return tuple(self._cache)

    def _valid(self,key,entry):
        return not self.integrity or fingerprint(key,entry)==entry.digest

    def query(self, source, deleted=()):
        deleted=frozenset(deleted)
        if source not in self._retained or source in deleted or not deleted <= self._graph.keys():
            raise ValueError('invalid query')
        key=(source,deleted)
        entry=self._cache.get(key)
        if entry is not None:
            if self._valid(key,entry):
                self.stats['hits']+=1
                self._cache.move_to_end(key)
                return entry.result
            self.stats['corrupt']+=1
            del self._cache[key]
        self.stats['misses']+=1
        seen={source}; stack=[source]
        while stack:
            u=stack.pop()
            for v in self._graph[u]:
                if v not in seen and v not in deleted:
                    seen.add(v);stack.append(v)
        result=frozenset(seen & self._retained)
        if self.capacity:
            entry=Entry(result,frozenset(seen),self.revision,'')
            if self.integrity:
                entry=replace(entry,digest=fingerprint(key,entry))
            self._cache[key]=entry
            if len(self._cache)>self.capacity:
                self._cache.popitem(last=False)
                self.stats['evicted']+=1
        return result

    def replace(self, source, targets):
        targets=frozenset(targets)
        if source not in self._graph or not targets <= self._graph.keys():
            raise ValueError('invalid edge replacement')
        if self._graph[source]==targets:
            return
        self._graph[source]=targets
        self.revision+=1
        if self.mode=='global':
            self.stats['invalidated']+=len(self._cache)
            self._cache.clear()
        else:
            for key,entry in tuple(self._cache.items()):
                if not self._valid(key,entry):
                    self.stats['corrupt']+=1
                    del self._cache[key]
                elif source in entry.dependencies:
                    self.stats['invalidated']+=1
                    del self._cache[key]

    def inject(self, source, deleted, field):
        """Controlled fault injection only; not a public mutation contract."""
        key=(source,frozenset(deleted))
        entry=self._cache[key]
        if field=='payload':
            self._cache[key]=replace(entry,result=entry.result ^ {source})
        elif field=='dependency':
            self._cache[key]=replace(entry,dependencies=frozenset())
        elif field=='revision':
            self._cache[key]=replace(entry,revision=entry.revision+1)
        elif field=='digest':
            self._cache[key]=replace(entry,digest='invalid')
        else:
            raise ValueError('unknown fault')
