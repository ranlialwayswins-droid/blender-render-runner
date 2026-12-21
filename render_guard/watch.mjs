// One observation by a SEPARATE trusted supervisor. Run on terminal events,
// on an independent repeating schedule, and at the absolute deadline.
// All providers and stores must have finite timeouts and authenticated records.
import {cleanupBinding} from "../shutdown-draft/lifecycle.mjs";
import {vastCleanup} from "../shutdown-draft/vast-contract.mjs";

const timestamp=t=>Number.isSafeInteger(t)&&t>0;
export function decision(s,observation,t){
  if(!timestamp(t)||!timestamp(s?.cleanupAt)||!timestamp(s?.retryUntil)||
     s.retryUntil<=s.cleanupAt||s.retryUntil-s.cleanupAt>120000)return "invalid-lease";
  if(t>=s.retryUntil)return "grant-expired";
  if(s.phase==="submitting"||s.phase==="ambiguous")
    return s.originalReceipt?"recover-receipt":"unknown-purchase";
  if(s.phase!=="bound")return "no-authority";
  if(t>=s.cleanupAt)return "deadline";
  // Times are pinned by the controller and cannot come from the worker.
  // Progress means verified durable output, not a repeating process heartbeat.
  const o=observation;
  if(!o||o.leaseKey!==s.leaseKey||o.id!==s.id||!timestamp(o.at)||o.at<s.sentAt||o.at>t||
     t-o.at>30000)return "observation-missing";
  if(["complete","failed","cancelled","transfer-limit"].includes(o.state))return o.state;
  if(o.state!=="running"||!timestamp(o.progressDue)||o.progressDue<=s.sentAt||
      o.progressDue>s.cleanupAt)return "observation-missing";
  return o.progressDue<=t?"stalled":"watch";
}
const release=new Set(["complete","failed","cancelled","transfer-limit","deadline","stalled"]);
const escalate=reason=>({state:"hold-and-alert",reason});
export async function tick({readLease,readObservation,accountRef,token,request,clock=Date.now}){
  try {
    const s=await readLease();
    if(!s||s.accountRef!==accountRef)return escalate("wrong-account");
    // No progress-service dependency on the absolute alarm path.
    const o=s.phase==="bound"&&clock()<s.cleanupAt?await readObservation(s.leaseKey):null;
    const reason=decision(s,o,clock());
    if(reason==="watch")return {state:"watch"};
    if(!release.has(reason))return escalate(reason);
    const readBinding=async()=>{
      const fresh=await readLease(), b=cleanupBinding(fresh);
      if(!b||b.leaseKey!==s.leaseKey||b.accountRef!==accountRef||b.id!==s.id||
        b.cleanupAt!==s.cleanupAt||b.retryUntil!==s.retryUntil||fresh.revision!==s.revision||
        b.label!==s.label||b.providerStart!==s.providerStart)return null;
      if(clock()>=s.cleanupAt)return b;
      // Recheck the controller's terminal event before an early DELETE.
      const again=await readObservation(s.leaseKey);
      if(again?.at!==o.at||decision(fresh,again,clock())!==reason)return null;
      return {...b,releaseAt:o.at};
    };
    const cleanup=vastCleanup({token,accountRef,readBinding,request,clock});
    const r=await cleanup();
    if(r.state!=="verified-absent")return escalate(r.state);
    return {state:"verified-absent",reason,leaseKey:s.leaseKey,id:s.id,checkedAt:clock()};
  }catch{return escalate("supervisor-error")}
}
