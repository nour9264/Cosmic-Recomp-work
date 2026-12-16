"""Local, isolated CB walk candidate. Never write the reference or another agent's profile."""
from pathlib import Path
import hashlib,struct,math
from cb_walk_check import Pose, WALK, IDLE, rot, inv, sample
from merge_alien_streams import entries,streamed_clip
BUILD=Path(__file__).resolve().parents[1]/'build'
BASE=BUILD/'heading-test-05/data'
OUT=BUILD/'cb-walk-only/data'
HASH={'g_cb.xbx':'a0c339140c085583d46d7128bed0fd66d45e86354e1326ddfedaf7f4c2a27540','player-records.bin':'3b68a1e49c9f7770245901bad8430190b4a156876794819f9419cd91528aeec3'}
def source(name):
    raw=(BASE/'vilgax/cannonbolt'/name).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=HASH[name]:raise ValueError('Unknown CB base: '+name)
    return raw

def patch_roles(raw):
    base=source('player-records.bin');out=bytearray(base)
    # Entries start after 24 bytes plus two words. The role belongs to the END of the row.
    for i,role in enumerate((1,0x49,7,8,3,4,9)):
        off=32+i*28
        if base[off+24]!=role or int.from_bytes(base[off:off+4],'big')!=(IDLE if i<2 else WALK):raise ValueError('Unexpected role')
        struct.pack_into('>ff',out,off+12,1.5 if role in (7,8,3) else 1.,3.5 if role in (1,0x49) else 5.)
    if raw not in (base,out):raise ValueError('Unknown player record')
    return bytes(out)

def patch_bank(raw):
    base=source('g_cb.xbx');p=Pose(base);bank=entries(base)[9];out=bytearray(base)
    off=base.index(bank);payload=off+struct.unpack_from('>I',bank,28)[0];table=off+32+struct.unpack_from('>I',bank,44)[0]
    def put(j,data):
        size,at=struct.unpack_from('>II',base,table+12*j+4);at+=payload
        if size!=len(data) or base[at:at+size]!=p.ch[j]:raise ValueError('Channel layout')
        out[at:at+size]=data
    # Shift the cycle to the double contact nearest idle. Keep event offsets relative to the feet.
    shift=22;period=45
    phase=lambda f:(f+shift)%period
    worlds=[p.world(i) for i in range(period)]
    hips={p.refs[36][0]:(39,.035),p.refs[40][0]:(43,-.062)}
    for j in sorted({v for ids in p.refs for v in ids}):
        c=p.ch[j];data=bytearray(c);size=c[1]*4
        if len(c)<=40 or c[0] not in (1,16):continue
        last=None
        for i in range(8,len(c),size):
            f=c[i+7] if c[0]==16 else struct.unpack_from('>f',c,i)[0]/160
            t=phase(f);q=sample(c,t)
            if c[0]==16:
                if last and sum(x*y for x,y in zip(last,q))<0:q=tuple(-x for x in q)
                last=q;w,x,y,z=q;struct.pack_into('>3hb',data,i,round(-x*32767),round(-y*32767),round(-z*32767),round(w*127))
            else:
                if j in hips:
                    toe,side=hips[j];pose=worlds[int(t)];height=pose[toe][0][1]
                    lift=.052*min(1.,max(0.,height/.11))**2
                    # Retain the stagger of the resting stance through the entire cycle.
                    delta=rot(inv(pose[2][1]),(side,lift,.065 if toe==39 else -.065))
                    q=tuple(x+y for x,y in zip(q,delta))
                struct.pack_into('>3f',data,i+4,*q)
        put(j,data)
    j=struct.unpack_from('>I',p.clip,80)[0];c=p.ch[j];rows=[]
    for i in range(8,len(c),36):
        t=(struct.unpack_from('>f',c,i)[0]-shift*160)%(period*160);rows.append((t,struct.pack('>f',t)+c[i+4:i+36]))
    put(j,c[:8]+b''.join(row for t,row in sorted(rows)))
    if raw not in (base,out):raise ValueError('Unknown bank')
    return bytes(out)

def stage():
    if OUT.exists():raise ValueError('Output exists: refusing overwrite')
    d=OUT/'vilgax/cannonbolt';g=OUT/'game/global';player=(BASE/'game/global/scripts/player.ddf').read_bytes()
    rec=source('player-records.bin');bank=source('g_cb.xbx')
    if player.count(rec)!=1 or (BASE/'game/global/g_cb.xbx').read_bytes()!=bank:raise ValueError('Mismatched source pair')
    b=patch_bank(bank);r=patch_roles(rec)
    # Only a sandbox for offline testing. Do not deploy this snapshot of the shared player table.
    files={d/'g_cb.xbx':b,d/'player-records.bin':r,g/'g_cb.xbx':b,g/'scripts/player.ddf':player.replace(rec,r,1)}
    OUT.mkdir(parents=True,exist_ok=False)
    for path,data in files.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(data)
        if path.read_bytes()!=data:raise IOError(path)
    print('CB-only staging verified:',OUT)
if __name__=='__main__':stage()
