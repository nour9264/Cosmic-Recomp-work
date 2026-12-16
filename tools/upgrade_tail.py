"""In-memory experiment for the exact truncated Alpha 9 layout. Never write a live save.
Imported zero rows are initialized on registration. The next save can overflow again.
"""
import struct
TABLE = bytes.fromhex('02bbbbbb')
END = bytes.fromhex('00000006')
NUM = bytes.fromhex('01bbbbbb')

def key(n): return struct.pack('>f', n)

def default_row(n):
    def levels(tag, order):
        return bytes.fromhex(tag)+TABLE+b''.join(key(i)+NUM+key(0) for i in order)+END
    return key(n)+TABLE+levels('fa7aeffb',(1,3,2))+levels('4c6b3fe3',(1,4,3,2))+END

def parse(data):
    def table(pos, depth):
        if depth > 2: raise ValueError('unexpected nesting')
        rows={}
        while pos+4<=len(data):
            start=pos; k=data[pos:pos+4]; pos+=4
            if k==END: return rows,pos
            if k in rows: raise ValueError('duplicate key')
            t=data[pos:pos+4]; pos+=4
            if t==TABLE: _,pos=table(pos,depth+1)
            elif t in (NUM,bytes.fromhex('00bbbbbb')): pos+=4
            else: raise ValueError('unknown tag')
            rows[k]=data[start:pos]
        raise ValueError('unterminated table')
    rows,end=table(0,0)
    if data[end:]!=b'\xbb'*(len(data)-end):raise ValueError('unexpected tail')
    return rows

def repair(data):
    if len(data)!=2048 or not data.endswith(key(7)+TABLE): raise ValueError('not the observed cutoff')
    rows=parse(data[:-8]+END)
    expected={key(n) for n in (*range(1,12), *range(19,25)) if n!=7}
    if {k for k,v in rows.items() if v[4:8]==TABLE}!=expected or key(7) in rows:raise ValueError('unexpected roster')
    for n in range(24,19,-1):
        if rows[key(n)]==default_row(n):break
    else:raise ValueError('no zero-level imported row to omit')
    del rows[key(n)]
    rows[key(7)]=default_row(7)
    out=(b''.join(rows.values())+END).ljust(2048,b'\xbb')
    if len(out)!=2048 or parse(out)!=rows:raise ValueError('round trip failed')
    return out,[n]
