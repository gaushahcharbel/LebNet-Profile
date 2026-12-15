"""Offline HarvestAPI mapping, cost, and retained-profile tests."""
import io, json, unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from urllib.error import HTTPError
from datetime import date
from harvestapi import HarvestAPI, normalize_harvestapi, MODE
from enrichment import ApiError,RecordError,profile_key,enrich
from excel_export import values, SKILLS

def row(num):
    slug=f"test-member-{num}"
    return {"firstName":f"Testperson{num}","lastName":"Member","publicIdentifier":slug,
        "linkedinUrl":"https://www.linkedin.com/in/"+slug,"about":"Summary","headline":"Engineer",
        "industry":{"name":"Software Development"},"emails":["ignore@example.test"],
        "skills":[{"name":"Python"}],"topSkills":["SQL"],"sectionTotals":{"skills":1},
        "experience":[
        {"companyName":"A","position":"Senior Engineer","startDate":{"year":2020,"month":"Jan"},"endDate":{"text":"Present"},"skills":["Python"]},
        {"companyName":"B","position":"Engineer","startDate":{"year":2018,"month":"Jun"},"endDate":{"year":2020,"month":"Dec"}},
        {"companyName":"C","position":None,"startDate":None,"endDate":None}],
        "education":[{"schoolName":"School A","degree":"MS","fieldOfStudy":"Computing","startDate":{"year":2018},"endDate":{"year":2020}},
        {"schoolName":"School B","degree":"BS","startDate":{"year":2014},"endDate":{"year":2018},"skills":["Java"]}]}

class HarvestTests(unittest.TestCase):
    def test_normalization_and_duration(self):
        p=normalize_harvestapi(row(1))
        self.assertEqual(profile_key(p),"harvestapi:test-member-1")
        self.assertEqual(len(p["experience"]),3)
        self.assertEqual(len(p["education"]),2)
        self.assertEqual(p["experience"][0]["from"],"2020-01")
        self.assertEqual(p["experience"][0]["to"],"Present")
        self.assertIsNone(p["experience"][2]["to"])
        self.assertIsNone(p["experience"][1]["industry"])
        self.assertEqual(p["industries"],["Software Development"])
        self.assertEqual(p["education_duration"]["estimated_months"],72)
        self.assertEqual(p["experience_duration"]["missing_date_records"],1)
        today=date.today()
        self.assertEqual(p["experience_duration"]["known_months"],(today.year-2018)*12+today.month-6+1)
        self.assertEqual(p["skills"],["Python"])
        self.assertEqual(p["related_skills"], {"top":["SQL"], "experience":["Python"], "education":["Java"]})
        self.assertEqual(p["skills_check"]["status"], "count_matches")
        self.assertFalse(p["skills_check"]["independently_verified"])
        self.assertEqual(values(p)[SKILLS], "Python")
        self.assertNotIn("ignore@example.test",json.dumps(p))
        bad=row(1);bad["publicIdentifier"]="wrong"
        with self.assertRaises(RecordError):normalize_harvestapi(bad)
    def test_missing_partial_legacy_and_malformed_skills(self):
        for payload, expected in [({"skills":None},"missing"),({"skills":{}},"invalid"),
                ({"skills":[],"sectionTotals":{"skills":7}},"count_mismatch"),
                ({"sectionTotals":{}},"count_unavailable"),
                ({"skills":[{"name":"Python"},{"name":"python"}],"sectionTotals":{"skills":2}},"invalid"),
                ({"skills":[{"name":"Python"},{"title":"Malformed"}],"sectionTotals":{"skills":2}},"invalid")]:
            r=row(1);r.update(payload);p=normalize_harvestapi(r)
            self.assertEqual(p["skills_check"]["status"],expected)
            self.assertNotIn(SKILLS,values(p,allow_inferred=True))
            self.assertNotIn("SQL",p["skills"])
        p=normalize_harvestapi(row(1));p["skills_check"]["provider_section_total"]=5
        self.assertNotIn(SKILLS,values(p))
        p=normalize_harvestapi(row(1));del p["skills_check"]
        self.assertNotIn(SKILLS,values(p))
        r=row(1);r.update(skills=[],sectionTotals={"skills":0})
        p=normalize_harvestapi(r);self.assertEqual(p["skills_check"]["status"],"count_matches")
        self.assertNotIn(SKILLS,values(p,allow_inferred=True))
    def test_request_mode_and_budget(self):
        with patch("harvestapi.urlopen",return_value=io.BytesIO(json.dumps([row(1)]).encode())) as request:
            api=HarvestAPI("test-key",budget="0.004")
            self.assertEqual(api.collect("test-member-1")["name"],"Testperson1 Member")
            req=request.call_args.args[0]
            self.assertIn("harvestapi~linkedin-profile-scraper/run-sync-get-dataset-items",req.full_url)
            self.assertEqual(parse_qs(urlsplit(req.full_url).query)["maxTotalChargeUsd"],["0.004"])
            self.assertEqual(json.loads(req.data),{"profileScraperMode":MODE,"queries":["https://www.linkedin.com/in/test-member-1"]})
            self.assertNotIn("test-key",req.full_url)
            with self.assertRaisesRegex(ApiError,"budget exhausted"):api.collect("test-member-2")
            self.assertEqual(request.call_count,1)
    def test_rate_limit_no_retry(self):
        with patch("harvestapi.urlopen",side_effect=HTTPError("https://example.invalid",429,"",{},io.BytesIO())) as f:
            api=HarvestAPI("test-key")
            with self.assertRaisesRegex(ApiError,"429"):api.collect("test-member-1")
            self.assertEqual(f.call_count,1)
    def test_38_saved_and_duplicate_skip(self):
        members=[{"id":str(i),"name":f"Testperson{i} Member","slug":f"test-member-{i}"} for i in range(1,42)]
        members.append({"id":"42","name":"Other member","slug":"test-member-41"})
        profiles={str(i):normalize_harvestapi(row(i)) for i in range(1,39)}
        cache={profile_key(p):p for p in profiles.values()}
        calls=[]
        class Backend:
            def collect(self,s):
                calls.append(s)
                return normalize_harvestapi(row(int(s.rsplit("-",1)[1])))
        saved,status=enrich(Backend(),members,profiles,cache,5000,lambda *args:None)
        self.assertEqual(calls,["test-member-39","test-member-40"])
        self.assertEqual(len(saved),40)
        self.assertIn("duplicate",status["41"])
if __name__=="__main__":unittest.main()
