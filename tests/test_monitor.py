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
    def test_featured_details(self):
        p=payload()
        def response(url):
            if url.endswith('/api/plan-discounts'): return {'models':[]}
            if '?' in url: return {'total':1228,'promotions':p['promotions']}
            return {'model':next(r for r in p['data'] if r['slug']==url.rsplit('/',1)[-1])}
        with patch('scripts.monitor.get_json',side_effect=response) as get:
            self.assertEqual(len(collect(fetch())),5)
            self.assertEqual(get.call_count,7)
    def test_bad_detail(self):
        with patch('scripts.monitor.get_json',side_effect=[{'promotions':[campaign('a')]},{'models':[]},{'model':model('b')}]):
            with self.assertRaises(ValueError): fetch()
    def test_report(self):
        msg=report(datetime.datetime(2026,12,12),collect(payload()),None)
        for item in ('Verified public offers: 5','Advertised free: 4','Discounted: 1','1.05M','First promotional baseline'): self.assertIn(item,msg)
    def test_diff(self):
        self.assertEqual(diff({'a':1,'b':2},{'b':3,'c':4}),(['c'],['a'],['b']))

    def test_discount_without_campaign(self):
        with patch('scripts.monitor.get_json',side_effect=[{'promotions':[]},{'models':[{'slug':'qwen','free':25}]},{'model':model('qwen')}]) as get:
            result=collect(fetch())
            self.assertEqual(result['qwen']['kind'],'discount')
            self.assertEqual(result['qwen']['labels'],['25% off (Free plan)'])
            self.assertEqual(get.call_count,3)
    def test_verified_empty_public_sources(self):
        with patch('scripts.monitor.get_json',side_effect=[{'promotions':[]},{'models':[]}]):
            result=collect(fetch())
        self.assertEqual(result,{})
        self.assertIn('Partial coverage',report(datetime.datetime(2026,12,14),result,None))
    def test_missing_discount_metadata(self):
        with patch('scripts.monitor.get_json',side_effect=[{'promotions':[]},{}]):
            with self.assertRaises(ValueError): fetch()
    def test_paid_plan_only_excluded(self):
        with patch('scripts.monitor.get_json',side_effect=[{'promotions':[]},{'models':[{'slug':'paid','free':0,'pro':100}]}]):
            self.assertEqual(collect(fetch()),{})

    def test_authenticated_core_and_discount(self):
        core={'listed_slugs':['new-core'],'free':True,'percent_off':100,'source':'free_core','continue_on_credits':False}
        with patch('scripts.monitor.account_campaigns',return_value=([core],True)), patch('scripts.monitor.get_json',side_effect=[{'promotions':[]},{'models':[{'slug':'qwen','free':25}]},{'model':model('new-core')},{'model':model('qwen')}]):
            p=fetch()
        self.assertTrue(p['account_checked'])
        result=collect(p)
        self.assertEqual(result['new-core']['labels'],['Free core allowance'])
        self.assertEqual(result['qwen']['kind'],'discount')
        msg=report(datetime.datetime(2026,12,14),result,None,True)
        self.assertIn('pauses at limit',msg)
        self.assertNotIn('Partial coverage',msg)

    def test_report_source_separation_and_overlap(self):
        p=payload()
        p['data'].append(model('api-extra',False))
        p['promotions'] += [
            {'listed_slugs':['api-extra','jev'],'free':True,'percent_off':100,
             'source':'free_core','continue_on_credits':False}
        ]
        msg=report(datetime.datetime(2026,12,16),collect(p),None,True)
        public, account=msg.split('🔑 ACCOUNT API BENEFITS',1)
        self.assertIn('Verified offers: 6',public)
        self.assertIn('Models: 5',public)
        self.assertIn('• qwen | 1.05M — 25% off',public)
        self.assertIn('• jev | 1.05M — Free',public)
        self.assertNotIn('api-extra',public)
        self.assertNotIn('Free core;',public)
        self.assertIn('Models: 2',account)
        self.assertIn('• api-extra | 1.05M',account)
        self.assertIn('• jev | 1.05M',account)
        self.assertIn('pauses at limit',account)
        self.assertNotIn('• qwen',account)
        self.assertIn('totals count unique models',account)
