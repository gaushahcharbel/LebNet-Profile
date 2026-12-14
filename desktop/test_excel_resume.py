"""Offline tests of the Boston Excel recovery and resume workflow."""
import io,json,os,tempfile,threading,time,unittest,zipfile
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from excel_recovery import compare,manifest,from_manifest
import server

from synthetic_fixtures import make_test_workbooks
_FIXTURES=tempfile.TemporaryDirectory()
BASE,ENRICHED=make_test_workbooks(_FIXTURES.name)
class ResumeTests(unittest.TestCase):
    def test_actual_comparison(self):
        r=compare(BASE,ENRICHED)
        self.assertEqual(len(r),37)
        self.assertEqual(compare(BASE,BASE),{})
        self.assertTrue(all(p['excel_restored'] and p['experience_duration']['estimated_months'] is None for p in r.values()))
    def test_portable_manifest_identity(self):
        r=compare(BASE,ENRICHED);data=manifest(ENRICHED,r)
        self.assertEqual(set(from_manifest(ENRICHED,data)),set(r))
        with self.assertRaisesRegex(ValueError,"does not match"):from_manifest(BASE,data)
        data['members'][0]['slug']='incorrect-slug'
        with self.assertRaisesRegex(ValueError,"identity"):from_manifest(ENRICHED,data)
    def test_http_resume_across_restart_and_providers(self):
        with tempfile.TemporaryDirectory() as t,patch.object(server,"DATA",Path(t)/"local_data"),patch.object(server,"STORE",None),patch.object(server,"saved",{}),patch.object(server,"state",dict(server.state,workbook=None,community=None,filename=None,members=[],profiles={},cache={},statuses={},running=False,provider=None,error=None)):
            server.restore()
            srv=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            url=f"http://127.0.0.1:{srv.server_port}"
            def req(path,body=None,headers=None):
                if isinstance(body,dict):body=json.dumps(body).encode()
                with urlopen(Request(url+path,data=body,headers={"X-Local-Token":server.TOKEN,**(headers or {})}),timeout=30) as r:return r.read()
            def snap():return json.loads(req("/api/state"))
            def wait():
                for _ in range(300):
                    s=snap()
                    if not s["running"]:return s
                    time.sleep(.02)
                self.fail("worker failed to finish")
            try:
                req("/api/workbook",ENRICHED.read_bytes(),{"X-Filename":ENRICHED.name,"X-Community":"Boston%20Community"})
                self.assertEqual(snap()["completed"],0)
                p=json.loads(req("/api/recover-excel",BASE.read_bytes()))
                self.assertEqual(p["count"],37)
                self.assertEqual(snap()["completed"],0) # preview does not mutate
                req("/api/recover-excel",BASE.read_bytes(),{"X-Confirm":"yes","X-Workbook":p["workbook"]})
                s=snap();self.assertEqual((s["completed"],s["restored"],s["fetched"]),(37,37,0))
                restored={m['id'] for m in s['members'] if m['status']=='Restored from Excel'}
                slugs={m['slug'] for m in server.state['members'] if m['id'] in restored}
                calls=[]
                class Mock:
                    def collect(self,slug):calls.append(slug);return None
                for code in ("coresignal","pdl"):
                    with patch("server.provider",return_value=Mock()):
                        req("/api/fetch",{"provider":code,"key":"fake","limit":1,"confirmed":True,"retrySkipped":True})
                        self.assertEqual(wait()["completed"],37)
                self.assertEqual(len(calls),2)
                self.assertFalse(slugs.intersection(calls))
                # Full provider JSON, if later imported, takes precedence over partial Excel.
                server.state.update(workbook=None,community=None,members=[],profiles={},cache={},statuses={})
                server.restore()
                self.assertEqual(snap()["restored"],37)
                # Resume file round-trip from the export ZIP.
                with zipfile.ZipFile(io.BytesIO(req("/api/export",{}))) as z:
                    r=json.loads(z.read("Resume_Excel_Progress.json"))
                    self.assertEqual(len(r["members"]),37)
                    exported=z.read("Boston_Community_Enriched.xlsx")
                req("/api/workbook",exported,{"X-Filename":"Boston_Community_Enriched.xlsx","X-Community":"Boston%20Community","X-Replace":"yes"})
                req("/api/import",r)
                self.assertEqual(snap()["restored"],37)
            finally:srv.shutdown();srv.server_close()
if __name__=="__main__":unittest.main()
