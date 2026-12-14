"""Licensed provider adapters. No scraping, session cookies, or account creation."""
import json, re, math, time
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
from enrichment import Coresignal, ApiError, RecordError, normalize, slug, valid_int, profile_key

from crustapi import CrustAPI, normalize_crustapi
from harvestapi import HarvestAPI, normalize_harvestapi

PROVIDERS = {"coresignal":"Coresignal","pdl":"People Data Labs","enrichlayer":"Enrich Layer","crustapi":"CrustAPI / Apify","harvestapi":"HarvestAPI / Apify"}
def obj(x):
    return x if isinstance(x,dict) else {}
def scalar(x):
    return x if isinstance(x,str) else None
def join(x):
    if isinstance(x,list): return ", ".join(a for a in x if isinstance(a,str) and a)
    return scalar(x)
def parts(x):
    """Preserve year/month precision. Never invent missing dates."""
    if not isinstance(x,str):return (None,None)
    m=re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-\d{2})?)?",x)
    if not m:return (None,None)
    return (valid_int(m[1],1,9999),valid_int(m[2],1,12))
def dates(x):
    sy,sm=parts(x.get("start_date"));ey,em=parts(x.get("end_date"))
    return {"date_from_year":sy,"date_from_month":sm,"date_to_year":ey,"date_to_month":em}
def entries(p,k):
    a=p.get(k)
    if a is None:return []
    if not isinstance(a,list) or any(not isinstance(x,dict) for x in a):
        raise RecordError(k+" history has an unsupported format")
    return a
def normalize_pdl(payload):
    p=payload.get("data") if isinstance(payload,dict) and isinstance(payload.get("data"),dict) else payload
    if not isinstance(p,dict):raise RecordError("Invalid PDL profile response")
    url=p.get("linkedin_url")
    if not slug(url):raise RecordError("PDL result has no verifiable LinkedIn URL")
    if not url.startswith("http"):url="https://"+url
    work,edu=[],[]
    for i,x in enumerate(entries(p,"experience")):
        company=obj(x.get("company"));title=obj(x.get("title"))
        work.append(dict(order_in_profile=i,company_name=scalar(company.get("name")),position_title=scalar(title.get("name")),company_industry=scalar(company.get("industry")),department=scalar(title.get("role")),description=scalar(x.get("summary")),location=join(x.get("location_names")),active_experience=x.get("is_primary") is True and not x.get("end_date"),**dates(x)))
    for i,x in enumerate(entries(p,"education")):
        edu.append(dict(order_in_profile=i,institution_name=scalar(obj(x.get("school")).get("name")),degree=join(x.get("degrees")),field_of_study=join(x.get("majors")),description=scalar(x.get("summary")),**dates(x)))
    raw=dict(id=p.get("id"),full_name=p.get("full_name"),linkedin_url=url,
             summary=scalar(p.get("summary")),headline=scalar(p.get("headline")),
             historical_skills=p.get("skills"),experience=work,education=edu,
             location_full=scalar(p.get("location_name")),certifications=p.get("certifications"))
    result=normalize(raw)
    result.update(provider="People Data Labs Person Enrichment",skills_note="PDL self-reported skills; not confirmed as current LinkedIn endorsements.",provider_updated_at=None)
    if isinstance(payload,dict) and isinstance(payload.get("likelihood"),(int,float)):
        result["match_likelihood"]=payload["likelihood"]
    return result

class PeopleDataLabs:
    def __init__(self,key):
        self.key=key;self.remaining=None
    def collect(self,identifier):
        params={"profile":"https://www.linkedin.com/in/"+identifier,"min_likelihood":8,
                "data_include":"id,full_name,linkedin_url,summary,headline,skills,experience,education,location_name,certifications"}
        req=Request("https://api.peopledatalabs.com/v5/person/enrich?"+urlencode(params),
                    headers={"X-API-Key":self.key,"Accept":"application/json","User-Agent":"LebNet-Community-Studio/5.0"})
        try:
            with urlopen(req,timeout=90) as res:
                self.remaining=res.headers.get("x-ratelimit-remaining")
                raw=json.load(res)
        except HTTPError as e:
            if e.code==404:return None
            if e.code in (400,422):raise RecordError("PDL HTTP "+str(e.code)+": invalid member request") from None
            detail={401:"Invalid API key",402:"Insufficient credits",403:"Access denied / plan or quota restriction",429:"Rate or quota limit"}.get(e.code,"Provider request failed")
            raise ApiError(f"People Data Labs: HTTP {e.code}. {detail}.") from None
        except (json.JSONDecodeError,UnicodeDecodeError):raise RecordError("PDL returned invalid JSON") from None
        except (OSError,URLError,IncompleteRead):raise ApiError("People Data Labs: connection interrupted; resume later.") from None
        if not isinstance(raw,dict) or not isinstance(raw.get("data"),dict):
            raise RecordError("PDL returned no profile object")
        try:return normalize_pdl(raw)
        except (TypeError,ValueError,KeyError,AttributeError,OverflowError) as e:
            raise RecordError("Unsupported PDL data ("+type(e).__name__+")") from None

def normalize_enrichlayer(payload):
    """Map documented v3 data; keep professional fields only."""
    p=payload
    if isinstance(p,dict) and not p.get("fullName"):
        for key in ("data","profile","person","result"):
            if isinstance(p.get(key),dict) and p[key].get("fullName"):
                p=p[key];break
    if not isinstance(p,dict):raise RecordError("Invalid Enrich Layer profile response")
    raw_slug=obj(p.get("slug")).get("linkedin")
    if not isinstance(raw_slug,str) or not raw_slug.strip():raise RecordError("Enrich Layer result lacks a verifiable LinkedIn username")
    raw_slug=raw_slug.strip()
    ident=slug(raw_slug) or (raw_slug.casefold() if re.fullmatch(r"[^/?:#\s]+",raw_slug) else None)
    if not ident:raise RecordError("Invalid Enrich Layer LinkedIn username")
    url="https://www.linkedin.com/in/"+ident
    current={str(v).strip().casefold() for v in p.get("currentCompanies",[]) or [] if isinstance(v,str)}
    work=[];edu=[]
    def date_fields(x):return dates({"start_date":x.get("startDate"),"end_date":x.get("endDate")})
    for i,x in enumerate(entries(p,"experience")):
        company=obj(x.get("company"));cn=scalar(company.get("name"))
        sectors=company.get("industries") or []
        industries=[d for d in sectors if isinstance(d,dict) and isinstance(d.get("value"),str)]
        primary=next((d for d in industries if d.get("primary") is True),industries[0] if industries else {})
        end=x.get("endDate")
        active=(isinstance(end,str) and end.strip().casefold() in ("present","current","now")) or (end is None and bool(cn and cn.strip().casefold() in current))
        work.append(dict(order_in_profile=i,company_name=cn,position_title=scalar(x.get("title")),company_industry=primary.get("value"),department=join(x.get("jobFunction")),description=scalar(x.get("description")),location=scalar(x.get("location")),active_experience=active,**date_fields(x)))
    for i,x in enumerate(entries(p,"education")):
        edu.append(dict(order_in_profile=i,institution_name=scalar(obj(x.get("school")).get("name")),degree=scalar(x.get("degreeName")),field_of_study=scalar(x.get("fieldOfStudy")),description=scalar(x.get("description")),activities_and_societies=scalar(x.get("activities")),**date_fields(x)))
    loc=obj(p.get("location"));meta=obj(p.get("meta"));career=obj(p.get("careerInsight"))
    cert=[{"name":scalar(x.get("name")),"organization":scalar(obj(x.get("organization")).get("name"))} for x in entries(p,"certifications")]
    raw=dict(id=ident,full_name=scalar(p.get("fullName")),linkedin_url=url,
        summary=scalar(p.get("about")),headline=scalar(p.get("headline")),historical_skills=career.get("skills"),
        experience=work,education=edu,location_full=scalar(loc.get("rawLocationString")),
        location_city=scalar(loc.get("city")),location_country=scalar(loc.get("countryFullName")),
        certifications=cert,updated_at=scalar(meta.get("updatedAt")))
    result=normalize(raw)
    result.update(provider="Enrich Layer Person Profile v3",skills_note="Provider-returned skills; may be historical or inferred. Review before export.")
    # Salary projections, phone/email, precise coordinates, social links and unrelated signals are discarded.
    return result

class CollectionCancelled(ApiError):
    """An operator stopped a wait; no new provider request was made."""

class EnrichLayer:
    """Budget-limited v3 client; cache-preferred and no automatic purchases."""
    # Trial accounts allow 2 requests/minute. Count the balance request too.
    # A 35-second interval provides headroom at the rolling minute boundary.
    INTERVAL=35
    MAX_RETRIES=3
    MAX_WAIT=600
    def __init__(self,key,budget=99,include_skills=False,cancel=lambda:False,on_wait=lambda message:None,use_remaining=False):
        self.key=key;self.budget=int(budget);self.include_skills=bool(include_skills)
        self.remaining=None;self.spent=0;self.max_cost=11 if include_skills else 10
        self.cancel=cancel;self.on_wait=on_wait;self.next_request=0.0
        self.use_remaining=bool(use_remaining)
        self.balance_calls=0;self.profile_calls=0;self.last_http=None
    def _wait_until(self,deadline,label):
        while True:
            if self.cancel():
                raise CollectionCancelled("Collection stopped by user before the next API request.")
            left=deadline-time.monotonic()
            if left<=0:return
            self.on_wait(f"{label} · {math.ceil(left)}s remaining")
            time.sleep(min(1,left))
    @staticmethod
    def _retry_after(headers):
        value=headers.get("Retry-After") if headers else None
        if value is None:return 0
        try:
            seconds=float(value)
        except (ValueError,TypeError):
            try:seconds=parsedate_to_datetime(value).timestamp()-time.time()
            except (ValueError,TypeError,OverflowError,AttributeError, OSError):return 0
        return max(0,seconds) if math.isfinite(seconds) else 0
    def request(self,url):
        req=Request(url,headers={"Authorization":"Bearer "+self.key,"Accept":"application/json","User-Agent":"LebNet-Community-Studio/10.0"})
        is_balance="/credit-balance" in url
        operation="Credit balance check (free)" if is_balance else "Profile lookup"
        for retry in range(self.MAX_RETRIES+1):
            self._wait_until(self.next_request,f"Waiting for {operation.lower()} · trial pacing")
            self.next_request=time.monotonic()+self.INTERVAL
            if is_balance:self.balance_calls+=1
            else:self.profile_calls+=1
            self.on_wait(f"Enrich Layer · {operation} in progress")
            try:
                with urlopen(req,timeout=90) as res:
                    raw=json.load(res)
                    self.last_http=f"{operation}: HTTP {getattr(res,'status',200)}"
                    return raw,getattr(res,"headers",{})
            except HTTPError as e:
                code=e.code
                self.last_http=f"{operation}: HTTP {code}"
                retry_after=self._retry_after(e.headers) if code==429 else 0
                e.close()
                if code==429:
                    if retry>=self.MAX_RETRIES:
                        raise ApiError("Enrich Layer: HTTP 429 persisted after 3 retries. Saved profiles retained; wait and resume later.") from None
                    delay=max(60*2**retry,retry_after)
                    if delay>self.MAX_WAIT:
                        raise ApiError(f"Enrich Layer: HTTP 429. Provider requests a long cooldown ({math.ceil(delay)}s). Saved profiles retained; resume after that wait.") from None
                    self._wait_until(max(self.next_request,time.monotonic()+delay),
                        f"{operation} rate limited (HTTP 429) · automatic retry {retry+1}/{self.MAX_RETRIES}")
                    continue
                if code==404:raise RecordError("Enrich Layer HTTP 404: profile not found") from None
                if code==400:raise RecordError("Enrich Layer HTTP 400: invalid profile request") from None
                if code==409:raise RecordError("Enrich Layer HTTP 409: requested profile unavailable") from None
                detail={401:"Invalid API key",402:"Insufficient credits",403:"Access denied, insufficient credits or account restriction"}.get(code,"Provider request failed")
                raise ApiError(f"Enrich Layer: HTTP {code}. {detail}.") from None
            except (json.JSONDecodeError,UnicodeDecodeError):
                raise ApiError("Enrich Layer returned invalid JSON; charge unknown. Check your balance before resuming.") from None
            except (OSError,URLError,IncompleteRead):
                raise ApiError("Enrich Layer connection interrupted; check balance before resuming.") from None
    def prepare(self):
        try:raw,_=self.request("https://enrichlayer.com/api/v2/credit-balance")
        except RecordError as e:raise ApiError("Could not verify Enrich Layer credit balance: "+str(e)) from None
        value=raw.get("credit_balance") if isinstance(raw,dict) else None
        self.remaining=valid_int(value,0,10**12)
        if self.remaining is None:raise ApiError("Unable to verify Enrich Layer credit balance. No profile calls made.")
        self.on_wait(f"Credit balance checked: {self.remaining} credits · no profile fetched by this check")
    def collect(self,identifier):
        # With explicit opt-in, verify the provider's actual low balance before
        # every last-credit attempt. No automatic top-ups or payment calls.
        if self.remaining is None or (self.use_remaining and 0<self.remaining<self.max_cost):
            self.prepare()
        run_left=self.budget-self.spent
        if self.remaining==0 or run_left<=0:
            raise ApiError("Enrich Layer: no tracked credits left or run budget exhausted. No profile request made.")
        # A smaller run budget alone cannot authorize a potentially costlier
        # request. Relax only when the ACCOUNT balance is itself low and fits
        # entirely within the remaining run budget. The operator must have
        # verified auto-top-up and overage billing are disabled.
        low_balance_attempt=(self.use_remaining and
                             0<self.remaining<self.max_cost and self.remaining<=run_left)
        if min(self.remaining,run_left)<self.max_cost and not low_balance_attempt:
            raise ApiError(f"Enrich Layer: safe budget limit reached. The next lookup could cost {self.max_cost} credits; no request made. Use the optional last-credit mode only after verifying auto top-up is disabled.")

        params={"profile":"https://www.linkedin.com/in/"+identifier,"maxAgeSeconds":946080000,"careerInsight":"include" if self.include_skills else "exclude"}
        try:raw,headers=self.request("https://api.enrichlayer.com/v3/person?"+urlencode(params))
        except RecordError as e:
            if "404" in str(e):return None
            raise
        cost=valid_int(headers.get("X-EnrichLayer-Credit-Cost"),0,10**9)
        # If the header is unavailable, reserve the documented maximum. Never assume zero cost.
        if cost is None:
            # In last-credit mode reserve the entire low balance. This avoids
            # further calls with uncertain spend; a fresh run rechecks balance.
            cost=self.remaining if low_balance_attempt else self.max_cost
        self.spent+=cost
        self.remaining=max(0,self.remaining-cost)
        try:return normalize_enrichlayer(raw)
        except (TypeError,ValueError,KeyError,AttributeError,OverflowError) as e:
            raise RecordError("Unsupported Enrich Layer data ("+type(e).__name__+")") from None

def provider(code,key,**options):
    if code=="coresignal":return Coresignal(key)
    if code=="pdl":return PeopleDataLabs(key)
    if code=="enrichlayer":return EnrichLayer(key,options.get("budget",99),options.get("include_skills",False),
                                             options.get("cancel",lambda:False),options.get("on_wait",lambda message:None),
                                             options.get("use_remaining",False))
    if code=="crustapi":return CrustAPI(key,options.get("budget_usd","1.00"),options.get("cancel",lambda:False),options.get("on_wait",lambda message:None))
    if code=="harvestapi":return HarvestAPI(key,options.get("budget_usd","1.00"),options.get("cancel",lambda:False),options.get("on_wait",lambda message:None))
    raise ValueError("Select an available provider")
