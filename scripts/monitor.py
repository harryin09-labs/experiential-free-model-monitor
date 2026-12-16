"""Monitor public catalog promotions, not the aggregated free directory."""
import argparse, datetime as dt, json, os, pathlib, time, urllib.request, urllib.parse, html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
URL='https://api.experientiallabs.ai/api/models'

def collect(payload):
    rows=payload.get('data',payload.get('models'))
    campaigns=payload.get('promotions')
    if not isinstance(rows,list) or not isinstance(campaigns,list):
        raise ValueError('Missing catalog rows or top-level campaigns')
    index={}
    for row in rows:
        slug=row.get('slug') or row.get('catalog_slug')
        if slug: index[slug]=row
    result={}
    for p in campaigns:
        if not isinstance(p.get('listed_slugs'),list):
            raise ValueError('Missing campaign listed_slugs')
        for slug in p['listed_slugs']:
            if slug not in index: raise ValueError('Listed promotion missing from catalog: '+slug)
            row=index[slug]
            percent=p.get('percent_off',0)
            free=p.get('free') is True or percent==100
            kind='free' if free else 'discount' if isinstance(percent,(int,float)) and 0<percent<100 else 'other'
            label=('Free as '+slug+':free' if p.get('free_only_via_suffix') and not slug.endswith(':free') else 'Free') if free else (f'{percent:g}% off' if kind=='discount' else p.get('label','Other offer'))
            entry=result.setdefault(slug,{'name':row.get('name') or row.get('display_name') or slug,'context':row.get('context_window') or row.get('context_length') or row.get('context_tokens') or row.get('max_input_tokens'),'labels':[],'kind':kind,'campaigns':[]})
            if kind=='free' or (kind=='discount' and entry['kind']=='other'): entry['kind']=kind
            if p.get('source')=='plan_discount': label+=' (Free plan)'
            if p.get('source')=='free_core': label='Free core allowance'
            if p.get('source')=='retiring_benefit': label+=' (retained benefit)'
            if label not in entry['labels']: entry['labels'].append(label)
            entry['campaigns'].append({k:p.get(k) for k in ('label','free','percent_off','free_only_via_suffix','requires_payment','requires_payment_method','display_only','free_input_tokens_per_day','free_output_tokens_per_day','source','continue_on_credits','ends_at')})
    missing=[slug for slug,row in index.items() if row.get('promotional_listed') is True and slug not in result]
    if missing: raise ValueError('Campaign metadata missing for listed models: '+str(missing))
    if not result and not payload.get('public_sources_checked'): raise ValueError('No listed promotions found; refusing unverified zero report')
    for v in result.values():
        v['labels'].sort()
        v['campaigns'].sort(key=lambda x:json.dumps(x,sort_keys=True))
    return result

def get_json(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'HSL-Free-Monitor/0.4'}),timeout=30) as r:
                return json.load(r)
        except (OSError,ValueError):
            if i==2: raise
            time.sleep(2**i)

def account_campaigns():
    key=os.environ.get('EXPLABS_API_KEY')
    if not key: return [],False
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    request=urllib.request.Request('https://api.experientiallabs.ai/api/v1/credits',headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=30) as response:
            plan=json.load(response)['data']['plan']
        if not isinstance(plan,dict) or plan.get('tier')!='free' or 'free_core' not in plan or 'retiring_benefits' not in plan:
            raise ValueError('Free plan metadata unavailable')
        out=[]
        core=plan['free_core']
        if core is not None:
            if not isinstance(core['models'],list) or type(core['continue_on_credits']) is not bool: raise ValueError('Invalid core metadata')
            for model in core['models']:
                out.append({'listed_slugs':[model['slug']],'free':True,'percent_off':100,'source':'free_core','label':'Free core allowance','continue_on_credits':core['continue_on_credits']})
        for benefit in plan['retiring_benefits']:
            if benefit['plan']!='free': continue
            expiry=dt.datetime.fromisoformat(benefit['ends_at'].replace('Z','+00:00'))
            percent=benefit['percent_off']
            if type(percent) not in (int,float) or not 0<=percent<=100: raise ValueError('Invalid benefit discount')
            if expiry>dt.datetime.now(dt.timezone.utc) and percent:
                out.append({'listed_slugs':[benefit['slug']],'free':percent==100,'percent_off':percent,'source':'retiring_benefit','label':'Retained plan benefit','ends_at':benefit['ends_at']})
        return out,True
    except Exception:
        raise RuntimeError('Authenticated Free-plan metadata unavailable; check repository key and plan') from None

def fetch():
    # The global campaign list is included in the catalog envelope.
    # Resolve only the featured slugs through the documented detail endpoint.
    page=get_json(URL+'?limit=1&offset=0')
    campaigns=page.get('promotions')
    if not isinstance(campaigns,list):
        raise ValueError('Public catalog returned no campaigns; cannot verify promotional section')
    account,checked=account_campaigns()
    campaigns=list(campaigns)+account
    slugs=set()
    for p in campaigns:
        listed=p.get('listed_slugs')
        if not isinstance(listed,list) or any(not isinstance(x,str) or not x for x in listed):
            raise ValueError('Invalid campaign listed_slugs')
        slugs.update(listed)
    discounts=get_json('https://api.experientiallabs.ai/api/plan-discounts').get('models')
    if not isinstance(discounts,list): raise ValueError('Missing plan discounts')
    for d in discounts:
        percent=d.get('free')
        if type(percent) not in (int,float) or not 0<=percent<=100: raise ValueError('Invalid Free-plan discount')
        if percent:
            slug=d.get('slug')
            if not isinstance(slug,str) or not slug: raise ValueError('Missing discount slug')
            slugs.add(slug)
            campaigns.append({'listed_slugs':[slug],'free':percent==100,'percent_off':percent,'label':'Free-plan discount','source':'plan_discount'})
    if len(slugs)>200:
        raise ValueError('Unexpected number of featured campaign slugs')
    rows=[]
    for slug in sorted(slugs):
        detail=get_json(URL+'/'+urllib.parse.quote(slug,safe=''))
        if not isinstance(detail,dict): raise ValueError('Invalid model detail')
        row=detail.get('model',detail.get('data',detail))
        if not isinstance(row,dict): raise ValueError('Invalid model detail envelope')
        actual=row.get('slug') or row.get('catalog_slug')
        if actual!=slug: raise ValueError('Model detail slug mismatch: '+slug+'; fields='+str(sorted(row)))
        rows.append(row)
    print(f'Catalog total: {page.get("total","unknown")}; campaigns: {len(campaigns)}; featured models: {len(rows)}')
    return {'data':rows,'promotions':campaigns,'public_sources_checked':True,'account_checked':checked}

def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n',encoding='utf-8'); temp.replace(path)

def diff(old,new):
    return sorted(new.keys()-old.keys()),sorted(old.keys()-new.keys()),sorted(k for k in old.keys()&new.keys() if old[k]!=new[k])

FOOTER = 'Sent By:- Github-<a href="https://github.com/harryin09-labs/experiential-free-model-monitor">experiential-free-model-monitor</a>'

def telegram(message):
    token=os.environ.get('TELEGRAM_BOT_TOKEN'); chat=os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat: raise RuntimeError('Telegram secrets missing')
    body=urllib.parse.urlencode({'chat_id':chat,'text':html.escape(message)+'\n\n'+FOOTER,'parse_mode':'HTML','disable_web_page_preview':'true'}).encode()
    try:
        with urllib.request.urlopen('https://api.telegram.org/bot'+token+'/sendMessage',body,timeout=30) as r: result=json.load(r)
        mid=result.get('result',{}).get('message_id')
        if result.get('ok') is not True or not isinstance(mid,int) or mid<=0: raise ValueError('Unconfirmed delivery')
        return mid
    except Exception: raise RuntimeError('Telegram delivery unconfirmed') from None

def format_context(context):
    if isinstance(context,(int,float)):
        return f'{context/1000000:.3g}M' if context>=1000000 else f'{context/1000:.0f}K' if context>=1000 else str(context)
    return context or 'context not listed'

def report(now,new,old,account_checked=False):
    free=[(k,v) for k,v in new.items() if v['kind']=='free']
    discount=[(k,v) for k,v in new.items() if v['kind']=='discount']
    other=[(k,v) for k,v in new.items() if v['kind']=='other']
    lines=['🤖 EXPERIENTIAL LABS FREE MODEL MONITOR',now.strftime('📅 %d %B %Y • %H:%M IST'),'━━━━━━━━━━━━━━━━━━━━','📊 FREE-PLAN OFFER SUMMARY' if account_checked else '📊 PUBLIC OFFER SUMMARY',f'🎁 Verified offers: {len(new)}' if account_checked else f'🎁 Verified public offers: {len(new)}',f'🆓 Advertised free: {len(free)}',f'🏷️ Discounted: {len(discount)}',f'❔ Other offers: {len(other)}']
    # Public listing metadata and account entitlements are different sources.
    public=[]; account=[]
    for slug,v in new.items():
        if any(p.get('source') not in ('free_core','retiring_benefit') for p in v['campaigns']):
            public.append((slug,v))
        if any(p.get('source') in ('free_core','retiring_benefit') for p in v['campaigns']):
            account.append((slug,v))
    lines+=['━━━━━━━━━━━━━━━━━━━━','🌐 PUBLIC CATALOG PROMOTIONS & DISCOUNTS',f'Models: {len(public)}']
    if not public: lines.append('None returned by public sources.')
    for slug,v in sorted(public,key=lambda x:x[1]['name'].lower()):
        terms=[]
        for p in v['campaigns']:
            if p.get('source') in ('free_core','retiring_benefit'): continue
            percent=p.get('percent_off') or 0
            if p.get('free') or percent==100:
                label='Free as '+slug.removesuffix(':free')+':free' if p.get('free_only_via_suffix') else 'Free'
            else: label=f'{percent:g}% off' if percent else (p.get('label') or 'Other offer')
            if p.get('source')=='plan_discount': label+=' (Free plan)'
            if p.get('display_only'): label+=' (display only)'
            if p.get('requires_payment_method') or p.get('requires_payment'): label+='; payment eligibility required'
            terms.append(label)
        lines.append(f'• {v["name"]} | {format_context(v["context"])} — '+', '.join(dict.fromkeys(terms)))
    lines+=['━━━━━━━━━━━━━━━━━━━━','🔑 ACCOUNT API BENEFITS',f'Models: {len(account)}' if account_checked else 'Not checked']
    if account_checked and not account: lines.append('No account benefits returned.')
    for slug,v in sorted(account,key=lambda x:x[1]['name'].lower()):
        context=format_context(v['context'])
        terms=[]
        for p in v['campaigns']:
            if p.get('source')=='free_core':
                terms.append('Free core; shared allowance; '+('may bill after limit' if p.get('continue_on_credits') else 'pauses at limit'))
            elif p.get('source')=='retiring_benefit':
                terms.append(f"{p.get('percent_off'):g}% off; retained benefit until {p.get('ends_at')}")
        lines += [f'• {v["name"]} | {context}', '   '+', '.join(dict.fromkeys(terms))]
    lines.append('Website card visibility is not independently verified. Account API benefits may overlap with or extend the website promotional section; totals count unique models.')
    lines+=['━━━━━━━━━━━━━━━━━━━━','📈 DAILY CHANGES']
    if old is None: lines.append('First promotional baseline')
    else:
        a,r,c=diff(old,new)
        lines += [f'🟢 Added: {len(a)}',f'🔴 Removed: {len(r)}',f'🔄 Changed: {len(c)}']
        for label,ids in [('Added',a),('Removed',r),('Changed',c)]:
            if ids: lines.append(label+': '+', '.join(ids))
    if not account_checked: lines.append('⚠️ Partial coverage: account-specific Free core benefits not checked. Zero public offers does not mean zero dashboard offers.')
    else: lines.append('ℹ️ Free core and retained benefits checked against account metadata.')
    lines+=['━━━━━━━━━━━━━━━━━━━━','ℹ️ Public offers; account eligibility and limits apply.','💵 Inference calls: 0','🔗 https://platform.experientiallabs.ai/models']
    return '\n'.join(lines)

def delivered_for_scope(receipt, authenticated):
    if not receipt.exists(): return False
    saved=json.loads(receipt.read_text())
    return not authenticated or saved.get('account_checked') is True

def main():
    p=argparse.ArgumentParser(); p.add_argument('--dry-run',action='store_true'); p.add_argument('--force-notify',action='store_true'); p.add_argument('--fixture',type=pathlib.Path); a=p.parse_args()
    now=dt.datetime.now(ZoneInfo('Asia/Kolkata')); day=now.date().isoformat(); data=ROOT/'data'/'offers_v6'; baseline=data/'latest.json'; receipt=data/'receipts'/f'{day}.json'
    if delivered_for_scope(receipt,bool(os.environ.get('EXPLABS_API_KEY'))) and not a.force_notify and not a.dry_run and not a.fixture: print('Already delivered'); return
    try:
        payload=json.loads(a.fixture.read_text()) if a.fixture else fetch()
        new=collect(payload)
    except Exception as exc:
        if not a.dry_run and not a.fixture:
            alert=data/'alerts'/f'{day}.json'
            if not alert.exists():
                mid=telegram('⚠️ EXPERIENTIAL LABS MONITOR — COLLECTION FAILED\n'+now.strftime('%d %B %Y • %H:%M IST')+'\nPublic offer metadata unavailable. Previous baseline preserved. Backup will retry.')
                save(alert,{'message_id':mid,'time':now.isoformat()})
        raise
    old=json.loads(baseline.read_text()) if baseline.exists() else None
    msg=report(now,new,old,payload.get('account_checked',False)); print(msg)
    if a.dry_run or a.fixture: return
    if len(msg)>3900: msg=msg[:3600]+'\n[Full details in repository snapshot]'
    mid=telegram(msg); print(f'Telegram delivery confirmed: message_id={mid}'); save(receipt,{'message_id':mid,'time':now.isoformat(),'account_checked':payload.get('account_checked',False)}); save(baseline,new); save(data/'history'/f'{day}.json',new)
if __name__=='__main__': main()
