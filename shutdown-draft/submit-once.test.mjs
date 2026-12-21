import assert from "node:assert/strict";
import {test} from "node:test";
import {submitOnce} from "./submit-once.mjs";
const accountRef="account-1", offerId=123, handoffHash="a".repeat(64), leaseKey="one-apollo";
const label="vast-pilot-"+"b".repeat(32), now=100000, cleanupAt=150000;
function rig(){
 let calls=0;
 let record={provider:"vast.ai",phase:"armed",leaseKey,accountRef,offerId,handoffHash,cleanupAt,
   retryUntil:cleanupAt+60000,label,runId:"timer-run-1",armEvidenceRef:"arm-proof-1",revision:2,
   armedAt:98000,updatedAt:98000};
 const config={offerId,handoffHash,accountRef,diskGb:25,maxUsdPerHour:0.5,maxUsdPerGb:0.02,
   maxRuntimeMs:100000,submitRef:"submit-id-1"};
 const store={async read(){return record}, async compareAndSwap(k,rev,next){
   if(k!==leaseKey||rev!==record.revision)return false; record=next; return true;
 }};
 const quote={offerId,gpu:"RTX 4090",quantity:1,verified:true,rentable:true,diskGb:25,
   usdPerHour:0.42,usdUploadPerGb:0.01,usdDownloadPerGb:0.01,checkedAt:now-50};
 const timer={runId:record.runId,armRef:record.armEvidenceRef,deadline:cleanupAt,
  active:true,independent:true,checkedAt:now-50};
 return {cfg:{config,store,leaseKey,clock:()=>now,readFreshQuote:async()=>quote,readArmedTimer:async()=>timer,
  createExact:async()=>{calls++;return {success:true,newContract:42,createRef:"receipt-1",receivedAt:now}},
  readExact:async()=>({provider:"vast.ai",accountRef,id:42,label,providerStart:now,receivedAt:now})},
  read:()=>record,calls:()=>calls,quote,timer};
}
test("parallel start requests produce at most one provider purchase; exact receipt bound",async()=>{
 const r=rig();
 const results=await Promise.all([submitOnce(r.cfg),submitOnce(r.cfg)]);
 assert.equal(r.calls(),1);assert.equal(r.read().id,42);assert.equal(r.read().originalReceipt.newContract,42);
 assert.ok(results.some(x=>x.status==="bound"));
});
test("quote and timer independently block all spend",async()=>{
 const r=rig();r.quote.usdPerHour=0.51;
 assert.equal((await submitOnce(r.cfg)).status,"quote-changed");assert.equal(r.calls(),0);
 const t=rig();t.timer.independent=false;
 assert.equal((await submitOnce(t.cfg)).status,"timer-not-verified");assert.equal(t.calls(),0);
});
test("ambiguous create is never retried; late read fails but retains exact receipt",async()=>{
 const r=rig();r.cfg.createExact=async()=>{throw Error("transport")};
 assert.equal((await submitOnce(r.cfg)).status,"creation-unconfirmed-do-not-retry");
 assert.equal((await submitOnce(r.cfg)).status,"lease-not-authorized");
 const t=rig();t.cfg.readExact=async()=>{throw Error("transport")};
 assert.equal((await submitOnce(t.cfg)).status,"receipt-saved-needs-exact-provider-confirmation");
 assert.equal(t.read().originalReceipt.newContract,42);
});
