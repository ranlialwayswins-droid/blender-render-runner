import {getWorkflowMetadata,sleep} from "workflow";
import {ledger,update,retired,bind,cleanup,key,hex,vast} from "./core.mjs";
export async function watch() {
 "use workflow";
 const runId=getWorkflowMetadata().workflowRunId;
 if(!await arm(runId))return "not-armed";
 for(let i=0;i<241;i++){
  const status=await tick(runId);
  if(status==="stop")return status;
  await sleep("8s");
 }
 return "watch-window-expired";
}
async function arm(runId){
 "use step";
 const armRef=hex();
 return Boolean(await update(s=>s.phase==="approved"&&s.cleanupAt>Date.now()?
   {phase:"armed",runId,armRef,armedAt:Date.now()}:null));
}
async function tick(runId){
 "use step";
 let s=await ledger().read(key);
 if(!s||s.runId!==runId||retired.has(s.phase))return "stop";
 const now=Date.now();
 if(s.phase==="received")s=await bind().catch(()=>s);
 if(s.phase==="bound"&&!s.releaseAt&&now<s.cleanupAt){
  const r=await vast("/api/v0/instances/"+s.instance).catch(()=>null);
  const x=r?.body?.instances;
  // No early destroy on transient disconnect. Bind exact time and identity again.
  const same=r?.status===200&&x?.id===s.instance&&x?.label===s.label&&x?.start_date===s.providerStart;
  if(same&&x.actual_status==="running"&&!s.seenRunning)
   s=await update(a=>a.phase==="bound"&&a.instance===s.instance?{seenRunning:true}:null)??s;
  if(same&&(s.seenRunning||now-s.sentAt>180000)&&["exited","stopped"].includes(x?.actual_status)){
   s=await update(a=>a.phase==="bound"&&a.instance===s.instance&&!a.releaseAt?{releaseAt:Date.now()}:null)??s;
  }
 }
 if(s.phase==="bound"&&(now>=s.cleanupAt||s.releaseAt&&now>=s.releaseAt)){
  if(await cleanup(s)==="verified-absent")return "stop";
 }
 if(now>=s.retryUntil){
  await update(a=>!retired.has(a.phase)?{phase:a.phase==="armed"?"cancelled":"unverified-termination"}:null);
  return "stop";
 }
 return "watch";
}
