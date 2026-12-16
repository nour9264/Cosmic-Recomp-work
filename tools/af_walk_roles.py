"""Pure player-set patch for three imported forms; CLI verifies only."""
from pathlib import Path
from hashlib import sha256
from struct import unpack_from
from merge_alien_streams import entries,channel_records,streamed_clip
import sys
DATA=Path(__file__).resolve().parents[1]/'build/heading-test-06/data'
FORMS=(('chromastone','cs',48,(0x4ff10032,0xabfeb473,0xc67f1b0b,0x35503202)),
       ('goop','gp',50,(0x0b80db04,0x569b20cd,0x3b1a8fb5,0xc835a6bc)),
       ('jetray','jr',55,(0x4056687b,0x0d3b3fac,0x60ba90d4,0x9395b9dd)))
FILES=tuple('vilgax/'+n+'/player-records.bin' for n,*_ in FORMS)+('game/global/scripts/player.ddf',)
BEFORE=('5c31946238d1cdd436b95eb21dbf67c4526484239b6329b512b0df8121e3d536','e57feead97b44cc451cf0c4241da06dc5a73fd6f1bb9a55fab4c3ebf243788c5','573c6209c9f4064954698fc5872a6418fbb115752c5005afb380a029a0f4ba20','8192b985a5be5ad138024951fa0a2a10dc44072689776e053cf7b9a0a08ea43c')
AFTER=('24965828a9900659ad4ca1ef19b5749d86504cbed69e15ece91cf912b7888a69','ea4c58018bfc3f9f551cac6cb2cfc0dbdd6ce027a751e666a1d2f1219fa7f87d','dd8a23c64d88ba7ba6b61c289a9bd44eced0a7fd248a18156829eb3a8b325b55','9f876aba7ddcf61d0bbf997d8ae7db9bb5f8b8786586ba928e4726a9fa6e2765')
BANKS=('c8ebf354d9e94e4eeb114d77e9296c50649ae873e5c44f442020cf07653f5b01','1572d43ebab0d17a3969743a08c85baebb9546457bed54b406ddcfecc3a8212a','50c0833bd435aaf6c2f89c261fb7c92c5b9a153dc542e63b2894fc03f14f84a8')

def read(root):return {f:(Path(root)/f).read_bytes() for f in FILES}
def hashes(data):return tuple(sha256(data[f]).hexdigest() for f in FILES)

def apply(data,*,undo=False):
    if set(data)!=set(FILES):raise ValueError('Expected exactly four inputs')
    state=hashes(data);target=BEFORE if undo else AFTER
    if state not in (BEFORE,AFTER):raise ValueError('Mixed or unknown inputs: rebase required')
    if state==target:return {f:data[f] for f in FILES}
    out={};table=data[FILES[-1]]
    for f,(_,_,n,keys) in zip(FILES[:3],FORMS):
        raw=data[f];b=bytearray(raw)
        if table.count(raw)!=1 or unpack_from('>I',b,24)[0]!=n:raise ValueError(f)
        # Loader 821DCFC8: first role is four bytes after the count, before its key.
        for row,old,new,key in zip((2,n-3,n-2,n-1),(73,0,74,72),(5,72,73,74),keys):
            pos=28+28*row
            if unpack_from('>BB2xI',b,pos)!=(new if undo else old,0,key):raise ValueError(f)
            b[pos]=old if undo else new
        out[f]=bytes(b);table=table.replace(raw,out[f],1)
    out[FILES[-1]]=table
    if hashes(out)!=target:raise ValueError('Output differs from approved changes')
    return out

def validate_banks(root):
    root=Path(root);expected={}
    for (name,code,_,keys),pin in zip(FORMS,BANKS):
        fn=f'g_{code}.xbx';raw=(root/'game/global'/fn).read_bytes()
        if sha256(raw).hexdigest()!=pin or raw!=(root/'vilgax'/name/fn).read_bytes():raise ValueError(fn)
        a=entries(raw);c=entries(a[13]);ch=channel_records(a[9])
        for k,label in zip(keys,('walk_01','cosmic_interact_in_01_'+code,'cosmic_interact_01_'+code,'cosmic_interact_out_01_'+code)):
            if c[k][:64].split(b'\0')[0]!=label.encode():raise ValueError(label)
            expected[k]=streamed_clip(c[k],ch)
    paths=list((root/'game').glob('l_*/a_*_s.xbx'))
    if len(paths)!=8 or len(expected)!=12:raise ValueError('Unexpected coverage')
    for p in paths:
        stream=entries(p.read_bytes(),True)
        if any(stream.get(k)!=v for k,v in expected.items()):raise ValueError(p.name)
    return len(paths),len(expected)

if __name__=='__main__':
    root=Path(sys.argv[1]);data=read(root)
    if apply(data)!=data:raise ValueError('Not integrated')
    print('AF walk roles OK: levels, keys =',validate_banks(root))
