from pathlib import Path
import struct,unittest
from heading_lock import paths,convert,second
class Profile(unittest.TestCase):
 def test_goop(self):
  raw=Path('build/af-tail-test/data/vilgax/goop/atk_gp.ddf').read_bytes()
  out=second('goop',raw);self.assertEqual(second('goop',out),out)
  expected=bytearray(raw)
  for off in (4,3140,5380):
   struct.pack_into('>f',expected,off+52,2.)
   struct.pack_into('>I',expected,off+100,0x41e30)
  self.assertEqual(out,bytes(expected))
 def test_changes(self):
  for name,(p,_) in paths(Path('build/af-tail-test/data')).items():
   raw=p.read_bytes();first=convert(name,raw);out=second(name,first)
   self.assertEqual(out,second(name,raw));self.assertEqual(out,second(name,out))
   self.assertEqual(len(out),len(raw));self.assertEqual(out[:4],raw[:4])
   with self.assertRaises(ValueError):second(name,out[:-1]+bytes([out[-1]^1]))
   for off in range(4,len(raw),224):
    row=slice(off,off+224);slot=struct.unpack_from('>I',raw,off+160)[0]
    if name=='chromastone' and slot==0x549d5666:
     self.assertEqual(struct.unpack_from('>f',out,off+52)[0],0)
     self.assertGreater(struct.unpack_from('>f',out,off+64)[0],0)
     self.assertEqual(struct.unpack_from('>I',out,off+100)[0]&0x84,0x80)
     for i in range(0,224,4):
      if i not in (64,100):self.assertEqual(out[row][i:i+4],raw[row][i:i+4])
    else:self.assertEqual(out[row],(raw if slot==0xba93374a else first)[row])
if __name__=='__main__':unittest.main()
