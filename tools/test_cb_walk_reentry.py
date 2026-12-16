import unittest
from cb_walk_reentry import *
from merge_alien_streams import animation_time_range
class Reentry(unittest.TestCase):
 def test_only_map(self):
  old=(DATA/'game/global/g_cb.xbx').read_bytes();new=fix(old)
  self.assertEqual(digest(new),AFTER);self.assertEqual(fix(new),new);self.assertEqual(len(old),len(new))
  self.assertEqual([i for i,(a,b) in enumerate(zip(old,new)) if a!=b],list(range(3843268,3843272)))
  a=entries(old);b=entries(new);c=entries(b[13]);ch=channel_records(b[9]);w=c[WALK]
  self.assertEqual(w[84:178],c[IDLE][84:178]);self.assertEqual(w[84:178],c[0x4b90d0a8][84:178]);self.assertNotEqual(w[84:88],c[0x548fcee2][84:88]);self.assertEqual(animation_time_range(w,ch),(0.,7200.))
  other=entries(a[13]);self.assertEqual([k for k in c if c[k]!=other[k]],[WALK]);self.assertEqual(a[9],b[9])
  with self.assertRaises(ValueError):fix(old[:-1])
 def test_undo_idle(self):
  pair=inputs(DATA);clean=restore(*pair);self.assertEqual(restore(*clean),clean);self.assertEqual(tuple(map(digest,clean)),BEFORE)
  with self.assertRaises(ValueError):restore(pair[0],pair[1][:-1])
 def test_trace(self):
  raw=UNIT.read_bytes();out=instrument(raw);self.assertEqual(instrument(out),out);self.assertEqual(instrument(out,undo=True),raw);self.assertEqual(out.count(b'CBREENTRY'),1)
  with self.assertRaises(ValueError):instrument(raw[:-2])
 def test_streams(self):
  raw=(DATA/'game/global/g_cb.xbx').read_bytes();b=entries(fix(raw));expected=streamed_clip(entries(b[13])[WALK],channel_records(b[9]));paths=list((DATA/'game').glob('l_*/a_*_s.xbx'));self.assertEqual(len(paths),8)
  for p in paths:
   x=entries(p.read_bytes(),True)[WALK];self.assertEqual(x[:84]+x[88:],expected[:84]+expected[88:])
if __name__=='__main__':unittest.main()
