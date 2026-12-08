"""Lossless narrow JSON input contract; caller controls transaction."""
import re
from json_insert import JsonInsert

def valid(value,typ):
    if value is None:return True
    if typ=='INTEGER':return type(value) is int and -2**31<=value<2**31
    if typ=='UBIGINT':return type(value) is int and 0<=value<2**64
    if typ=='VARCHAR':return type(value) is str
    if typ=='VARCHAR[]':return type(value) in (list,tuple) and all(valid(v,'VARCHAR') for v in value)
    if typ=='MAP(UBIGINT, UTINYINT)':
        return type(value) is dict and all(type(k) is int and 0<=k<2**64 and
            (v is None or type(v) is int and 0<=v<=255) for k,v in value.items())
    return False

class StrictJsonInsert(JsonInsert):
    def executemany(self,q,rows):
        match=re.fullmatch(r'INSERT INTO ([A-Za-z_][A-Za-z_0-9]*) VALUES \((\?(?:,\?)*)\)',q)
        if not match:raise ValueError('unsupported insert shape')
        types=[r[1] for r in self.db.execute('DESCRIBE '+match[1]).fetchall()]
        allowed={'VARCHAR','VARCHAR[]','INTEGER','UBIGINT','MAP(UBIGINT, UTINYINT)'}
        if len(types)!=match[2].count('?') or any(t not in allowed for t in types):
            raise ValueError('unsupported schema')
        # Validate all rows before any insert, independent of chunk boundaries.
        for row in rows:
            if len(row)!=len(types) or not all(valid(v,t) for v,t in zip(row,types)):
                raise ValueError('invalid typed row')
        return super().executemany(q,rows)
