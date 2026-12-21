// Request builder only: never talks to Vast or rents anything. Use only after
// the durable one-shot claim, fresh quote and independent shutdown heartbeat.
import {createHash} from "node:crypto";
export const IMAGE="ghcr.io/ranlialwayswins-droid/blender-runtime-4-3-2@sha256:4f2ef5562fd78a7d45dc3a4e6eb50113411d353e7f1997f8d58a6061c64e27b6";
const sha=s=>createHash("sha256").update(s).digest("hex");
const check=(ok,why)=>{if(!ok)throw Error(why)};
const field=(str,permission,deadline)=>{
 check(typeof str==="string"&&str.length<4500,"Missing scoped object access");
 const u=new URL(str);
 const host=permission==="w"?/^oaisd(?:mntpr|orpr)[a-z0-9]+\.blob\.core\.windows\.net$/:/^(?:sdmntpr[a-z0-9]+\.oaiusercontent\.com|oaisd(?:mntpr|orpr)[a-z0-9]+\.blob\.core\.windows\.net)$/;
 const q=u.searchParams;
 check(u.protocol==="https:"&&!u.username&&!u.password&&!u.port&&!u.hash&&host.test(u.hostname)&&u.pathname.length>12,"Unapproved storage");
 for(const key of ["sp","sr","se","sig"]) check(q.getAll(key).length===1&&q.get(key),"Ambiguous scoped access");
 check(q.get("sp")===permission&&q.get("sr")==="b"&&Date.parse(q.get("se"))>=deadline,"Object access too broad or expires early");
 return str;
};
export function makeVastRequest({
 offerId,label,diskGb,deadline,bootstrap,bootstrapSha,expectedBootstrapSha,readKit,writeMovie,
 proofUpload,proofShaEndpoint,proofEndpointExpected,proofReceipt,reportEndpoint,reportEndpointExpected,reportReceipt
}, now=Date.now()) {
 check(Number.isSafeInteger(offerId)&&offerId>0&&/^vast-pilot-[a-f0-9]{32}$/.test(label),"Invalid offer or label");
 check(Number.isSafeInteger(diskGb)&&diskGb>=25&&diskGb<=50,"Wrong disk budget");
 check(Number.isSafeInteger(deadline)&&deadline-now>=180000&&deadline-now<=1800000,"Wrong cleanup deadline");
 check(typeof bootstrap==="string"&&Buffer.byteLength(bootstrap)<=40000&&/^[a-f0-9]{64}$/.test(bootstrapSha)&&
   bootstrapSha===expectedBootstrapSha&&sha(bootstrap)===expectedBootstrapSha,"Bootstrap is not the independently tested version");
 check(typeof proofShaEndpoint==="string"&&proofShaEndpoint===proofEndpointExpected,"No approved independent proof verifier");
 check(typeof reportEndpoint==="string"&&reportEndpoint===reportEndpointExpected,"No approved status receiver");
 const [p,status]=[proofShaEndpoint,reportEndpoint].map(x=>new URL(x));
 for(const u of [p,status])check(u.protocol==="https:"&&!u.username&&!u.password&&!u.hash&&!u.search&&!u.port,"Invalid receipt endpoint");
 for(const credential of [proofReceipt,reportReceipt])check(typeof credential==="string"&&/^[A-Za-z0-9_-]{32,128}$/.test(credential),"Missing scoped receipt credential");
 const kit=field(readKit,"r",deadline), movie=field(writeMovie,"w",deadline), proof=field(proofUpload,"w",deadline);
 check(movie!==proof&&new URL(movie).pathname!==new URL(proof).pathname,"Proof and movie must be separate");
 return {offerId, payload:{
    image:IMAGE, label, disk:diskGb, runtype:"args",
    args:["/usr/bin/python3","-I","-B","-c",bootstrap],
    env:{APOLLO_INPUT:kit,APOLLO_MOVIE:movie,APOLLO_PROOF:proof,APOLLO_PROOF_VERIFY:p.href,APOLLO_PROOF_RECEIPT:proofReceipt,APOLLO_REPORT:status.href,APOLLO_REPORT_RECEIPT:reportReceipt,APOLLO_RELEASE_EPOCH:String(Math.floor(deadline/1000))}
 }};
}
