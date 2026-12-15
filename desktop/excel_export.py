"""LebNet profile enrichment: fetch, review, export without overwriting the original."""
import json, threading, queue, sys
from pathlib import Path
from collections import Counter
import openpyxl
from enrichment import Coresignal, enrich, slug, normalize, atomic_json, name_matches

URL="LinkedIn profile url"
YEARS="_227dfd07_Number_of_years_of_experience"
SKILLS="_e5916520_Skills"
JOB={"position":"Last Job:Position","organization":"Last Job:Company:Name","industry":"Last Job:Industry:Name","job_function":"Last Job:Job Function:Name","from":"Last Job:From","to":"Last Job:To"}
EDU={"school":"Last Education:School","degree":"Last Education:Degree","field":"Last Education:Field of study","from":"Last Education:From","to":"Last Education:To"}

def workbook(path):
    w=openpyxl.load_workbook(path);s=w.active
    cols={c.value:c.column for c in s[1] if c.value}
    # Core identity columns must exist. Optional fields vary by export; map only
    # unambiguous headers and leave unmapped fields unmodified.
    core={"ID","First name","Last name",URL}
    expected=core|{"Summary","Headline",YEARS,SKILLS,"Industries:Industries",*JOB.values(),*EDU.values()}
    normalized={}
    for h,i in cols.items():
        if isinstance(h,str):normalized.setdefault(h.strip().casefold(),[]).append(i)
    for h in expected:
        if h not in cols and len(normalized.get(h.casefold(),[]))==1:
            cols[h]=normalized[h.casefold()][0]
    if core-set(cols):raise ValueError("Required identity headers missing: "+", ".join(sorted(core-set(cols))))
    members=[];ids=set()
    for row in range(2,s.max_row+1):
        def v(k):return s.cell(row,cols[k]).value
        if v("ID") is None:continue
        i=str(v("ID"))
        if i in ids:raise ValueError("Duplicate Hivebrite ID: "+i)
        ids.add(i);members.append({"id":i,"row":row,"name":f"{v('First name') or ''} {v('Last name') or ''}".strip(),"url":v(URL),"slug":slug(v(URL))})
    return w,s,cols,members

def values(p,allow_inferred=False,approx_dates=False):
    # Legacy HarvestAPI records mixed Skills with job/school/top skills. An
    # absent or mismatching section total cannot establish list completeness.
    if p.get("provider", "").startswith("HarvestAPI"):
        check = p.get("skills_check") or {}
        candidate = p.get("skills")
        expected = check.get("provider_section_total")
        matched = (check.get("source") == "skills" and check.get("status") == "count_matches"
                   and isinstance(candidate, list) and type(expected) is int
                   and expected == len(candidate) == check.get("returned_count") == check.get("unique_count")
                   and all(isinstance(skill, str) and skill.strip() for skill in candidate))
        reported = candidate if matched else []
    else:
        reported = p.get("skills") or (p.get("inferred_skills", []) if allow_inferred else [])
    d={"Summary":p.get("summary"),"Headline":p.get("headline"),YEARS:p.get("years_category"),
       SKILLS:", ".join(reported),
       "Industries:Industries":", ".join(p.get("industries") or [])}
    for key,cols in (("experience",JOB),("education",EDU)):
        arr=p.get(key) or []
        if not arr:continue
        x=arr[0] # top-listed role / education in source
        # CrustAPI's logged-out source often omits positions. Do not create a
        # potentially invalid Hivebrite work entry, or combine unrelated roles.
        # The complete returned history remains available in JSON/CSV.
        if key=="experience" and p.get("provider","").startswith(("CrustAPI","HarvestAPI")) and not (x.get("organization") and x.get("position")):
            continue
        for k,h in cols.items():
            value=x.get(k)
            if k in ("from","to"):
                if not value or value=="Present":continue
                if len(value)==4:
                    if not approx_dates:continue
                    value+="-01-01"
                elif len(value)==7:
                    if not approx_dates:continue
                    value+="-01"
            d[h]=value
    return {k:v for k,v in d.items() if v not in (None,"",[])}

def export(path,target,profiles,allow_inferred=False,approx_dates=False,overwrite=False):
    w,s,cols,members=workbook(path)
    changes=[]; dup=Counter(m["slug"] for m in members)
    for m in members:
        p=profiles.get(m["id"])
        if not p or not m["slug"] or dup[m["slug"]]>1 or m["slug"] not in p.get("aliases",[]) or not name_matches(m["name"],p.get("name")):continue
        proposed=values(p,allow_inferred,approx_dates)
        # Never append dates/details from another role to a pre-existing job or school.
        if not overwrite:
            for group,identity in ((JOB,("organization","position")),(EDU,("school","degree"))):
                conflict=any(s.cell(m["row"],cols[group[k]]).value not in ("",None) and proposed.get(group[k]) and str(s.cell(m["row"],cols[group[k]]).value).strip().casefold()!=str(proposed[group[k]]).strip().casefold() for k in identity if group[k] in cols)
                if conflict:
                    for h in group.values():proposed.pop(h,None)
        for h,v in proposed.items():
            if h not in cols:continue
            c=s.cell(m["row"],cols[h])
            if c.value is not None and c.value!="" and not overwrite:continue
            if c.value==v:continue
            changes.append({"id":m["id"],"field":h,"old":c.value,"new":v,"source":p["source"],"provider":p["provider"],"inferred_skills":h==SKILLS and not p.get("skills"),"approximate_date":h in (JOB["from"],JOB["to"],EDU["from"],EDU["to"])})
            c.value=v
            if isinstance(v,str):c.data_type="s"
    if Path(path).resolve()==Path(target).resolve():raise ValueError("Choose a different output file.")
    w.save(target)
    atomic_json(str(target)+".audit.json",json.loads(json.dumps(changes,default=str)))
    expected={"Summary","Headline",YEARS,SKILLS,"Industries:Industries",*JOB.values(),*EDU.values()}
    atomic_json(str(Path(target).with_suffix(".mapping.json")),{"mapped_columns":{k:s.cell(1,cols[k]).value for k in sorted(expected) if k in cols},"unmapped_columns":sorted(expected-set(cols))})
    atomic_json(str(Path(target).with_suffix(".profiles.json")),profiles)
    return len(changes)
