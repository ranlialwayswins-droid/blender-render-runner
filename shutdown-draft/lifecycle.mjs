// Offline state reducer; contracts below are not production adapters.
const name=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{8,100}$/.test(x);
const integer=x=>Number.isSafeInteger(x)&&x>0;
const digest=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
const invariant=(b)=>{if(!b)throw new Error("invalid or unauthorized lease transition");};
const state=(s,extra)=>Object.freeze({...s,...extra,revision:s.revision+1});
const WINDOW=120_000;
function boundProbe(p,s,id) {
 return p?.provider==="vast.ai"&&p.accountRef===s.accountRef&&p.id===id&&p.label===s.label
   &&Number.isFinite(p.providerStart)&&p.providerStart>0&&integer(p.receivedAt)&&p.receivedAt>=s.sentAt;
}
// evidence by these events must already be authenticated outside this reducer.
export function advance(s,e,now) {
 invariant(integer(now)&&integer(e.expectedRevision));
 invariant(s&&s.revision===e.expectedRevision&&now>=s.updatedAt);
 const write=extra=>state(s,{...extra,updatedAt:now});
 switch(e.type) {
 case "arm":
  invariant(s.phase==="approved"&&name(e.runId)&&name(e.armRef)&&integer(e.observedAt)
   &&e.observedAt<=now&&now-e.observedAt<=60_000
   &&e.cleanupAt===s.cleanupAt&&e.leaseKey===s.leaseKey&&e.handoffHash===s.handoffHash
   &&e.executionWorld==="independent-production"&&now<s.cleanupAt);
  return write({phase:"armed",runId:e.runId,armEvidenceRef:e.armRef,armedAt:e.observedAt});
 case "claim-submit":
  invariant(s.phase==="armed"&&name(e.submitRef)&&e.runId===s.runId&&e.armRef===s.armEvidenceRef
    &&integer(e.heartbeat)&&e.heartbeat>=s.armedAt&&e.heartbeat<=now&&now-e.heartbeat<=60_000
    &&s.cleanupAt-now>=15_000);
  // MUST commit before the lone, non-retried create request. Crash burns claim.
  return write({phase:"submitting",submitRef:e.submitRef,sentAt:now});
 case "ambiguous":
  invariant(s.phase==="submitting"&&e.submitRef===s.submitRef);
  return write({phase:"ambiguous"});
 case "bind":
  invariant((s.phase==="submitting"||s.phase==="ambiguous")&&now<s.retryUntil
    &&e.submitRef===s.submitRef&&e.accountRef===s.accountRef&&e.offerId===s.offerId
    &&validProviderReceipt(e,s)&&boundProbe(e.probe,s,e.newContract)
    &&e.probe.receivedAt>=e.receivedAt&&e.probe.receivedAt<=now);
  return write({phase:"bound",id:e.newContract,providerStart:e.probe.providerStart,createEvidenceRef:e.createRef});
 case "revoke":
  invariant(s.phase!=="revoked"&&name(e.revocationRef));
  return write({phase:"revoked"});
 default: throw new Error("unsupported lease transition");
 }
}
function validProviderReceipt(e,s) {
 // A provider success response (new_contract), durably captured by the original
 // submit adapter, may arrive late. An inventory hit, user-entered ID, or
 // caller-supplied boolean is not a receipt.
 return e.source==="captured-original-vast-response"&&e.success===true&&integer(e.newContract)
   &&name(e.createRef)&&integer(e.receivedAt)&&e.receivedAt>=s.sentAt;
}

export function approve(a,now) {
 invariant(a.provider==="vast.ai"&&name(a.leaseKey)&&name(a.accountRef)&&name(a.approvalRef)
   &&digest(a.handoffHash)&&integer(a.offerId)&&integer(now)&&integer(a.cleanupAt)&&integer(a.retryUntil)
   &&a.cleanupAt>now&&a.retryUntil>a.cleanupAt&&a.retryUntil-a.cleanupAt<=WINDOW
   &&typeof a.label==="string"&&/^vast-pilot-[a-f0-9]{32}$/.test(a.label));
 return Object.freeze({provider:a.provider,phase:"approved",leaseKey:a.leaseKey,accountRef:a.accountRef,
   approvalRef:a.approvalRef,handoffHash:a.handoffHash,offerId:a.offerId,label:a.label,
   cleanupAt:a.cleanupAt,retryUntil:a.retryUntil,updatedAt:now,revision:1});
}

export function cleanupBinding(s) {
 if(s?.phase!=="bound")return null;
 const {provider,leaseKey,accountRef,id,label,providerStart,armEvidenceRef,createEvidenceRef,approvalRef,
   armedAt,sentAt,cleanupAt,retryUntil}=s;
 return Object.freeze({provider,leaseKey,accountRef,id,label,providerStart,armEvidenceRef,createEvidenceRef,
   approvalRef,armedAt,submittedAt:sentAt,cleanupAt,retryUntil});
}

// Store must implement an atomic update where version matches and one unique
// program/pilot slot and globally unique label. Lost CAS or unavailable store
// returns no success. This does NOT itself provide a persistent store.
export async function applyCAS(store,key,event,now) {
 const old=await store.read(key);
 invariant(old?.leaseKey===key);
 const result=advance(old,event,now);
 invariant((await store.compareAndSwap(key,old.revision,result))===true);
 return result;
}
