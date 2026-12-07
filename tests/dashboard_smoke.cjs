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
}
async function checkRealDcFan() {
  const elements={},calls=[];
  const get=id=>elements[id]??={textContent:"",value:"",disabled:false,hidden:id==="alarmSection",addEventListener(){},replaceChildren(){},appendChild(){}};
  const config={device_id:"dc-fan-01",mode:"dc",source:"device",label:"12 V DC fan",notice:"Gerçek 12 V DC fan ölçümleri. AI alarmı kapalı: model bu fanın verisiyle henüz eğitilip doğrulanmadı.",ai_ready:false,ac_simulation_ai:false,alarm_endpoint:"/api/analiz/alarmlar"};
  const context={console,Intl,Date,URLSearchParams,AbortSignal,setInterval(){},Chart:class {constructor(el,options){this.data=options.data}update(){}},
    document:{hidden:false,getElementById:get,createElement:()=>({})},
    fetch:async url=>{calls.push(url);return {ok:true,json:async()=>url==="/api/config"?config:url==="/api/health"?{database:"online",subscriber:{status:"running",broker_connected:true,subscribed:true,worker_alive:true,queue:{pending:0,dead:0}},ac_detector:{status:"offline"}}:[{device_id:"dc-fan-01",source:"device",voltage:11.92,current:.152,power:1.81,created_at:new Date().toISOString(),measured_at:new Date().toISOString()}]}}};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(get("deviceLabel").textContent,/dc-fan-01 · 12 V DC fan · Cihaz ölçümleri/);
  assert.match(get("analysisNotice").textContent,/AI alarmı kapalı/);
  assert.match(get("power").textContent,/1,81/);
  assert.equal(get("alarmSection").hidden,true);
  assert.equal(get("liveAlarmStatus").textContent,"Canlı alarm analizi kapalı.");
  assert.ok(calls.some(url=>url.startsWith("/api/veriler?")&&url.includes("device_id=dc-fan-01")&&url.includes("source=device")));
  assert.ok(!calls.some(url=>url.startsWith("/api/analiz/")||url.startsWith("/api/ac/")));
}
(async()=>{await check(false);await check(true);await check(false,"device");await checkRealDcFan();console.log("Dashboard status, AC simulation gating and real 12 V DC fan profile passed");})().catch(error=>{console.error(error);process.exitCode=1});
