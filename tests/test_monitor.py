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

    def test_live_shape_offers(self):
        p={'object':'free_catalog','data':[{'catalog_slug':'example','display_name':'Example','context_length':131072,'offers':[{'serving':'external'},{'serving':'experiential','kind':'promotion'}]},{'catalog_slug':'other','offers':[{'serving':'external'}]}]}
        got=collect(p)
        self.assertEqual(list(got),['example'])
        self.assertEqual(got['example']['context_window'],131072)
        self.assertEqual(got['example']['name'],'Example')
        self.assertEqual(len(got['example']['routes']),1)
    def test_unknown_offer_fails_closed(self):
        with self.assertRaises(ValueError): collect({'object':'free_catalog','data':[{'catalog_slug':'example','offers':[{'serving':'unknown'}]}]})

    def test_observed_unmarked_offer(self):
        p={'object':'free_catalog','data':[{'catalog_slug':'example','context_length':100,'offers':[{'provider':'example-provider','model_id':'example:free','free_until':None,'limit_note':'limited','data_note':'example'}]}]}
        route=collect(p)['example:free']['routes'][0]
        self.assertEqual(route['serving'],'unverified')
        self.assertEqual(route['limit_note'],'limited')
