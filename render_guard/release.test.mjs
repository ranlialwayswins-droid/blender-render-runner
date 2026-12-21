import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {quoteForPilot,limits,submitPilot,image} from "./release.mjs";
const {quote,approval}=JSON.parse(readFileSync(new URL("./example.json",import.meta.url)));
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

