import unittest,struct
from cb_walk_reentry import DATA,inputs,WALK,IDLE,BEFORE,digest
from cb_walk_roles import apply,AFTER,validate_bank

def lookup(rec,key):
    count=struct.unpack_from('>I',rec,24)[0]
    rows=list(struct.iter_unpack('>BB2xI20x',rec[28:28+28*count]))
    def find(role): return [clip for r,var,clip in rows if (r,var)==(role,0)]
    return find(key) or find(0)

class WalkRoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a,cls.b=inputs(DATA)
        cls.new,cls.table=apply(cls.a,cls.b)
    def test_native_lookup(self):
        original,_=apply(self.new,self.table,undo=True)
        self.assertEqual(lookup(original,5),[IDLE,0xc14e9481])
        for key in (0,1):self.assertEqual(lookup(self.new,key),[IDLE])
        for key in (3,4,5,7,8):self.assertEqual(lookup(self.new,key),[WALK])
        for key,val in [(9,0x548fcee2),(13,0x324c54f3),(14,0x4b90d0a8),(72,0xc14e9481),(73,0xaccf3bf9),(74,0x5fe012f0)]:self.assertEqual(lookup(self.new,key),[val])
    def test_scope(self):
        r,d=apply(self.new,self.table,undo=True)
        self.assertEqual([i for i in range(len(r)) if r[i]!=self.new[i]],[84,1372,1400,1428]);self.assertEqual(d.replace(r,self.new,1),self.table)
        self.assertEqual((digest(r),digest(d)),BEFORE);self.assertEqual((digest(self.new),digest(self.table)),AFTER)
    def test_repeat(self):
        self.assertEqual(apply(self.new,self.table),(self.new,self.table));pair=apply(self.new,self.table,undo=True);self.assertEqual(apply(*pair,undo=True),pair)
    def test_unknown(self):
        old,t=apply(self.new,self.table,undo=True)
        for x,y in [(old,self.table),(self.new,t),(old,t+old),(old,t[:-1]),(old[:-1],t)]:
            with self.assertRaises(ValueError):apply(x,y)
    def test_streams(self):self.assertEqual(validate_bank(DATA),8)
if __name__=='__main__':unittest.main()
