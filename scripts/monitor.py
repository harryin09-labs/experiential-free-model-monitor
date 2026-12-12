"""Monitor public catalog promotions, not the aggregated free directory."""
import argparse, datetime as dt, json, os, pathlib, time, urllib.request, urllib.parse, html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
URL='https://api.experientiallabs.ai/api/models'

def collect(payload):
    rows=payload.get('data',payload.get('models'))
    campaigns=payload.get('promotions')
    if not isinstance(rows,list) or not rows or not isinstance(campaigns,list):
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
            if label not in entry['labels']: entry['labels'].append(label)
            entry['campaigns'].append({k:p.get(k) for k in ('label','free','percent_off','free_only_via_suffix','requires_payment','requires_payment_method','display_only','free_input_tokens_per_day','free_output_tokens_per_day')})
    missing=[slug for slug,row in index.items() if row.get('promotional_listed') is True and slug not in result]
    if missing: raise ValueError('Campaign metadata missing for listed models: '+str(missing))
    if not result: raise ValueError('No listed promotions found; refusing unverified zero report')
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

def fetch():
    # The global campaign list is included in the catalog envelope.
    # Resolve only the featured slugs through the documented detail endpoint.
    page=get_json(URL+'?limit=1&offset=0')
    campaigns=page.get('promotions')
    if not isinstance(campaigns,list) or not campaigns:
        raise ValueError('Public catalog returned no campaigns; cannot verify promotional section')
    slugs=set()
    for p in campaigns:
        listed=p.get('listed_slugs')
        if not isinstance(listed,list) or any(not isinstance(x,str) or not x for x in listed):
            raise ValueError('Invalid campaign listed_slugs')
        slugs.update(listed)
    if not slugs or len(slugs)>200:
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
    return {'data':rows,'promotions':campaigns}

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

def report(now,new,old):
    free=[(k,v) for k,v in new.items() if v['kind']=='free']
    discount=[(k,v) for k,v in new.items() if v['kind']=='discount']
    other=[(k,v) for k,v in new.items() if v['kind']=='other']
    lines=['🤖 EXPERIENTIAL LABS FREE MODEL MONITOR',now.strftime('📅 %d %B %Y • %H:%M IST'),'━━━━━━━━━━━━━━━━━━━━','📊 PROMOTIONAL SUMMARY',f'🎁 Listed promotions: {len(new)}',f'🆓 Advertised free: {len(free)}',f'🏷️ Discounted: {len(discount)}',f'❔ Other offers: {len(other)}']
    for heading,items in [('🆓 FREE MODELS',free),('🏷️ DISCOUNTED MODELS',discount),('❔ OTHER OFFERS',other)]:
        if not items: continue
        lines+=['━━━━━━━━━━━━━━━━━━━━',heading]
        for i,(slug,v) in enumerate(sorted(items,key=lambda x:x[1]['name'].lower()),1):
            context=v['context']
            if isinstance(context,(int,float)):
                context=(f'{context/1000000:g}M' if context>=1000000 else f'{context/1000:g}K' if context>=1000 else str(context))
            lines += [f'{i}. {v["name"]}',f'   Offer: {", ".join(v["labels"])}',f'   Context: {context or "not listed"}']
    lines+=['━━━━━━━━━━━━━━━━━━━━','📈 DAILY CHANGES']
    if old is None: lines.append('First promotional baseline')
    else:
        a,r,c=diff(old,new)
        lines += [f'🟢 Added: {len(a)}',f'🔴 Removed: {len(r)}',f'🔄 Changed: {len(c)}']
        for label,ids in [('Added',a),('Removed',r),('Changed',c)]:
            if ids: lines.append(label+': '+', '.join(ids))
    lines+=['━━━━━━━━━━━━━━━━━━━━','ℹ️ Public offers; account eligibility and limits apply.','💵 Inference calls: 0','🔗 https://platform.experientiallabs.ai/models']
    return '\n'.join(lines)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--dry-run',action='store_true'); p.add_argument('--force-notify',action='store_true'); p.add_argument('--fixture',type=pathlib.Path); a=p.parse_args()
    now=dt.datetime.now(ZoneInfo('Asia/Kolkata')); day=now.date().isoformat(); data=ROOT/'data'/'promotions_v3'; baseline=data/'latest.json'; receipt=data/'receipts'/f'{day}.json'
    if receipt.exists() and not a.force_notify and not a.dry_run: print('Already delivered'); return
    new=collect(json.loads(a.fixture.read_text()) if a.fixture else fetch()); old=json.loads(baseline.read_text()) if baseline.exists() else None
    if old and len(new)<len(old)*0.5: raise ValueError('Suspicious promotion removal; baseline preserved')
    msg=report(now,new,old); print(msg)
    if a.dry_run or a.fixture: return
    if len(msg)>3900: msg=msg[:3600]+'\n[Full details in repository snapshot]'
    mid=telegram(msg); print(f'Telegram delivery confirmed: message_id={mid}'); save(receipt,{'message_id':mid,'time':now.isoformat()}); save(baseline,new); save(data/'history'/f'{day}.json',new)
if __name__=='__main__': main()
