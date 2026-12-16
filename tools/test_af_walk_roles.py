import unittest,struct
from af_walk_roles import apply,read,DATA,validate_banks,FILES

class Walk(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.old=apply(read(DATA),undo=True);cls.new=apply(cls.old)
 def test_native_roles(self):
  for name,b in list(self.new.items())[:3]:
   with self.subTest(name=name):
    n=int.from_bytes(b[24:28],'big');rows=list(struct.iter_unpack('>BB2xI20x',b[28:28+n*28]));get=lambda r:[k for role,var,k in rows if role==r and var==0]
    self.assertEqual(get(0),get(1));self.assertEqual(len(get(0)),1);self.assertEqual(get(5),get(7));self.assertEqual(len(get(5)),1)
    self.assertEqual([get(i) for i in (72,73,74)],[[x[2]] for x in rows[-3:]])
 def test_exact_scope(self):
  t=FILES[-1];merged=self.old[t]
  for f,positions in zip(FILES[:3],([84,1288,1316,1344],[84,1344,1372,1400],[84,1484,1512,1540])):
   a,b=self.old[f],self.new[f];self.assertEqual(len(a),len(b));self.assertEqual([i for i in range(len(a)) if a[i]!=b[i]],positions);merged=merged.replace(a,b,1)
  self.assertEqual(merged,self.new[t]);cb=(DATA/'vilgax/cannonbolt/player-records.bin').read_bytes();self.assertEqual(merged.count(cb),1)
 def test_repeat_and_undo(self):
  self.assertEqual(apply(self.new),self.new);self.assertEqual(apply(self.new,undo=True),self.old);self.assertEqual(apply(self.old,undo=True),self.old)
 def test_drift(self):
  for name in FILES:
   for wrong in (self.old[name][:-1],self.new[name]):
    with self.assertRaises(ValueError):apply({**self.old,name:wrong})
 def test_streams(self):self.assertEqual(validate_banks(DATA),(8,12))
if __name__=='__main__':unittest.main()
