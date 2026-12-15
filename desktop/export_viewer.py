"""Export saved community records for the browser-only viewer, without API requests."""
import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path
from excel_export import workbook
from enrichment import name_matches

FIELDS = ("source","provider","provider_id","provider_updated_at","name","aliases",
          "summary","headline","location","languages","certifications",
          "provider_experience_months","skills","inferred_skills","skills_note","related_skills","skills_check",
          "industries","experience","education","experience_duration","education_duration",
          "years_category","experience_complete","approved","excel_restored","changed_fields",
          "match_likelihood")

def make_snapshot(data_dir, community):
    data_dir = Path(data_dir).resolve()
    db = data_dir / "communities.sqlite3"
    if not db.is_file():
        raise FileNotFoundError(db)
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        c = conn.execute("SELECT * FROM communities WHERE name=?", (community,)).fetchone()
        if not c or not c["file"]:
            raise ValueError("No saved workbook for this community")
        w,s,cols,members = workbook(data_dir / Path(c["file"]).name)
        for member in members:
            member["first_name"] = str(s.cell(member["row"], cols["First name"]).value or "")
            member["last_name"] = str(s.cell(member["row"], cols["Last name"]).value or "")
        w.close()
        cache = [json.loads(r["body"]) for r in conn.execute("SELECT body FROM profiles")]
        progress = conn.execute("SELECT body FROM progress WHERE community=? AND file=? AND provider=?", (c["name"],c["file"],c["last_provider"])).fetchone()
        statuses = json.loads(progress["body"]) if progress else {}
        rec = conn.execute("SELECT body FROM excel_recovery WHERE community=? AND file=?", (c["name"],c["file"])).fetchone()
        recovered = json.loads(rec["body"]) if rec else {}
    counts = Counter(m["slug"] for m in members if m["slug"])
    by_slug = {}
    for p in cache:
        for alias in set(p.get("aliases",[])):
            by_slug.setdefault(alias,[]).append(p)
    result = []
    profiles = {}
    for m in members:
        mid = m["id"]
        alias = m["slug"]
        status = statuses.get(mid,"Ready")
        p = None
        if not alias:
            status = "No LinkedIn URL"
        elif counts[alias] > 1:
            status = "Duplicate URL"
        else:
            matches = [p for p in by_slug.get(alias,[]) if name_matches(m["name"],p.get("name"))]
            if len(matches) == 1: p = matches[0]
            elif mid in recovered: p = recovered[mid]
            elif len(matches) > 1: status = "Ambiguous provider match"
        if p:
            profiles[mid] = {k:p[k] for k in FIELDS if k in p}
            status = "Restored from Excel" if p.get("excel_restored") else "Fetched"
        result.append({"id":mid,"name":m["name"],"first_name":m["first_name"],"last_name":m["last_name"],"url":m["url"] if alias else None,"status":status})
    return {"format":"lebnet-viewer-v1","community":c["name"],"filename":c["original"],
            "members":result,"profiles":profiles}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=Path(__file__).resolve().parent/"local_data")
    parser.add_argument("--community",default="Boston Community")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    snapshot=make_snapshot(args.data_dir,args.community)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"{snapshot['community']}: {len(snapshot['members'])} members; {len(snapshot['profiles'])} saved profiles.")
    print("PRIVATE FILE: only share with authorized recipients. Never commit it to a public repository.")

if __name__ == "__main__":main()
