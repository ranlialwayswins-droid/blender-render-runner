import test from "node:test";
import assert from "node:assert/strict";
import {approve,advance,cleanupBinding,applyCAS} from "./lifecycle.mjs";
const a={provider:"vast.ai",leaseKey:"key_pilot",accountRef:"key_account",approvalRef:"approve_exact",
handoffHash:"a".repeat(64),label:"vast-pilot-"+"a".repeat(32),offerId:455,cleanupAt:60000,retryUntil:100000};
const arm={type:"arm",expectedRevision:1,runId:"wrun_001",armRef:"verified_execution",observedAt:2000,cleanupAt:a.cleanupAt,
leaseKey:a.leaseKey,handoffHash:a.handoffHash,executionWorld:"independent-production"};
const claim={type:"claim-submit",expectedRevision:2,submitRef:"one_submit",runId:arm.runId,armRef:arm.armRef,heartbeat:3000};
const original=approve(a,1000), armed=advance(original,arm,2000), sent=advance(armed,claim,3000);
const receipt={type:"bind",expectedRevision:3,submitRef:claim.submitRef,accountRef:a.accountRef,
 offerId:a.offerId,source:"captured-original-vast-response",success:true,newContract:321,createRef:"provider_receipt",
 receivedAt:4000,probe:{provider:"vast.ai",id:321,accountRef:a.accountRef,label:a.label,providerStart:1700000000.9,receivedAt:4200}};
test("unbound leases never supply cleanup credentials or identity; authorized exact binding",()=>{
 assert.equal(cleanupBinding(sent),null);
 const s=advance(sent,receipt,5000);
 assert.equal(cleanupBinding(s).id,321);
 assert.equal(cleanupBinding(s).providerStart,1700000000.9);
 const rev=advance(s,{type:"revoke",expectedRevision:4,revocationRef:"revoked_001"},6000);
 assert.equal(cleanupBinding(rev),null);
});
test("ambiguous never authorizes label-only deletion and cannot re-submit",()=>{
 const x=advance(sent,{type:"ambiguous",expectedRevision:3,submitRef:claim.submitRef},5000);
 assert.equal(cleanupBinding(x),null);
 assert.throws(()=>advance(x,{...claim,expectedRevision:4},5100));
 assert.throws(()=>advance(x,{...receipt,expectedRevision:4,source:"inventory"},5200));
 assert.equal(cleanupBinding(advance(x,{...receipt,expectedRevision:4},5200)).id,321);
});
test("incorrect correlation, tenant, label, times and mock arm fail",()=>{
 assert.throws(()=>advance(original,{...arm,executionWorld:"mock"},2000));
 for(const diff of [{receivedAt:2800},{submitRef:"wrong_submission"},{accountRef:"another_tenant"},
 {probe:{...receipt.probe,label:"different"}},{probe:{...receipt.probe,id:444}}])
   assert.throws(()=>advance(sent,{...receipt,...diff},5000));
 assert.throws(()=>advance(armed,claim,50000));
 assert.throws(()=>advance(sent,receipt,100000));
});
test("two submit claims racing against same revision permit only one",async()=>{
 let v=armed;
 const store={read:async()=>v,compareAndSwap:async(_,old,next)=>{
    if(v.revision!==old)return false;v=next;return true;
 }};
 const results=await Promise.allSettled([applyCAS(store,a.leaseKey,claim,3000),applyCAS(store,a.leaseKey,claim,3000)]);
 assert.equal(results.filter(x=>x.status==="fulfilled").length,1);
 assert.equal(v.phase,"submitting");
});
