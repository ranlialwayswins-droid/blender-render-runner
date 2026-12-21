import * as blob from "@vercel/blob";
import {sleep, RetryableError} from "workflow";
import {singlePilotLedger} from "./blob-ledger.mjs";
import {cleanupBinding} from "./lifecycle.mjs";
import {vastCleanup} from "./vast-contract.mjs";

export async function guardedPilot({mode,leaseKey,deadline}) {
  "use workflow";
  await sleep(new Date(deadline));
  if(mode==="smoke") return await checkSyntheticLease(leaseKey,deadline);
  if(mode!=="live") return {state:"invalid-mode"};
  for(let attempt=0;attempt<3;attempt++){
    const report=await checkLiveLease(leaseKey,deadline,attempt);
    if(report.state!=="deletion-unverified"&&report.state!=="unverified-inventory") return report;
    if(attempt<2) await sleep("10s");
  }
  return {state:"unverified-at-end"};
}
async function checkSyntheticLease(leaseKey,deadline){
  "use step";
  if(Date.now()<deadline)throw new RetryableError("woke before deadline",{retryAfter:"1s"});
  const l=singlePilotLedger(blob,leaseKey), r=await l.read(leaseKey);
  if(r?.phase==="smoke-verified")return {state:"smoke-verified",deadline,observedAt:r.observedAt};
  if(r?.phase!=="smoke-armed"||r.deadline!==deadline)throw new Error("synthetic lease mismatch");
  const observedAt=Date.now();
  if(!await l.compareAndSwap(leaseKey,r.revision,{...r,phase:"smoke-verified",revision:r.revision+1,observedAt}))
    throw new RetryableError("lease compare-and-swap conflicted",{retryAfter:"1s"});
  return {state:"smoke-verified",deadline,observedAt};
}
async function checkLiveLease(leaseKey,deadline){
  "use step";
  // No deployed endpoint can set this or create a paid rental. Store authoritative
  // original create receipt before binding. A request parameter doesn't grant authority.
  if(process.env.VAST_LIVE_SHUTDOWN!=="1"||process.env.VAST_LEASE_KEY!==leaseKey)
    return {state:"not-enabled"};
  const accountRef=process.env.VAST_PILOT_ACCOUNT_REF;
  const ledger=singlePilotLedger(blob,leaseKey);
  const cleanup=vastCleanup({token:process.env.VAST_PILOT_KEY,accountRef,readBinding:async()=>{
    const b=cleanupBinding(await ledger.read(leaseKey));
    return b?.cleanupAt===deadline?b:null;
  }});
  return await cleanup();
}
// Never let the step runtime blindly retry a failed external write.
// The enclosing workflow does bounded, newly verified follow-up checks instead.
checkLiveLease.maxRetries=0;
