"""Isolated profile 04. Repair duplicate binding, leave keyframe channels intact."""
from pathlib import Path
import struct,hashlib
from merge_alien_streams import entries
from heading_lock import third,second_paths
WALK=0x58ea0dcd
BUILD=Path(__file__).resolve().parents[1]/'build'

def wheel(raw):
    if hashlib.sha256(raw).hexdigest()!='7fed4a5f2c624cd3d50eddbc059fb94549e91f0686c29e65b77f55c8a5ac412e':raise ValueError('Unknown CB bank')
    bank=entries(raw)[13];v=entries(bank)[WALK];tags=struct.unpack_from('>46H',v,88)
    if tags[:3]!=(0,0,31) or len(set(tags))!=45 or len(v)!=768:raise ValueError('Walk layout')
    if struct.unpack_from('>3I',v,228)!=(0xb72,0x1a4e,0x344):raise ValueError('Unexpected secondary root')
    out=bytearray(raw);base=raw.index(bank);_,n,_,at,stride=struct.unpack_from('>5I',bank,32)
    idx,=[32+at+i*stride for i in range(n) if struct.unpack_from('>I',bank,32+at+i*stride)[0]==WALK]
    pos=base+struct.unpack_from('>I',bank,28)[0]+struct.unpack_from('>I',bank,idx+8)[0]
    if raw[pos:pos+768]!=v:raise ValueError('Walk index')
    struct.pack_into('>I',out,base+idx+4,756);struct.pack_into('>II',out,pos+72,45,45)
    out[pos+90:pos+178]=v[92:180];out[pos+178:pos+180]=bytes(2)
    out[pos+228:pos+756]=v[240:];out[pos+756:pos+768]=bytes(12)
    return bytes(out)

def travel(code,raw):
    name,value={'cs':('chromastone',3.2),'gp':('goop',3.)}[code]
    source=second_paths(BUILD/'heading-test-02/data')[name][0].read_bytes()
    base=third(name,source);out=bytearray(base);count=0
    for off in range(4,len(base),224):
        if base[off+160:off+164].hex()=='ba93374a':
            struct.pack_into('>f',out,off+52,value);count+=1
    if count!=3 or raw not in (base,out):raise ValueError('Attack layout')
    return bytes(out)

if __name__=='__main__':
    r=BUILD/'heading-test-04/data';g=r/'game/global';updates={}
    if (r/'running.lock').exists():raise ValueError('Already launched')
    for name,code in [('cannonbolt','cb'),('chromastone','cs'),('goop','gp')]:
        path=g/'g_cb.xbx' if code=='cb' else g/'scripts'/f'atk_{code}.ddf'
        src=r/'vilgax'/name/path.name;raw=src.read_bytes()
        if raw!=path.read_bytes():raise ValueError('Mismatch')
        out=wheel(raw) if code=='cb' else travel(code,raw)
        for f in (src,path):
            if not f.resolve().is_relative_to(r) or f.stat().st_nlink!=1:raise ValueError('Shared target')
            updates[f]=out
    for f,out in updates.items():
        f.write_bytes(out)
        if f.read_bytes()!=out:raise IOError(f)
        print(f.relative_to(r),hashlib.sha256(out).hexdigest()[:12])
