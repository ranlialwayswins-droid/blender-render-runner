import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {quoteForPilot,limits,submitPilot,image} from "./release.mjs";
const {quote,approval:fixture}=JSON.parse(readFileSync(new URL("./example.json",import.meta.url)));
const approval={...fixture,maxJobCents:100,maxUsdPerHour:0.5,maxUsdPerGb:0.05};
const q={...quote,usdPerHour:0.50,usdUploadPerGb:0.05,usdDownloadPerGb:0.05};
test("ceiling includes 32 min, 10 GB and a 25 percent reserve",()=>{
 const {config,estimate}=quoteForPilot(q,approval);
 assert.equal(estimate.reserveCents,96);
 assert.equal(config.maxJobCents,100);
 assert.equal(config.frames,120);
 assert.equal(config.maxRuntimeMs,1800000);
 assert.ok(image.endsWith(limits.imageDigest));
 assert.throws(()=>quoteForPilot({...q,usdPerHour:0.51},approval));
 assert.throws(()=>quoteForPilot({...q,usdUploadPerGb:0.051},approval));
 assert.throws(()=>quoteForPilot({...q,diskGb:20},approval));
});
test("missing registry access or stale evidence cannot buy",async()=>{
 let n=0;
 for(const p of [{},{image,checkedAt:1},{image,checkedAt:Date.now(),vastRegistryAccess:false}]){
   await assert.rejects(submitPilot({approvedQuote:q,approval,readProof:async()=>p,
     createPrivateExact:async()=>{n++}}),/hold/);
 }
 assert.equal(n,0);
});
test("any price, workload or machine change invalidates the manifest",()=>{
 const original=quoteForPilot(q,approval).config.handoffHash;
 for(const patch of [{machineId:11},{usdPerHour:0.38},{diskGb:33},{hostId:913}]){
   assert.notEqual(original,quoteForPilot({...q,...patch},approval).config.handoffHash);
 }
});


test("no spending defaults, implicit run or inherited budget",async()=>{
 for(const k of ["maxJobCents","maxUsdPerHour","maxUsdPerGb","jobKey"]){
   assert.equal(Object.hasOwn(limits,k),false);
   const a={...approval};delete a[k];
   assert.throws(()=>quoteForPilot(q,a));
 }
 let calls=0;
 for(const cap of [undefined,null,0,-1,1.25,"100",true,NaN,Infinity,Number.MAX_SAFE_INTEGER+1,95]){
   await assert.rejects(submitPilot({approvedQuote:q,approval:{...approval,maxJobCents:cap},
     readProof:async()=>{calls++},createPrivateExact:async()=>{calls++}}),/budget/);
 }
 assert.equal(calls,0);
});
test("budget is independent per run and binds the proof even when the estimate stays the same",async()=>{
 const low={...approval,maxJobCents:96};
 const first=quoteForPilot(q,low);
 const second=quoteForPilot(q,{...approval,jobKey:"second-run",maxJobCents:250});
 assert.equal(first.config.maxJobCents,96);
 assert.equal(second.config.maxJobCents,250);
 assert.equal(first.estimate.reserveCents,second.estimate.reserveCents);
 assert.equal(first.config.handoffHash,quoteForPilot(q,low).config.handoffHash);
 assert.ok(Object.isFrozen(first.config));
 for(const patch of [{jobKey:"other-run"},{maxJobCents:97},{maxUsdPerGb:0.06},{maxUsdPerHour:0.55}]){
   assert.notEqual(first.config.handoffHash,quoteForPilot(q,{...low,...patch}).config.handoffHash);
 }
 let asked, purchases=0;
 const receipt={image,source:"2b260448a46edc192c59064adb697424bdfaa8c7b19ea4554d29e7a9f60a012e",
   handoffHash:first.config.handoffHash,checkedAt:Date.now(),vastRegistryAccess:true,transferRoundtrip:true,
   emptyInventory:true,singleSlot:true,externalShutdown:true,transferLimits:true};
 await assert.rejects(submitPilot({approvedQuote:q,approval:{...low,maxJobCents:97},
   readProof:async key=>{asked=key;return receipt},createPrivateExact:async()=>{purchases++}}),/hold/);
 assert.equal(asked,low.jobKey);assert.equal(purchases,0);
});
