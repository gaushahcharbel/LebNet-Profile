"""Offline integration tests. No real API keys, network requests or credits."""
import io,json,tempfile,threading,time,zipfile,unittest,os
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import openpyxl
import server
from enrichment import ApiError,RecordError
from providers import normalize_pdl, PeopleDataLabs
from storage import Store

from synthetic_fixtures import make_test_workbooks
_FIXTURES=tempfile.TemporaryDirectory()
SOURCE,_=make_test_workbooks(_FIXTURES.name)
def fake_pdl(name,sl):
    return {"status":200,"likelihood":10,"data":{"id":"mock_"+sl,"full_name":name,"linkedin_url":"linkedin.com/in/"+sl,
      "summary":"Synthetic test summary","skills":["python"],"experience":[{"company":{"name":"Synthetic Company","industry":"software"},"title":{"name":"Engineer","role":"engineering"},"start_date":"2020-02","end_date":"2022-04","is_primary":False}],"education":[{"school":{"name":"Synthetic School"},"degrees":["bachelor"],"majors":["computer science"],"start_date":"2016-09","end_date":"2020-06"}]}}
class Studio(unittest.TestCase):
    def test_pdl_adapter(self):
        p=normalize_pdl(fake_pdl('Test Member','test-member'))
        self.assertEqual(p["provider"],"People Data Labs Person Enrichment")
        self.assertEqual(p["education"][0]["from"],"2016-09")
        self.assertEqual(p["education_duration"]["known_months"],46)
        self.assertEqual(p["experience_duration"]["known_months"],27)
        self.assertEqual(p["skills"],["python"])
        class Response(io.BytesIO):
            headers={}
        with patch("providers.urlopen",return_value=Response(json.dumps(fake_pdl('Test Member','test-member')).encode())) as f:
            result=PeopleDataLabs("dummy").collect("test-member")
            req=f.call_args.args[0]
            self.assertIn("profile=https%3A%2F%2Fwww.linkedin.com%2Fin%2Ftest-member",req.full_url)
            self.assertNotIn("dummy",req.full_url)
            self.assertEqual(result["name"],"Test Member")
        with patch("providers.urlopen",side_effect=HTTPError("https://example.invalid",402,"",{},io.BytesIO())):
            with self.assertRaisesRegex(ApiError,"402"):PeopleDataLabs("dummy").collect("test")
    def test_studio_http(self):
        with tempfile.TemporaryDirectory() as d,patch.object(server,"DATA",Path(d)/"local_data"),patch.object(server,"STORE",None),patch.object(server,"saved",{}),patch.object(server,"state",dict(server.state,workbook=None,community=None,filename=None,members=[],profiles={},cache={server.profile_key(server.SAMPLE):server.SAMPLE},statuses={},running=False,provider=None,error=None)):
            server.restore()
            srv=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            url=f"http://127.0.0.1:{srv.server_port}"
            def req(path,body=None,headers=None):
                hdr={"X-Local-Token":server.TOKEN,**(headers or {})}
                if isinstance(body,dict):body=json.dumps(body).encode()
                with urlopen(Request(url+path,data=body,headers=hdr),timeout=30) as r:return r.read()
            def snap():return json.loads(req("/api/state"))
            def wait():
                for i in range(100):
                    s=snap()
                    if not s["running"]:return s
                    time.sleep(.02)
                self.fail("Worker did not finish")
            try:
                self.assertIn("Community directory",req("/").decode())
                self.assertEqual(len(snap()["communities"]),15)
                self.assertEqual(sum(x["expected"] for x in snap()["communities"]),3849)
                buf=SOURCE.read_bytes()
                s=json.loads(req("/api/workbook",buf,{"X-Filename":SOURCE.name,"X-Community":"Boston%20Community"}))
                self.assertEqual((s["total"],s["links"],s["fetched"]),(215,147,1))
                # First missing identity is a fictional workbook row for offline testing.
                m=next(x for x in server.state["members"] if x["slug"] and x["id"] not in server.state["profiles"])
                calls=[]
                class Blocked:
                    def collect(self,sl):calls.append(sl);raise ApiError("HTTP 402. Insufficient credits.")
                class Match:
                    def collect(self,sl):
                        calls.append(sl)
                        if sl==m["slug"]:return normalize_pdl(fake_pdl(m["name"],sl))
                        return None
                with patch("server.provider",return_value=Blocked()):
                    req("/api/fetch",{"provider":"coresignal","key":"dummy","limit":10,"confirmed":True})
                    s=wait()
                self.assertIn("402",s["error"]);self.assertEqual(s["fetched"],1);self.assertEqual(len(calls),1)
                self.assertEqual(s["activity"]["interrupted"],1);self.assertEqual(s["activity"]["matched"],0)
                with patch("server.provider",return_value=Match()):
                    req("/api/fetch",{"provider":"pdl","key":"dummy","limit":1,"confirmed":True})
                    s=wait()
                self.assertEqual(s["fetched"],2);self.assertEqual(len(calls),2)
                self.assertEqual(s["activity"]["matched"],1);self.assertTrue(s["activity"]["finished"])
                # Same workbook under another community tests cross-community reuse and independent state.
                s=json.loads(req("/api/workbook",buf,{"X-Filename":"Chicago Test.xlsx","X-Community":"Chicago%20Community"}))
                self.assertEqual((s["community"],s["fetched"]),("Chicago Community",2))
                self.assertEqual(json.loads(req("/api/community",{"name":"Boston Community"}))["fetched"],2)
                z=zipfile.ZipFile(io.BytesIO(req("/api/export",{})))
                names=z.namelist()
                self.assertIn("Boston_Community_Enriched.xlsx",names)
                self.assertIn("Collection_Report.csv",names)
                self.assertIn("Experience_History.csv",names)
                self.assertIn("Education_History.csv",names)
                w=openpyxl.load_workbook(io.BytesIO(z.read("Boston_Community_Enriched.xlsx")))
                self.assertEqual((w.active.max_row,w.active.max_column),(216,143))
                direct=req("/api/export",{"format":"xlsx"})
                self.assertEqual(openpyxl.load_workbook(io.BytesIO(direct)).active.max_row,216)
                # Restart restores selected community and cached data.
                server.state.update(workbook=None,community=None,members=[],profiles={},cache={},statuses={})
                server.restore()
                self.assertEqual(snap()["fetched"],2)
                self.assertEqual(snap()["community"],"Boston Community")
                self.assertEqual(len(calls),2)
            finally:srv.shutdown();srv.server_close()
    def test_v4_migration(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"legacy.xlsx").write_bytes(SOURCE.read_bytes())
            (p/"session.json").write_text(json.dumps({"workbook":"legacy.xlsx","filename":"Users in Boston Community.xlsx"}))
            (p/"legacy.cache.json").write_text(json.dumps({"old":server.SAMPLE}))
            (p/"legacy.statuses.json").write_text(json.dumps({"42":"Skipped: example"}))
            s=Store(p);s.migrate_v4();s.migrate_v4()
            self.assertEqual(s.selected(),"Boston Community")
            self.assertEqual(len(s.cache()),1)
            self.assertEqual(s.statuses("Boston Community","legacy.xlsx","coresignal")["42"],"Skipped: example")
if __name__=="__main__":unittest.main()
