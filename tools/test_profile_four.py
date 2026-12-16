from pathlib import Path
from merge_alien_streams import entries,channel_records,streamed_clip,animation_time_range
import unittest,struct
from profile_four import wheel,travel,WALK
from finish_drive import inject
root=Path('build/heading-test-03/data/game/global')
class Test(unittest.TestCase):
 def test_walk(self):
  raw=(root/'g_cb.xbx').read_bytes();before=entries(raw);after=entries(wheel(raw));ch=channel_records(before[9]);a,b=entries(before[13]),entries(after[13]);v=b[WALK]
  self.assertEqual([k for k in before if after[k]!=before[k]],[13]);self.assertEqual([k for k in a if a[k]!=b[k]],[WALK])
  self.assertEqual(v[216:228],a[WALK][216:228]);self.assertEqual(v[228:],a[WALK][240:]);self.assertEqual(len(set(struct.unpack_from('>45H',v,88))),45)
  self.assertEqual(animation_time_range(v,ch),(0.,7200.));self.assertGreater(len(streamed_clip(v,ch)),756)
  with self.assertRaises(ValueError):wheel(raw[:-1])
 def test_data(self):
  for n,val in [('gp',3.),('cs',3.2)]:
   raw=(root/'scripts'/f'atk_{n}.ddf').read_bytes();out=travel(n,raw);expected=bytearray(raw)
   for i in range(4,len(raw),224):
    if raw[i+160:i+164].hex()=='ba93374a':struct.pack_into('>f',expected,i+52,val)
   self.assertEqual(out,expected);self.assertEqual(travel(n,out),out)
 def test_live_offset(self):
  t=inject(Path('native-rex/generated/default/ben10_recomp.72.cpp').read_text());self.assertIn('ctx.r10.u32 + 28) == 0x404CCCCDu',t);self.assertEqual(t,inject(t))
if __name__=='__main__':unittest.main()
