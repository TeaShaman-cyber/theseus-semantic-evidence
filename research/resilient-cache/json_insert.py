"""Typed JSON transport for the report's narrow schema, caller-owned transaction."""
import json,re

class JsonInsert:
    def __init__(self,db,chunk=512):
        if type(chunk) is not int or chunk<1:raise ValueError('chunk')
        self.db=db;self.chunk=chunk
    def execute(self,*args,**kw):return self.db.execute(*args,**kw)
    def executemany(self,q,rows):
        match=re.fullmatch(r'INSERT INTO ([A-Za-z_][A-Za-z_0-9]*) VALUES \((\?(?:,\?)*)\)',q)
        if not match:raise ValueError('unsupported insert shape')
        table=match[1];width=match[2].count('?')
        fields=[(r[0],r[1]) for r in self.db.execute('DESCRIBE '+table).fetchall()]
        if len(fields)!=width or any(len(row)!=width for row in rows):raise ValueError('row width')
        allowed={'VARCHAR','VARCHAR[]','INTEGER','UBIGINT','MAP(UBIGINT, UTINYINT)'}
        if any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',n) or t not in allowed for n,t in fields):
            raise ValueError('unsupported column')
        schema=','.join('"'+n+'" '+t for n,t in fields)
        query='INSERT INTO '+table+' SELECT unnest(CAST(?::JSON AS STRUCT('+schema+')[]), recursive := true)'
        for start in range(0,len(rows),self.chunk):
            batch=rows[start:start+self.chunk]
            payload=json.dumps([dict(zip((n for n,_ in fields),row)) for row in batch],ensure_ascii=True,allow_nan=False,separators=(',',':'))
            self.db.execute(query,[payload])
