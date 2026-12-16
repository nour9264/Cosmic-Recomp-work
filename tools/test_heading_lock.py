import unittest,struct,sys
from pathlib import Path
from heading_lock import convert, paths

class Test(unittest.TestCase):
    def test_tables(self):
        for name,files in paths(root).items():
            raw=files[0].read_bytes()
            self.assertEqual(raw,files[1].read_bytes())
            out=convert(name,raw)
            self.assertEqual(convert(name,out),out)
            self.assertEqual(len(raw),len(out))
            damaged=bytearray(raw);damaged[-1]^=1
            with self.assertRaises(ValueError):convert(name,bytes(damaged))
            changed=0
            for off in range(4,len(raw),224):
                before=raw[off:off+224];after=out[off:off+224]
                slot=struct.unpack_from('>I',before,160)[0]
                if slot not in (0xba93374a,0x239a66f0,0x549d5666,0xcaf9c3c5) or (name=='chromastone' and slot!=0xba93374a):
                    self.assertEqual(before,after);continue
                changed+=1
                dash=slot==0xcaf9c3c5
                self.assertEqual(struct.unpack_from('>f',after,52)[0],4 if dash else 0)
                self.assertEqual(struct.unpack_from('>f',after,64)[0],0)
                flags=struct.unpack_from('>I',after,100)[0]
                self.assertFalse(flags & 0x84)
                for i in range(0,224,4):
                    if i not in (52,64,100):self.assertEqual(before[i:i+4],after[i:i+4])
            self.assertEqual(changed,12 if name=='jetray' else 3)
if __name__=='__main__':
    root=Path(sys.argv.pop(1));unittest.main()
