// Execute dashboard JS with controlled browser/HTTP fixtures. No external services.
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const html = fs.readFileSync(path.join(__dirname,"../dashboard/index.html"),"utf8");
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)][0][1];
async function check(acEnabled, source="simulator") {
  const elements={},calls=[];
  const get=id=>elements[id]??={textContent:"",value:"",disabled:false,hidden:id==="alarmSection",addEventListener(){},replaceChildren(){},appendChild(){}};
  const context={console,Intl,Date,URLSearchParams,AbortSignal,setInterval(){},Chart:class {constructor(el,options){this.data=options.data}update(){}},
    document:{hidden:false,getElementById:get,createElement:()=>({})},
    fetch:async url=>{calls.push(url);return {ok:true,json:async()=>url==="/api/config"?{device_id:"ac-demo-01",mode:"ac",source,label:"230 V AC",ai_ready:acEnabled,ac_simulation_ai:acEnabled,alarm_endpoint:"/api/ac/alarmlar"}:url==="/api/health"?{database:"online",subscriber:{status:"running",broker_connected:true,subscribed:true,worker_alive:true,queue:{pending:2,dead:1}},ac_detector:{status:"running",active:null}}:url.startsWith("/api/ac/")?[]:[{voltage:230,current:1,power:115,power_factor:.5,energy_wh:0,frequency_hz:50,created_at:new Date().toISOString(),measured_at:new Date().toISOString()}]}}};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(get("power").textContent,/115/);
  assert.match(get("energy_wh").textContent,/0 Wh/);
  assert.match(get("connectionStatus").textContent,/Bekleyen ölçüm: 2/);
  assert.equal(get("alarmSection").hidden,!acEnabled);
  assert.equal(calls.includes("/api/ac/alarmlar"),acEnabled);
  for (const id of ["powerFactorCard", "energyCounterCard", "frequencyCard", "energyCounterNote"]) {
    assert.equal(get(id).hidden,false);
  }
  assert.equal(get("rangeEnergy").hidden,true);
  assert.equal(get("hourlyEnergy").hidden,true);
}
async function checkRealDcFan(ruleEnabled = false) {
  const elements={},calls=[];
  const get=id=>elements[id]??={textContent:"",value:"",disabled:false,hidden:id==="alarmSection",addEventListener(){},replaceChildren(){},appendChild(){}};
  const config={device_id:"dc-fan-01",mode:"dc",source:"device",label:"12 V DC fan",notice:"Gerçek 12 V DC fan ölçümleri. AI alarmı kapalı: model bu fanın verisiyle henüz eğitilip doğrulanmadı.",ai_ready:false,dc_fan_rule_ready:ruleEnabled,ac_simulation_ai:false,alarm_endpoint:"/api/analiz/alarmlar"};
  const context={console,Intl,Date,URLSearchParams,AbortSignal,setInterval(){},Chart:class {constructor(el,options){this.data=options.data}update(){}},
    document:{hidden:false,getElementById:get,createElement:()=>({})},
    fetch:async url=>{calls.push(url);return {ok:true,json:async()=>url==="/api/config"?config:url==="/api/health"?{database:"online",subscriber:{status:"running",broker_connected:true,subscribed:true,worker_alive:true,queue:{pending:0,dead:0}},ac_detector:{status:"offline"}}:url===config.alarm_endpoint?[{kind:"high_current",alarm_type:"rule",started_at:new Date().toISOString(),ended_at:null,start_power:1.81}]:[{device_id:"dc-fan-01",source:"device",voltage:11.92,current:.152,power:1.81,created_at:new Date().toISOString(),measured_at:new Date().toISOString()}]}}};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(get("deviceLabel").textContent,/dc-fan-01 · 12 V DC fan · Cihaz ölçümleri/);
  assert.match(get("analysisNotice").textContent,/AI alarmı kapalı/);
  assert.match(get("power").textContent,/1,81/);
  assert.equal(get("current").textContent,"152 mA");
  for (const id of ["powerFactorCard", "energyCounterCard", "frequencyCard", "energyCounterNote"]) {
    assert.equal(get(id).hidden,true);
  }
  assert.equal(get("alarmSection").hidden,!ruleEnabled);
  assert.equal(get("liveAlarmStatus").textContent,ruleEnabled ? "Aktif alarm: Yüksek akım" : "Canlı alarm analizi kapalı.");
  assert.ok(calls.some(url=>url.startsWith("/api/veriler?")&&url.includes("device_id=dc-fan-01")&&url.includes("source=device")));
  assert.equal(calls.includes(config.alarm_endpoint),ruleEnabled);
  assert.ok(!calls.some(url=>url.startsWith("/api/ac/")));
}
async function checkDcFanHistory() {
  const now = Date.parse("2026-12-04T12:00:00Z");
  const elements = {}, calls = [];
  const get = id => elements[id] ??= {
    textContent: "", value: "", disabled: false, hidden: id === "alarmSection",
    addEventListener(event, handler) { this[event] = handler; }
  };
  const config = {device_id: "dc-fan-01", mode: "dc", source: "device",
    label: "12 V DC fan", ai_ready: false, stale_after_seconds: 15};
  const recent = {voltage: 12, current: .15, power: 1.8,
    created_at: new Date(now - 2000).toISOString(), measured_at: new Date(now - 3000).toISOString()};
  let latest = {...recent, measured_at: new Date(now - 20000).toISOString()};
  let summaryAvailable = true;
  let chart;
  const context = {
    Intl, URLSearchParams, AbortSignal, setInterval() {},
    Date: class extends Date { static now() { return now; } },
    Chart: class { constructor(el, options) { this.data = options.data; chart = this; } update() {} },
    document: {hidden: false, getElementById: get},
    fetch: async url => {
      calls.push(url);
      const {pathname, searchParams} = new URL(url, "http://localhost");
      const ok = data => ({ok: true, json: async () => data});
      if (pathname === "/api/config") return ok(config);
      if (pathname === "/api/health") return ok({
        database: "online",
        subscriber: {status: "running", broker_connected: true, subscribed: true, worker_alive: true, queue: {pending: 0, dead: 0}},
        ac_detector: {status: "offline"}
      });
      assert.equal(searchParams.get("device_id"), "dc-fan-01");
      assert.equal(searchParams.get("source"), "device");
      if (pathname === "/api/veriler/ozet") {
        assert.equal(searchParams.get("hours"), "24");
        return summaryAvailable
          ? ok([{bucket_start: "2026-12-04T10:00:00Z", avg_power: 1.5}])
          : {ok: false, status: 503};
      }
      if (pathname === "/api/ozet") {
        const hours = searchParams.get("hours");
        assert.ok(hours === "1" || hours === "24");
        return ok({measurement_count: 100, energy_wh: hours === "1" ? 0.6 : 1.8, avg_power: 1.5, max_power: 2.1, cost_tl: .0045});
      }
      assert.equal(pathname, "/api/veriler");
      assert.equal(searchParams.get("limit"), "20");
      return ok(searchParams.has("hours") ? [{...recent, power: 1.6}] : [latest]);
    }
  };
  vm.runInNewContext(script, context);
  await new Promise(resolve => setImmediate(resolve));
  assert.match(get("deviceFreshness").textContent, /Cihaz çevrimdışı olabilir · son veri 20 sn önce/);
  assert.ok(!calls.some(url => url.startsWith("/api/veriler/ozet?")));
  assert.ok(calls.some(url => url.startsWith("/api/ozet?") && url.includes("hours=1")));
  assert.equal(get("hourlyEnergy").hidden,false);
  assert.match(get("hourlyEnergy").textContent, /Son 1 saat tüketimi: 0,6 Wh/);
  assert.equal(chart.data.datasets[0].data[0].y, 1.8);
  const mqttStatus = get("connectionStatus").textContent;
  assert.match(mqttStatus, /MQTT/);

  get("timeRange").value = "24";
  await get("timeRange").change();
  assert.equal(chart.data.datasets[0].data[0].y, 1.5);
  assert.equal(chart.data.datasets[0].spanGaps, 300000);
  assert.match(get("power").textContent, /1,8 W/);
  assert.equal(get("rangeEnergy").hidden,false);
  assert.match(get("hourlyEnergy").textContent, /Son 1 saat tüketimi: 0,6 Wh/);
  assert.match(get("rangeEnergy").textContent, /Seçilen aralık: 1,8 Wh · ort 1,5 W · maks 2,1 W · ≈ 0,0045 TL/);
  assert.equal(get("chartWarning").textContent, "");

  summaryAvailable = false;
  latest = recent;
  await get("refresh").click();
  assert.ok(calls.some(url => url.startsWith("/api/veriler?") && url.includes("hours=24")));
  assert.match(get("chartWarning").textContent, /son ham kayıtlar/);
  assert.equal(chart.data.datasets[0].data[0].y, 1.6);
  assert.match(get("power").textContent, /1,8 W/);
  assert.equal(get("deviceFreshness").textContent, "");
  assert.equal(get("connectionStatus").textContent, mqttStatus);
  assert.ok(!calls.some(url => url.startsWith("/api/analiz/") || url.startsWith("/api/ac/")));

  latest = {...recent, measured_at: null, created_at: new Date(now - 16000).toISOString()};
  get("timeRange").value = "";
  await get("timeRange").change();
  assert.match(get("deviceFreshness").textContent, /son veri 16 sn önce/);
  assert.equal(get("rangeEnergy").textContent, "");
  assert.equal(get("rangeEnergy").hidden,true);
  assert.equal(get("chartWarning").textContent, "");
}

(async()=>{await check(false);await check(true);await check(false,"device");await checkRealDcFan();await checkRealDcFan(true);await checkDcFanHistory();console.log("6 dashboard smoke scenarios passed");})().catch(error=>{console.error(error);process.exitCode=1});
