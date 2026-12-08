"""Narrow typed-column transport for fixed whole-row parameterized INSERTs.

Transaction ownership remains with the caller. No implicit commit.
"""
import re
import duckdb

class ColumnarInsert:
    def __init__(self,db,chunk=512):
        if type(chunk) is not int or chunk<1:raise ValueError('chunk')
        self.db=db;self.chunk=chunk
    def execute(self,*args,**kw):return self.db.execute(*args,**kw)
    def executemany(self,q,rows):
        match=re.fullmatch(r'INSERT INTO ([A-Za-z_][A-Za-z_0-9]*) VALUES \((\?(?:,\?)*)\)',q)
        if not match:raise ValueError('unsupported insert shape')
        table=match[1]
        width=match[2].count('?')
        types=[duckdb.sqltype(r[1]) for r in self.db.execute('DESCRIBE '+table).fetchall()]
        if len(types)!=width or any(len(row)!=width for row in rows):raise ValueError('row width')
        query='INSERT INTO '+table+' SELECT '+','.join('unnest(?)' for _ in types)
        for start in range(0,len(rows),self.chunk):
            batch=rows[start:start+self.chunk]
            columns=[duckdb.ListValue(list(col),typ) for col,typ in zip(zip(*batch),types)]
            self.db.execute(query,columns)
