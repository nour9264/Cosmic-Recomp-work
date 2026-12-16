import unittest,struct
from pathlib import Path
from cb_walk_probe import transform,check,IDLE,WALK
D=Path(__file__).resolve().parents[1]/'build/heading-test-06/data'
class Probe(unittest.TestCase):
 def setUp(self):
  self.r=(D/'vilgax/cannonbolt/player-records.bin').read_bytes();self.t=(D/'game/global/scripts/player.ddf').read_bytes()
 def test_only_idle_keys(self):
  a,b=transform(self.r,self.t);expected=bytearray(self.r)
  for off in (32,60):struct.pack_into('>I',expected,off,WALK)
  self.assertEqual(a,expected);self.assertEqual(b,self.t.replace(self.r,a,1));self.assertEqual(transform(a,b),(a,b))
 def test_reverse(self):
  old=self.r,self.t;probe=transform(*old);self.assertEqual(transform(*probe,undo=True),old);self.assertEqual(transform(*old,undo=True),old)
 def test_drift(self):
  a,b=transform(self.r,self.t)
  for pair in [(a,self.t),(self.r,b),(self.r,self.t[:-1]),(self.r,self.t+self.r),(self.r[:-1],self.t)]:
   with self.assertRaises(ValueError):transform(*pair)
 def test_reference(self):
  self.assertEqual(check(D,False),8)
  with self.assertRaises(ValueError):check(D,True)
if __name__=='__main__':unittest.main()
