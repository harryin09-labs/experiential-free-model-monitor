import unittest
from scripts.monitor import collect,diff
class Tests(unittest.TestCase):
    def test_hosted(self):
        p={'object':'free_catalog','data':[{'slug':'a:free','serving':'experiential'},{'slug':'b','serving':'external'}]}
        self.assertEqual(list(collect(p)),['a:free'])
    def test_nested(self):
        p={'object':'free_catalog','models':[{'slug':'a','providers':[{'serving':'experiential'},{'serving':'experiential'}]}]}
        self.assertEqual(len(collect(p)['a']['routes']),1)
    def test_empty(self):
        for p in ({},{'object':'free_catalog','data':[]}):
            with self.assertRaises(ValueError): collect(p)
    def test_unknown(self):
        with self.assertRaises(ValueError): collect({'object':'free_catalog','data':[{'slug':'a'}]})
    def test_external_only(self):
        with self.assertRaises(ValueError): collect({'object':'free_catalog','data':[{'slug':'a','serving':'external'}]})
    def test_diff(self): self.assertEqual(diff({'a':1,'b':2},{'b':3,'c':4}),(['c'],['a'],['b']))

    def test_top_level_serving_with_provider_metadata(self):
        p={'object':'free_catalog','data':[{'slug':'a:free','serving':'experiential','providers':['openai']},{'slug':'b','serving':'external','providers':['other']}]}
        self.assertEqual(list(collect(p)),['a:free'])
