import * as blob from "@vercel/blob";
import {createHash,randomBytes,timingSafeEqual} from "node:crypto";
import {singlePilotLedger} from "./blob-ledger.mjs";
import {vastCleanup} from "./vast-contract.mjs";
export const key="apollo-r5-public-once-v1";
export const origin="https://console.vast.ai";
export const account="vast-pilot-account";
export const retired=new Set(["removed","cancelled","ambiguous","unverified-termination"]);
export const hash=(s)=>createHash("sha256").update(s).digest("hex");
export const hex=(n=24)=>randomBytes(n).toString("hex");
export const good=x=>Number.isFinite(x)&&x>=0&&x<1000;
export const id=x=>Number.isSafeInteger(x)&&x>0;
export const ledger=()=>singlePilotLedger(blob,key);
export function eq(a,b){
 if(typeof a!=="string"||typeof b!=="string"||b.length<32||a.length!==b.length)return false;
 return timingSafeEqual(Buffer.from(a),Buffer.from(b));
}
export async function update(mut){
 const s=ledger();
 for(let i=0;i<3;i++){
  const old=await s.read(key); if(!old)return null;
  const patch=mut(old); if(!patch)return null;
  const next={...old,...patch,revision:old.revision+1};
  if(await s.compareAndSwap(key,old.revision,next))return next;
 }
 return null;
}
export async function vast(path,method="GET",data,signal){
 if(!process.env.VAST_PILOT_KEY||!path.startsWith("/api/"))throw Error("provider unavailable");
 const res=await fetch(origin+path,{method,redirect:"error",cache:"no-store",
  headers:{Authorization:"Bearer "+process.env.VAST_PILOT_KEY,Accept:"application/json",...(data?{"Content-Type":"application/json"}:{})},
  signal:signal??AbortSignal.timeout(8000),body:data?JSON.stringify(data):undefined});
 return {status:res.status,body:await res.json().catch(()=>null)};
}
export function toQuote(x){
 if(!x||x.gpu_name!=="RTX 4090"||x.num_gpus!==1||x.gpu_frac!==1||x.verified!==true||
      x.rentable!==true||x.rented!==false||!id(x.id)||!id(x.machine_id)||!id(x.host_id)||
      !good(x.dph_total)||x.dph_total<=0||!good(x.inet_up_cost)||!good(x.inet_down_cost)||
      x.disk_space<25||x.inet_down<300||x.reliability<0.98)return null;
 // Caller uses allocated_storage=25 in an on-demand query; dph_total
 // is the provider's effective hourly quote for that disk size.
 const cost=Math.ceil((x.dph_total*32/60+x.inet_down_cost*8+x.inet_up_cost*2)*125);
 if(cost>100)return null;
 return {offerId:x.id,machineId:x.machine_id,hostId:x.host_id,rate:x.dph_total,up:x.inet_up_cost,down:x.inet_down_cost,reserveCents:cost,diskGb:25};
}
export async function quotes(offer){
 const query={type:"on-demand",limit:offer?29:40,verified:{eq:true},rentable:{eq:true},rented:{eq:false},
  num_gpus:{eq:1},gpu_frac:{eq:1},gpu_name:{eq:"RTX 4090"},reliability:{gte:0.98},disk_space:{gte:25},
  inet_down:{gte:300},allocated_storage:25,order:[["dph_total","asc"]]};
 if(offer)query.machine_id={eq:offer.machineId};
 const r=await vast("/api/v0/bundles/","POST",query);
 if(r.status!==200||!Array.isArray(r.body?.offers))throw Error("no verified quote");
 return r.body.offers.map(toQuote).filter(Boolean).sort((a,b)=>a.reserveCents-b.reserveCents||a.rate-b.rate);
}
export async function bind(){
 const s=await ledger().read(key);
 if(!s||!s.receipt||s.phase!=="received")return s;
 const r=await vast("/api/v0/instances/"+s.receipt.id);
 const x=r.body?.instances;
 if(r.status!==200||x?.id!==s.receipt.id||x?.label!==s.label||!goodEpoch(x.start_date)||
   x.start_date*1000<s.sentAt-60000||x.start_date*1000>Date.now()+30000)return s;
 return await update(t=>t.phase==="received"&&t.receipt?.id===x.id?{
   phase:"bound",instance:x.id,providerStart:x.start_date}:null)??s;
}
const goodEpoch=x=>Number.isFinite(x)&&x>1000000000;
export async function cleanup(s){
 if(s.phase!=="bound")return "unbound";
 const live=()=>ledger().read(key);
 const binding=async()=>{
  const a=await live();
  if(a?.phase!=="bound")return null;
  return {provider:"vast.ai",accountRef:account,leaseKey:key,id:a.instance,label:a.label,providerStart:a.providerStart,
   approvalRef:a.approvalRef,armEvidenceRef:a.armRef,createEvidenceRef:a.receipt.ref,armedAt:a.armedAt,submittedAt:a.sentAt,
   cleanupAt:a.cleanupAt,retryUntil:a.retryUntil,releaseAt:a.releaseAt};
 };
 const result=await vastCleanup({token:process.env.VAST_PILOT_KEY,accountRef:account,readBinding:binding})();
 if(result.state==="verified-absent")await update(t=>t.phase==="bound"&&t.instance===s.instance?{phase:"removed",removedAt:Date.now()}:null);
 return result.state;
}
