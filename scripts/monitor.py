"""Monitor public catalog promotions, not the aggregated free directory."""
import argparse, datetime as dt, json, os, pathlib, time, urllib.request, urllib.parse, html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
URL='https://api.experientiallabs.ai/api/models'

def collect(payload):
    if not isinstance(payload,dict) or payload.get('object')=='free_catalog':
        raise ValueError('Expected full catalog, not free directory')
    rows=payload.get('data',payload.get('models'))
    if not isinstance(rows,list) or not rows: raise ValueError('Unsupported full catalog envelope: '+str(sorted(payload)))
    result={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('promotional_listed'),bool):
            raise ValueError('Missing promotional_listed marker; fields='+str(sorted(row)))
        if not row['promotional_listed']: continue
        slug=row.get('slug') or row.get('id') or row.get('catalog_slug')
        if not isinstance(slug,str) or not slug: raise ValueError('Missing promotion slug')
        promos=row.get('promotions')
        if not isinstance(promos,list) or not promos: raise ValueError('Missing promotions for '+slug)
        labels=[]
        for p in promos:
            if not isinstance(p,dict): raise ValueError('Invalid promotion')
            if p.get('listed') is False: continue
            label=p.get('label')
            if not isinstance(label,str) or not label.strip(): raise ValueError('Missing promotion label')
            labels.append(label.strip())
        if not labels: raise ValueError('No listed promotion for '+slug)
        free=any(x.lower()=='free' or x.lower().startswith('free as ') for x in labels)
        discount=not free and any('%' in x and 'off' in x.lower() for x in labels)
        result[slug]={'name':row.get('name') or row.get('display_name') or slug,'context':row.get('context_window',row.get('context_length')),'labels':sorted(set(labels)),'kind':'free' if free else 'discount' if discount else 'other'}
    return result

def fetch():
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL,headers={'Accept':'application/json','User-Agent':'HSL-Free-Monitor/0.1'}),timeout=30) as r:
                return json.load(r)
        except (OSError,ValueError):
            if i==2: raise
            time.sleep(2**i)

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
    now=dt.datetime.now(ZoneInfo('Asia/Kolkata')); day=now.date().isoformat(); data=ROOT/'data'/'promotions'; baseline=data/'latest.json'; receipt=data/'receipts'/f'{day}.json'
    if receipt.exists() and not a.force_notify and not a.dry_run: print('Already delivered'); return
    new=collect(json.loads(a.fixture.read_text()) if a.fixture else fetch()); old=json.loads(baseline.read_text()) if baseline.exists() else None
    msg=report(now,new,old); print(msg)
    if a.dry_run or a.fixture: return
    if len(msg)>3900: msg=msg[:3600]+'\n[Full details in repository snapshot]'
    mid=telegram(msg); save(receipt,{'message_id':mid,'time':now.isoformat()}); save(baseline,new); save(data/'history'/f'{day}.json',new)
if __name__=='__main__': main()
