"""Coresignal API integration; local cache contains professional data only."""
import json, re, unicodedata, time
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
from urllib.parse import urlencode

BASE = "https://api.coresignal.com/cdapi/v2/employee_multi_source"
FIELDS = ["id","full_name","linkedin_url","linkedin_shorthand_names","linkedin_canonical_shorthand_name","summary","headline","historical_skills","inferred_skills","experience","education","updated_at","location_full","location_city","location_country","languages","certifications","total_experience_duration_months","active_experience_title"]
def slug(url):
    if not url: return None
    url=str(url).strip()
    match=re.fullmatch(r'(?:https?://\s*)?(?:https?://)?(?:[a-z]+\.)?linkedin\.com/in/([^/?#\s]+)/?(?:[?#].*)?',url,re.I)
    return unquote(match.group(1)).casefold() if match else None

def clean_name(name):
    return set(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",name or "").encode("ascii","ignore").decode().lower()))
def name_matches(expected, actual):
    a,b=clean_name(expected),clean_name(actual)
    return bool(a and b and (a<=b or b<=a or len(a&b)>=2))

def valid_int(value, low, high):
    if isinstance(value,bool):return None
    try:
        n=int(str(value).strip())
        return n if low<=n<=high else None
    except (ValueError,TypeError,OverflowError):return None

def date_str(y,m=None):
    y=valid_int(y,1,9999);m=valid_int(m,1,12)
    if y is None:return None
    return f"{y:04d}-{m:02d}" if m is not None else str(y)

def order_key(item):
    return valid_int(item.get("order_in_profile"),0,999999) if valid_int(item.get("order_in_profile"),0,999999) is not None else 999999

def merge(intervals):
    if not intervals: return None
    out=[]
    for a,b in sorted(intervals):
        if not out or a>out[-1][1]+1: out.append([a,b])
        else: out[-1][1]=max(out[-1][1],b)
    return sum(b-a+1 for a,b in out)

def month_index(y,m): return int(y)*12+int(m)-1
def totals(history, education=False, today=None):
    """Return conservative known months, estimated months and missing count.
    Education dates are year-only: estimate using elapsed years, not inclusive years.
    Work dates with only years use January as a disclosed estimate.
    Blank end is not 'present' unless provider explicitly confirms active work."""
    today=today or date.today()
    now=month_index(today.year,today.month)
    exact,estimated=[],[]
    missing=0; approximate=0
    for r in history:
        sy,ey=(valid_int(r.get(k),1,9999) for k in ("date_from_year","date_to_year"))
        sm,em=(valid_int(r.get(k),1,12) for k in ("date_from_month","date_to_month"))
        active=not education and r.get("active_experience") in (1,True)
        if not sy or (not ey and not active):
            missing+=1;continue
        if education:
            # End year excludes its January; dates within years unknown.
            if sm and em:
                a,b=month_index(sy,sm),month_index(ey,em)
                if a>b or a>now:missing+=1;continue
                b=min(b,now);estimated.append((a,b));exact.append((a,b));continue
            a,b=int(sy)*12,int(ey)*12-1
            if b<a or a>now:
                approximate+=1;continue
            estimated.append((a,min(b,now)));approximate+=1;continue
        a=month_index(sy,sm or 1); b=now if active else month_index(ey,em or 1)
        if a>b or a>now:missing+=1;continue
        b=min(b,now); estimated.append((a,b))
        if sm and (em or active):exact.append((a,b))
        else:approximate+=1
    return {"known_months":merge(exact),"estimated_months":merge(estimated),
            "missing_date_records":missing,"approximate_records":approximate,
            "record_count":len(history),"as_of":today.isoformat()}
def category(months):
    if months is None:return None
    return "Less than 5 years" if months<60 else "Between 5 and 10 years" if months<=120 else "More than 10 years"
def best_title(item, keys):
    for k in keys:
        if item.get(k): return item[k]
    return None
def strings(seq):
    if not isinstance(seq,list):return []
    out=[]
    for v in seq:
        if isinstance(v,str) and v.strip():out.append(v.strip())
        elif isinstance(v,dict):
            s=best_title(v,["name","skill","title"])
            if isinstance(s,str) and s.strip():out.append(s.strip())
    return list(dict.fromkeys(out))

def normalize(p):
    if not isinstance(p,dict):raise RecordError("Response is not a profile object")
    exp=p.get("experience");edu=p.get("education")
    exp=[] if exp is None else exp
    edu=[] if edu is None else edu
    for label,history in (("Experience",exp),("Education",edu)):
        if not isinstance(history,list) or any(not isinstance(x,dict) for x in history):
            raise RecordError(label+" history has an unsupported format")
    if not isinstance(p.get("full_name"),str) or not p.get("full_name").strip():
        raise RecordError("Missing or invalid profile name")
    if not isinstance(p.get("id"),(str,int)) or not p.get("id"):
        raise RecordError("Missing or invalid provider ID")
    dates=totals(exp); ed_dates=totals(edu,True)
    jobs=[]
    for x in sorted(exp,key=order_key):
        jobs.append({"organization":x.get("company_name"),"position":x.get("position_title"),
                     "industry":x.get("company_industry"),"job_function":x.get("department"),
                     "from":date_str(x.get("date_from_year"),x.get("date_from_month")),
                     "to":"Present" if x.get("active_experience") in (1,True) else date_str(x.get("date_to_year"),x.get("date_to_month")),
                     "description":x.get("description"),"location":x.get("location"),
                     "duration_months_provider":x.get("duration_months")})
    schools=[]
    for x in sorted(edu,key=order_key):
        schools.append({"school":x.get("institution_name"),"degree":x.get("degree"),"field":x.get("field_of_study"),
                        "from":date_str(x.get("date_from_year"),x.get("date_from_month")),"to":date_str(x.get("date_to_year"),x.get("date_to_month")),
                        "description":x.get("description"),"activities":x.get("activities_and_societies")})
    known=dates["known_months"]; est=dates["estimated_months"]
    # A known lower bound >10y establishes category despite missing/approximate dates.
    # Otherwise automatically categorize only fully precise histories.
    yrs=category(known) if known is not None and known>120 else category(est) if not dates["missing_date_records"] and not dates["approximate_records"] else None
    reported=strings(p.get("historical_skills"))
    inferred=strings(p.get("inferred_skills"))
    source=p.get("linkedin_url") or p.get("professional_network_url")
    raw_aliases=p.get("linkedin_shorthand_names") or p.get("professional_network_shorthand_names") or []
    if isinstance(raw_aliases,str):raw_aliases=[raw_aliases]
    if not isinstance(raw_aliases,list):raw_aliases=[]
    aliases=[x.casefold() for x in raw_aliases if isinstance(x,str)]
    aliases.extend([slug(source),str(p.get("linkedin_canonical_shorthand_name") or p.get("professional_network_canonical_shorthand_name") or "").casefold()])
    return {"source":source,"provider":"Coresignal multi-source employee",
            "provider_id":p.get("id"),"provider_updated_at":p.get("updated_at"),
            "name":p.get("full_name"),"aliases":list(dict.fromkeys(x for x in aliases if x)),
            "summary":p.get("summary"),"headline":p.get("headline"),
            "location":p.get("location_full") or ", ".join(str(x) for x in [p.get("location_city"),p.get("location_country")] if x),
            "languages":[{"language":x.get("language"),"proficiency":x.get("proficiency")} for x in p.get("languages") or [] if isinstance(x,dict)],
            "certifications":[{"name":x.get("name") or x.get("title") or x.get("certification_name"),"issuer":x.get("organization") or x.get("issuer") or x.get("issuing_organization")} for x in p.get("certifications") or [] if isinstance(x,dict)],
            "provider_experience_months":p.get("total_experience_duration_months"),
            "skills":reported,"inferred_skills":inferred,
            "skills_note":"Provider historical skills may be stale; inferred skills are not verified LinkedIn endorsements.",
            "industries":list(dict.fromkeys(x["industry"] for x in jobs if isinstance(x.get("industry"),str) and x["industry"])),
            "experience":jobs,"education":schools,"experience_duration":dates,
            "education_duration":ed_dates,"years_category":yrs,"experience_complete":False,"approved":False}

def profile_key(p):
    name=str(p.get("provider",""))
    provider="pdl" if name.startswith("People Data Labs") else "enrichlayer" if name.startswith("Enrich Layer") else "crustapi" if name.startswith("CrustAPI") else "harvestapi" if name.startswith("HarvestAPI") else "coresignal"
    return provider+":"+str(p["provider_id"])

def atomic_json(path, data):
    path=Path(path); temp=path.with_suffix(path.suffix+".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)
class ApiError(Exception): pass
class RecordError(Exception): pass

def is_skipped(status):
    return status.startswith(("Skipped:", "profile not found", "URL/name mismatch", "ambiguous provider match"))
class Coresignal:
    def __init__(self,key):
        self.key=key;self.remaining=None
    def request(self,method,path,**kwargs):
        url=BASE+path
        if kwargs.get("params"):url+="?"+urlencode(kwargs["params"])
        body=json.dumps(kwargs["json"]).encode("utf-8") if "json" in kwargs else None
        req=Request(url,data=body,method=method,headers={"apikey":self.key,"Accept":"application/json","Content-Type":"application/json","User-Agent":"LebNet-Profile-Intelligence/4.0"})
        for attempt in range(3):
            try:
                with urlopen(req,timeout=90) as r:
                    self.remaining=getattr(r,"headers",{}).get("x-credits-remaining")
                    return json.load(r)
            except HTTPError as e:
                if e.code==429:
                    raise ApiError("Coresignal HTTP 429: rate or quota limit. Resume later.") from None
                if e.code==404:return None
                try:
                    data=json.loads(e.read(8192))
                    detail=data.get("detail") or data.get("message") or ""
                    detail=str(detail).replace(self.key,"[REDACTED]")[:220]
                except Exception:
                    detail=""
                explanation={401:"Invalid API key.",402:"Insufficient credits.",403:"This service is unavailable for the selected team/API key."}.get(e.code,"Request rejected.")
                if e.code in (400,422):
                    raise RecordError(f"HTTP {e.code}: member identifier rejected") from None
                raise ApiError(f"{method} {path}: HTTP {e.code}. {explanation}"+(f" Provider: {detail}" if detail else "")) from None
            except (URLError,TimeoutError,ConnectionError,OSError,IncompleteRead):
                raise ApiError("API connection failed or timed out; cached results retained. Resume later.") from None
            except (json.JSONDecodeError,UnicodeDecodeError):
                raise RecordError("API returned invalid JSON") from None
        raise ApiError("API rate limit persisted. Resume later.")
    def collect(self,identifier):
        # Official direct-collect endpoint supports employee ID or LinkedIn shorthand.
        # Use the same full GET format as the verified Postman request. Normalize
        # immediately and retain only professional fields in the local cache.
        raw=self.request("GET","/collect/"+quote(str(identifier),safe=""))
        if raw is None:return None
        if not isinstance(raw,dict) or not (raw.get("linkedin_url") or raw.get("professional_network_url")):
            raise RecordError("Response lacks a network URL; cannot safely match")
        try:
            return normalize(raw)
        except (TypeError,ValueError,KeyError,AttributeError,OverflowError) as e:
            raise RecordError("Unsupported profile data ("+type(e).__name__+")") from None

def enrich(api, members, profiles, cache, max_records, progress, cancel=lambda:False, previous_statuses=None, retry_skipped=False, on_event=lambda kind,member,detail:None):
    """One direct GET per eligible LinkedIn username, no paid search request."""
    counts=Counter(x["slug"] for x in members if x["slug"])
    pending={x["slug"]:x for x in members if x["slug"] and counts[x["slug"]]==1 and x["id"] not in profiles}
    status={x["id"]:("duplicate URL; needs identity review" if x["slug"] and counts[x["slug"]]>1 else "no valid LinkedIn URL" if not x["slug"] else "ready") for x in members}
    previous_statuses=previous_statuses or {}
    for item in profiles:status[item]="fetched"
    # Reuse already collected records only when the URL and name agree.
    for shorthand,m in list(pending.items()):
        matches=[p for p in cache.values() if shorthand in p.get("aliases",[]) and name_matches(m["name"],p.get("name"))]
        if len(matches)==1:
            profiles[m["id"]]=matches[0];status[m["id"]]="fetched";pending.pop(shorthand)
        elif len(matches)>1:
            status[m["id"]]="ambiguous provider match; review";pending.pop(shorthand)
    if not retry_skipped:
        for shorthand,m in list(pending.items()):
            previous=previous_statuses.get(m["id"],"")
            if is_skipped(previous):
                status[m["id"]]=previous
                pending.pop(shorthand)
    on_event("plan",None,min(len(pending),max_records))
    progress(profiles,status,"Ready for direct collection")
    count=0
    for shorthand,m in list(pending.items()):
        if cancel() or count>=max_records:break
        count+=1
        on_event("start",m,f"Member {count} of {min(len(pending)+count-1,max_records)}")
        progress(profiles,status,f"Direct collection {count}/{max_records}: {m['name']}")
        try:
            p=api.collect(shorthand)
        except RecordError as e:
            status[m["id"]]="Skipped: "+str(e)
            pending.pop(shorthand,None)
            on_event("review",m,str(e))
            progress(profiles,status,f"Skipped {m['name']}; continuing · {len(profiles)} matched members")
            continue
        except ApiError as e:
            status[m["id"]]="Interrupted: "+str(e)
            on_event("interrupted",m,str(e))
            progress(profiles,status,f"Interrupted at {m['name']}")
            raise
        if p is None:
            status[m["id"]]="profile not found" if hasattr(api,"not_found_detail") else "profile not found (404)"
            on_event("not_found",m,getattr(api,"not_found_detail","HTTP 404 · no profile returned"))
        else:
            cache[profile_key(p)]=p
            if shorthand not in p.get("aliases",[]) or not name_matches(m["name"],p.get("name")):
                status[m["id"]]="URL/name mismatch; review"
                on_event("review",m,"Profile returned, but the URL or name did not match. No member assigned.")
            else:
                profiles[m["id"]]=p;status[m["id"]]="fetched; review"
                on_event("matched",m,"New profile matched and saved")
        pending.pop(shorthand,None)
        progress(profiles,status,f"Processed {count}/{max_records}; {len(profiles)} matched members")
    for m in pending.values():
        if status[m["id"]]=="ready":status[m["id"]]="not collected / record limit"
    return profiles,status
