// Server-only candidate. No API route and no launch function. Supply an authoritative
// ledger closure (not request input). Tests replace request and never contact Vast.
const origin = "https://console.vast.ai";
const tokenOk = s => typeof s === "string" && /^[A-Za-z0-9._~+/=-]{16,512}$/.test(s);
const idOk = n => Number.isSafeInteger(n) && n > 0;
const labelOk = x => typeof x === "string" && /^vast-pilot-[a-f0-9]{32}$/.test(x);
const positive = n => typeof n === "number" && Number.isFinite(n) && n > 0;
const simple = (id,label,providerStart) => ({id,label,providerStart});
const same = (a,b) => a?.id === b?.id && a?.label === b?.label && a?.providerStart === b?.providerStart;
const clean = v => v && idOk(v.id) && typeof v.label === "string" && positive(v.start_date)
  ? simple(v.id,v.label,v.start_date) : null;
const result = state => Object.freeze({state});
const paths = {
  list:"/api/v1/instances/",
  contract:id=>"/api/v0/instances/"+id
};
async function limitedJson(r) {
  const reader=r.body?.getReader?.();
  if(!reader) return null;
  const dec=new TextDecoder("utf-8",{fatal:true});
  let bytes=0, s="";
  try {
    for (;;) {
      const {done,value}=await reader.read();
      if(done) break;
      bytes+=value.byteLength;
      if(bytes>262144) return null;
      s+=dec.decode(value,{stream:true});
    }
    return JSON.parse(s+dec.decode());
  } catch { return null; }
  finally { void reader.cancel().catch(()=>{}); }
}
function active(b,now) {
  return b?.provider==="vast.ai" && idOk(b.id) && labelOk(b.label) && positive(b.providerStart)
    && typeof b.accountRef==="string" && typeof b.leaseKey==="string"
    && typeof b.approvalRef==="string" && typeof b.armEvidenceRef==="string"
    && typeof b.createEvidenceRef==="string"
    && idOk(b.armedAt) && idOk(b.submittedAt) && idOk(b.cleanupAt) && idOk(b.retryUntil)
    && b.armedAt <= b.submittedAt && b.submittedAt < b.cleanupAt && (now >= b.cleanupAt ||
      (idOk(b.releaseAt)&&b.releaseAt>=b.submittedAt&&now>=b.releaseAt))
    && now < b.retryUntil && b.retryUntil-b.cleanupAt <= 120000;
}
function matchesGrant(a,b) {
  return same(a,b) && ["accountRef","leaseKey","approvalRef","armEvidenceRef",
    "createEvidenceRef","armedAt","submittedAt","cleanupAt","retryUntil","releaseAt"].every(k=>a[k]===b[k]);
}
export function vastCleanup({token,accountRef,readBinding,request=fetch,clock=Date.now}) {
  if(!tokenOk(token)||typeof accountRef!=="string"||!accountRef||typeof readBinding!=="function")
    throw new Error("invalid shutdown configuration");
  async function call(path,method,deadline) {
    try {
      const budget=Math.min(8000,deadline-clock());
      if(!Number.isSafeInteger(budget)||budget<1) return null;
      const r=await request(origin+path,{method,redirect:"error",cache:"no-store",
        headers:{Authorization:"Bearer "+token,Accept:"application/json"},
        signal:AbortSignal.timeout(budget)});
      return {status:r.status, body:await limitedJson(r)};
    } catch { return null; }
  }
  async function inventory(b) {
    // Request just identity columns, consume every page. Missing cursors,
    // repeated IDs and a moving total forbid an absence claim.
    const ids=new Set(), tokens=new Set(), found=[];
    let total=null,cursor;
    for(let page=0;page<100;page++){
      const params=new URLSearchParams({limit:"25",select_cols:'["id","label","start_date"]'});
      if(cursor)params.set("after_token",cursor);
      const r=await call(paths.list+"?"+params,"GET",b.retryUntil), j=r?.body;
      if(r?.status!==200||j?.success!==true||!Array.isArray(j.instances)||
        !Number.isSafeInteger(j.total_instances)||j.total_instances<0||j.instances_found!==j.instances.length||
        j.instances_found>25||!("next_token" in j))return null;
      total??=j.total_instances;
      if(total!==j.total_instances)return null;
      for(const v of j.instances){
        if(!idOk(v?.id)||ids.has(v.id)||!(typeof v.label==="string"||v.label===null))return null;
        ids.add(v.id);
        if(v.id===b.id||v.label===b.label)found.push(v);
      }
      cursor=j.next_token;
      if(cursor===null){
        if(ids.size!==total)return null;
        if(!found.length)return "absent";
        return found.length===1&&same(clean(found[0]),b)?"present":"mismatch";
      }
      if(!j.instances_found||ids.size>=total||typeof cursor!=="string"||!cursor||
          cursor.length>4096||tokens.has(cursor))return null;
      tokens.add(cursor);
    }
    return null;
  }
  return async function cleanupExactLease() {
    try {
      const b=await readBinding();
      if(!active(b,clock())||b.accountRef!==accountRef)return result("not-authorized");
      const decision=await inventory(b);
      if(decision==="absent") return result("verified-absent");
      if(decision!=="present")return result("unverified-inventory");
      const path=paths.contract(b.id), info=await call(path,"GET",b.retryUntil);
      if(info?.status!==200||!same(clean(info.body?.instances),b))
        return result("instance-mismatch");
      const current=await readBinding();
      if(!active(current,clock())||!matchesGrant(b,current))return result("authorization-changed");
      // Acknowledge neither 200 nor 404 as success by itself. No implicit retries.
      await call(path,"DELETE",b.retryUntil);
      return result(await inventory(b)==="absent"?"verified-absent":"deletion-unverified");
    } catch { return result("unverified"); }
  };
}
