import unittest, datetime
from scripts.monitor import collect, diff, report
def row(slug,label,listed=True):
    return {'slug':slug,'name':slug,'context_window':1050000,'promotional_listed':listed,'promotions':[{'label':label}]}
class Tests(unittest.TestCase):
    def test_free(self):
        self.assertEqual(collect({'data':[row('a','Free')]})['a']['kind'],'free')
    def test_variant(self):
        self.assertEqual(collect({'data':[row('a','Free as a:free')]})['a']['kind'],'free')
    def test_discount(self):
        self.assertEqual(collect({'data':[row('a','25% off')]})['a']['kind'],'discount')
    def test_nonlisted(self):
        self.assertEqual(collect({'data':[row('a','Free',False)]}),{})
    def test_directory(self):
        with self.assertRaises(ValueError): collect({'object':'free_catalog','data':[row('a','Free')]})
    def test_unknown_schema(self):
        with self.assertRaises(ValueError): collect({'data':[{'slug':'a'}]})
    def test_empty_catalog(self):
        with self.assertRaises(ValueError): collect({'data':[]})
    def test_diff(self):
        self.assertEqual(diff({'a':1,'b':2},{'b':3,'c':4}),(['c'],['a'],['b']))
    def test_report(self):
        data=collect({'data':[row('astra','Free as astra:free'),row('qwen','25% off')]})
        msg=report(datetime.datetime(2026,12,12),data,None)
        self.assertIn('Advertised free: 1',msg)
        self.assertIn('Discounted: 1',msg)
        self.assertIn('1.05M',msg)
        self.assertIn('First promotional baseline',msg)
