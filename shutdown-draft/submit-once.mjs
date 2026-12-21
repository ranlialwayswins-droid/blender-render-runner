// Candidate only. Inject trusted market reads, timer attestations and origin-pinned
// provider methods. No HTTP entry point, rental, credential, or remote side effects.
import {checkLimits,plan} from "../render_guard/budget.mjs";
import {applyCAS} from "./lifecycle.mjs";

const stop = status => ({status});
const valid = n => Number.isSafeInteger(n) && n > 0;
export async function submitOnce({leaseKey,store,config,budget,readFreshQuote,readArmedTimer,createExact,readExact,clock=Date.now}){
  // Snapshot primitives before yielding. Approval must come from a trusted store.
  config=Object.freeze({...config});
  try {checkLimits(config)} catch {return stop("invalid-limits")}
  if(!budget?.reserve||!budget?.receipt||!budget?.bound)return stop("no-durable-budget");
  const lease=await store.read(leaseKey);
  if(lease?.phase!=="armed"||lease.provider!=="vast.ai"||lease.offerId!==config.offerId||
      lease.approvalRef!==config.approvalRef||lease.handoffHash!==config.handoffHash||lease.accountRef!==config.accountRef)
    return stop("lease-not-authorized");
  const [raw,timer]=await Promise.all([readFreshQuote(config.offerId),readArmedTimer(lease.runId)]);
  const quote=Object.freeze({...raw});
  const now=clock();
  try{plan(config,quote)}catch{return stop("quote-changed")}
  if(quote?.gpu!=="RTX 4090"||quote.offerId!==config.offerId||quote.quantity!==1||
      quote.verified!==true||quote.rentable!==true||quote.diskGb!==config.diskGb||
      !valid(quote.checkedAt)||quote.checkedAt>now||now-quote.checkedAt>30000||
      !Number.isFinite(quote.usdPerHour)||quote.usdPerHour<=0||quote.usdPerHour>config.maxUsdPerHour||
      !Number.isFinite(quote.usdUploadPerGb)||quote.usdUploadPerGb<0||quote.usdUploadPerGb>config.maxUsdPerGb||
      !Number.isFinite(quote.usdDownloadPerGb)||quote.usdDownloadPerGb<0||quote.usdDownloadPerGb>config.maxUsdPerGb||
      lease.cleanupAt-now>config.maxRuntimeMs)
    return stop("quote-changed");
  if(timer?.runId!==lease.runId||timer.armRef!==lease.armEvidenceRef||timer.deadline!==lease.cleanupAt||
      timer.independent!==true||timer.active!==true||!valid(timer.checkedAt)||
      timer.checkedAt>now||now-timer.checkedAt>30000)
    return stop("timer-not-verified");
  const submitRef=config.submitRef;
  let claimed;
  try {
    claimed=await applyCAS(store,leaseKey,{type:"claim-submit",expectedRevision:lease.revision,
      runId:timer.runId,armRef:timer.armRef,heartbeat:timer.checkedAt,submitRef},now);
  } catch { return stop("slot-not-claimed"); }
  // Commit funds before the single attempt. A lost claim or hold never
  // authorizes another request. The same job may not get a second label.
  try {
    const held=await budget.reserve(config,quote,claimed,clock());
    if(held!==plan(config,quote).reserveCents)return stop("budget-not-confirmed");
  } catch {return stop("budget-not-confirmed")}
  const sent=clock();
  if(!valid(sent)||sent<now||sent-quote.checkedAt>30000||sent-timer.checkedAt>30000||
      claimed.cleanupAt-sent<Math.max(15000,config.startupMs+config.frames*config.p95MsPerFrame+config.finalizeMs))
    return stop("held-expired-review");
  let receipt;
  try {
    // A transport deadline is not a Vast billing deadline. Treat ambiguity as urgent
    // manual reconciliation, never as authority to retry or delete a label match.
    receipt=await createExact({offerId:config.offerId,label:claimed.label,diskGb:config.diskGb,
      imageDigest:config.imageDigest,handoffHash:config.handoffHash,deadline:claimed.cleanupAt,jobKey:config.jobKey});
  } catch { return stop("creation-unconfirmed-do-not-retry"); }
  if(receipt?.success!==true||!valid(receipt.newContract)||!valid(receipt.receivedAt)||
      !receipt.createRef||receipt.receivedAt<sent||receipt.receivedAt>clock())
    return stop("creation-unconfirmed-do-not-retry");
  // Record the original response before the next provider call. If memory or network
  // disappears, the existing exact receipt can be reconciled without another purchase.
  const recorded={...claimed,revision:claimed.revision+1,originalReceipt:{
    newContract:receipt.newContract,receivedAt:receipt.receivedAt,createRef:receipt.createRef
  }};
  // Two recovery paths. Attempt each even when the other is unavailable.
  let inBudget=false,inLease=false;
  try {await budget.receipt(leaseKey,receipt);inBudget=true}catch{}
  try {inLease=await store.compareAndSwap(leaseKey,claimed.revision,recorded)===true}catch{}
  if(!inLease)return {status:"receipt-could-not-be-persisted",id:receipt.newContract};
  let probe;
  try { probe=await readExact(receipt.newContract); } catch {}
  if(!probe)return {status:"receipt-saved-needs-exact-provider-confirmation",id:receipt.newContract};
  try {
    const bound=await applyCAS(store,leaseKey,{type:"bind",expectedRevision:recorded.revision,
      submitRef,accountRef:lease.accountRef,offerId:lease.offerId,
      source:"captured-original-vast-response",success:true,newContract:receipt.newContract,
      receivedAt:receipt.receivedAt,createRef:receipt.createRef,probe},clock());
    if(!inBudget)return {status:"bound-budget-reconciliation-required",id:receipt.newContract};
    try {await budget.bound(bound)}catch{return {status:"bound-budget-reconciliation-required",id:receipt.newContract}}
  } catch { return {status:"receipt-saved-needs-exact-provider-confirmation",id:receipt.newContract};}
  return {status:"bound",id:receipt.newContract,deadline:lease.cleanupAt};
}
