import unittest,copy
from stock_rules import valid,changes,balances
class Rules(unittest.TestCase):
    def setUp(self):
        self.empty={'version':1,'purchases':[],'usage':[],'masters':[]}
        self.d=copy.deepcopy(self.empty)
        self.d['purchases'].append(dict(id='p1',lot='test',date='2026-12-25',supplier='test',shape='Round',size='3 MM',quality='D-F',pcs=10,ct=1,rate=100,payment=0))
    def test_valid(self):
        valid(self.d);self.assertEqual(balances(self.d)[('round','3 mm')],[1,10]);self.assertIn('Added',changes(self.empty,self.d,'staff'))
    def test_delete(self):
        with self.assertRaises(PermissionError): changes(self.d,self.empty,'staff')
    def test_overuse(self):
        n=copy.deepcopy(self.d);n['usage'].append(dict(id='u1',lot='test',date='2026-12-25',tag='',type='Ring',shape='Round',size='3 MM',karigar='',remarks='',issuedCt=2,returnCt=0,issuedPcs=2,returnPcs=0,sale=None))
        valid(n)
        with self.assertRaises(ValueError):changes(self.d,n,'admin')
    def test_duplicates(self):
        self.d['purchases'].append(self.d['purchases'][0])
        with self.assertRaises(ValueError):valid(self.d)
if __name__=='__main__':unittest.main()
