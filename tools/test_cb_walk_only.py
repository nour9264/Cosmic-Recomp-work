from cb_walk_check import *
from cb_walk_only import patch_bank,patch_roles,source
from merge_alien_streams import streamed_clip,animation_time_range
import unittest,math
class WalkOnly(unittest.TestCase):
 def test_scope(self):
  raw=source('g_cb.xbx');out=patch_bank(raw);self.assertEqual(patch_bank(out),out)
  a,b=entries(raw),entries(out);self.assertEqual([i for i in a if a[i]!=b[i]],[9]);ca,cb=channel_records(a[9]),channel_records(b[9]);self.assertEqual(len(ca),len(cb))
  for k,v in entries(a[13]).items():
   if k!=WALK:self.assertEqual(streamed_clip(v,ca),streamed_clip(v,cb))
  with self.assertRaises(ValueError):patch_bank(raw[:-1])
 def test_walk(self):
  raw=source('g_cb.xbx');p=Pose(patch_bank(raw));idle=Pose(raw,IDLE).world(0);old=Pose(raw);poses=[p.world(f)for f in range(46)]
  self.assertEqual(animation_time_range(p.clip,p.ch),(0.,7200.))
  for i in (39,43):
   xyz=[s[i][0] for s in poses];ys=[v[1] for v in xyz];zs=[v[2] for v in xyz];print(i,'lift',max(ys),'stride',max(zs)-min(zs),'start/idle',math.dist(xyz[0],idle[i][0]))
   self.assertLess(math.dist(xyz[0],idle[i][0]),math.dist(old.world(0)[i][0],idle[i][0])*.68)
   # Releasing the stick can happen at any sample, not just the seam.
   distances=[math.dist(x,idle[i][0]) for x in xyz[:-1]]
   prior=[math.dist(old.world(f)[i][0],idle[i][0]) for f in range(45)]
   self.assertLess(sum(distances),sum(prior)*.94);self.assertLess(max(distances),max(prior))
   self.assertGreater(max(ys),.145);self.assertGreater(max(zs)-min(zs),.3);self.assertLess(math.dist(*[xyz[j] for j in (0,-1)]),.005);self.assertLess(max(math.dist(x,y) for x,y in zip(xyz,xyz[1:])),.08)
  self.assertTrue(all(min(m[39][0][1],m[43][0][1])<.025 for m in poses))
 def test_stop(self):
  raw=source('player-records.bin');b=patch_roles(raw);self.assertEqual(patch_roles(b),b);self.assertEqual(b[32+7*28:],raw[32+7*28:]);self.assertEqual(b[:32],raw[:32])
  for i in range(7):
   off=32+28*i;self.assertEqual(raw[off:off+12],b[off:off+12]);self.assertEqual(raw[off+20:off+28],b[off+20:off+28]);self.assertLessEqual(struct.unpack_from('>f',b,off+16)[0],5)
  with self.assertRaises(ValueError):patch_roles(raw[:-4])
if __name__=='__main__':unittest.main()
