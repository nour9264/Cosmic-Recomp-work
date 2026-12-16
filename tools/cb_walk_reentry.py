"""Pure transforms for integrator. CLI reads only. No changes to motion channels."""
from pathlib import Path
from cb_walk_probe import BEFORE, BANK, IDLE, WALK, digest, transform
from merge_alien_streams import entries, channel_records, streamed_clip
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'build/heading-test-06/data'
UNIT=ROOT/'native-rex/generated/default/ben10_recomp.4.cpp'
UNIT_HASH='90ceec8bbe623612dfb7dbc13f46f14d87a8c76cca826542e2f4075c448cce74'
AFTER='217a6c71bdae66c2eea7c1f1262b032b30539111e66b85864d7671e5a46644d7'

def inputs(data):
    return tuple((data/p).read_bytes() for p in ('vilgax/cannonbolt/player-records.bin','game/global/scripts/player.ddf'))

def restore(record,table):
    return transform(record,table,undo=True)

def fix(raw):
    sha=digest(raw)
    if sha==AFTER:return raw
    if sha!=BANK:raise ValueError('Unknown CB revision')
    clips=entries(entries(raw)[13]);walk=clips[WALK];idle=clips[IDLE];stop=clips[0x4b90d0a8]
    layout=lambda c:c[72:80]+c[88:178]
    if not (layout(walk)==layout(idle)==layout(stop) and idle[84:88]==stop[84:88] and raw.count(walk)==1):raise ValueError('Unexpected binding')
    pos=raw.index(walk)+84
    out=raw[:pos]+idle[84:88]+raw[pos+4:]
    if digest(out)!=AFTER:raise ValueError('Unexpected output')
    return out

# At the point of sampling, r3 is the non-null clip already read by the engine,
# f0 is its normalized time and f1 the time span. No guest writes or extra calls.
ANCHOR=b'\tctx.lr = 0x8222D7A4;\n'
TRACE=b'''\t{
\t    const uint32_t clip04 = ctx.r3.u32;
\t    const uint32_t signature04 = REX_LOAD_U32(clip04 + 84);
\t    if (signature04 == 0xF77929EFu || signature04 == 0x20F758C8u || signature04 == 0xEB33CC60u) {
\t        static thread_local unsigned count04 = 0;
\t        static thread_local unsigned calls04[16] = {};
\t        static thread_local uint32_t prev04[16] = {}, owner04[16] = {};
\t        const uint32_t slot04 = (ctx.r31.u32 >> 4) & 15u;
\t        const bool changed04 = owner04[slot04] != ctx.r31.u32 || prev04[slot04] != clip04;
\t        if (changed04) { owner04[slot04]=ctx.r31.u32; prev04[slot04]=clip04; calls04[slot04]=0; }
\t        if (count04 < 1200u && (calls04[slot04]++ % 8u)==0u) {
\t            ++count04;
\t            REXLOG_INFO("CBREENTRY track={:08X} name={:08X}{:08X} layout={:08X} phase={} span={} change={}", ctx.r31.u32, REX_LOAD_U32(clip04), REX_LOAD_U32(clip04 + 4), signature04, ctx.f0.f64, ctx.f1.f64, changed04);
\t        }
\t    }
\t}
'''

def instrument(raw,*,undo=False):
    clean=raw.replace(TRACE+ANCHOR,ANCHOR,1)
    if digest(clean)!=UNIT_HASH or clean.count(ANCHOR)!=1:raise ValueError('Unknown sampler source')
    return clean if undo else clean.replace(ANCHOR,TRACE+ANCHOR,1)

def verify(data):
    pair=inputs(data)
    if restore(*pair)!=pair:raise ValueError('Old idle probe still active')
    raw=(data/'game/global/g_cb.xbx').read_bytes()
    if digest(raw)!=AFTER or raw!=(data/'vilgax/cannonbolt/g_cb.xbx').read_bytes():raise ValueError('Bank mismatch')
    a=entries(raw);expected=streamed_clip(entries(a[13])[WALK],channel_records(a[9]));paths=list((data/'game').glob('l_*/a_*_s.xbx'))
    if len(paths)!=8:raise ValueError('Stream count')
    for path in paths:
        if entries(path.read_bytes(),True).get(WALK)!=expected:raise ValueError(path.name)
    return len(paths)
if __name__=='__main__':
    import sys
    print('Verified walk streams:',verify(Path(sys.argv[1])))
