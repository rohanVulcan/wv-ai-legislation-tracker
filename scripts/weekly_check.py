"""Weekly public digest. Never mark an unread filing as screened."""
import concurrent.futures as cf,datetime as dt, json,re,os,threading,sys,time
from pathlib import Path
from urllib.parse import urljoin,parse_qs,urlparse,quote
from zoneinfo import ZoneInfo
from email.utils import format_datetime
import xml.etree.ElementTree as E
import requests
from bs4 import BeautifulSoup as Soup
R=Path(__file__).resolve().parents[1];BASE='https://www.wvlegislature.gov';SITE='https://rohanvulcan.github.io/wv-ai-legislation-tracker/';GIT='https://github.com/rohanVulcan/wv-ai-legislation-tracker';today=dt.datetime.now(ZoneInfo('America/New_York')).date();mon=today-dt.timedelta(days=today.weekday());end=(mon-dt.timedelta(days=1) if today.weekday()==0 or os.getenv('GITHUB_EVENT_NAME')=='schedule' else today);start=end-dt.timedelta(days=end.weekday());iso=today.isoformat();errors=[];local=threading.local()
def get(url):
 if not hasattr(local,'s'):local.s=requests.Session();local.s.headers['User-Agent']='WV-legislative-monitor/2.0 (weekly public bill record check)'
 for i in range(3):
  try:
   r=local.s.get(url,timeout=(8,24));r.raise_for_status();return Soup(r.content,'lxml')
  except requests.RequestException:
   if i==2:raise
   time.sleep(1+i)
def txt(e):return ' '.join(e.get_text(' ',strip=True).split())
def actions(s):
 rows=[]
 for tr in s.select('#action-table tr'):
  c=[txt(e) for e in tr.select('td')];
  if len(c)>2 and re.fullmatch(r'\d+/\d+/\d+',c[2]):rows.append([dt.datetime.strptime(c[2],'%m/%d/%y').date().isoformat(),c[0],c[1]])
 if not rows:raise ValueError('missing or unreadable official Actions table')
 return sorted(rows,key=lambda a:a[0],reverse=True)
def put(path,x): (R/path).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def read(path):return json.loads((R/path).read_text())
pat=re.compile(r'\bAI\b|artificial(?:ly)?[- ](?:intelligen(?:t|ce)|generated)|machine[- ]learning|deep[ -]?fake|synthetic (?:media|content|imag\w*|voice|audio|video)|fabricated (?:intimate|sexual)|digital (?:forger\w*|replica)|digitally (?:manipulated|fabricated)|generative (?:model|system)|foundation model|large language model|chat[ -]?bot|virtual companion|facial (?:recognition|analysis)|face geometry|age estimation|automated (?:decision|employment|profiling|processing)|solely automated|algorithmic(?:ally)?|machine.based system|predictive analytics|recommender system|computer[- ]generated (?:visual|sexual|intimate|image)|voice clon(?:ing|e)|autonomous computational|automated license.plate|digital impersonation',re.I)
def index(y,ss):
 u=f'{BASE}/Bill_Status/Bills_all_bills.cfm?year={y}&sessiontype={ss}&btype=bill';s=get(u);text=txt(s);ls=[]
 for tr in s.select('tr'):
  c=tr.select(':scope > td');
  if len(c)<2 or not c[0].a:continue
  num=txt(c[0]);a=c[0].a
  if re.fullmatch(r'[SH]B\s*\d+',num,re.I):ls.append((f'{y}-{ss}-{num.replace(" ","").upper()}',num,txt(c[1]),urljoin(u,a['href'])))
 if not ls and not ('All Bills' in text and str(y) in text and ('Filter by Chamber' in text or 'does not exist' in text)):raise ValueError('unrecognized session index; not recorded as empty')
 count=re.search(r'([\d,]+) Total Bills',text)
 if count and int(count[1].replace(',',''))!=len(ls):raise ValueError('index row count mismatch')
 return ls

def screen(row):
 key,num,title,page=row;y,ss,b=key.split('-');s=get(page);docs=[]
 for a in s.select('table.bstat a[href]'):
  doc=parse_qs(urlparse(a['href']).query).get('billdoc',[''])[0]
  if doc and txt(a).lower()=='html' and doc not in docs:docs.append(doc)
 docs.sort(key=lambda f:(not bool(re.search(r' (intr|org)\.',f,re.I)),f));
 if not docs:raise ValueError('no posted bill text yet; will retry')
 doc=docs[0];u=f'{BASE}/Bill_Text_HTML/{y}_SESSIONS/{ss}/bills/'+quote(doc);t=txt(get(u));
 if len(t)<200 or not re.search(r'legislature|A BILL|Be it enacted',t,re.I):raise ValueError('unrecognized bill text; will retry')
 m=pat.search(t);mt=pat.search(title)
 if not (m or mt):return key,None
 try:acts=actions(s);filed=min((a[0] for a in acts if re.search(r'filed for introduction|introduced in|originat',a[2],re.I)),default=None)
 except ValueError:filed=None
 return key,{'label':num,'session':f'{y} {ss}','title':title,'url':page,'text_url':u,'filed':filed,'found':iso,'match':(m or mt)[0],'excerpt':(t[max(0,m.start()-55):m.end()+90] if m else title)}

def main():
 d=read('bills.json');st=read('data/monitor-v2.json');items=d['bills'];actlines=[];bstart=start.isoformat();bend=end.isoformat();week=bstart;oldhist=read('alerts/history.json') if (R/'alerts/history.json').exists() else [];newrec=False
 def load(item):return actions(get(item['url']))
 with cf.ThreadPoolExecutor(4) as pool:
  fut={pool.submit(load,v):v for v in items}
  for f in cf.as_completed(fut):
   v=fut[f];key=v['key'];
   try:rows=f.result()
   except Exception as e:errors.append(f'{key}: {e}');continue
   prev=st['actions'].get(key,[]);known={tuple(a) for a in prev};st['actions'][key]=rows
   for a in rows:
    if a[0]>iso:continue
    msg=f"[{v['bill_number']} · {v['session']}]({v['url']}) — {a[0]}: {a[1]} {a[2]}";aid=key+'|'+repr(a)
    if bstart<=a[0]<=bend:actlines.append(msg)
    elif a[0]<bstart and prev and tuple(a) not in known:st['late_actions'][aid]={'reported':iso,'report_week':week,'msg':msg}
   date,ch,desc=rows[0];la=(ch+': ' if ch else '')+desc
   if (date,la)!=(v['last_action_date'],v['last_action']):v.update(last_action_date=date,last_action=la);newrec=True
 if newrec:d['as_of']=iso;put('bills.json',d)
 extra=[v['msg'] for v in st['late_actions'].values() if v.get('report_week')==week];checked=[];queue=[]
 for y,ss in [(2027,'RS')]+([(2026,f'{i}X') for i in range(1,8)] if today.year<=2026 else []):
  try:ls=index(y,ss);checked.append(f'{y} {ss}: {len(ls)} posted bill entries.');queue.extend(r for r in ls if r[0] not in st['screened'])
  except Exception as e:errors.append(f'{y} {ss} index: {e}')
 with cf.ThreadPoolExecutor(4) as pool:
  fs={pool.submit(screen,r):r for r in queue}
  for f in cf.as_completed(fs):
   r=fs[f]
   try:key,flag=f.result()
   except Exception as e:
    errors.append(f'{r[0]}: {e}');
    if pat.search(r[2]) and r[0] not in st['flags']:st['flags'][r[0]]={'label':r[1],'session':r[0].rsplit('-',1)[0],'title':r[2],'url':r[3],'text_url':r[3],'filed':None,'found':iso,'report_week':week,'match':'title match; text pending','excerpt':r[2]}
    continue
   st['screened'][key]=iso
   if flag:
    flag['report_week']=st['flags'].get(key,{}).get('report_week',week)
    if key in st['flags']:flag['found']=st['flags'][key]['found']
    st['flags'][key]=flag
 flags=[v for v in st['flags'].values() if v.get('report_week')==week];newlines=[f"[{v['label']} · {v['session']}]({v['url']}) — {v['title']} (filed/introduced: {v['filed'] or 'not yet verified'}; first identified {v['found']}; [text]({v['text_url']}), match: {v['match']})." for v in sorted(flags,key=lambda r:(r['found'],r['label']))];actlines=sorted(set(actlines));summary=f'Actions from {bstart} through {bend} (Eastern); filings through {iso}.';report={'week_of':week,'through':bend,'checked':iso,'summary':summary,'actions':actlines,'new_bills':newlines,'backfills':sorted(set(extra)),'errors':errors,'indexes':checked};(R/'alerts').mkdir(exist_ok=True)
 put('data/monitor-v2.json',st);put('alerts/latest.json',report);hist=[h for h in oldhist if h.get('week_of')!=week]+[report];hist.sort(key=lambda r:r['week_of']);put('alerts/history.json',hist);(R/'alerts/LAST_CHECKED.txt').write_text(iso+'\n')
 def lines(ls):return '\n'.join('- '+v for v in ls) if ls else ('No matches in records successfully read; see coverage warnings.' if errors else 'None.')
 body=f"# WV AI bill alert — week of {week}\n\n{summary}\n\n## Tracked bills with a dated action\n{lines(actlines)}\n\n## Newly identified AI filings — 2027 regular session and any late 2026 special session\n{lines(newlines)}\n\nKeyword matches are leads for analyst confirmation, not automatically confirmed AI bills. Unread texts are retried.\n\n## Older actions newly posted or corrected\n{lines(report['backfills'])}\n\n## Source coverage\n{len(items)} tracked bills (including the related-policy list).\n"+'\n'.join('- '+v for v in checked)+'\n';
 if errors:body+='\n**Coverage warning — incomplete or pending**\n'+lines(errors)+'\n'
 body+=f'\n[Public dashboard]({SITE}) · [Official bill indexes]({BASE}/Bill_Status/bill_status.cfm)\n';(R/'alerts/latest.md').write_text(body);(R/'alerts'/f'{week}.md').write_text(body)
 rss=E.Element('rss',version='2.0');channel=E.SubElement(rss,'channel');
 def el(p,t,s):E.SubElement(p,t).text=s
 el(channel,'title','West Virginia AI legislation — weekly alert');el(channel,'link',SITE);el(channel,'description','Legislative actions and newly identified 2027 AI filings.');
 for h in reversed(hist[-52:]):
  it=E.SubElement(channel,'item');el(it,'title','WV AI bill alert — '+h['week_of']);u=GIT+'/blob/main/alerts/'+h['week_of']+'.md';el(it,'link',u);E.SubElement(it,'guid',isPermaLink='false').text='wv-ai-'+h['week_of']+'-'+h['checked'];el(it,'pubDate',format_datetime(dt.datetime.fromisoformat(h['checked']+'T13:00:00+00:00')));el(it,'description','Actions: '+('; '.join(h.get('actions',[])) or 'none identified')+'. New AI filings: '+('; '.join(h.get('new_bills',[])) or 'none identified')+('. Coverage incomplete.' if h.get('errors') else '.'))
 E.ElementTree(rss).write(R/'feed.xml',encoding='utf-8',xml_declaration=True);print(body);return len(errors)
if __name__=='__main__':main()
