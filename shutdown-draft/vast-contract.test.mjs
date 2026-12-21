import assert from "node:assert/strict";
import {test} from "node:test";
import {vastCleanup} from "./vast-contract.mjs";
const label="vast-pilot-"+"a".repeat(32), clock=()=>5000;
const row={id:34,label,start_date:100.1};
const b={provider:"vast.ai",id:34,label,providerStart:100.1,accountRef:"account-1",
 leaseKey:"one-apollo",approvalRef:"approval",armEvidenceRef:"timer",createEvidenceRef:"receipt",
 armedAt:100,submittedAt:101,cleanupAt:4900,retryUntil:9000};
const list=instances=>({success:true,total_instances:instances.length,instances_found:instances.length,instances});
function run(replies,readBinding=async()=>b) {
 const calls=[];
 const fn=vastCleanup({token:"x".repeat(32),accountRef:b.accountRef,clock,readBinding,
   request:async (url,options)=>{
     assert.equal(options.redirect,"error"); assert.equal(options.cache,"no-store");
     calls.push([options.method,new URL(url).pathname]); 
     const response=replies.shift(); if(response instanceof Error)throw response;
     const [status,body]=response;
     return new Response(JSON.stringify(body),{status});
   }});
 return {calls,fn};
}
test("deletes only exact checked instance and verifies fresh inventory",async()=>{
 const {calls,fn}=run([[200,list([row])],[200,{instances:row}],[200,{success:true}],[200,list([])]]);
 assert.deepEqual(await fn(),{state:"verified-absent"});
 assert.deepEqual(calls,[["GET","/api/v1/instances/"],["GET","/api/v0/instances/34"],["DELETE","/api/v0/instances/34"],["GET","/api/v1/instances/"]]);
});
test("independently reject wrong ID, wrong timestamp, incomplete list, and revoked grant",async()=>{
 for(const bad of [[200,list([{...row,id:55}])],[200,list([{...row,start_date:100.2}])],
   [200,{...list([]),total_instances:3}],[200,{...list([]),next_token:"hidden"}]]) {
   const {calls,fn}=run([bad]); assert.equal((await fn()).state,"unverified-inventory"); assert.equal(calls.length,1);
 }
 let reads=0;
 const {calls,fn}=run([[200,list([row])],[200,{instances:row}]],async()=> (++reads===1?b:null));
 assert.equal((await fn()).state,"authorization-changed"); assert.equal(calls.length,2);
});
test("does not treat 200/404 as proof without successful complete inventory",async()=>{
 for(const ack of [[200,{success:true}],[404,{error:"not_found"}],new Error("timeout")]){
   const {calls,fn}=run([[200,list([row])],[200,{instances:row}],ack,[200,list([row])]]);
   assert.equal((await fn()).state,"deletion-unverified");
   assert.equal(calls.filter(([m])=>m==="DELETE").length,1);
 }
});
test("absent is idempotent and not-yet-due makes no requests",async()=>{
 const a=run([[200,list([])]]);assert.equal((await a.fn()).state,"verified-absent");assert.equal(a.calls.length,1);
 const e=run([],async()=>({...b,cleanupAt:5001}));assert.equal((await e.fn()).state,"not-authorized");assert.equal(e.calls.length,0);
});
