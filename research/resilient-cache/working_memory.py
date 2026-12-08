"""Private sequential working memory; explicit immutable snapshot boundary."""
from theseus_semantic_evidence.memory import ByteMemory

class WorkingMemory:
    __slots__=('_scope','_endian','_spaces','_known')
    def __init__(self,initial):
        if type(initial) is not ByteMemory:raise TypeError('validated snapshot required')
        self._scope=initial.scope;self._endian=initial.endian
        self._spaces=initial.spaces;self._known=dict(initial.known)

    def _range(self,space,address,width):
        spec=self._spaces.get(space)
        if spec is None or not spec.contains_byte_range(address,width):raise ValueError('address range')

    def read(self,space,address,width):
        self._range(space,address,width)
        return tuple(self._known.get((space,address+i)) for i in range(width))

    def read_int(self,space,address,width):
        data=self.read(space,address,width)
        if None in data:return None
        return int.from_bytes(bytes(data),self._endian)

    def write(self,space,address,payload):
        self._range(space,address,len(payload))
        if any(v is not None and (type(v) is not int or not 0<=v<=255) for v in payload):
            raise ValueError('byte')
        for i,v in enumerate(payload):
            k=(space,address+i)
            if v is None:self._known.pop(k,None)
            else:self._known[k]=v
        return self

    def write_int(self,space,address,width,value):
        self._range(space,address,width)
        if value is None:return self.write(space,address,(None,)*width)
        if type(value) is not int or value<0 or value.bit_length()>8*width:
            raise ValueError('integer value')
        return self.write(space,address,tuple(value.to_bytes(width,self._endian)))

    def snapshot(self):
        return ByteMemory(self._scope,self._endian,self._spaces,self._known)
