"""Patch 03 data-only locomotion changes, only on a fresh isolated stage."""
import hashlib,struct
from pathlib import Path
PIN={'atk_cb.ddf':'5c1f8d48aeb7f938e9f64beb5629b580aca0ee1d5f8d071b964c3e7f29b8c28e',
'xbx-records.bin':'e80641594491824a9dbfb8554187e21cc0149138135ae9a878cf139c0b16f871',
'player-records.bin':'62ad55c6adc423105c5e7d602fdffd37a9c80ed92796fef7366ed190d8c1db54'}
ROOT=Path(__file__).resolve().parents[1]/'build'

def tune(file,raw):
    source=(ROOT/'heading-test-02/data/vilgax/cannonbolt'/file).read_bytes()
    if hashlib.sha256(source).hexdigest()!=PIN[file]:raise ValueError('Unexpected base '+file)
    b=bytearray(source)
    if file=='atk_cb.ddf':
        for i in range(4,len(b),224):
            slot=struct.unpack_from('>I',b,i+160)[0]
            if slot==0xcaf9c3c5:struct.pack_into('>I',b,i+100,0x41e30)
            if slot in (0x239a66f0,0xba93374a):struct.pack_into('>I',b,i+100,0x41eb0)
    elif file=='xbx-records.bin':
        struct.pack_into('>f',b,24+24,5.775)
    else:
        # Keep all existing clips. Bring the three half-rate walk records up to 1.
        for i in range(2,10):
            p=24+i*28
            clip=struct.unpack_from('>I',b,p+8)[0]
            if clip==0x58ea0dcd and struct.unpack_from('>f',b,p+20)[0]==.5:struct.pack_into('>f',b,p+20,1.)
            if clip==0x548fcee2:struct.pack_into('>f',b,p+20,5.25)
    if raw not in (source,b):raise ValueError('Unknown revision '+file)
    return bytes(b)

if __name__=='__main__':
    r=ROOT/'heading-test-03/data';updates={}
    if (r/'running.lock').exists():raise ValueError('Already launched')
    for f in PIN:
        src=r/'vilgax/cannonbolt'/f;dst=r/'game/global/scripts'/dict(zip(PIN,('atk_cb.ddf','xbx.ddf','player.ddf')))[f]
        raw=src.read_bytes();new=tune(f,raw);active=dst.read_bytes()
        if active.count(raw)!=1:raise ValueError('Record mismatch '+f)
        updates[src]=new;updates[dst]=active.replace(raw,new,1)
    for p in updates:
        if p.stat().st_nlink!=1 or not p.resolve().is_relative_to(r):raise ValueError('Shared target')
    for p,data in updates.items():
        p.write_bytes(data)
        if p.read_bytes()!=data:raise IOError(p)
        print(p.name,hashlib.sha256(data).hexdigest()[:12])
