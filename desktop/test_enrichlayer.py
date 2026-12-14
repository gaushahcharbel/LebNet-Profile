"""Offline regression tests for the new licensed v3 provider."""
import io,json,unittest
from unittest.mock import patch
from urllib.error import HTTPError
from providers import EnrichLayer,normalize_enrichlayer,profile_key,CollectionCancelled
from enrichment import ApiError,RecordError,enrich

def fixture(name="Synthetic Member",username="synthetic-user"):
    return {"slug":{"linkedin":username},"fullName":name,"about":"Synthetic summary","headline":"Engineer",
            "currentCompanies":["Synthetic Company"],"location":{"city":"Boston","countryFullName":"United States","coordinates":{"latitude":1}},
            "experience":[{"company":{"name":"Synthetic Company","industries":[{"value":"Software","primary":True}]},"title":"Engineer","startDate":"2020-02","endDate":"2022-04","jobFunction":["engineering"]}],
            "education":[{"school":{"name":"Synthetic School"},"degreeName":"Bachelor","fieldOfStudy":"Computing","startDate":"2016-09","endDate":"2020-06"}],
            "careerInsight":{"skills":["Python"],"estimatedSalary":{"min":12345}},
            "contactInformation":{"emails":[{"value":"not-retained@example.invalid"}]},
            "meta":{"updatedAt":"2026-12-01T09:00:00Z"}}
class Resp(io.BytesIO):
    def __init__(self,data,cost=None):
        super().__init__(json.dumps(data).encode());self.headers={} if cost is None else {"X-EnrichLayer-Credit-Cost":str(cost)}
class Adapter(unittest.TestCase):
    def setUp(self):
        self.now=1000.0
        self.addCleanup(patch.stopall)
        patch("providers.time.monotonic",side_effect=lambda:self.now).start()
        patch("providers.time.sleep",side_effect=self.advance).start()
    def advance(self,seconds):
        self.now+=seconds
    def rate_error(self,headers=None):
        return HTTPError("https://api.enrichlayer.com/v3/person",429,"",headers or {},io.BytesIO())
    def test_fields(self):
        p=normalize_enrichlayer(fixture())
        self.assertEqual(p["experience_duration"]["known_months"],27)
        self.assertEqual(p["education_duration"]["known_months"],46)
        self.assertEqual(p["skills"],["Python"])
        self.assertEqual(p["industries"],["Software"])
        self.assertEqual(p["summary"],"Synthetic summary")
        self.assertEqual(p["aliases"],["synthetic-user"])
        self.assertEqual(profile_key(p),"enrichlayer:synthetic-user")
        self.assertNotIn("estimatedSalary",json.dumps(p))
        self.assertNotIn("not-retained@",json.dumps(p))
        self.assertNotIn("coordinates",json.dumps(p))
    def test_balance_and_cost_cap(self):
        a=EnrichLayer("test-token",budget=12,include_skills=True)
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":99}),Resp(fixture(),2)]) as fetch:
            p=a.collect("synthetic-user")
            self.assertEqual(a.remaining,97);self.assertEqual(a.spent,2)
            self.assertEqual(p["name"],"Synthetic Member")
            self.assertIn("careerInsight=include",fetch.call_args.args[0].full_url)
            self.assertIn("maxAgeSeconds=946080000",fetch.call_args.args[0].full_url)
            self.assertNotIn("test-token",fetch.call_args.args[0].full_url)
            with self.assertRaisesRegex(ApiError,"safe budget limit"):
                a.collect("next")
            self.assertEqual(fetch.call_count,2)
    def test_missing_balance_no_profile_call(self):
        with patch("providers.urlopen",return_value=Resp({"credit_balance":3})) as fetch:
            with self.assertRaisesRegex(ApiError,"safe budget limit"):EnrichLayer("test-token").collect("test")
            self.assertEqual(fetch.call_count,1)
    def test_403_stops(self):
        a=EnrichLayer("test-token");a.remaining=99
        with patch("providers.urlopen",side_effect=HTTPError("https://api.enrichlayer.com/v3/person",403,"",{},io.BytesIO())):
            with self.assertRaisesRegex(ApiError,"403"):a.collect("synthetic-user")
    def test_404_skips_and_no_credit(self):
        a=EnrichLayer("test-token");a.remaining=99
        with patch("providers.urlopen",side_effect=HTTPError("https://api.enrichlayer.com/v3/person",404,"",{},io.BytesIO())):
            self.assertIsNone(a.collect("synthetic-user"));self.assertEqual(a.spent,0)
    def test_no_cost_header_reserves_maximum(self):
        a=EnrichLayer("test-token",budget=10);a.remaining=99
        with patch("providers.urlopen",return_value=Resp(fixture())) as f:
            a.collect("synthetic-user");self.assertEqual(a.spent,10)
            with self.assertRaises(ApiError):a.collect("next")
            self.assertEqual(f.call_count,1)
    def test_trial_pacing_includes_balance_and_profile_requests(self):
        a=EnrichLayer("test-token");calls=[]
        responses=iter([Resp({"credit_balance":99}),Resp(fixture(),1),Resp(fixture(),1)])
        def fetch(*args,**kwargs):
            calls.append(self.now);return next(responses)
        with patch("providers.urlopen",side_effect=fetch):
            a.collect("synthetic-user");a.collect("next")
        self.assertEqual(calls,[1000,1035,1070])
        self.assertEqual(a.spent,2)
    def test_429_waits_and_retries_without_extra_charge(self):
        notes=[];calls=[]
        a=EnrichLayer("test-token",on_wait=notes.append);a.remaining=99
        responses=iter([self.rate_error({"Retry-After":"75"}),self.rate_error(),Resp(fixture(),2)])
        def fetch(req,timeout):
            calls.append((self.now,req.full_url));res=next(responses)
            if isinstance(res,Exception):raise res
            return res
        with patch("providers.urlopen",side_effect=fetch):
            p=a.collect("synthetic-user")
        self.assertEqual([x[0] for x in calls],[1000,1075,1195])
        self.assertEqual(len(set(x[1] for x in calls)),1)
        self.assertEqual((a.spent,a.remaining),(2,97))
        self.assertEqual(p["name"],"Synthetic Member")
        self.assertTrue(any("retry 1/3" in n for n in notes))
    def test_http_date_retry_after(self):
        from email.utils import formatdate
        with patch("providers.time.time",return_value=1000):
            self.assertEqual(EnrichLayer._retry_after({"Retry-After":formatdate(1100,usegmt=True)}),100)
    def test_repeated_429_stops_without_charging(self):
        a=EnrichLayer("test-token");a.remaining=99
        with patch("providers.urlopen",side_effect=[self.rate_error() for _ in range(4)]) as fetch:
            with self.assertRaisesRegex(ApiError,"persisted after 3 retries"):
                a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,4);self.assertEqual((a.spent,a.remaining),(0,99))
        self.assertEqual(self.now,1420)
    def test_long_retry_after_stops_without_early_retry(self):
        a=EnrichLayer("test-token");a.remaining=99
        with patch("providers.urlopen",side_effect=self.rate_error({"Retry-After":"900"})) as fetch:
            with self.assertRaisesRegex(ApiError,"900s"):
                a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
    def test_stop_during_cooldown(self):
        a=EnrichLayer("test-token",cancel=lambda:self.now>=1003);a.remaining=99
        with patch("providers.urlopen",side_effect=self.rate_error()) as fetch:
            with self.assertRaises(CollectionCancelled):
                a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
        self.assertEqual(self.now,1003)
        self.assertEqual(a.spent,0)
    def test_network_error_not_retried(self):
        a=EnrichLayer("test-token");a.remaining=99
        with patch("providers.urlopen",side_effect=OSError("connection lost")) as fetch:
            with self.assertRaisesRegex(ApiError,"check balance"):
                a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
    def test_nine_credits_strict_default_still_stops(self):
        a=EnrichLayer("test-token",budget=9,include_skills=True)
        with patch("providers.urlopen",return_value=Resp({"credit_balance":9})) as fetch:
            with self.assertRaisesRegex(ApiError,"safe budget limit"):a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
        self.assertEqual((a.spent,a.remaining),(0,9))
    def test_last_credit_mode_rechecks_and_collects(self):
        a=EnrichLayer("test-token",budget=9,include_skills=True,use_remaining=True)
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":9}),Resp(fixture(),2),
                 Resp({"credit_balance":7}),Resp(fixture("Another Member","another-member"),2)]) as fetch:
            a.collect("synthetic-user")
            p=a.collect("another-member")
        self.assertEqual(fetch.call_count,4)
        self.assertEqual((a.spent,a.remaining),(4,5))
        self.assertEqual(p["name"],"Another Member")
    def test_last_credit_mode_cannot_override_smaller_run_budget(self):
        a=EnrichLayer("test-token",budget=4,include_skills=True,use_remaining=True)
        with patch("providers.urlopen",return_value=Resp({"credit_balance":9})) as fetch:
            with self.assertRaisesRegex(ApiError,"safe budget limit"):a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
    def test_last_credit_mode_cannot_override_budget_with_high_balance(self):
        a=EnrichLayer("test-token",budget=9,include_skills=True,use_remaining=True)
        with patch("providers.urlopen",return_value=Resp({"credit_balance":99})) as fetch:
            with self.assertRaisesRegex(ApiError,"safe budget limit"):a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
    def test_last_credit_mode_stops_on_provider_403(self):
        a=EnrichLayer("test-token",budget=9,include_skills=True,use_remaining=True)
        err=HTTPError("https://api.enrichlayer.com/v3/person",403,"",{},io.BytesIO())
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":9}),err]) as fetch:
            with self.assertRaisesRegex(ApiError,"403"):a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,2)
        self.assertEqual((a.spent,a.remaining),(0,9))
    def test_last_credit_mode_reserves_unknown_cost_and_stops(self):
        a=EnrichLayer("test-token",budget=9,include_skills=True,use_remaining=True)
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":9}),Resp(fixture())]) as fetch:
            a.collect("synthetic-user")
            with self.assertRaisesRegex(ApiError,"budget exhausted"):a.collect("another-member")
        self.assertEqual(fetch.call_count,2)
        self.assertEqual((a.spent,a.remaining),(9,0))
    def test_last_credit_mode_zero_balance_makes_no_profile_request(self):
        a=EnrichLayer("test-token",budget=9,use_remaining=True)
        with patch("providers.urlopen",return_value=Resp({"credit_balance":0})) as fetch:
            with self.assertRaisesRegex(ApiError,"no tracked credits"):a.collect("synthetic-user")
        self.assertEqual(fetch.call_count,1)
    def test_diagnostics_balance_checks_404_then_success(self):
        notes=[];events=[]
        a=EnrichLayer("test-token",budget=7,include_skills=True,use_remaining=True,on_wait=notes.append)
        members=[{"id":"miss","slug":"missing-user","name":"Missing Member"},{"id":"good","slug":"synthetic-user","name":"Synthetic Member"}]
        missing=HTTPError("https://api.enrichlayer.com/v3/person",404,"",{},io.BytesIO())
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":7}),missing,Resp({"credit_balance":7}),Resp(fixture(),2)]) as f:
            profiles,statuses=enrich(a,members,{}, {},2,lambda *x:None,on_event=lambda kind,m,detail:events.append((kind,m,detail)))
        self.assertEqual(f.call_count,4)
        self.assertEqual((a.balance_calls,a.profile_calls),(2,2))
        self.assertEqual((a.spent,a.remaining),(2,5))
        self.assertEqual(len(profiles),1)
        self.assertEqual([e[0] for e in events],["plan","start","not_found","start","matched"])
        self.assertTrue(any("credit balance check (free)" in n.lower() for n in notes))
        self.assertTrue(any("waiting for profile lookup" in n.lower() for n in notes))
        self.assertIn("HTTP 200",a.last_http)
    def test_mismatch_reports_review_without_incrementing_saved(self):
        a=EnrichLayer("test-token",budget=7,include_skills=True,use_remaining=True)
        m=[{"id":"a","slug":"synthetic-user","name":"Completely Different"}]
        events=[]
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":7}),Resp(fixture(),2)]):
            profiles,status=enrich(a,m,{}, {},1,lambda *x:None,on_event=lambda k,m,d:events.append(k))
        self.assertEqual(profiles,{})
        self.assertEqual(events,["plan","start","review"])
        self.assertEqual(a.spent,2)
    def test_previously_fetched_38_not_refetched(self):
        cache={};members=[]
        for i in range(38):
            username=f"member-{i}"
            name=f"Synthetic Member {i}"
            p=normalize_enrichlayer(fixture(name,username))
            cache[profile_key(p)]=p
            members.append({"id":str(i),"slug":username,"name":name})
        members.append({"id":"38","slug":"synthetic-user","name":"Synthetic Member"})
        a=EnrichLayer("test-token",budget=9,include_skills=True,use_remaining=True)
        with patch("providers.urlopen",side_effect=[Resp({"credit_balance":9}),Resp(fixture(),2)]) as fetch:
            profiles,statuses=enrich(a,members,{},cache,50,lambda *x:None)
        self.assertEqual(len(profiles),39)
        self.assertEqual(fetch.call_count,2)
        self.assertEqual((a.spent,a.remaining),(2,7))
    def test_cache_reuse(self):
        p=normalize_enrichlayer(fixture());members=[{"id":"one","slug":"synthetic-user","name":"Synthetic Member"}]
        class Backend:
            def collect(self,identifier):raise AssertionError("Cached record should not trigger another request")
        pr,status=enrich(Backend(),members,{}, {profile_key(p):p},100,lambda *x:None)
        self.assertEqual(pr["one"]["provider"],"Enrich Layer Person Profile v3")
if __name__=="__main__":unittest.main()
