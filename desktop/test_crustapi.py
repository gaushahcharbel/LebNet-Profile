"""Offline regression tests for the new Actor and safe resume."""
import io,json,tempfile,unittest,threading,time,zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
import openpyxl
import server
from crustapi import CrustAPI,normalize_crustapi
from enrichment import ApiError,RecordError,profile_key
from excel_export import workbook,values

def row(num):
    alias=f"test-member-{num}"
    return {"name":f"Testperson{num} Member","publicIdentifier":alias,"linkedinUrl":f"https://www.linkedin.com/in/{alias}",
      "headline":"Software engineer","currentCompany":"Synthetic Company","industry":"Software Development",
      "summary":"Synthetic professional summary","skills":["Python"],"location":{"linkedinText":"Boston"},
      "workEmail":"ignore@example.test","experience":[
        {"companyName":"Synthetic Company","position":"Engineer","startDate":{"year":2020,"month":1},"endDate":{"year":2022,"month":12}},
        {"companyName":"Second Company","position":None,"startDate":{"text":"2021"},"endDate":None}],
      "education":[{"schoolName":"Synthetic University","degree":"Bachelor","fieldOfStudy":"Computer Science","startDate":{"text":"Sep 2016"},"endDate":{"text":"Jun 2020"}}]}

class Tests(unittest.TestCase):
    def test_adapter_mapping(self):
        p=normalize_crustapi(row(1))
        self.assertEqual(p["provider"],"CrustAPI via Apify")
        self.assertEqual(profile_key(p),"crustapi:test-member-1")
        self.assertEqual(p["experience"][0]["industry"],"Software Development")
        self.assertIsNone(p["experience"][1]["industry"])
        self.assertIsNone(p["experience"][1]["position"])
        self.assertIsNone(p["experience"][1]["to"])
        self.assertEqual(p["experience_duration"]["known_months"],36)
        self.assertEqual(p["education_duration"]["known_months"],46)
        self.assertEqual(p["skills"],["Python"])
        self.assertNotIn("ignore@example.test",json.dumps(p))
        q=row(1);q["experience"][0]["position"]=None
        self.assertNotIn("Last Job:Company:Name",values(normalize_crustapi(q)))
        q["publicIdentifier"]="wrong"
        with self.assertRaises(RecordError):normalize_crustapi(q)
    def test_api_limited_and_budget_stop(self):
        response=io.BytesIO(json.dumps([row(1)]).encode())
        with patch("crustapi.urlopen",return_value=response) as f:
            api=CrustAPI("FAKE_TOKEN",budget="0.0035")
            self.assertEqual(api.collect("test-member-1")["aliases"],["test-member-1"])
            req=f.call_args.args[0];q=parse_qs(urlsplit(req.full_url).query)
            self.assertEqual(q["maxTotalChargeUsd"],["0.0035"])
            self.assertEqual(q["forcePermissionLevel"],["LIMITED_PERMISSIONS"])
            self.assertEqual(json.loads(req.data),{"profiles":["https://www.linkedin.com/in/test-member-1"],"findEmail":False,"maxItems":1})
            self.assertNotIn("FAKE_TOKEN",req.full_url)
            with self.assertRaisesRegex(ApiError,"budget exhausted"):api.collect("test-member-2")
            self.assertEqual(f.call_count,1);self.assertEqual(api.spent,0.0035)
    def test_rate_limit_and_billing_stop_no_retry(self):
        for code in (401,402,403,429,408):
            with patch("crustapi.urlopen",side_effect=HTTPError("https://example.invalid",code,"",{},io.BytesIO())) as f:
                api=CrustAPI("fake")
                with self.assertRaisesRegex(ApiError,str(code)):api.collect("test-member-1")
                self.assertEqual(f.call_count,1)
                self.assertEqual(api.spent,0.0035)
    def test_resume_38_and_fetch_only_pending(self):
        with tempfile.TemporaryDirectory() as d,patch.object(server,"DATA",Path(d)/"local_data"),patch.object(server,"STORE",None),patch.object(server,"saved",{}),patch.object(server,"state",dict(server.state,workbook=None,community=None,filename=None,members=[],profiles={},cache={},statuses={},running=False,provider=None,error=None)):
            def do_req(path,body=None,headers=None):
                if isinstance(body,(dict,list)):body=json.dumps(body).encode()
                with urlopen(Request(base+path,data=body,headers={"X-Local-Token":server.TOKEN,**(headers or {})}),timeout=30) as r:return r.read()
            def snap():return json.loads(do_req("/api/state"))
            def wait():
                for _ in range(300):
                    s=snap()
                    if not s["running"]:return s
                    time.sleep(.02)
                self.fail("Worker did not finish")
            w=openpyxl.Workbook();s=w.active
            s.append(["ID","First name","Last name","LinkedIn profile url","Summary","Last Job:Position","Last Job:Company:Name"])
            for i in range(1,41):s.append([i,f"Testperson{i}","Member",row(i)["linkedinUrl"],None,None,None])
            buf=io.BytesIO();w.save(buf)
            server.restore()
            srv=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            base=f"http://127.0.0.1:{srv.server_port}"
            calls=[]
            class Mock:
                def collect(self,ident):
                    calls.append(ident)
                    return normalize_crustapi(row(int(ident.rsplit("-",1)[1])))
            try:
                do_req("/api/workbook",buf.getvalue(),{"X-Filename":"Test.xlsx","X-Community":"Test"})
                old=[]
                for i in range(1,39):
                    p=normalize_crustapi(row(i));p["provider"]="Enrich Layer Person Profile v3";old.append(p)
                do_req("/api/import",old)
                self.assertEqual(snap()["completed"],38)
                server.state.update(workbook=None,community=None,members=[],profiles={},cache={},statuses={})
                server.restore()
                self.assertEqual(snap()["completed"],38)
                with patch("server.provider",return_value=Mock()):
                    do_req("/api/fetch",{"provider":"crustapi","key":"fake","limit":1,"budgetUsd":"1","confirmed":True})
                    self.assertEqual(wait()["completed"],39)
                    do_req("/api/fetch",{"provider":"crustapi","key":"fake","limit":5000,"budgetUsd":"1","confirmed":True})
                    self.assertEqual(wait()["completed"],40)
                self.assertEqual(calls,["test-member-39","test-member-40"])
                with zipfile.ZipFile(io.BytesIO(do_req("/api/export",{}))) as z:
                    self.assertEqual(len(json.loads(z.read("Full_Profiles.json"))),40)
                    self.assertIn("Resume_Excel_Progress.json",z.namelist())
            finally:srv.shutdown();srv.server_close()
if __name__=="__main__":unittest.main()
