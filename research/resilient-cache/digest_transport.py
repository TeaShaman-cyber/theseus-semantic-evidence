"""Research-only ordered receipt verification, optional independent exact oracle."""
import hashlib,json
from itertools import zip_longest
from native_transport import check_row


def verify_digest(rows,expected,types,cap,oracle=None):
    """Count + SHA256 equality, not mathematical proof of row equality.

    Byte cap applies to each canonical encoded row, not driver memory.
    Caller must independently check table schema and deterministic order.
    """
    if type(cap) is not int or cap<2:raise ValueError('invalid byte cap')
    if not types or any(t not in ('VARCHAR','VARCHAR[]') for t in types):raise ValueError('unsupported schema')
    h=hashlib.sha256(b'[');count=0
    missing=object()
    pairs=((row,row) for row in rows) if oracle is None else zip_longest(rows,oracle,fillvalue=missing)
    for row,reference in pairs:
        if row is missing or reference is missing or row!=reference:raise ValueError('row mismatch at '+str(count))
        check_row(row,types)
        encoded=json.dumps(row,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
        if len(encoded)>cap:raise ValueError('encoded row exceeds verifier cap')
        if count:h.update(b',')
        h.update(encoded);count+=1
        if count>expected[0]:raise ValueError('extra row')
    h.update(b']');actual=(count,h.hexdigest())
    if actual!=expected:raise ValueError('receipt mismatch')
    return actual
