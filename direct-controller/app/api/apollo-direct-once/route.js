import {start} from "workflow/api";
import {watch} from "../../../lib/watch.js";
import {launchWhenArmed} from "../../../lib/direct-flow.js";
import {ledger,key,quotes,account,eq,hex} from "../../../lib/core.mjs";
export const dynamic="force-dynamic";
export const maxDuration=45;
export async function GET(req){
 const secret=process.env.CRON_SECRET;
 const header=req.headers.get("authorization")??"";
 if(!secret||!eq(header,"Bearer "+secret))return Response.json({}, {status:401});
 // Default blocked. Only a protected server-side envelope with the explicit
 // one-run approval, current deadline and scoped storage can permit spending.
 if(process.env.APOLLO_DIRECT_ENABLED!=="1")return Response.json({state:"disabled"});
 try{
  const d=JSON.parse(process.env.APOLLO_DIRECT_JOB_PRIVATE??"{}");
  if(typeof d.approvalRef!=="string"||!/^[a-zA-Z0-9_-]{15,100}$/.test(d.approvalRef)||
    d.maxCents!==100||!Number.isSafeInteger(d.validUntil)||Date.now()>d.validUntil||
    d.validUntil-Date.now()>300000)return Response.json({state:"invalid-approval-or-window"}, {status:409});
  const s=ledger();
  if(await s.read(key))return Response.json({state:"already-claimed"});
  const quote=(await quotes())[0];
  if(!quote)return Response.json({state:"no-affordable-verified-quote"});
  const now=Date.now(), cleanupAt=now+1_680_000;
  await s.create(key,{leaseKey:key,revision:1,phase:"approved",mode:"direct",accountRef:account,approvalRef:d.approvalRef,
    cleanupAt,retryUntil:cleanupAt+120_000,quote,label:"vast-pilot-"+hex(16),maxCents:d.maxCents});
  await start(watch,[]);
  await start(launchWhenArmed,[]);
  return Response.json({state:"guard-and-launch-queued"});
 }catch{return Response.json({state:"no-verified-launch"}, {status:409})}
}
