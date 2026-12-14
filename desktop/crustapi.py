"""Apify CrustAPI profile-only adapter. No email lookups; no silent retries."""
import json,re
from decimal import Decimal, InvalidOperation
from datetime import datetime
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
from http.client import IncompleteRead
from enrichment import normalize,slug,valid_int,ApiError,RecordError

ACTOR="https://api.apify.com/v2/actors/crustapi~linkedin-profile-scraper-email-finder"
COST=Decimal("0.0035")
def scalar(v):
    return v.strip() if isinstance(v,str) and v.strip() else None
def obj(v):return v if isinstance(v,dict) else {}
def arr(p,k):
    x=p.get(k)
    if x is None:return []
    if not isinstance(x,list) or any(not isinstance(v,dict) for v in x):
        raise RecordError("Unsupported CrustAPI "+k+" history")
    return x
def first_text(*args):
    return next((s for v in args if (s:=scalar(v))),None)
def parse_date(v):
    # Structured dates retain their precision; parse documented text and familiar
    # month/year representations only. A missing end is NOT assumed current.
    if isinstance(v,dict):
        y=valid_int(v.get("year"),1,9999)
        m=valid_int(v.get("month"),1,12)
        if y:return y,m,False
        v=v.get("text")
    if not isinstance(v,str):return None,None,False
    v=v.strip()
    if v.casefold() in ("present","current","now"):return None,None,True
    match=re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-\d{2})?)?",v)
    if match:return valid_int(match[1],1,9999),valid_int(match[2],1,12),False
    for fmt in ("%b %Y","%B %Y"):
        try:
            d=datetime.strptime(v,fmt);return d.year,d.month,False
        except ValueError:pass
    return None,None,False
def fields(r):
    sy,sm,_=parse_date(r.get("startDate"))
    ey,em,active=parse_date(r.get("endDate"))
    return dict(date_from_year=sy,date_from_month=sm,date_to_year=ey,date_to_month=em,active_experience=active)
def normalize_crustapi(p):
    if not isinstance(p,dict):raise RecordError("Invalid CrustAPI result")
    url=scalar(p.get("linkedinUrl"))
    alias=slug(url)
    public=scalar(p.get("publicIdentifier"))
    if not alias:raise RecordError("CrustAPI result has no verifiable LinkedIn profile URL")
    if public and public.casefold()!=alias:raise RecordError("CrustAPI returned inconsistent profile identifiers")
    name=scalar(p.get("name"))
    if not name:raise RecordError("CrustAPI result has no profile name")
    company=first_text(p.get("currentCompany"),obj(p.get("currentCompany")).get("name"))
    current_industry=first_text(p.get("industry"),p.get("companyIndustry"),obj(p.get("currentCompany")).get("industry"))
    exp=[];edu=[]
    for i,r in enumerate(arr(p,"experience")):
        cn=scalar(r.get("companyName"))
        # Never infer a job title from a headline or apply current industry to past employers.
        sec=first_text(r.get("industry"),r.get("companyIndustry"))
        if not sec and company and cn and company.casefold()==cn.casefold():sec=current_industry
        exp.append(dict(order_in_profile=i,company_name=cn,position_title=scalar(r.get("position")),
            company_industry=sec,description=scalar(r.get("description")),location=first_text(r.get("location"),obj(r.get("location")).get("linkedinText")),**fields(r)))
    for i,r in enumerate(arr(p,"education")):
        d=fields(r);d.pop("active_experience")
        edu.append(dict(order_in_profile=i,institution_name=scalar(r.get("schoolName")),degree=first_text(r.get("degree"),r.get("degreeName")),
            field_of_study=scalar(r.get("fieldOfStudy")),description=scalar(r.get("description")),activities_and_societies=scalar(r.get("activities")),**d))
    location=obj(p.get("location"))
    raw=dict(id=alias,full_name=name,linkedin_url=url,headline=scalar(p.get("headline")),
        summary=first_text(p.get("about"),p.get("summary")),historical_skills=p.get("skills") if isinstance(p.get("skills"),list) else [],
        experience=exp,education=edu,location_full=first_text(location.get("linkedinText"),p.get("location")),
        certifications=[{"name":first_text(x.get("name"),x.get("title")),"organization":first_text(x.get("issuer"),x.get("organization"))} for x in arr(p,"certifications")])
    result=normalize(raw)
    if current_industry and current_industry not in result["industries"]:result["industries"].append(current_industry)
    result.update(provider="CrustAPI via Apify",skills_note="Only provider-returned skills are retained. Public profiles may omit skills, summary, job titles and dates.")
    return result

class CrustAPI:
    """One limited Actor run per member; reserve maximum cost, not verified spend."""
    def __init__(self,key,budget="1.00",cancel=lambda:False,on_wait=lambda message:None):
        self.key=key
        try:self.budget=Decimal(str(budget))
        except (InvalidOperation,ValueError):raise ValueError("Invalid Apify budget")
        if not self.budget.is_finite() or not COST<=self.budget<=Decimal("1000"):raise ValueError("Invalid Apify budget")
        self.reserved=Decimal("0")
        self.remaining=float(self.budget);self.spent=0.0
        self.cancel=cancel;self.on_wait=on_wait
        self.profile_calls=0;self.balance_calls=0;self.last_http=None
        self.not_found_detail="No publicly accessible profile returned by CrustAPI"
    def collect(self,identifier):
        if self.cancel():raise ApiError("CrustAPI: stopped before the next request.")
        if self.budget-self.reserved<COST:raise ApiError("CrustAPI: run budget exhausted. No new request made. Check actual Apify usage before resuming.")
        # The platform's per-run monetary cap is enforced by Apify; reserve it
        # even on failures, because the response alone cannot prove billing.
        self.reserved+=COST
        self.spent=float(self.reserved);self.remaining=float(self.budget-self.reserved)
        self.profile_calls+=1
        q=urlencode({"maxTotalChargeUsd":str(COST),"timeout":120,"restartOnError":"false","forcePermissionLevel":"LIMITED_PERMISSIONS"})
        body=json.dumps({"profiles":["https://www.linkedin.com/in/"+identifier],"findEmail":False,"maxItems":1}).encode()
        req=Request(ACTOR+"/run-sync-get-dataset-items?"+q,data=body,method="POST",
            headers={"Authorization":"Bearer "+self.key,"Content-Type":"application/json","Accept":"application/json","User-Agent":"LebNet-Community-Studio/11.0"})
        self.on_wait("CrustAPI · profile lookup in progress · email lookup disabled")
        try:
            with urlopen(req,timeout=140) as r:
                self.last_http=f"Profile lookup: HTTP {getattr(r,'status',200)}"
                data=json.load(r)
        except HTTPError as e:
            code=e.code;self.last_http=f"Profile lookup: HTTP {code}";e.close()
            detail={400:"Invalid input or cost cap rejected",401:"Invalid or expired token",402:"Insufficient Apify usage balance",403:"Token permission, account or usage limit",404:"Actor or endpoint unavailable",408:"Run timeout; check Apify Runs before retrying",429:"Rate or usage limit"}.get(code,"Provider error; check Apify Runs")
            raise ApiError(f"CrustAPI: HTTP {code}. {detail}. Saved profiles retained; no automatic retry.") from None
        except (OSError,URLError,IncompleteRead,json.JSONDecodeError,UnicodeDecodeError):
            raise ApiError("CrustAPI: response interrupted or unreadable. Check Apify Runs and import its dataset before retrying; no automatic retry.") from None
        if not isinstance(data,list):raise RecordError("CrustAPI response is not a dataset array")
        if not data:return None
        if len(data)!=1 or not isinstance(data[0],dict):raise RecordError("Expected exactly one CrustAPI result")
        row=data[0]
        if not row.get("name") and (row.get("error") or row.get("errorMessage") or row.get("success") is False):
            raise RecordError("CrustAPI returned an unavailable/failed profile; review source")
        return normalize_crustapi(row)
