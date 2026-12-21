import {createHash} from "node:crypto";
import {IMAGE} from "./public-launch.mjs";
export function directRequest({quote,lease,bootstrap,expectedSha,input,output,proof},now=Date.now()){
 const ok=(b)=>{if(!b)throw Error("invalid direct launch")};
 ok(lease.phase==="armed"&&lease.armedAt<=now&&now-lease.armedAt<=60000&&lease.cleanupAt-now>=1500000&&lease.cleanupAt-now<=1800000);
 ok(Number.isSafeInteger(quote.offerId)&&quote.offerId>0&&quote.diskGb===25&&quote.reserveCents<=lease.maxCents&&lease.maxCents===100);
 ok(/^vast-pilot-[a-f0-9]{32}$/.test(lease.label)&&createHash("sha256").update(bootstrap).digest("hex")===expectedSha);
 const check=(v,access)=>{
  ok(typeof v==="string"&&v.length<4200);
  const u=new URL(v),q=u.searchParams;
  ok(u.protocol==="https:"&&!u.username&&!u.password&&!u.port&&!u.hash&&u.pathname.length>12);
  const h=access==="r"?/^(?:sdmntpr[a-z0-9]+\.oaiusercontent\.com|oaisd(?:mntpr|orpr)[a-z0-9]+\.blob\.core\.windows\.net)$/:/^oaisd(?:mntpr|orpr)[a-z0-9]+\.blob\.core\.windows\.net$/;
  ok(h.test(u.hostname));
  for(const k of ["sp","sr","se","sig"])ok(q.getAll(k).length===1&&q.get(k));
  ok(q.get("sp")===access&&q.get("sr")==="b"&&Date.parse(q.get("se"))>=lease.cleanupAt);
  return {v,path:u.origin+u.pathname};
 };
 const x=check(input,"r"), y=check(output,"w"), z=check(proof,"w");
 ok(new Set([x.path,y.path,z.path]).size===3);
 return {image:IMAGE,label:lease.label,disk:quote.diskGb,runtype:"args",
   args:["/usr/bin/python3","-I","-B","-c",bootstrap],
   env:{APOLLO_INPUT:x.v,APOLLO_MOVIE:y.v,APOLLO_PROOF:z.v,APOLLO_RELEASE_EPOCH:String(Math.floor(lease.cleanupAt/1000))}};
}
