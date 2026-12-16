import unittest
from upgrade_tail import default_row, repair, key, TABLE, END, parse

class Tail(unittest.TestCase):
    def setUp(self):
        self.rows = b''.join(default_row(n) for n in [6,24,5,22,1,20,4,3,11,23,10,21,2,9,19,8])
        self.data = self.rows + b''.join(key(n)+b'\x01\xbb\xbb\xbb'+key(3) for n in range(100,110)) + key(7)+TABLE
    def test_recover(self):
        out, removed=repair(self.data)
        self.assertEqual(len(out),2048)
        self.assertEqual(len(removed),1)
        before=parse(self.data[:-8]+END)
        after=parse(out)
        self.assertEqual(after.pop(key(7)),default_row(7))
        for n in removed:self.assertEqual(before.pop(key(n)),default_row(n))
        self.assertEqual(before,after)
        with self.assertRaises(ValueError):repair(out)
    def test_refuse(self):
        for d in [self.data[:-1],self.data[:-8]+key(2)+TABLE, self.data.replace(key(6)+TABLE,key(8)+TABLE,1),self.data.replace(key(1)+b'\x01\xbb\xbb\xbb'+key(0),key(1)+b'\x01\xbb\xbb\xbb'+key(3))]:
            with self.assertRaises(ValueError):repair(d)
    def test_protect(self):
        data=bytearray(self.data);data[144:148]=key(2)
        out,removed=repair(bytes(data));self.assertNotIn(24,removed);self.assertEqual(parse(out)[key(24)][24:28],key(2))
if __name__=='__main__':unittest.main()
