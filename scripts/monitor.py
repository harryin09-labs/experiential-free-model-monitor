"""Keyless free-directory monitor; no inference calls."""
import argparse, datetime as dt, json, os, pathlib, time, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
URL='https://api.experientiallabs.ai/api/models?free=true'

def collect(payload):
    if not isinstance(payload,dict) or payload.get('object')!='free_catalog':
        raise ValueError('Unexpected catalog envelope')
    rows=payload.get('data',payload.get('models'))
    if not isinstance(rows,list) or not rows: raise ValueError('Empty or unsupported directory')
    result={}
    seen=0
    for row in rows:
        if not isinstance(row,dict): raise ValueError('Invalid row')
        routes=row.get('offers') if 'offers' in row else ([row] if row.get('serving') in ('experiential','external') else row.get('routes',row.get('providers',[row])))
        if not isinstance(routes,list) or not routes: raise ValueError('Unsupported routes')
        for route in routes:
            if not isinstance(route,dict): raise ValueError('Invalid route')
            serving=route.get('serving',row.get('serving'))
            # Unmarked offers are directory listings, not verified gateway routes.
            if serving is None and 'offers' in row and isinstance(route.get('model_id'),str) and route.get('provider'):
                serving='unverified'
            if serving not in ('experiential','external','unverified'):
                raise ValueError(f'Unknown serving type; row fields={sorted(row)}; route fields={sorted(route)}; row serving={row.get("serving")!r}; route serving={route.get("serving")!r}')
            seen+=1
            if serving=='external': continue
            slug=route.get('model_id') or route.get('slug') or row.get('catalog_slug') or row.get('slug') or row.get('id')
            if not isinstance(slug,str) or not slug.strip(): raise ValueError('Missing model ID')
            key=slug
            entry=result.setdefault(key,{'id':slug,'name':row.get('display_name') or row.get('name',slug),'routes':[]})
            details={k:v for k,v in route.items() if k in ('serving','provider','rate_limits','limits','pricing','promotion','free_kind','kind','requires_payment','context_window','expires_at','model_id','slug','free_slug','eligibility','allowance','plan','reset','free_model_id','label','conditions','free_until','limit_note','data_note')}
            details['serving']=serving
            if details not in entry['routes']: entry['routes'].append(details)
            entry['context_window']=row.get('context_length',row.get('context_window'))
    if not result or not seen: raise ValueError('No hosted free listings; preserving baseline')
    for entry in result.values(): entry['routes'].sort(key=lambda x:json.dumps(x,sort_keys=True))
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

def telegram(message):
    token=os.environ.get('TELEGRAM_BOT_TOKEN'); chat=os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat: raise RuntimeError('Telegram secrets missing')
    body=urllib.parse.urlencode({'chat_id':chat,'text':message}).encode()
    try:
        with urllib.request.urlopen('https://api.telegram.org/bot'+token+'/sendMessage',body,timeout=30) as r: result=json.load(r)
        mid=result.get('result',{}).get('message_id')
        if result.get('ok') is not True or not isinstance(mid,int) or mid<=0: raise ValueError('Unconfirmed delivery')
        return mid
    except Exception: raise RuntimeError('Telegram delivery unconfirmed') from None

def main():
    p=argparse.ArgumentParser(); p.add_argument('--dry-run',action='store_true'); p.add_argument('--force-notify',action='store_true'); p.add_argument('--fixture',type=pathlib.Path); a=p.parse_args()
    now=dt.datetime.now(ZoneInfo('Asia/Kolkata')); day=now.date().isoformat(); data=ROOT/'data'; baseline=data/'latest.json'; receipt=data/'receipts'/f'{day}.json'
    if receipt.exists() and not a.force_notify and not a.dry_run: print('Already delivered'); return
    new=collect(json.loads(a.fixture.read_text()) if a.fixture else fetch()); old=json.loads(baseline.read_text()) if baseline.exists() else {}
    if old and len(new)<len(old)*0.5: raise ValueError('Suspicious mass removal; baseline preserved')
    added,removed,changed=diff(old,new) if old else ([],[],[])
    lines=['🤖 EXPERIENTIAL LABS FREE MODEL MONITOR',now.strftime('%Y-%m-%d %H:%M IST'),'━━━━━━━━━━━━━━━━━━━━',f'Advertised free directory IDs (including unverified routes): {len(new)}','Unmarked routes may be external; gateway and account eligibility unverified.','Baseline pending' if not old else f'Added: {len(added)} | Removed: {len(removed)} | Changed: {len(changed)}']
    lines += ['\nFREE WATCHLIST']+[f'{k} | context: {v.get("context_window") or "unknown"} | routes: {", ".join(sorted({x["serving"] for x in v["routes"]}))}' for k,v in sorted(new.items())]
    for label,items in [('Added',added),('Removed',removed),('Changed',changed)]:
        if items: lines.append(label+': '+', '.join(items))
    lines += ['https://platform.experientiallabs.ai/models']
    if now.weekday()==6: lines.insert(2,'Sunday weekly checkpoint (daily comparison only)')
    msg='\n'.join(lines); print(msg)
    if a.dry_run or a.fixture: return
    if len(msg)>3900: msg=msg[:3700]+'\n[Truncated; full list in repository snapshot]'
    mid=telegram(msg); save(receipt,{'message_id':mid,'time':now.isoformat()}); save(baseline,new); save(data/'history'/f'{day}.json',new)
if __name__=='__main__': main()
