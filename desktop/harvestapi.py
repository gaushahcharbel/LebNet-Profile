"""Apify HarvestAPI profile-only collection and professional data normalization."""
import json
import unicodedata
from decimal import Decimal, InvalidOperation
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
from enrichment import normalize, slug, valid_int, ApiError, RecordError
from crustapi import scalar, obj, arr, first_text, parse_date

ACTOR = "https://api.apify.com/v2/actors/harvestapi~linkedin-profile-scraper"
COST = Decimal("0.004")
MODE = "Profile details no email ($4 per 1k)"

def industry_name(v):
    return first_text(v, obj(v).get("name"))

def parse_harvest_date(v):
    if isinstance(v, dict):
        year = valid_int(v.get("year"), 1, 9999)
        month = valid_int(v.get("month"), 1, 12)
        if month is None and isinstance(v.get("month"), str):
            for fmt in ("%b", "%B"):
                try:
                    month = datetime.strptime(v["month"].strip(), fmt).month
                    break
                except ValueError:
                    pass
        if year:
            return year, month, False
        return parse_date(v.get("text"))
    return parse_date(v)

def dates(r, education=False):
    sy, sm, _ = parse_harvest_date(r.get("startDate"))
    ey, em, active = parse_harvest_date(r.get("endDate"))
    result = dict(date_from_year=sy, date_from_month=sm, date_to_year=ey, date_to_month=em)
    if not education:
        result["active_experience"] = bool(active or (r.get("isCurrent") is True and ey is None))
    return result

def skill_names(values):
    """Only accept actual skill strings or named skill objects; preserve source order."""
    if not isinstance(values, list):
        return [], 0, 0
    names, seen, invalid, duplicates = [], set(), 0, 0
    for raw in values:
        name = raw if isinstance(raw, str) else raw.get("name") if isinstance(raw, dict) else None
        if not isinstance(name, str) or not name.strip():
            invalid += 1
            continue
        name = name.strip()
        key = unicodedata.normalize("NFKC", name).casefold()
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        names.append(name)
    return names, invalid, duplicates


def profile_skill_check(p):
    """Validate the dedicated Skills section against HarvestAPI's own section total.

    Matching counts are a provider-level coverage check, not an endorsement check
    or proof that every skill still appears on the live LinkedIn profile.
    """
    raw = p.get("skills")
    reported, invalid, duplicates = skill_names(raw)
    expected = valid_int(obj(p.get("sectionTotals")).get("skills"), 0, 1000000)
    if not isinstance(raw, list):
        status = "missing" if raw is None else "invalid"
    elif invalid or duplicates:
        status = "invalid"
    elif expected is None:
        status = "count_unavailable"
    elif expected != len(reported):
        status = "count_mismatch"
    else:
        status = "count_matches"
    related = {"top": skill_names(p.get("topSkills"))[0]}
    for field in ("experience", "education"):
        all_items = []
        for entry in arr(p, field):
            if isinstance(entry.get("skills"), list):
                all_items.extend(entry["skills"])
        related[field] = skill_names(all_items)[0]
    check = {"source": "skills", "status": status,
             "provider_section_total": expected,
             "returned_count": len(raw) if isinstance(raw, list) else None,
             "unique_count": len(reported), "invalid_items": invalid,
             "duplicate_items": duplicates, "independently_verified": False}
    return reported, related, check


def normalize_harvestapi(p):
    if not isinstance(p, dict):
        raise RecordError("Invalid HarvestAPI record")
    url = scalar(p.get("linkedinUrl"))
    alias = slug(url)
    public = scalar(p.get("publicIdentifier"))
    if not alias or (public and public.casefold() != alias):
        raise RecordError("HarvestAPI returned missing or inconsistent profile URL")
    name = " ".join(x for x in (scalar(p.get("firstName")), scalar(p.get("lastName"))) if x)
    if not name:
        raise RecordError("HarvestAPI result has no profile name")
    experience, education = [], []
    reported, related, check = profile_skill_check(p)
    for i, r in enumerate(arr(p, "experience")):
        experience.append(dict(order_in_profile=i, company_name=scalar(r.get("companyName")),
             position_title=scalar(r.get("position")), company_industry=first_text(
             industry_name(r.get("companyIndustry")), industry_name(r.get("industry")),
             industry_name(obj(r.get("company")).get("industry"))),
             description=scalar(r.get("description")), location=first_text(r.get("location"), obj(r.get("location")).get("linkedinText")),
             **dates(r)))
    for i, r in enumerate(arr(p, "education")):
        education.append(dict(order_in_profile=i, institution_name=scalar(r.get("schoolName")),
            degree=first_text(r.get("degree"), r.get("degreeName")), field_of_study=scalar(r.get("fieldOfStudy")),
            description=scalar(r.get("description")), activities_and_societies=first_text(r.get("activities"),r.get("activitiesAndSocieties")),
            **dates(r, education=True)))
    location = obj(p.get("location"))
    result = normalize(dict(id=alias, full_name=name, linkedin_url=url,
        headline=scalar(p.get("headline")), summary=scalar(p.get("about")),
        historical_skills=reported, experience=experience, education=education,
        location_full=first_text(location.get("linkedinText"), p.get("location")),
        certifications=[{"name":first_text(x.get("name"),x.get("title")), "organization":first_text(x.get("issuedBy"),x.get("issuer"))} for x in arr(p,"certifications")]))
    profile_industry = industry_name(p.get("industry"))
    if profile_industry and profile_industry not in result["industries"]:
        result["industries"].append(profile_industry)
    result.update(provider="HarvestAPI via Apify", related_skills=related, skills_check=check,
        skills_note="Only the dedicated LinkedIn Skills section returned by HarvestAPI is listed. Top, job and education skills are kept separately. Matching the provider section total checks coverage, not endorsements or live LinkedIn verification.")
    return result

class HarvestAPI:
    """One profile per run, maximum reserved charge, no retries/purchases."""
    def __init__(self, key, budget="1.00", cancel=lambda:False, on_wait=lambda message:None):
        self.key = key
        try: self.budget = Decimal(str(budget))
        except (InvalidOperation, ValueError): raise ValueError("Invalid Apify budget") from None
        if not self.budget.is_finite() or not COST <= self.budget <= Decimal("1000"):
            raise ValueError("Invalid Apify budget")
        self.reserved=Decimal("0"); self.remaining=float(self.budget); self.spent=0.0
        self.cancel=cancel; self.on_wait=on_wait
        self.profile_calls=0; self.balance_calls=0; self.last_http=None
        self.not_found_detail="No profile returned by HarvestAPI"
    def collect(self, identifier):
        if self.cancel(): raise ApiError("HarvestAPI: stopped before the next request.")
        if self.budget-self.reserved < COST:
            raise ApiError("HarvestAPI: local run budget exhausted. No new request made. Check actual Apify usage before resuming.")
        self.reserved+=COST
        self.spent=float(self.reserved); self.remaining=float(self.budget-self.reserved)
        self.profile_calls+=1
        q=urlencode({"maxTotalChargeUsd":str(COST),"timeout":120,"restartOnError":"false","forcePermissionLevel":"LIMITED_PERMISSIONS"})
        body=json.dumps({"profileScraperMode":MODE,"queries":["https://www.linkedin.com/in/"+identifier]}).encode()
        req=Request(ACTOR+"/run-sync-get-dataset-items?"+q,data=body,method="POST",
            headers={"Authorization":"Bearer "+self.key,"Content-Type":"application/json","Accept":"application/json","User-Agent":"LebNet-Community-Studio/12.0"})
        self.on_wait("HarvestAPI · profile lookup in progress · email lookup disabled")
        try:
            with urlopen(req, timeout=140) as r:
                self.last_http=f"Profile lookup: HTTP {getattr(r,'status',200)}"
                data=json.load(r)
        except HTTPError as e:
            code=e.code; self.last_http=f"Profile lookup: HTTP {code}"; e.close()
            detail={400:"Invalid input or cost cap rejected",401:"Invalid or expired token",402:"Insufficient Apify usage balance",403:"Token permission, account or usage limit",404:"Actor or endpoint unavailable",408:"Run timeout; check Apify Runs before retrying",429:"Rate or usage limit"}.get(code,"Provider error; check Apify Runs")
            raise ApiError(f"HarvestAPI: HTTP {code}. {detail}. Saved profiles retained; no automatic retry.") from None
        except (OSError,URLError,IncompleteRead,json.JSONDecodeError,UnicodeDecodeError):
            raise ApiError("HarvestAPI: response interrupted or unreadable. Check Apify Runs and import its dataset before retrying; no automatic retry.") from None
        if not isinstance(data,list): raise RecordError("HarvestAPI response is not a dataset array")
        if not data: return None
        if len(data)!=1 or not isinstance(data[0],dict): raise RecordError("Expected exactly one HarvestAPI result")
        row=data[0]
        if not row.get("firstName") and (row.get("error") or row.get("errorMessage") or row.get("success") is False):
            raise RecordError("HarvestAPI returned an unavailable/failed profile; review source")
        return normalize_harvestapi(row)
