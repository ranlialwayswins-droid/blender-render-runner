import {sleep} from "workflow";
import {ledger,key,update,quotes,hex,id,vast,account} from "./core.mjs";
import {directRequest} from "./direct-launch.mjs";
import {bootstrap,bootstrapSha} from "./direct-runtime.mjs";
export async function launchWhenArmed() {
 "use workflow";
 for(let i=0;i<5;i++){
  await sleep("3s");
  const ready=await launchStep();
  if(ready!=="waiting")return ready;
 }
 return "not-armed";
}
async function launchStep(){
 "use step";
 const a=await ledger().read(key);
 if(a?.phase==="approved")return "waiting";
 if(a?.phase!=="armed"||a.cleanupAt-Date.now()<1_500_000)return "not-armed";
 let cfg;
 try{cfg=JSON.parse(process.env.APOLLO_DIRECT_JOB_PRIVATE??"{}");}catch{return "bad-config"}
 if(cfg.approvalRef!==a.approvalRef||cfg.maxCents!==100||Date.now()>cfg.validUntil)return "no-approval";
 const all=await vast("/api/v1/instances/?limit=25");
 if(all.status!==200||all.body?.success!==true||all.body.total_instances!==0||all.body.instances_found!==0||
    all.body.next_token!==null||all.body.instances?.length!==0)return "account-not-idle";
 const quote=(await quotes(a.quote)).find(x=>x.offerId===a.quote.offerId);
 if(!quote||!Object.keys(quote).every(k=>quote[k]===a.quote[k]))return "price-changed";
 let request;
 try{request=directRequest({quote,lease:a,bootstrap,expectedSha:bootstrapSha,input:cfg.input,output:cfg.output,proof:cfg.proof});}
 catch{return "invalid-transfer-or-launch"}
 const claim=await update(s=>s.phase==="armed"&&s.runId===a.runId&&Date.now()-s.armedAt<60000?{
    phase:"submitting",sentAt:Date.now(),heldCents:quote.reserveCents}:null);
 if(!claim)return "already-claimed";
 console.log("APOLLO_DIRECT_ONE_SHOT_CLAIMED");
 let reply;
 try{reply=await vast("/api/v0/asks/"+quote.offerId,"PUT",request);}catch{}
 if(reply?.status!==200||!reply.body?.success||!id(reply.body.new_contract)){
  await update(s=>s.phase==="submitting"?{phase:"ambiguous"}:null);
  console.log("APOLLO_DIRECT_AMBIGUOUS_DO_NOT_RETRY");
  return "ambiguous";
 }
 const receipt={id:reply.body.new_contract,ref:hex()};
 // Record the original contract ID immediately. The separate watchdog
 // will bind it only after checking the authenticated instance identity.
 const saved=await update(s=>s.phase==="submitting"?{phase:"received",receipt}:null).catch(()=>null);
 console.log(saved?"APOLLO_DIRECT_RECEIPT_SAVED":"APOLLO_DIRECT_RECEIPT_UNSAVED",receipt.id);
 return saved?"received":"receipt-unsaved";
}
