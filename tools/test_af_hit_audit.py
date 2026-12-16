"""Read-only reference audit, not assertions about correct gameplay."""
from pathlib import Path
import struct, unittest
from merge_alien_streams import entries,channel_records,animation_time_range,streamed_clip
from prepare_vilgax_import import ddf_records,FOUR_ARMS_PERSON
G=Path(__file__).resolve().parents[1]/'build/heading-test-06/data/game/global'
class Audit(unittest.TestCase):
 def test_installed_reactions(self):
  raw=(G/'scripts/xbx.ddf').read_bytes();people=ddf_records(raw);expected={}
  for code,name,duration in [('fa',None,None),('hm',None,None),('cb','cannonbolt',2400),('cs','chromastone',2400),('gp','goop',4000),('jr','jetray',1920)]:
   bank=entries((G/f'g_{code}.xbx').read_bytes());channels=channel_records(bank[9]);clips=entries(bank[13]);labels={v[:64].split(b'\0')[0].decode():k for k,v in clips.items()}
   for label in (('gethit_01','knockback_out_01','fall_01') if name else ('gethit_front_01','knockback_01','fall_01')):
    k=labels[label];expected[k]=streamed_clip(clips[k],channels)
   if name and duration is not None:
    record=(G.parents[1]/'vilgax'/name/'xbx-records.bin').read_bytes();self.assertEqual(raw.count(record),1);body=people[int.from_bytes(record[:4],'big')][1];self.assertEqual(body,record[24:]);key=labels['gethit_01'];self.assertEqual(animation_time_range(clips[key],channels),(0,duration));print(code,hex(key),duration/4800)
    for offset in (0x124,0x2dc,0x308,0x320,0x338,0x350):self.assertEqual(struct.unpack_from('>I',body,offset)[0],key)
    self.assertEqual(struct.unpack_from('>I',body,0x368)[0],labels['fall_01'])
   elif code=='fa':self.assertEqual(struct.unpack_from('>I',people[FOUR_ARMS_PERSON][1],0x368)[0],labels['knockback_01'])
  paths=list(G.parent.glob('l_*/a_*_s.xbx'));self.assertEqual(len(paths),8);self.assertEqual(len(expected),18)
  for p in paths:
   stream=entries(p.read_bytes(),True)
   for key,v in expected.items():self.assertEqual(stream.get(key),v,(p.name,hex(key)))
if __name__=='__main__':unittest.main()
