// One distinct approval per run. No HTTP endpoints, secrets or provisioner here.
// Call only from the authenticated controller. Pass callbacks, never user input.
import {readFileSync,realpathSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {pathToFileURL} from "node:url";
import {plan} from "./budget.mjs";
import {submitOnce} from "../shutdown-draft/submit-once.mjs";

export const image="ghcr.io/ranlialwayswins-droid/blender-render-runner/apollo-runtime-r5-d956615b@sha256:112bc02579dfd1943f2c9eeb99922dcea8fe960db18513ea4bdc0b3fb5b097df";
export const imageDigest=image.split("sha256:")[1];
const source="2b260448a46edc192c59064adb697424bdfaa8c7b19ea4554d29e7a9f60a012e";
const controller="c0dbb4ca6e940b9c88ecbe2b9a77a79ddde4f1f01563b2e96f37b98b4c500bb5";
const worker="530a6485814d5cde0d333714dc3bf6bdca72e0e94713571d262139c278d1a864";
const sha=v=>createHash("sha256").update(v).digest("hex");
const check=(x,reason)=>{if(!x)throw Error(reason)};
export const limits=Object.freeze({
 imageDigest,frames:120,maxRuntimeMs:1800000,cleanupMs:120000,
 startupMs:180000,finalizeMs:90000,p95MsPerFrame:10000,marginBps:2500,
 maxDownloadBytes:8000000000,maxUploadBytes:2000000000
});
export function quoteForPilot(q,approval){
 // The reserve holds the entire runtime even if frame 60 is the only frame made.
 const {hostId,machineId,offerId,diskGb,usdPerHour,usdUploadPerGb,usdDownloadPerGb}=q;
 // Each trusted approval supplies the run identity and all spending limits.
 // Keep the same identity on retries. Never inherit the previous run's cap.
 const {accountRef,submitRef,approvalRef,jobKey,maxJobCents,maxUsdPerHour,maxUsdPerGb}=approval??{};
 check(Number.isSafeInteger(maxJobCents)&&maxJobCents>0,"explicit run budget in US cents required");
 check(Number.isFinite(maxUsdPerHour)&&maxUsdPerHour>0&&Number.isFinite(maxUsdPerGb)&&maxUsdPerGb>=0,
       "explicit hourly and transfer rate limits required");
 const immutable={...limits,hostId,machineId,offerId,diskGb,usdPerHour,usdUploadPerGb,usdDownloadPerGb,
   accountRef,submitRef,approvalRef,jobKey,maxJobCents,maxUsdPerHour,maxUsdPerGb};
 const handoffHash=sha(JSON.stringify({source,controller,worker,image,immutable}));
 const config=Object.freeze({...immutable,handoffHash});
 check(diskGb>=25,"insufficient job disk");
 const estimate=plan(config,q);
 return {config,estimate};
}
export function proveLocalImage(blend){
 const path=realpathSync(blend);
 check(!path.includes(",")&&sha(readFileSync(path))===source,"wrong pilot or unsafe mount");
 check(sha(readFileSync(new URL("./pilot.py",import.meta.url)))===controller,"wrong controller");
 // Run this as the operator with the same isolated read-only registry identity
 // intended for Vast. No authenticated strings on the command line or in logs.
 const docker=(args,ms)=>execFileSync("docker",args,{encoding:"utf8",timeout:ms,
    stdio:["ignore","pipe","pipe"],maxBuffer:8*1024*1024});
 docker(["pull","--platform","linux/amd64",image],360000);
 const data=docker(["run","--rm","--pull","never","--network","none","--platform","linux/amd64",
  "--mount","type=bind,src="+path+",dst=/input.blend,readonly",image,
  "/opt/blender/blender","-b","--factory-startup","--disable-autoexec","/input.blend",
  "--python-exit-code","1","--python","/opt/job/apollo_worker.py","--","--mode","preflight"],90000);
 const line=data.split("\n").find(x=>x.startsWith("APOLLO_PREFLIGHT "));
 check(line,"missing native preflight");
 const m=JSON.parse(line.slice("APOLLO_PREFLIGHT ".length));
 check(m.source===source&&m.delivery_frames===120&&m.delivery_fps===24&&m.layer==="CLEAN"&&
   m.camera==="CAM_Hero"&&m.cycles_samples===1024,"preflight mismatch");
 return {image,source,checkedAt:Date.now()};
}
export async function submitPilot(deps){
 // Call preflight BEFORE choosing the short-lived offer and arming the watchdog.
 // All attestations come from trusted services on the operator side.
 const {readProof,approvedQuote,approval,createPrivateExact,clock=Date.now}=deps;
 const {config,estimate}=quoteForPilot(approvedQuote,approval);
 const proof=await readProof(config.jobKey),t=clock();
 check(proof?.image===image&&proof.source===source&&Number.isSafeInteger(proof.checkedAt)&&
    proof.checkedAt<=t&&t-proof.checkedAt<300000&&proof.vastRegistryAccess===true&&
    proof.transferRoundtrip===true&&proof.emptyInventory===true&&proof.singleSlot===true&&
    proof.externalShutdown===true&&proof.transferLimits===true&&proof.handoffHash===config.handoffHash,
    "hold before creating a lease");
 check(typeof createPrivateExact==="function","missing protected purchase adapter");
 return submitOnce({...deps,config,createExact:args=>createPrivateExact({...args,image,
    maxJobCents:config.maxJobCents,reserveCents:estimate.reserveCents,
    runtype:"args",maxDownloadBytes:limits.maxDownloadBytes,maxUploadBytes:limits.maxUploadBytes})});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{
  if(process.argv.length===3)console.log(JSON.stringify(proveLocalImage(process.argv[2])));
  else if(process.argv.length===2)console.log(JSON.stringify({image,limits,requiredPerRun:["jobKey","approvalRef","submitRef","accountRef","maxJobCents","maxUsdPerHour","maxUsdPerGb"],source,controller,worker},null,2));
  else throw Error();
 }catch{console.error("Preflight failed. Check source, registry read permission, Docker and Blender. No rental.");process.exitCode=2}
}
