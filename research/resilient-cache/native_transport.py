"""Narrow strict transport pilot; caller owns transaction and input snapshot."""
import json,re,tempfile
from pathlib import Path
from strict_json import valid

ALLOWED={'VARCHAR','VARCHAR[]'}

def check_schema(names,types):
    if not names or len(names)!=len(types) or len(set(names))!=len(names) or any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',n) for n in names) or any(t not in ALLOWED for t in types):
        raise ValueError('unsupported schema')

def check_row(row,types):
    if len(row)!=len(types) or not all(valid(v,t) for v,t in zip(row,types)):
        raise ValueError('invalid typed row')

def encode(row,names):
    return json.dumps(dict(zip(names,row)),ensure_ascii=True,allow_nan=False,separators=(',',':'))

def bounded_payloads(rows,names,types,cap):
    check_schema(names,types)
    if type(cap) is not int or cap<2:raise ValueError('invalid byte cap')
    batch=[];size=2
    for row in rows:
        check_row(row,types);record=encode(row,names);n=len(record)
        if n+2>cap:raise ValueError('record exceeds payload cap')
        if batch and size+1+n>cap:
            yield '['+','.join(batch)+']';batch=[];size=2
        size+=n+bool(batch);batch.append(record)
    if batch:yield '['+','.join(batch)+']'

def write_bounded(db,rows,names,types,cap):
    # Two passes intentionally require a stable, replayable sequence. All
    # input validation precedes database mutation; transaction is caller-owned.
    if not isinstance(rows,(list,tuple)):raise ValueError('stable sequence required')
    count=0;total=0;maximum=0
    for payload in bounded_payloads(rows,names,types,cap):
        count+=1;total+=len(payload);maximum=max(maximum,len(payload))
    fields=','.join('"'+n+'" '+t for n,t in zip(names,types))
    q='INSERT INTO report SELECT unnest(CAST(?::JSON AS STRUCT('+fields+')[]), recursive := true)'
    for payload in bounded_payloads(rows,names,types,cap):db.execute(q,[payload])
    return dict(payload_bytes=total,max_payload_bytes=maximum,statements=count)

def csv_record(row):
    return ','.join('NULL' if v is None else '"'+v.replace('"','""')+'"' for v in row)+'\n'

def write_native(db,rows,names,types,mode,directory,file_cap=8*1024*1024,record_cap=64*1024):
    check_schema(names,types)
    if mode not in ('csv','ndjson') or (mode=='csv' and any(t!='VARCHAR' for t in types)):
        raise ValueError('unsupported mode')
    if any(type(n) is not int or n<1 for n in (file_cap,record_cap)):raise ValueError('invalid cap')
    with tempfile.TemporaryDirectory(prefix='native-input-',dir=directory) as tmp:
        p=Path(tmp)/('rows.csv' if mode=='csv' else 'rows.jsonl')
        size=0;maximum=0
        with p.open('wb') as f:
            for row in rows:
                check_row(row,types)
                data=(csv_record(row) if mode=='csv' else encode(row,names)+'\n').encode('utf-8')
                if len(data)>record_cap or size+len(data)>file_cap:raise ValueError('file or record cap exceeded')
                f.write(data);size+=len(data);maximum=max(maximum,len(data))
        if size:
            q=("COPY report FROM ? (FORMAT CSV, HEADER false, AUTO_DETECT false, DELIMITER ',', QUOTE '\"', ESCAPE '\"', NULLSTR 'NULL', ALLOW_QUOTED_NULLS false)" if mode=='csv' else 'COPY report FROM ? (FORMAT JSON)')
            db.execute(q,[str(p)])
        return dict(payload_bytes=size,max_payload_bytes=maximum,statements=int(bool(size)))
