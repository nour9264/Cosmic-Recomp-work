import unittest
from pathlib import Path
from heading_lock import third, second_paths

class ProfileThree(unittest.TestCase):
    def test_only_triangle_and_square(self):
        def load(stage):
            return second_paths(Path('build')/stage/'data')['jetray'][0].read_bytes()
        base,first,live=map(load,('af-tail-test','heading-test-01','heading-test-02'))
        expected=bytearray(live)
        for off in range(4,len(base),224):
            slot=base[off+160:off+164].hex()
            if slot in ('239a66f0','ba93374a'):
                source=base if slot=='239a66f0' else first
                expected[off:off+224]=source[off:off+224]
        for raw in (base,first,live,bytes(expected)):
            self.assertEqual(third('jetray',raw),expected)
        with self.assertRaises(ValueError):third('jetray',live[:-1])
    def test_others(self):
        for name,(src,_) in second_paths(Path('build/heading-test-02/data')).items():
            if name=='jetray': continue
            import struct
            base=src.read_bytes();expected=bytearray(base);count=0
            for off in range(4,len(base),224):
                if base[off+160:off+164].hex()=='ba93374a':
                    struct.pack_into('>f',expected,off+52,2.3);count+=1
            self.assertEqual(count,3)
            self.assertEqual(third(name,base),expected)
            self.assertEqual(third(name,bytes(expected)),expected)
            with self.assertRaises(ValueError):third(name,base[:-1])

if __name__=='__main__':unittest.main()
