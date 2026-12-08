import unittest
from random import Random
from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from working_memory import WorkingMemory

class WorkingMemoryTests(unittest.TestCase):
    def make(self,endian='little'):
        return ByteMemory('test',endian,{'ram':AddressSpaceSpec(3,1),'word':AddressSpaceSpec(2,2)},{('ram',0):42})
    def test_isolation(self):
        a=self.make();b=WorkingMemory(a);c=b.snapshot()
        b.write_int('ram',0,1,7)
        self.assertEqual(a,c);self.assertEqual(c.read_int('ram',0,1),42)
        self.assertEqual(b.snapshot().read_int('ram',0,1),7)
    def test_atomic_rejection(self):
        b=WorkingMemory(self.make());before=b.snapshot()
        for address,payload in [(0,(1,256)),(0,(True,)),(7,(1,2)),(0,()),(True,(1,)),(0,(1,1.0))]:
            with self.assertRaises(ValueError):b.write('ram',address,payload)
            self.assertEqual(b.snapshot(),before)
        for v in (-1,256,True,1.0):
            with self.assertRaises(ValueError):b.write_int('ram',0,1,v)
            self.assertEqual(b.snapshot(),before)
    def test_unknown_and_endian(self):
        for endian in ('little','big'):
            a=self.make(endian);b=WorkingMemory(a)
            for s,p,w,v in [('word',5,2,0x1234),('ram',2,3,0),('word',6,1,None)]:
                a=a.write_int(s,p,w,v);b.write_int(s,p,w,v)
                self.assertEqual(b.snapshot(),a)
                self.assertEqual(b.read_int(s,p,w),a.read_int(s,p,w))
    def test_differential(self):
        rng=Random(15967)
        for endian in ('little','big'):
            a=self.make(endian);b=WorkingMemory(a)
            for _ in range(2000):
                s=rng.choice(('ram','word'));p=rng.randrange(8);w=rng.randrange(1,9-p)
                v=tuple(rng.choice((None,0,1,255,rng.randrange(256))) for _ in range(w))
                a=a.write(s,p,v);b.write(s,p,v)
                self.assertEqual(a,b.snapshot())
                self.assertEqual(a.read(s,p,w),b.read(s,p,w))
                self.assertEqual(a.read_int(s,p,w),b.read_int(s,p,w))
if __name__=='__main__':unittest.main()
