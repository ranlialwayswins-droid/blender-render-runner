import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync,mkdtempSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {Book,plan} from "./budget.mjs";
import {tick,decision} from "./watch.mjs";
import {submitOnce} from "../shutdown-draft/submit-once.mjs";
const {approval:c,quote:q}=JSON.parse(readFileSync(new URL("./example.json",import.meta.url)));
const now=1000000, cleanupAt=now+c.maxRuntimeMs;
const {offerId,accountRef,handoffHash,approvalRef,submitRef}=c;
const record={accountRef,handoffHash,approvalRef,submitRef,provider:"vast.ai",offerId,
  leaseKey:"lease-demo",phase:"submitting",label:"vast-pilot-"+"a".repeat(32),
  cleanupAt,retryUntil:cleanupAt+120000,runId:"timer-id",armEvidenceRef:"timer-proof",
  armedAt:now-2000,updatedAt:now-1000,revision:2,sentAt:now};
function book(t,capCents=40,slots=2){
  const dir=mkdtempSync(tmpdir()+"/guard-"), file=dir+"/db";
  const policy={accountRef,capCents,slots}, b=new Book(file,policy,true), second=new Book(file,policy);
  t.after(()=>{b.close();second.close();rmSync(dir,{force:true,recursive:true})});
  return {b,second,file,policy};
}
const another=(b)=>b.reserve({...c,jobKey:"job-other",approvalRef:"approve-new"},q,{
 ...record,leaseKey:"lease-other",approvalRef:"approve-new",label:"vast-pilot-"+"b".repeat(32)},now);
const received={newContract:919,success:true,createRef:"receipt-id",receivedAt:now};
const bound={...record,phase:"bound",id:919,providerStart:1000,createEvidenceRef:received.createRef};
function bind(b){b.receipt(record.leaseKey,received);b.bound(bound)}
test("all-in hold rounds up, fits 120, rejects changes, tiny caps and excessive duration",()=>{
 assert.equal(plan(c,q).reserveCents,26);
 for(const patch of [{maxJobCents:25},{frames:128},{maxRuntimeMs:NaN},{maxUploadBytes:0}])
  assert.throws(()=>plan({...c,...patch},q));
 for(const patch of [{diskIncluded:false},{machineId:1},{kind:"bid"},{usdPerHour:0.43}])
  assert.throws(()=>plan(c,{...q,...patch}));
});
test("two scheduler connections cannot reuse funds or a job. Pending invoice holds funds",t=>{
 const {b,second,file,policy}=book(t);
 b.reserve(c,q,record,now);bind(b);
 assert.throws(()=>new Book(file,{...policy,capCents:5000}));
 assert.throws(()=>another(second),/budget/);
 b.absent("lease-demo",919,"inventory-1");
 assert.throws(()=>another(second),/budget/);
 assert.throws(()=>b.settle("lease-demo",919,0,"estimate"));
 b.settle("lease-demo",919,9,"statement-1");
 assert.throws(()=>second.reserve(c,q,record,now),/UNIQUE/);
 assert.equal(another(second),26);assert.equal(b.report().committedCents,35);
});
test("one concurrent slot and an overrun freeze",t=>{
 const {b,second}=book(t,1000,1);
 b.reserve(c,q,record,now);bind(b);
 assert.throws(()=>another(second),/capacity/);
 b.absent("lease-demo",919,"inventory-2");b.settle("lease-demo",919,31,"statement-1");
 assert.equal(second.report().committedCents,31);assert.throws(()=>another(second),/reconciliation/);
});
test("lost purchase response freezes even a different job and preserves the hold",async t=>{
 const {b,second}=book(t,1000);let row={...record,phase:"armed"},n=0;
 const cfg={leaseKey:row.leaseKey,config:c,budget:b,clock:()=>now,
  store:{read:async()=>row,compareAndSwap:async(k,v,next)=>{if(v!==row.revision)return false;row=next;return true}},
  readFreshQuote:async()=>({...q,checkedAt:now}),
  readArmedTimer:async()=>({runId:row.runId,armRef:row.armEvidenceRef,deadline:cleanupAt,active:true,independent:true,checkedAt:now}),
  createExact:async()=>{n++;throw Error("timeout")}};
 assert.match((await submitOnce(cfg)).status,/do-not-retry/);
 await submitOnce(cfg);assert.equal(n,1);assert.equal(second.report().committedCents,26);
 assert.throws(()=>another(second),/reconciliation/);
 assert.equal(decision(row,null,cleanupAt),"unknown-purchase");
});
test("stall and terminal observations; missing authority cannot delete",async()=>{
 const observation={leaseKey:bound.leaseKey,id:919,at:now+5000,state:"running",progressDue:now+5000};
 assert.equal(decision(bound,observation,now+5001),"stalled");
 assert.equal(decision(bound,{...observation,state:"complete"},now+5001),"complete");
 assert.equal(decision(bound,null,cleanupAt),"deadline");
 assert.equal(decision(bound,null,bound.retryUntil),"grant-expired");
 let calls=0;
 const args={readLease:async()=>record,accountRef,token:"x".repeat(32),clock:()=>cleanupAt,
    request:async()=>{calls++;return Response.json({success:true,total_instances:0,instances_found:0,next_token:null,instances:[]})}};
 assert.equal((await tick(args)).state,"hold-and-alert");assert.equal(calls,0);
 assert.equal((await tick({...args,readLease:async()=>bound})).state,"verified-absent");assert.equal(calls,1);
});

