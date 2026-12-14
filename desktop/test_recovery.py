"""Offline regression tests for collection recovery and restart."""
import unittest, io, json
from unittest.mock import patch
from urllib.error import HTTPError
from enrichment import Coresignal, ApiError, RecordError, enrich, normalize

def member(i, name):
    return {"id":str(i),"name":name,"slug":name.lower().replace(" ","-")}

MEMBERS=[member(1,"First Member"),member(2,"Middle Member"),member(3,"Last Member")]
def raw(m):
    return {"id":int(m["id"]),"full_name":m["name"],
            "professional_network_url":"https://www.linkedin.com/in/"+m["slug"],
            "experience":[{"company_name":"Example","order_in_profile":"1","date_from_year":"2020","date_from_month":"bad","date_to_year":2022}],
            "education":[]}
class Recovery(unittest.TestCase):
    def test_skip_and_resume(self):
        api=Coresignal("test-key")
        payload={m["slug"]:raw(m) for m in MEMBERS}
        payload["middle-member"]["experience"]=["invalid"]
        calls=[]
        def request(method,path):
            s=path.rsplit("/",1)[-1];calls.append(s);return payload[s]
        api.request=request
        profiles, cache={},{}
        profiles,status=enrich(api,MEMBERS,profiles,cache,3,lambda *args:None)
        self.assertEqual(list(profiles),["1","3"])
        self.assertIn("Experience history",status["2"])
        self.assertEqual(profiles["1"]["experience_duration"]["approximate_records"],1)
        self.assertEqual(len(calls),3)
        profiles,status=enrich(api,MEMBERS,profiles,cache,3,lambda *args:None,previous_statuses=status)
        self.assertEqual(len(calls),3)
        payload["middle-member"]=raw(MEMBERS[1])
        profiles,status=enrich(api,MEMBERS,profiles,cache,3,lambda *args:None,previous_statuses=status,retry_skipped=True)
        self.assertEqual(len(calls),4)
        self.assertEqual(len(profiles),3)
    def test_global_failure_stops(self):
        api=Coresignal("test-key")
        def request(method,path):
            if path.endswith("middle-member"):raise ApiError("HTTP 403")
            return raw(MEMBERS[0])
        api.request=request
        events=[];p={};cache={}
        with self.assertRaisesRegex(ApiError,"403"):
            enrich(api,MEMBERS,p,cache,3,lambda pr,st,msg:events.append((dict(pr),dict(st),msg)))
        self.assertEqual(list(p),["1"])
        self.assertIn("Interrupted",events[-1][1]["2"])
        self.assertEqual(events[-1][1]["3"],"ready")
    def test_http_record_errors(self):
        api=Coresignal("test-key")
        for code, cls in [(400,RecordError),(422,RecordError),(403,ApiError),(402,ApiError),(500,ApiError)]:
            err=HTTPError("https://example.invalid",code,"error",{},io.BytesIO(b'{"detail":"example"}'))
            with patch("enrichment.urlopen",side_effect=err):
                with self.assertRaises(cls):api.collect("example")
    def test_bad_json(self):
        api=Coresignal("test-key")
        with patch("enrichment.urlopen",return_value=io.BytesIO(b'{invalid')):
            with self.assertRaisesRegex(RecordError,"invalid JSON"):api.collect("example")
    def test_persisted_status(self):
        from storage import Store
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            db=Store(tmp)
            db.set_workbook("Test Community","members.xlsx","members.xlsx",3,3)
            db.save_progress("Test Community","members.xlsx","coresignal",{"2":"Skipped: invalid JSON"},2)
            self.assertEqual(Store(tmp).statuses("Test Community","members.xlsx","coresignal")["2"],"Skipped: invalid JSON")
            self.assertEqual(Store(tmp).statuses("Test Community","members.xlsx","pdl"),{})
if __name__=="__main__":unittest.main()
