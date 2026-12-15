"""Private, localhost-only profile dashboard. Start with python server.py."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json, threading, secrets, hashlib, tempfile, webbrowser, sys, re
from collections import Counter
from enrichment import normalize, Coresignal, enrich, slug, name_matches, atomic_json, ApiError, is_skipped
from excel_export import workbook, export
from providers import provider, profile_key, normalize_pdl, normalize_enrichlayer, normalize_crustapi, normalize_harvestapi, PROVIDERS, CollectionCancelled
from storage import Store, PRESETS
from excel_recovery import compare, manifest, from_manifest

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'local_data'
TOKEN=secrets.token_urlsafe(32)
SAMPLE=json.loads((ROOT/'sample_profile.json').read_text(encoding='utf-8'))
lock=threading.RLock()
STORE=None
state={'workbook':None,'filename':None,'community':None,'members':[], 'profiles':{},'cache':{profile_key(SAMPLE):SAMPLE},
       'activity':None,'statuses':{},'provider':None,'remaining':None,'spent':None,'running':False,'stop':False,'message':'Choose a community or upload an Excel workbook','error':None}
saved={}
def store():
    global STORE
    if STORE is None or STORE.base!=DATA:STORE=Store(DATA)
    return STORE
def hydrate():
    if not state['workbook']:return
    counts=Counter(m['slug'] for m in state['members'] if m['slug'])
    by_slug={}
    for p in state['cache'].values():
        for alias in p.get('aliases',[]):by_slug.setdefault(alias,[]).append(p)
    state['profiles']={}
    recovered=store().recovered(state['community'],state['workbook'].name)
    for m in state['members']:
        if not m['slug']:state['statuses'][m['id']]='No LinkedIn URL';continue
        if counts[m['slug']]>1:state['statuses'][m['id']]='Duplicate URL';continue
        matches=[p for p in by_slug.get(m['slug'],[]) if name_matches(m['name'],p.get('name'))]
        if len(matches)==1:state['profiles'][m['id']]=matches[0]
        elif m['id'] in recovered:state['profiles'][m['id']]=recovered[m['id']]
        elif len(matches)>1:state['statuses'][m['id']]='Ambiguous provider match'
def save():
    db=store()
    dirty=[p for k,p in state['cache'].items() if saved.get(k) is not p]
    if dirty:
        db.save_profiles(dirty)
        saved.update({profile_key(p):p for p in dirty})
    if state['workbook']:
        db.save_progress(state['community'],state['workbook'].name,state['provider'],state['statuses'],len(state['profiles']))
def open_community(name):
    entry=store().get(name)
    if not entry or not entry['file']:raise ValueError('Upload a workbook for this community first.')
    path=DATA/Path(entry['file']).name
    _,_,_,members=workbook(path)
    code=entry['last_provider'] or 'coresignal'
    state.update(workbook=path,filename=entry['original'],community=entry['name'],members=members,
                 statuses=store().statuses(entry['name'],path.name,code),profiles={},activity=None,provider=code,remaining=None,spent=None,error=None,
                 message='Community opened · cached profiles reused')
    hydrate();store().select(entry['name']);save()
def restore():
    db=store();db.migrate_v4()
    restored=db.cache();state['cache'].update(restored);saved.update(restored)
    name=db.selected()
    if name:
        try:open_community(name)
        except (OSError,ValueError,KeyError):state['message']='Choose a community; the previous workbook could not be opened.'
def profile_status(member_id):
    p=state['profiles'].get(member_id)
    if p:return 'Restored from Excel' if p.get('excel_restored') else 'Fetched'
    return state['statuses'].get(member_id,'Ready')
def snapshot():
    with lock:
        if not state['workbook']:members=[]
        else:
            members=[{'id':m['id'],'name':m['name'],'url':m['url'],'status':profile_status(m['id'])} for m in state['members']]
        return {'members':members,'filename':state['filename'],'community':state['community'],'hasWorkbook':bool(state['workbook']),
                'running':state['running'],'activity':json.loads(json.dumps(state.get('activity'))),'message':state['message'],'error':state['error'],'provider':state['provider'],'remaining':state['remaining'],'spent':state.get('spent'),
                'communities':store().list(),'cacheCount':len(state['cache']),
                'total':len(members),'fetched':sum(m['status']=='Fetched' for m in members),'restored':sum(m['status']=='Restored from Excel' for m in members),'completed':len(state['profiles']),'links':sum(bool(slug(m['url'])) for m in members)}
def import_records(data):
    if isinstance(data,dict) and ('full_name' in data or 'fullName' in data or ('linkedinUrl' in data and ('name' in data or 'firstName' in data)) or 'provider_id' in data or isinstance(data.get('data'),dict)):items=[data]
    elif isinstance(data,list):items=data
    elif isinstance(data,dict):items=next((data[k] for k in ('records','results','data') if isinstance(data.get(k),list)),list(data.values()))
    else:raise ValueError('Expected a provider profile JSON object or array.')
    result=[];skipped=0
    for x in items:
        if not isinstance(x,dict):skipped+=1;continue
        try:
            if 'linkedinUrl' in x and 'firstName' in x and 'name' not in x:
                p=normalize_harvestapi(x)
            elif 'linkedinUrl' in x and 'name' in x:
                p=normalize_crustapi(x)
            elif 'fullName' in x or any(isinstance(x.get(k),dict) and 'fullName' in x[k] for k in ('data','profile','person','result')):
                p=normalize_enrichlayer(x)
            elif isinstance(x.get('data'),dict) or (x.get('linkedin_url') and ('skills' in x or 'dataset_version' in x or (isinstance(x.get('experience'),list) and any('company' in r for r in x['experience'] if isinstance(r,dict))))):
                p=normalize_pdl(x)
            elif 'full_name' in x and ('linkedin_url' in x or 'professional_network_url' in x):p=normalize(x)
            elif all(k in x for k in ['provider_id','aliases','name','experience','education','experience_duration','education_duration','source','provider']):
                allowed=set(SAMPLE)|{'match_likelihood','related_skills','skills_check'}
                p={k:v for k,v in x.items() if k in allowed}
            else:skipped+=1;continue
            if not slug(p.get('source')) or not p.get('provider_id'):skipped+=1;continue
            result.append(p)
        except (ValueError,TypeError,KeyError,AttributeError):skipped+=1
        except Exception as e:
            from enrichment import RecordError
            if isinstance(e,RecordError):skipped+=1
            else:raise
    if not result:raise ValueError('No supported professional profile records found.')
    imported={}
    for p in result:
        k=profile_key(p)
        if k in imported:
            skipped+=1
            continue
        # A raw HarvestAPI import must not create an ambiguous match with a
        # previously saved profile from another provider. Keep the existing
        # profile protected; an explicit future refresh workflow can replace it.
        if p.get("provider","").startswith("HarvestAPI") and any(
            k!=other_key and set(p.get("aliases",[])) & set(other.get("aliases",[]))
            and name_matches(p.get("name"),other.get("name"))
            for other_key,other in {**state["cache"],**imported}.items()):
            skipped+=1
            continue
        imported[k]=p
    state["cache"].update(imported)
    hydrate();save()
    return len(imported),skipped
def new_activity(cap):
    return {'planned':cap,'started':0,'matched':0,'not_found':0,'review':0,'interrupted':0,
            'balance_calls':0,'profile_calls':0,'last_http':None,'current':None,'recent':[],'finished':False}
def worker(code,key,cap,retry_skipped=False,options=None):
    backend=None
    try:
        with lock:
            if not state.get('activity'):state['activity']=new_activity(cap)
        def provider_stats():
            if code in ('enrichlayer','crustapi','harvestapi') and backend is not None:
                a=state['activity']
                a['balance_calls']=getattr(backend,'balance_calls',0)
                a['profile_calls']=getattr(backend,'profile_calls',0)
                a['last_http']=getattr(backend,'last_http',None)
                state['remaining']=getattr(backend,'remaining',None)
                state['spent']=getattr(backend,'spent',None)
        def wait_notice(message):
            with lock:
                provider_stats()
                if not state['stop']:state['message']=message
        def event(kind,m,detail):
            with lock:
                a=state['activity']
                provider_stats()
                if kind=='plan':
                    a['planned']=detail
                    return
                if kind=='start':
                    a['started']+=1;a['current']={'id':m['id'],'name':m['name']}
                    return
                if kind in ('matched','not_found','review','interrupted'):
                    a[kind]+=1
                    a['recent'].insert(0,{'name':m['name'],'kind':kind,'detail':str(detail)})
                    del a['recent'][10:]
                    a['current']=None
        config=dict(options or {})
        if code in ('enrichlayer','crustapi','harvestapi'):
            config.update(cancel=lambda:state['stop'],on_wait=wait_notice)
        backend=provider(code,key,**config)
        def progress(pr,st,msg):
            with lock:
                state['profiles']=dict(pr);state['statuses']=dict(st);state['message']=msg
                state['remaining']=getattr(backend,'remaining',None) if code in ('coresignal','enrichlayer','crustapi','harvestapi') else None
                state['spent']=getattr(backend,'spent',None) if code in ('enrichlayer','crustapi','harvestapi') else None
                provider_stats()
                save()
        pr,st=enrich(backend,list(state['members']),dict(state['profiles']),state['cache'],cap,progress,lambda:state['stop'],dict(state['statuses']),retry_skipped,on_event=event)
        a=state['activity']
        progress(pr,st,'Collection stopped safely.' if state['stop'] else
                 f"Collection finished · {a['matched']} new profiles · {a['not_found']} not found · {a['review']} need review")
    except CollectionCancelled:
        with lock:
            state['error']=None
            state['message']='Collection stopped safely · saved profiles retained'
    except Exception as e:
        with lock:
            state['error']=str(e) if isinstance(e,ApiError) else f'Collection interrupted ({type(e).__name__}). Saved profiles were retained.'
            state['message']='Collection stopped · switch provider or resume when access is available'
    finally:
        with lock:
            state['running']=False
            if state.get('activity'):
                state['activity']['finished']=True
                state['activity']['current']=None
            save()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,data,code=200,ctype='application/json',filename=None):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(data)
    def error(self,msg,code=400):self.send({'error':msg},code)
    def check(self):
        if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):
            self.error('Local requests only.',403);return False
        return True
    def do_GET(self):
        if not self.check():return
        u=urlparse(self.path);q=parse_qs(u.query)
        if u.path=='/':
            self.send((ROOT/'dashboard.html').read_text(encoding='utf-8').replace('__SESSION_TOKEN__',TOKEN).replace('__PREVIEW_DATA__','null').encode(),200,'text/html; charset=utf-8');return
        if self.headers.get('X-Local-Token')!=TOKEN:self.error('Session token required.',403);return
        if u.path=='/api/state':self.send(snapshot());return
        if u.path=='/api/profile':
            i=q.get('id',[''])[0]
            with lock:p=state['profiles'].get(i)
            self.send({'profile':p});return
        self.error('Not found',404)
    def do_POST(self):
        if not self.check():return
        if self.headers.get('X-Local-Token')!=TOKEN:self.error('Session token required.',403);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>30_000_000:raise ValueError('File exceeds 30 MB limit.')
            body=self.rfile.read(n);route=urlparse(self.path).path
            if route=='/api/stop':
                with lock:state['stop']=True;state['message']='Stopping after current request'
                self.send({'ok':True});return
            with lock:
                if state['running']:raise ValueError('Stop collection before importing or exporting.')
                if route=='/api/community':
                    d=json.loads(body);open_community(str(d.get('name','')));self.send(snapshot());return
                if route=='/api/workbook':
                    DATA.mkdir(exist_ok=True)
                    filename=Path(self.headers.get('X-Filename','members.xlsx')).name
                    from urllib.parse import unquote
                    name=unquote(self.headers.get('X-Community','')).strip()
                    if not name:name=next((n for n in PRESETS if n.casefold() in filename.casefold()),Path(filename).stem)
                    if not name or len(name)>120:raise ValueError('Enter a community name of up to 120 characters.')
                    path=DATA/(hashlib.sha256(body).hexdigest()[:20]+'.xlsx')
                    with tempfile.TemporaryDirectory() as t:
                        tmp=Path(t)/'input.xlsx';tmp.write_bytes(body)
                        _,_,_,members=workbook(tmp)
                    existing=store().get(name)
                    if existing and existing['file'] and existing['file']!=path.name and self.headers.get('X-Replace')!='yes':
                        raise ValueError('This community already has a workbook. Confirm replacement first.')
                    if not path.exists():path.write_bytes(body)
                    store().set_workbook(name,path.name,filename,len(members),sum(bool(m['slug']) for m in members))
                    open_community(name)
                    self.send(snapshot());return
                if route=='/api/recover-excel':
                    if not state['workbook']:raise ValueError('Open the enriched Excel first.')
                    # Compare only the original baseline, never write to either input.
                    with tempfile.TemporaryDirectory() as t:
                        baseline=Path(t)/'original.xlsx';baseline.write_bytes(body)
                        recovered=compare(baseline,state['workbook'])
                    if self.headers.get('X-Confirm')!='yes':
                        self.send({'count':len(recovered),'alreadyFull':sum(i in state['profiles'] and not state['profiles'][i].get('excel_restored') for i in recovered),
                                   'workbook':state['workbook'].name});return
                    if self.headers.get('X-Workbook')!=state['workbook'].name:
                        raise ValueError('Active workbook changed; run the comparison again.')
                    if not recovered:raise ValueError('No new populated professional fields were found compared with that original.')
                    existing=store().recovered(state['community'],state['workbook'].name)
                    existing.update(recovered)
                    store().save_recovered(state['community'],state['workbook'].name,existing)
                    hydrate();save()
                    state['message']=f"Recovered {len(recovered)} Excel rows · saved/API profiles take priority · no API calls"
                    state['error']=None;self.send(snapshot());return
                if route=='/api/import':
                    data=json.loads(body.decode('utf-8-sig'))
                    if isinstance(data,dict) and data.get('format')=='lebnet-excel-resume-v1':
                        if not state['workbook']:raise ValueError('Open the matching enriched workbook first.')
                        recovered=from_manifest(state['workbook'],data)
                        if not recovered:raise ValueError('Recovery file contains no member records.')
                        # Merge rather than remove existing protected records.
                        existing=store().recovered(state['community'],state['workbook'].name)
                        existing.update(recovered)
                        store().save_recovered(state['community'],state['workbook'].name,existing)
                        hydrate();save()
                        state['message']=f'Restored {len(recovered)} saved member markers · no API calls'
                    else:
                        count,skipped=import_records(data)
                        state['message']=f'Imported {count} provider profile(s) · {skipped} invalid record(s) skipped'
                    state['error']=None
                    self.send(snapshot());return
                if route=='/api/fetch':
                    d=json.loads(body);key=str(d.get('key','')).strip();cap=int(d.get('limit',0));code=d.get('provider','coresignal')
                    if not state['workbook'] or not key or not 1<=cap<=5000 or code not in PROVIDERS:raise ValueError('Load Excel, select a provider, enter its API key and set a limit between 1 and 5000.')
                    if not d.get('confirmed'):raise ValueError('Confirm authorized data use and possible provider charges.')
                    opts={}
                    if code=='enrichlayer':
                        budget=int(d.get('budget',0))
                        if not 1<=budget<=1000000:raise ValueError('Enter an Enrich Layer credit budget between 1 and 1,000,000.')
                        opts={'budget':budget,'include_skills':bool(d.get('includeSkills')),
                              'use_remaining':d.get('useRemainingConfirmed') is True}
                    if code in ('crustapi','harvestapi'):
                        from decimal import Decimal,InvalidOperation
                        try: budget=Decimal(str(d.get('budgetUsd','')))
                        except (InvalidOperation,ValueError): raise ValueError('Enter an Apify run budget in USD.')
                        minimum=Decimal('0.004') if code=='harvestapi' else Decimal('0.0035')
                        if not budget.is_finite() or not minimum<=budget<=Decimal('1000'):
                            raise ValueError(f'Enter an Apify run budget from ${minimum} to $1000.')
                        opts={'budget_usd':str(budget)}
                    state['provider']=code;state['statuses']=store().statuses(state['community'],state['workbook'].name,code)
                    hydrate()
                    state.update(running=True,activity=new_activity(cap),stop=False,error=None,remaining=None,spent=None,message='Starting '+PROVIDERS[code]+' collection...')
                    threading.Thread(target=worker,args=(code,key,cap,bool(d.get("retrySkipped")),opts),daemon=True).start();self.send({'ok':True});return
                if route=='/api/export':
                    if not state['workbook']:raise ValueError('Load an Excel workbook first.')
                    d=json.loads(body or b'{}')
                    with tempfile.TemporaryDirectory() as t:
                        safe=re.sub(r'[^A-Za-z0-9_-]+','_',state['community']).strip('_') or 'Community'
                        path=Path(t)/(safe+'_Enriched.xlsx')
                        full_profiles={i:p for i,p in state['profiles'].items() if not p.get('excel_restored')}
                        count=export(state['workbook'],path,full_profiles,bool(d.get('inferred')),bool(d.get('approxDates')),bool(d.get('overwrite')))
                        state['message']=f'Excel exported · {count} cells updated'
                        if d.get('format')=='xlsx':
                            self.send(path.read_bytes(),200,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',path.name);return
                        import zipfile,io,csv
                        portable={m['id']:{**p,'aliases':[m['slug']]} for m in state['members']
                                  if m['slug'] and (p:=state['profiles'].get(m['id']))}
                        atomic_json(Path(t)/'Resume_Excel_Progress.json',manifest(path,portable))
                        atomic_json(Path(t)/'Full_Profiles.json',list(full_profiles.values()))
                        with open(Path(t)/'Collection_Report.csv','w',newline='',encoding='utf-8-sig') as report:
                            writer=csv.writer(report);writer.writerow(['Hivebrite ID','Member','Status','Provider','Experience entries','Education entries','Reported skills','Summary available'])
                            def plain(x):
                                s=str(x or '')
                                return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
                            for m in state['members']:
                                p=state['profiles'].get(m['id'],{})
                                writer.writerow([plain(m['id']),plain(m['name']),plain(profile_status(m['id'])),plain(p.get('provider')),len(p.get('experience',[])),len(p.get('education',[])),len(p.get('skills',[])),bool(p.get('summary'))])

                        for group,fields in [('experience',['organization','position','industry','job_function','from','to','description','location']),('education',['school','degree','field','from','to','description','activities'])]:
                            with open(Path(t)/(group.title()+'_History.csv'),'w',newline='',encoding='utf-8-sig') as report:
                                writer=csv.writer(report);writer.writerow(['Hivebrite ID','Member','Source','Provider',*fields])
                                for m in state['members']:
                                    p=state['profiles'].get(m['id'],{})
                                    for item in p.get(group,[]):
                                        writer.writerow([plain(m['id']),plain(m['name']),plain(p.get('source')),plain(p.get('provider')),*[plain(item.get(f)) for f in fields]])
                        buf=io.BytesIO()
                        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                            for f in Path(t).iterdir():z.write(f,f.name)
                        self.send(buf.getvalue(),200,'application/zip',safe+'_Enriched_Export.zip');return
                self.error('Not found',404)
        except Exception as e:
            self.error(str(e) if isinstance(e,(ValueError,KeyError)) else 'Could not process the file or request. Check format and try again.')
def main():
    restore()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('LebNet Community Enrichment Studio V12:',url,'\nKeep this window open. Press Ctrl+C to stop.')
    if '--no-browser' not in sys.argv:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
if __name__=='__main__':main()
