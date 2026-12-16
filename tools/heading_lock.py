"""Opt-in movement profile. Use on a private test stage only, before launch."""
from pathlib import Path
import hashlib,struct,sys
from collections import Counter

HASH={'jetray':'71ec3c3fad0c21ba85abf37e2b31f5962aac54cd44685fdf32f4bc23f91c73d6',
      'chromastone':'2e1f3d0b74937fec5d1bf4cdd5babb6b65835527af6cf396dc34256484b751f8'}
SQUARE=0xba93374a
DASH=0xcaf9c3c5
SLOTS=(SQUARE,0x549d5666,0x239a66f0,DASH)

def paths(root):
    return {name:(root/'vilgax'/name/file,root/'game/global/scripts'/file) for name,file in [('jetray','atk_jr.ddf'),('chromastone','atk_cs.ddf')]}

def convert(name,raw):
    if len(raw)!=6500 or raw[:4]!=bytes.fromhex('1badbabe'):raise ValueError('Unexpected format')
    targets=SLOTS if name=='jetray' else (SQUARE,)
    seen=Counter();out=bytearray(raw);original=bytearray(raw)
    for off in range(4,len(raw),224):
        slot,=struct.unpack_from('>I',raw,off+160)
        if slot not in targets:continue
        seen[slot]+=1
        # Reconstruct the exact known input to validate both input and reapplication.
        speed,turn=(2.,3.) if name=='chromastone' else (2.5,{SQUARE:18.84955596923828,0x549d5666:3.1415927410125732,0x239a66f0:18.84955596923828,DASH:0.}[slot])
        if slot==DASH:speed=4.
        for buf,travel,rate,flags in [(original,speed,turn,0x41eb4),(out,4. if slot==DASH else 0.,0.,0x41e30 if slot==DASH else 0x41e38)]:
            # Heading selection at 8214A7C0: neither stick (80) nor target (04).
            struct.pack_into('>f',buf,off+52,travel)
            struct.pack_into('>f',buf,off+64,rate)
            struct.pack_into('>I',buf,off+100,flags)
    if seen!=Counter({k:3 for k in targets}) or hashlib.sha256(original).hexdigest()!=HASH[name] or raw not in (original,out):
        raise ValueError('Unknown table revision or mixed profile: '+name)
    return bytes(out)

def second_paths(root):
    return {**paths(root),'goop':(root/'vilgax/goop/atk_gp.ddf',root/'game/global/scripts/atk_gp.ddf')}

def second(name,raw):
    # Reuse the verified base, accept only a complete known profile.
    src=Path(__file__).resolve().parents[1]/'build/af-tail-test/data'
    base=second_paths(src)[name][0].read_bytes()
    if name=='goop':
        if hashlib.sha256(base).hexdigest()!='1532bf0071e939cb430b082df5e907db6dca6e9cce8d06bf5c3f92e8e0ae7faa':raise ValueError('Unknown base')
        out=bytearray(base)
        for i in range(4,len(base),224):
            if struct.unpack_from('>I',base,i+160)[0]==SQUARE:
                struct.pack_into('>f',out,i+52,2.)
                struct.pack_into('>I',out,i+100,0x41e30)
        if raw not in (base,out):raise ValueError('Unknown input')
        return bytes(out)
    if hashlib.sha256(base).hexdigest()!=HASH[name]:raise ValueError('Base changed')
    first=convert(name,base); out=bytearray(first)
    for i in range(4,len(base),224):
        slot,=struct.unpack_from('>I',base,i+160)
        if slot==SQUARE:out[i:i+224]=base[i:i+224]
        elif name=='chromastone' and slot==0x549d5666:
            struct.pack_into('>f',out,i+64,3.14159265)
            struct.pack_into('>I',out,i+100,0x41eb8)
    if raw not in (base,first,out):raise ValueError('Unexpected source')
    return bytes(out)

def third(name,raw):
    if name in ('chromastone','goop'):
        src=Path(__file__).resolve().parents[1]/'build/af-tail-test/data'
        previous=second(name,second_paths(src)[name][0].read_bytes())
        out=bytearray(previous); count=0
        for i in range(4,len(out),224):
            if struct.unpack_from('>I',out,i+160)[0]==SQUARE:
                if struct.unpack_from('>f',out,i+52)[0]!=2.:raise ValueError('Unexpected travel')
                struct.pack_into('>f',out,i+52,2.3);count+=1
        if count!=3:raise ValueError('Unexpected square variants')
        if raw!=out and second(name,raw)!=previous:raise ValueError('Unknown profile')
        return bytes(out)
    src=Path(__file__).resolve().parents[1]/'build/af-tail-test/data'
    base=paths(src)[name][0].read_bytes()
    previous=second(name,base)
    first=convert(name,base)
    out=bytearray(first)
    for i in range(4,len(base),224):
        if struct.unpack_from('>I',base,i+160)[0]==0x239a66f0:  # Triangle only
            out[i:i+224]=base[i:i+224]
    if raw not in (base,first,previous,out):raise ValueError('Unknown profile')
    return bytes(out)

if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    build=Path(__file__).resolve().parents[1]/'build'
    profile={build/'heading-test-01/data':convert,build/'heading-test-02/data':second,
             build/'heading-test-03/data':third}.get(root)
    if profile is None or (root/'running.lock').exists():raise SystemExit('Not a fresh test stage')
    updates={}
    for name,(a,b) in (paths if profile is convert else second_paths)(root).items():
        raw=a.read_bytes()
        if raw!=b.read_bytes():raise ValueError('Pair mismatch')
        for p in (a,b):
            if not p.resolve().is_relative_to(root) or p.stat().st_nlink!=1:raise ValueError('Shared path')
            updates[p]=profile(name,raw)
    for p,data in updates.items():
        p.write_bytes(data)
        if p.read_bytes()!=data:raise IOError(str(p))
        print(p.relative_to(root),hashlib.sha256(data).hexdigest())
