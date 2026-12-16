import unittest,struct
from pathlib import Path
from cb_profile import tune
class Test(unittest.TestCase):
 def test_limits(self):
  root=Path('build/heading-test-02/data/vilgax/cannonbolt')
  for file in ['atk_cb.ddf','xbx-records.bin','player-records.bin']:
   raw=(root/file).read_bytes();b=tune(file,raw);self.assertEqual(len(raw),len(b));self.assertNotEqual(raw,b);self.assertEqual(tune(file,b),b)
   with self.assertRaises(ValueError):tune(file,raw[:-1])
   if file=='atk_cb.ddf':
    for i in range(4,len(raw),224):
     slot=raw[i+160:i+164].hex();self.assertEqual(raw[i:i+100],b[i:i+100]);self.assertEqual(raw[i+104:i+224],b[i+104:i+224]);flags=struct.unpack_from('>I',b,i+100)[0]
     if slot=='caf9c3c5':self.assertEqual(flags&0x84,0)
     elif slot in ('239a66f0','ba93374a'):self.assertEqual(flags&0x84,0x80)
     else:self.assertEqual(b[i:i+224],raw[i:i+224])
   if file=='xbx-records.bin':self.assertAlmostEqual(struct.unpack_from('>f',b,48)[0],5.775,places=5)
   if file=='player-records.bin':self.assertEqual(b.count(bytes.fromhex('58ea0dcd')),5)
if __name__=='__main__':unittest.main()
