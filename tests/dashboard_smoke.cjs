// Execute dashboard JS with controlled browser/HTTP fixtures. No external services.
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const html = fs.readFileSync(path.join(__dirname,"../dashboard/index.html"),"utf8");
const chartJs = fs.readFileSync(path.join(__dirname,"../dashboard/fan-chart.js"),"utf8");
const script = chartJs + "\n" + [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)][0][1];
async function check(acEnabled, source="simulator") {
  const elements={},calls=[];
  const get=id=>elements[id]??={textContent:"",value:"",disabled:false,hidden:id==="alarmSection",addEventListener(){},replaceChildren(){},appendChild(){}};
  const context={console,Intl,Date,URLSearchParams,AbortSignal,setInterval(){},Chart:class {constructor(el,options){this.data=options.data}update(){}},
    document:{hidden:false,getElementById:get,createElement:()=>({})},
    fetch:async url=>{calls.push(url);return {ok:true,json:async()=>url==="/api/config"?{device_id:"ac-demo-01",mode:"ac",source,label:"230 V AC",ai_ready:acEnabled,ac_simulation_ai:acEnabled,alarm_endpoint:"/api/ac/alarmlar"}:url==="/api/health"?{database:"online",subscriber:{status:"running",broker_connected:true,subscribed:true,worker_alive:true,queue:{pending:2,dead:1}},ac_detector:{status:"running",active:null}}:url.startsWith("/api/ac/")?[]:[{voltage:230,current:1,power:115,power_factor:.5,energy_wh:0,frequency_hz:50,created_at:new Date().toISOString(),measured_at:new Date().toISOString()}]}}};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(get("power").textContent,/115/);
  assert.equal(get("fanPanel").hidden,true);
  assert.equal(calls.some(url=>url.startsWith("/api/dc-fan/ai")),false);
  assert.equal(get("openDemo").hidden,true);
  assert.ok(!calls.includes("/api/dc-fan/bant"));
  assert.match(get("energy_wh").textContent,/0 Wh/);
  assert.match(get("connectionStatus").textContent,/Bekleyen ölçüm: 2/);
  assert.equal(get("alarmSection").hidden,!acEnabled);
  assert.equal(calls.includes("/api/ac/alarmlar"),acEnabled);
  for (const id of ["powerFactorCard", "energyCounterCard", "frequencyCard", "energyCounterNote"]) {
    assert.equal(get(id).hidden,false);
  }
  assert.equal(get("rangeEnergy").hidden,true);
  assert.equal(get("hourlyEnergy").hidden,true);
  assert.equal(get("downloadCsv").href, "/api/veriler/csv");
}
async function checkRealDcFan(ruleEnabled = false) {
  const elements={},calls=[];
  const intervals = new Map();
  let now = Date.now();
  let lastMeasurement = now;
  let aiState = "normal";
  class Clock extends Date { static now() { return now; } }
  const element = () => ({
    textContent: "", value: "", disabled: false, children: [], addEventListener() {}, setAttribute() {},
    replaceChildren() { this.children = []; }, appendChild(child) { this.children.push(child); }
  });
  const get = id => elements[id] ??= {...element(), hidden: id === "alarmSection"};
  const config={device_id:"dc-fan-01",mode:"dc",source:"device",label:"12 V DC fan",notice:"Gerçek 12 V DC fan ölçümleri. AI alarmı kapalı: model bu fanın verisiyle henüz eğitilip doğrulanmadı.",ai_ready:false,dc_fan_rule_ready:ruleEnabled,ac_simulation_ai:false,alarm_endpoint:"/api/analiz/alarmlar"};
  const context={console,Intl,Date:Clock,URLSearchParams,AbortSignal,
    setInterval(handler, delay) { if (delay === 5000) intervals.set(delay, handler); },
    Chart:class {constructor(el,options){this.data=options.data}update(){}},
    document:{hidden:false,getElementById:get,createElement:element},
    fetch:async url=>{
      calls.push(url);
      return {ok:true, json:async()=>{
        if (url === "/api/config") return config;
        if (url.startsWith("/api/dc-fan/ai?")) {
          if (aiState === "unavailable") return {state:"unavailable"};
          if (aiState === "warming") return {state:"warming",samples:21,required:63,threshold:.6715};
          const at = new Date(lastMeasurement).toISOString();
          return {measured_at:at,threshold:.6715,state:aiState,points:[
            {at:new Date(lastMeasurement-1000).toISOString(),score:.69,state:"suspect"},
            {at,score:aiState==="normal"?.4321:.71,state:aiState}
          ]};
        }
        if (url === "/api/dc-fan/bant") return {low: 94,high: 110,gapMs:1800,duration:0.75};
        if (url === "/api/health") return {database:"online",subscriber:{status:"running",broker_connected:true,subscribed:true,worker_alive:true,queue:{pending:0,dead:0}},ac_detector:{status:"offline"}};
        if (url === config.alarm_endpoint) return [
          {kind:"high_current",started_at:new Date(now - 2000).toISOString(),detected_at:new Date(now).toISOString(),ended_at:null,start_power:1.81,start_current:0.142}
        ];
        if (url === config.alarm_endpoint + "?hours=168&limit=100") return [
          {kind:"low_current",started_at:"2026-12-04T12:00:00Z",ended_at:"2026-12-04T12:00:08Z",start_current:0.0796,start_power:0.1}
        ];
        const stamp = new Date(lastMeasurement).toISOString();
        return [{device_id:"dc-fan-01",source:"device",voltage:11.92,current:.152,power:1.81,created_at:stamp,measured_at:stamp}];
      }};
    }};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(get("deviceLabel").textContent,/dc-fan-01 · 12 V DC fan · Cihaz ölçümleri/);
  assert.match(get("analysisNotice").textContent,/AI alarmı kapalı/);
  assert.match(get("power").textContent,/1,81/);
  assert.equal(get("current").textContent,"152 mA");
  assert.equal(get("fanPanel").hidden,false);
  assert.equal(get("aiDecision").textContent,"Normal");
  assert.match(get("aiThreshold").textContent,/0,6715/);
  assert.match(get("aiScore").textContent,/0,4321/);
  assert.match(get("aiPlot").innerHTML,/stroke-dasharray="6 4"/);
  assert.doesNotMatch(get("aiPlot").innerHTML,/NaN|undefined| mA/);
  assert.equal(get("openDemo").hidden,false);
  assert.equal(get("bandLabel").hidden,!ruleEnabled);
  assert.equal(calls.includes("/api/dc-fan/bant"),ruleEnabled);
  assert.match(get("fanPlot").innerHTML,/152 mA/);
  assert.doesNotMatch(get("fanPlot").innerHTML,/NaN|undefined/);
  for (const id of ["powerFactorCard", "energyCounterCard", "frequencyCard", "energyCounterNote"]) {
    assert.equal(get(id).hidden,true);
  }
  assert.equal(get("alarmSection").hidden,!ruleEnabled);
  if (ruleEnabled) {
    const sample = (i, ma=102, w=1.2) => ({
      measured_at:new Date(now - (143-i)*1000).toISOString(),current:ma/1000,power:w
    });
    const trend = Array.from({length:144},(_,i)=>sample(i));
    context.updateLoadTrend(trend);
    assert.doesNotMatch(get("loadTrend").textContent,/Yük artışı/);
    trend[129] = sample(129, 130, 1.5);
    context.updateLoadTrend(trend);
    assert.doesNotMatch(get("loadTrend").textContent,/Yük artışı/);
    for(let i=125;i<130;i++) trend[i] = sample(i, 109, 1.2);
    context.updateLoadTrend(trend);
    assert.doesNotMatch(get("loadTrend").textContent,/Yük artışı/);
    for(let i=125;i<130;i++) trend[i] = sample(i, 109, 1.28);
    context.updateLoadTrend(trend);
    assert.match(get("loadTrend").textContent,/Yük artışı.*7 mA.*0,08 W/);
    assert.equal(get("aiDecision").textContent,"Normal");
    now += 5000;
    lastMeasurement = now;
    intervals.get(5000)();
    await new Promise(resolve=>setImmediate(resolve));
    assert.match(get("loadTrend").textContent,/1 \/ 125/);
    assert.match(get("fanPlot").innerHTML,/Alarm doğrulandı/);
    assert.match(get("bandLabel").textContent,/94–110 mA/);
    assert.match(get("liveAlarmStatus").textContent,/142 mA/);
    assert.match(get("liveAlarmStatus").textContent, /^Aktif alarm: Yüksek akım/);
    assert.match(get("liveAlarmStatus").className, /is-active/);
    assert.equal(get("ruleDecision").textContent,"Yüksek akım");
    assert.match(get("alarmHeading").textContent, /Son 7 gün/);
    const history = get("alarmList").children;
    assert.equal(history.length, 1);
    assert.equal(history[0].children[0].textContent, "Düşük akım");
    assert.match(history[0].children[1].textContent, /4\.12\.2026/);
    assert.match(history[0].children[1].textContent, /8 sn · Başlangıç akımı 79,6 mA · Başlangıç gücü 0,1 W/);
    now += 16000;
    intervals.get(5000)();
    assert.match(get("liveAlarmStatus").textContent, /^Ölçüm kesildi.*16 sn/);
    await new Promise(resolve=>setImmediate(resolve));
    assert.match(get("liveAlarmStatus").className, /is-unavailable/);
    assert.equal(get("aiDecision").textContent,"Veri eski");
    assert.equal(get("aiChart").hidden,true);
    lastMeasurement = now;
    aiState = "anomaly";
    intervals.get(5000)();
    await new Promise(resolve=>setImmediate(resolve));
    assert.match(get("liveAlarmStatus").textContent, /^Aktif alarm: Yüksek akım/);
    assert.equal(get("aiDecision").textContent,"Anomali");
    assert.match(get("aiPlot").innerHTML,/AI anomalisi/);
    for (const [state,label] of [["suspect","Şüpheli"],["warming","Hazırlanıyor"],["unavailable","Model yok"]]) {
      aiState = state;
      intervals.get(5000)();
      await new Promise(resolve=>setImmediate(resolve));
      assert.equal(get("aiDecision").textContent,label);
      assert.equal(get("ruleDecision").textContent,"Yüksek akım");
    }
  } else {
    assert.doesNotMatch(get("fanPlot").innerHTML,/Alarm doğrulandı/);
    assert.equal(get("liveAlarmStatus").textContent, "Canlı alarm analizi kapalı.");
  }
  assert.ok(calls.some(url=>url.startsWith("/api/veriler?")&&url.includes("device_id=dc-fan-01")&&url.includes("source=device")));
  assert.equal(calls.includes(config.alarm_endpoint),ruleEnabled);
  assert.equal(calls.filter(url => url === config.alarm_endpoint + "?hours=168&limit=100").length,
               ruleEnabled ? 1 : 0);
  assert.ok(!calls.some(url=>url.startsWith("/api/ac/")));
}
async function checkDcFanHistory() {
  const now = Date.parse("2026-12-04T12:00:00Z");
  const elements = {}, calls = [];
  const get = id => elements[id] ??= {
    textContent: "", value: "", disabled: false, hidden: id === "alarmSection",
    setAttribute() {}, addEventListener(event, handler) { this[event] = handler; }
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
  assert.equal(get("downloadCsv").href, "/api/veriler/csv?hours=24");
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
  assert.equal(get("downloadCsv").href, "/api/veriler/csv");
  assert.match(get("deviceFreshness").textContent, /son veri 16 sn önce/);
  assert.equal(get("rangeEnergy").textContent, "");
  assert.equal(get("rangeEnergy").hidden,true);
  assert.equal(get("chartWarning").textContent, "");
}

function checkChartGaps() {
  const svg = {clientWidth: 320, setAttribute() {}};
  vm.runInNewContext(chartJs + `
    drawFanChart(svg, [[1000,100],[2000,140],[5000,150]], {low:89,high:122,gapMs:1800}, []);
  `, {svg});
  const line = svg.innerHTML.match(/<path d="([^"]+)"/)[1];
  assert.equal(line.match(/M/g).length,2);
  assert.doesNotMatch(svg.innerHTML,/Alarm doğrulandı|NaN|undefined/);
}

function checkReplay() {
  const archive = {
    normal:105, total:2017, recovered:660, band:{low:89.1,high:122.14,gapMs:1800,duration:.75},
    points: Array.from({length:100},(_,i) => [i*1000,i===11 ? 200 : 103]),
    events: [{name:"Durdurma",at:10000,until:13000,detected:11000,ended:14000,peak:200}]
  };
  const page = process.env.FAN_DEMO_FILE
    ? fs.readFileSync(process.env.FAN_DEMO_FILE,"utf8")
    : fs.readFileSync(path.join(__dirname,"../dashboard/fan-demo.html"),"utf8")
        .replace("/*CHART*/",chartJs).replace("/*ARCHIVE*/",JSON.stringify(archive));
  const elements = {}, buttons = [];
  let tick;
  const get = id => elements[id] ??= {appendChild:btn=>buttons.push(btn), setAttribute(){},clientWidth:320};
  vm.runInNewContext(page.match(/<script>([\s\S]*?)<\/script>/)[1], {
    document:{getElementById:get,createElement:()=>({setAttribute(){}})},
    window:{addEventListener(){}}, setInterval(fn){tick=fn;return 1;},clearInterval(){tick=null;}
  });
  assert.equal(buttons.length,process.env.FAN_DEMO_FILE ? 6 : 2);
  for (const btn of buttons.slice(1)) {
    btn.onclick();
    assert.doesNotMatch(get("chart").innerHTML,/NaN|undefined/);
    assert.match(get("chart").innerHTML,/Alarm doğrulandı/);
    get("play").onclick();
    assert.doesNotMatch(get("chart").innerHTML,/Alarm doğrulandı/);
    tick();
    get("play").onclick();
    assert.equal(tick,null);
    get("seek").value=2;
    get("seek").oninput();
    get("play").onclick();
    get("speed").value="5";
    get("speed").onchange();
    let hit=false;
    for(let i=0; i<50 && tick; i++){
      tick();
      hit ||= get("note").className === "active";
    }
    assert.ok(hit);
    assert.equal(tick,null);
    assert.match(get("note").textContent,/Gecikme/);
  }
}

(async()=>{
  await check(false); await check(true); await check(false,"device");
  await checkRealDcFan(); await checkRealDcFan(true); await checkDcFanHistory();
  checkChartGaps(); checkReplay();
  console.log("8 dashboard smoke scenarios passed");
})().catch(error=>{console.error(error);process.exitCode=1});
