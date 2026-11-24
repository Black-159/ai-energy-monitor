import unittest
from unittest.mock import patch
import httpx
import test_read_api

class AcRouteTests(unittest.TestCase):
    setUp=test_read_api.ReadApiTests.setUp
    tearDown=test_read_api.ReadApiTests.tearDown
    handle_request=test_read_api.ReadApiTests.handle_request
    def test_ac_routes_fail_closed_when_disabled_or_real_source(self):
        with patch.object(self.module,"AC_SIMULATION_AI",False):
            self.assertEqual(self.client.get("/api/ac/olcumler").status_code,503)
        with patch.object(self.module,"AC_SIMULATION_AI",True),patch.object(self.module,"SOURCE","device"):
            self.assertEqual(self.client.get("/api/ac/olcumler").status_code,503)
        self.assertEqual(self.requests,[])
    def test_ac_feed_filters_device_source_and_includes_pf(self):
        with patch.object(self.module,"AC_SIMULATION_AI",True),patch("ac_api.model_info",return_value={"model_id":"a"*64,"scope":"synthetic_ac_45_55w"}):
            self.assertEqual(self.client.get("/api/ac/olcumler").status_code,200)
        params=self.requests[-1].url.params
        self.assertEqual(params["device_id"],"eq.ac-demo-01")
        self.assertEqual(params["source"],"eq.simulator")
        self.assertIn("power_factor",params["select"])
    def test_measurement_retry_verified_only_when_payload_matches(self):
        data=dict(device_id="ac-demo-01",voltage=230,current=1,power=115,measurement_id="2e4e46c1-39ac-4a2b-a361-73f95c996a8f")
        def handler(request):
            if request.method=="POST":return httpx.Response(409,json={"code":"23505","message":"unique","details":None,"hint":None})
            return httpx.Response(200,json=[data])
        self.transport_client._transport=httpx.MockTransport(handler)
        r=self.client.post("/api/veri-ekle",json=data)
        self.assertEqual(r.status_code,409);self.assertTrue(r.json()["duplicate"])
        def changed(request):
            if request.method=="POST":return handler(request)
            return httpx.Response(200,json=[dict(data,power=116)])
        self.transport_client._transport=httpx.MockTransport(changed)
        r=self.client.post("/api/veri-ekle",json=data)
        self.assertEqual(r.status_code,409);self.assertNotIn("duplicate",r.json())

    def test_simulation_pipeline_retries_and_saves_completed_alarm(self):
        import json
        import tempfile
        from pathlib import Path
        from uuid import uuid4
        from analysis.ac_simulation import fit_model, make_rows
        from analysis.live_ac_detector import Engine,Checkpoint
        from mqtt.delivery import Outbox,deliver_once
        measurements=[];events=[]
        def transport(request):
            table=request.url.path.rsplit("/",1)[-1]
            target=measurements if table=="energy_measurements" else events
            if request.method=="POST":
                data=json.loads(request.content)
                key="measurement_id" if table=="energy_measurements" else "event_id"
                if any(r.get(key)==data.get(key) for r in target):
                    if table=="energy_measurements":return httpx.Response(409,json={"code":"23505","message":"unique","details":None,"hint":None})
                    return httpx.Response(201,json=[])
                target.append(dict(data,id=len(target)+1))
                return httpx.Response(201,json=[target[-1]])
            rows=list(target)
            for key,value in request.url.params.multi_items():
                if value.startswith("eq."):rows=[r for r in rows if str(r.get(key))==value[3:]]
                if value.startswith("gt."):rows=[r for r in rows if r.get(key,0)>int(value[3:])]
            order=request.url.params.get("order","")
            for term in reversed(order.split(",")):
                if term:
                    key,way=term.split(".");rows.sort(key=lambda r:r[key],reverse=way=="desc")
            return httpx.Response(200,json=rows[:int(request.url.params.get("limit",100))])
        self.transport_client._transport=httpx.MockTransport(transport)
        bundle=fit_model(train_count=600,calibration_count=600);model_id="a"*64
        with tempfile.TemporaryDirectory() as folder,patch.object(self.module,"AC_SIMULATION_AI",True),patch("ac_api.model_info",return_value={"model_id":model_id}):
            from types import SimpleNamespace
            bridge=SimpleNamespace(post=lambda url,**kwargs:self.client.post(url,json=kwargs["json"],follow_redirects=False))
            q=Outbox(Path(folder)/"measurements.sqlite")
            rows=make_rows(91,60)
            for index,row in enumerate(rows):
                row["measurement_id"]=str(uuid4())
                if 30<=index<33:row["power"]=100
                q.put(row)
            while q.counts()["pending"]:self.assertEqual(deliver_once(q,bridge,"/api/veri-ekle"),"sent")
            q.put(rows[0]);self.assertEqual(deliver_once(q,bridge,"/api/veri-ekle"),"duplicate")
            self.assertEqual(len(measurements),60)
            engine=Engine(bundle,model_id);checkpoint=Checkpoint(Path(folder)/"analysis.sqlite",model_id)
            feed=self.client.get("/api/ac/olcumler");self.assertEqual(feed.status_code,200)
            for row in feed.json():engine.process(row);checkpoint.save(engine.state)
            engine=Engine(bundle,model_id,checkpoint.load())
            for event in engine.state["pending"]:
                self.assertEqual(self.client.post("/api/ac/alarmlar",json=event).status_code,200)
                self.assertEqual(self.client.post("/api/ac/alarmlar",json=event).status_code,200)
            visible=self.client.get("/api/ac/alarmlar").json()
            self.assertTrue(any(e["alarm_type"]=="rule" for e in visible))
            self.assertEqual(len(events),len(engine.state["pending"]))
