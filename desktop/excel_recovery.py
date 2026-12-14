"""Recover evidence of prior enrichment from two Hivebrite workbook versions.
No provider calls; no inferred histories or dates; both input files are read-only.
"""
from collections import Counter
from datetime import date, datetime
from excel_export import workbook, JOB, EDU, YEARS, SKILLS
from enrichment import clean_name

FIELDS=("Summary","Headline",YEARS,SKILLS,"Industries:Industries",*JOB.values(),*EDU.values())

def clean(v):
    if isinstance(v,datetime):return v.date().isoformat()
    if isinstance(v,date):return v.isoformat()
    if v is None:return None
    return str(v).strip() or None

def rows(path):
    _,sheet,cols,members=workbook(path)
    return members,{m["id"]:{h:clean(sheet.cell(m["row"],cols[h]).value) for h in FIELDS if h in cols} for m in members},set(cols)

def partial(m,fields,changed):
    def parts(h):return [v.strip() for v in (fields.get(h) or "").split(",") if v.strip()]
    def history(mapping):
        r={k:fields.get(h) for k,h in mapping.items()}
        return [r] if any(r.values()) else []
    exp=history(JOB);edu=history(EDU)
    def unavailable(h):return {"record_count":len(h),"missing_date_records":len(h),"approximate_records":0,
                              "estimated_months":None,"known_months":None,"as_of":None}
    return {"provider_id":m["id"],"provider":"Restored Excel (partial)","name":m["name"],
            "aliases":[m["slug"]],"source":m["url"],"summary":fields.get("Summary"),"headline":fields.get("Headline"),
            "skills":parts(SKILLS),"inferred_skills":[],"industries":parts("Industries:Industries"),
            "experience":exp,"education":edu,"years_category":fields.get(YEARS),
            "experience_duration":unavailable(exp),"education_duration":unavailable(edu),
            "location":None,"provider_updated_at":None,"experience_complete":False,
            "skills_note":"Copied from the saved Excel cells. Full API histories and exact durations are not recoverable from this workbook.",
            "excel_restored":True,"changed_fields":changed}

def compare(original, enriched):
    base,bvals,bcols=rows(original);current,cvals,ccols=rows(enriched)
    byid={m["id"]:m for m in base}
    # Require the same membership and stable identities, not an unrelated export.
    if set(byid)!={m["id"] for m in current}:
        raise ValueError("The original and enriched workbooks must contain exactly the same Hivebrite IDs.")
    if not set(FIELDS)&bcols&ccols:raise ValueError("No shared profile fields found.")
    count1=Counter(m["slug"] for m in base if m["slug"])
    count2=Counter(m["slug"] for m in current if m["slug"])
    result={}
    for m in current:
        prior=byid[m["id"]]
        ident=m["slug"]
        if m["name"].strip().casefold()!=prior["name"].strip().casefold() or ident!=prior["slug"]:
            raise ValueError("The workbooks contain changed member names or LinkedIn URLs; use the matching original export.")
        if not ident or count1[ident]!=1 or count2[ident]!=1:continue
        # A pre-existing value unchanged between templates is NOT evidence of a fetch.
        old=bvals[m["id"]];new=cvals[m["id"]]
        changed=[h for h in FIELDS if h in old and h in new and new[h] is not None and new[h]!=old[h]]
        if changed:result[m["id"]]=partial(m,new,changed)
    return result

def manifest(path,profiles):
    """A portable marker file for the exact XLSX, without member profile contents."""
    import hashlib
    from pathlib import Path
    return {"format":"lebnet-excel-resume-v1","workbook_sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "members":[{"id":str(i),"slug":p.get("aliases",[None])[0],"changed_fields":p.get("changed_fields",[])}
                       for i,p in profiles.items() if p.get("aliases")]}

def from_manifest(path,data):
    import hashlib
    from pathlib import Path
    if data.get("format")!="lebnet-excel-resume-v1" or data.get("workbook_sha256")!=hashlib.sha256(Path(path).read_bytes()).hexdigest():
        raise ValueError("Recovery file does not match this exact Excel file. Open the matching enriched file or compare against its original.")
    members,vals,_=rows(path)
    byid={m["id"]:m for m in members};counts=Counter(m["slug"] for m in members if m["slug"])
    items=data.get("members")
    if not isinstance(items,list):raise ValueError("Invalid recovery record list.")
    out={}
    for x in items:
        if not isinstance(x,dict):raise ValueError("Invalid recovery record.")
        i=str(x.get("id",""));m=byid.get(i)
        if not m or not m["slug"] or m["slug"]!=x.get("slug") or counts[m["slug"]]!=1 or i in out:
            raise ValueError("Recovery contains an invalid or ambiguous member identity.")
        changed=x.get("changed_fields",[])
        if not isinstance(changed,list) or any(h not in FIELDS for h in changed):raise ValueError("Invalid recovery field list.")
        out[i]=partial(m,vals[i],changed)
    return out
