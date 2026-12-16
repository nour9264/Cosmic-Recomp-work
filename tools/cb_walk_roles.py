"""Normal CB only: fix animation dispatch. Pure byte transform, read-only CLI."""
from pathlib import Path
import struct,sys
from cb_walk_reentry import inputs, BEFORE, AFTER as BANK, digest, WALK
from merge_alien_streams import entries,channel_records,streamed_clip
AFTER=('7b6e5494435f0bfdd669d9d94abf4087050f0a6059a655c22149fe12d61474f2',
       '8192b985a5be5ad138024951fa0a2a10dc44072689776e053cf7b9a0a08ea43c')
# 821DCFC8: count at payload+0; role, variant at +4,+5, clip at +8.
# 821367B0 asks for 5. Missing 5 falls through to 0 (821DCBA8),
# and 821DCAA8 can randomly choose either duplicate. Stock sets use 72/73/74.
ROWS=((2,73,5,WALK),(48,0,72,0xc14e9481),(49,74,73,0xaccf3bf9),(50,72,74,0x5fe012f0))

def apply(record,table,*,undo=False):
    state=digest(record),digest(table)
    if state not in (BEFORE,AFTER) or table.count(record)!=1:
        raise ValueError('Unknown or mixed CB player inputs')
    target=BEFORE if undo else AFTER
    if state==target:return record,table
    if struct.unpack_from('>I',record,24)[0]!=51:raise ValueError('CB count')
    out=bytearray(record)
    for row,old,new,clip in ROWS:
        pos=24+4+row*28
        if struct.unpack_from('>BB2xI',record,pos)!=(new if undo else old,0,clip):
            raise ValueError('Unexpected role or variant')
        out[pos]=old if undo else new
    out=bytes(out);merged=table.replace(record,out,1)
    if (digest(out),digest(merged))!=target:raise ValueError('Output drift')
    return out,merged

def validate_bank(root):
    bank=(root/'game/global/g_cb.xbx').read_bytes()
    if digest(bank)!=BANK or bank!=(root/'vilgax/cannonbolt/g_cb.xbx').read_bytes():raise ValueError('Unexpected bank')
    a=entries(bank);clips=entries(a[13]);ch=channel_records(a[9]);expected={k:streamed_clip(clips[k],ch) for _,_,_,k in ROWS}
    paths=list((root/'game').glob('l_*/a_*_s.xbx'))
    if len(paths)!=8:raise ValueError('Stream count')
    for path in paths:
        stream=entries(path.read_bytes(),True)
        if any(stream.get(k)!=v for k,v in expected.items()):raise ValueError('Stream drift: '+path.name)
    return len(paths)

def verify(root):
    pair=inputs(root)
    if apply(*pair)!=pair:raise ValueError('Role fix not installed')
    return validate_bank(root)
if __name__=='__main__':print('Verified CB roles and streams:',verify(Path(sys.argv[1])))
