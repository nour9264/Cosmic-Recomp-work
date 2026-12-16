import unittest,struct
from pathlib import Path
from finish_drive import gain,inject

class Drive(unittest.TestCase):
 def test_motion(self):
  import prepare_vilgax_import as m
  from merge_alien_streams import entries,channel_records,animation_time_range
  g=Path('build/heading-test-02/data/game/global')
  a=entries((g/'g_cs.xbx').read_bytes());ch=channel_records(a[9]);clip=m.table(a[13])[0x436b0ee0]
  self.assertEqual(animation_time_range(clip,ch),(0,13600))
  i=m.bone_ids(clip).index(0);k=struct.unpack_from('>I',clip,216+12*i)[0]
  v=list(struct.iter_unpack('>4f',ch[k][8:]));peak=max(v,key=lambda x:x[3]);self.assertEqual(peak[0]/160,62)
  self.assertEqual(len(v),86);self.assertAlmostEqual(v[-1][3],0,places=4)
  print('Root Z peak:',peak,'end:',v[-1]);print('Relative speeds:',[(i,round(gain(i),3)) for i in (0,37,40,42,50,58,61,64,85)])
  for f in range(37):self.assertEqual(gain(f),1)
  self.assertGreater(gain(45),2);self.assertEqual(gain(64),1);self.assertEqual(gain(85),1)
  for hz in (30,60,120):
   count=85*hz//30
   distance=sum(gain(85*i/count) for i in range(count))*4.2/count
   print(hz, distance);self.assertTrue(5.4<distance<5.9)
 def test_hook(self):
  text=Path('native-rex/generated/default/ben10_recomp.72.cpp').read_text()
  if 'Cosmic finish drive' in text:
   begin=text.index('\t// Cosmic finish drive:');end=text.index('\t// lfs f13,1944(r31)',begin)
   text=text[:begin]+text[end:]
  new=inject(text);self.assertEqual(inject(new),new)
  self.assertIn('1928) == 5u',new)
  self.assertEqual(new.count('0x232A7457u'),1)
  with self.assertRaises(ValueError):inject(text.replace('loc_82149308:', 'unknown:'))
if __name__=='__main__':unittest.main()
