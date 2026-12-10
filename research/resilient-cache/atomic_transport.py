"""Research-only one-pass bounded transport, with owned transaction."""
from native_transport import bounded_payloads,check_schema


def write_atomic(db,rows,names,types,cap):
    """Consume once; publish only after all rows pass and the commit succeeds.

    Requires exclusive use of an idle connection, no enclosing transaction.
    A failure to begin is not ours to roll back. Rollback failure propagates
    with the original error chained; caller must discard that connection.
    """
    check_schema(names,types)
    if type(cap) is not int or cap<2:raise ValueError('invalid byte cap')
    fields=','.join('"'+n+'" '+t for n,t in zip(names,types))
    q='INSERT INTO report SELECT unnest(CAST(?::JSON AS STRUCT('+fields+')[]), recursive := true)'
    db.execute('BEGIN')
    try:
        schema=tuple((r[0],r[1]) for r in db.execute('DESCRIBE report').fetchall())
        if schema!=tuple(zip(names,types)):raise ValueError('target schema mismatch')
        count=total=maximum=0
        for payload in bounded_payloads(rows,names,types,cap):
            db.execute(q,[payload]);count+=1;total+=len(payload);maximum=max(maximum,len(payload))
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return dict(payload_bytes=total,max_payload_bytes=maximum,statements=count)
