"""CB normal: reversible idle-route diagnostic. Pure transform; CLI only reads."""
import argparse,hashlib,struct
from pathlib import Path
from merge_alien_streams import entries,channel_records,streamed_clip
IDLE,WALK=0xdf190cde,0x58ea0dcd
BEFORE=('f7fa1e14c8765dda5ecc7c12972080a751eaa3d17820b5f160ab87b6b6f55962','8e9f09330b7c062b166102f8d94691b8f7b71bb121fa85368f216f932b65d641')
PROBE=('fbf105e8ede151a0044d38cb8a525836be95c3c1c55ac397eaddcd8705dfbe8b','9f56fb837f25aa268660acb30dd1872b05940f5bc70980e48c52e3686b452cb8')
BANK='d0f5e778ce2c84614483efd53441ce54039c9ce30636a471e5e2aaa55948ab81'
def digest(b):return hashlib.sha256(b).hexdigest()
def transform(record,table,*,undo=False):
    hashes=digest(record),digest(table)
    if hashes not in (BEFORE,PROBE) or table.count(record)!=1:raise ValueError('Unknown or mixed player revision')
    result=bytearray(record)
    for offset,role in ((32,1),(60,0x49)):
        if result[offset+24]!=role:raise ValueError('Unexpected idle role')
        struct.pack_into('>I',result,offset,IDLE if undo else WALK)
    result=bytes(result);updated=table.replace(record,result,1)
    if (digest(result),digest(updated))!=(BEFORE if undo else PROBE):raise ValueError('Invalid output')
    return result,updated

def check(root,probe):
    root=Path(root);v=root/'vilgax/cannonbolt';g=root/'game/global'
    pair=(v/'player-records.bin').read_bytes(),(g/'scripts/player.ddf').read_bytes()
    if transform(*pair,undo=not probe)!=pair:raise ValueError('Wrong diagnostic state')
    bank=(g/'g_cb.xbx').read_bytes()
    if digest(bank)!=BANK or bank!=(v/'g_cb.xbx').read_bytes():raise ValueError('Unexpected bank')
    sections=entries(bank);clip=entries(sections[13])[WALK]
    expected=streamed_clip(clip,channel_records(sections[9]));paths=list((root/'game').glob('l_*/a_*_s.xbx'))
    if len(paths)!=8:raise ValueError('Unexpected level count')
    for p in paths:
        if entries(p.read_bytes(),True).get(WALK)!=expected:raise ValueError('Walk mismatch: '+p.name)
    return len(paths)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('data');parser.add_argument('--probe',action='store_true');args=parser.parse_args()
    print('Verified streams:',check(args.data,args.probe))
