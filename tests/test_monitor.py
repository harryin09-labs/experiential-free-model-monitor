import unittest, datetime
from unittest.mock import patch
from scripts.monitor import collect, diff, report, fetch

def model(slug,listed=True):
    return {'slug':slug,'name':slug,'context_length':1050000,'promotional_listed':listed}
def campaign(slug,free=True,percent=0,suffix=False):
    return {'id':slug,'label':slug,'listed_slugs':[slug],'free':free,'percent_off':percent,'free_only_via_suffix':suffix}
def payload():
    return {'data':[model(s) for s in ('jev','clef','luna','astra','qwen')]+[model('paid',False)],
            'promotions':[campaign(s) for s in ('jev','clef','luna')]+[campaign('astra',suffix=True),campaign('qwen',False,25)]}
class Tests(unittest.TestCase):
    def test_five_promotions(self):
        got=collect(payload())
        self.assertEqual(len(got),5)
        self.assertEqual(sum(v['kind']=='free' for v in got.values()),4)
        self.assertEqual(got['qwen']['kind'],'discount')
        self.assertEqual(got['astra']['labels'],['Free as astra:free'])
        self.assertNotIn('paid',got)
    def test_campaign_without_row_flag(self):
        p=payload()
        for row in p['data']: row['promotional_listed']=False
        self.assertEqual(len(collect(p)),5)
    def test_empty_rejected(self):
        with self.assertRaises(ValueError): collect({'data':[model('paid',False)],'promotions':[]})
    def test_missing_campaign(self):
        p=payload(); p['promotions'].pop()
        with self.assertRaises(ValueError): collect(p)
    def test_missing_model(self):
        p=payload(); p['data'].pop(0)
        with self.assertRaises(ValueError): collect(p)
    def test_paginated(self):
        p=payload()
        pages=[{'data':p['data'][:2],'promotions':p['promotions'],'total':6,'offset':0},
               {'data':p['data'][2:],'promotions':p['promotions'],'total':6,'offset':2}]
        with patch('scripts.monitor.get_page',side_effect=pages) as get:
            self.assertEqual(len(collect(fetch())),5)
            self.assertEqual([c.args[0] for c in get.call_args_list],[0,2])
    def test_bad_pagination(self):
        with patch('scripts.monitor.get_page',return_value={'data':[model('a')],'promotions':[],'total':2,'offset':0}):
            with self.assertRaises(ValueError): fetch()
    def test_report(self):
        msg=report(datetime.datetime(2026,12,12),collect(payload()),None)
        for item in ('Listed promotions: 5','Advertised free: 4','Discounted: 1','1.05M','First promotional baseline'): self.assertIn(item,msg)
    def test_diff(self):
        self.assertEqual(diff({'a':1,'b':2},{'b':3,'c':4}),(['c'],['a'],['b']))
