// Money admission for a single trusted scheduler. No HTTP, no credentials.
// Use one persistent database for the whole isolated account, including all series.
import {DatabaseSync} from "node:sqlite";
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
const requireOk=(condition,why)=>{if(!condition)throw new Error(why)};
const positive=n=>Number.isSafeInteger(n)&&n>0;
const ref=s=>typeof s==="string"&&/^[A-Za-z0-9_-]{5,120}$/.test(s);
const digest=s=>typeof s==="string"&&/^[0-9a-f]{64}$/.test(s);
const ceil=(n,d)=>(n+d-1n)/d;
function nanos(v){
  requireOk(typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<10000,"invalid rate");
  // Prices requiring more precision must be rounded UP by the quote adapter.
  const a=String(v).match(/^(\d+)(?:\.(\d{1,9}))?$/);
  if(!a){
    const units=Math.round(v*1e9);
    requireOk(units/1e9===v,"price precision");
    return BigInt(units);
  }
  return BigInt(a[1])*1000000000n+BigInt((a[2]??"").padEnd(9,"0"));
}
export function checkLimits(c) {
  requireOk(positive(c?.offerId)&&positive(c.machineId)&&positive(c.hostId)&&positive(c.diskGb)&&
    positive(c.maxRuntimeMs)&&positive(c.maxJobCents)&&positive(c.maxDownloadBytes)&&
    positive(c.maxUploadBytes)&&positive(c.cleanupMs)&&positive(c.marginBps)&&
    c.marginBps<=10000&&positive(c.frames)&&positive(c.startupMs)&&positive(c.finalizeMs)&&
    positive(c.p95MsPerFrame)&&ref(c.accountRef)&&digest(c.handoffHash)&&digest(c.imageDigest)&&
    ref(c.jobKey)&&ref(c.approvalRef)&&ref(c.submitRef),"invalid limits or workload");
  requireOk(nanos(c.maxUsdPerHour)>0n&&nanos(c.maxUsdPerGb)>=0n,"invalid rate limit");
  requireOk(nanos(c.usdPerHour)>0n&&nanos(c.usdPerHour)<=nanos(c.maxUsdPerHour)&&
    nanos(c.usdDownloadPerGb)<=nanos(c.maxUsdPerGb)&&
    nanos(c.usdUploadPerGb)<=nanos(c.maxUsdPerGb),"unapproved price");
}
// maxRuntimeMs includes boot + full workload + transfer, starting before create.
// cleanupMs is EXTRA financial headroom, never extra render time.
export function plan(c,q){
  checkLimits(c);
  requireOk(q?.gpu==="RTX 4090"&&q.quantity===1&&q.verified===true&&q.rentable===true&&
    q.kind==="on-demand"&&q.diskIncluded===true&&
    ["offerId","machineId","hostId","diskGb","usdPerHour","usdDownloadPerGb","usdUploadPerGb"]
      .every(k=>q[k]===c[k]),"offer differs from approval");
  const ms=BigInt(c.maxRuntimeMs)+BigInt(c.cleanupMs);
  const hourly=ceil(nanos(q.usdPerHour)*ms,3600000n);
  const down=ceil(nanos(q.usdDownloadPerGb)*BigInt(c.maxDownloadBytes),1000000000n);
  const up=ceil(nanos(q.usdUploadPerGb)*BigInt(c.maxUploadBytes),1000000000n);
  const cents=ceil((hourly+up+down)*(10000n+BigInt(c.marginBps)),10000n*10000000n);
  const frames=(BigInt(c.maxRuntimeMs)-BigInt(c.startupMs)-BigInt(c.finalizeMs))/BigInt(c.p95MsPerFrame);
  requireOk(frames>=BigInt(c.frames),"frames do not fit the time budget");
  requireOk(cents<=BigInt(c.maxJobCents),"job exceeds budget");
  return Object.freeze({frames:c.frames,fitAtAssumedSpeed:Number(frames),reserveCents:Number(cents),
    gpuAndDiskUSD:Number(hourly)/1e9,downloadUSD:Number(down)/1e9,uploadUSD:Number(up)/1e9});
}

// Install policy once. A restart must reopen the SAME db. No automatic reset,
// TTL refund, pending-charge refund or upward policy changes.
export class Book {
  #db;
  constructor(file,{accountRef,capCents,slots},initialize=false){
    requireOk(ref(accountRef)&&positive(capCents)&&positive(slots)&&slots<=1000,"invalid policy");
    requireOk(typeof file==="string"&&file.startsWith("/")&&!file.includes("\0"),"absolute ledger path required");
    this.#db=new DatabaseSync(file);
    try{
      this.#db.exec("PRAGMA busy_timeout=3000; PRAGMA synchronous=FULL;");
      if(initialize)this.#tx(()=>{
        this.#db.exec('CREATE TABLE policy (account TEXT PRIMARY KEY,cap INTEGER,slots INTEGER);'+
          'CREATE TABLE jobs (job TEXT PRIMARY KEY,lease TEXT UNIQUE,approval TEXT UNIQUE,label TEXT UNIQUE,'+
          'data TEXT NOT NULL,deadline INTEGER,held INTEGER,phase TEXT,instance INTEGER UNIQUE,'+
          'receipt TEXT,proof TEXT,final INTEGER,statement TEXT);');
        this.#db.prepare("INSERT INTO policy VALUES(?,?,?)").run(accountRef,capCents,slots);
      });
      const p=this.#db.prepare("SELECT * FROM policy").get();
      requireOk(p?.account===accountRef&&p.cap===capCents&&p.slots===slots,"policy mismatch");
    }catch(e){this.#db.close();throw e}
  }
  #tx(fn){
    this.#db.exec("BEGIN IMMEDIATE");
    try{const r=fn();this.#db.exec("COMMIT");return r}
    catch(e){this.#db.exec("ROLLBACK");throw e}
  }
  report(){
    return this.#db.prepare("SELECT COALESCE(SUM(COALESCE(final,held)),0) committedCents,"+
      "COUNT(*) FILTER(WHERE phase IN ('claimed','received','bound')) active,"+
      "COUNT(*) FILTER(WHERE phase='absent') awaitingBill,"+
      "COUNT(*) FILTER(WHERE phase IN ('claimed','received') OR final>held) blocked FROM jobs").get();
  }
  get(lease){return this.#db.prepare("SELECT * FROM jobs WHERE lease=?").get(lease)}
  reserve(c,q,lease,now){
    const {reserveCents}=plan(c,q);
    return this.#tx(()=>{
      const p=this.#db.prepare("SELECT * FROM policy").get(), r=this.report();
      requireOk(c.accountRef===p.account&&ref(lease.leaseKey)&&lease.accountRef===p.account&&
        lease.approvalRef===c.approvalRef&&lease.handoffHash===c.handoffHash&&lease.offerId===c.offerId&&
        lease.submitRef===c.submitRef&&lease.phase==="submitting"&&
        /^vast-pilot-[a-f0-9]{32}$/.test(lease.label)&&positive(now)&&
        positive(lease.cleanupAt)&&positive(lease.retryUntil)&&lease.retryUntil>lease.cleanupAt&&
        lease.retryUntil-lease.cleanupAt<=c.cleanupMs&&lease.cleanupAt-now<=c.maxRuntimeMs&&
        lease.cleanupAt-now>=c.startupMs+c.frames*c.p95MsPerFrame+c.finalizeMs,"invalid reservation");
      requireOk(!r.blocked&&!this.#db.prepare("SELECT 1 FROM jobs WHERE phase='bound' AND deadline<=?").get(now),
        "reconciliation required");
      requireOk(r.active<p.slots&&reserveCents<=p.cap-r.committedCents,"capacity or campaign budget exhausted");
      this.#db.prepare("INSERT INTO jobs (job,lease,approval,label,data,deadline,held,phase) VALUES(?,?,?,?,?,?,?,'claimed')")
        .run(c.jobKey,lease.leaseKey,c.approvalRef,lease.label,JSON.stringify({c,q}),lease.cleanupAt,reserveCents);
      return reserveCents;
    });
  }
  // All writes below are for trusted control-plane callers only. Never expose
  // these as HTTP inputs. The node which runs Blender cannot write this ledger.
  receipt(lease,r){
    requireOk(r?.success===true&&positive(r.newContract)&&ref(r.createRef)&&positive(r.receivedAt),"invalid receipt");
    const saved=JSON.stringify({newContract:r.newContract,receivedAt:r.receivedAt,createRef:r.createRef});
    requireOk(this.#db.prepare("UPDATE jobs SET instance=?,receipt=?,phase='received' WHERE lease=? AND phase='claimed'")
      .run(r.newContract,saved,lease).changes===1,"receipt conflict");
  }
  bound(b){
    requireOk(b?.phase==="bound"&&positive(b.id)&&Number.isFinite(b.providerStart)&&b.providerStart>0,"unbound");
    this.#tx(()=>{
      const j=this.get(b.leaseKey);
      requireOk(j?.phase==="received"&&j.instance===b.id&&j.label===b.label&&
        JSON.parse(j.receipt).createRef===b.createEvidenceRef&&JSON.parse(j.data).c.accountRef===b.accountRef&&
        j.deadline===b.cleanupAt,"binding mismatch");
      this.#db.prepare("UPDATE jobs SET phase='bound' WHERE lease=?").run(b.leaseKey);
    });
  }
  absent(lease,id,evidence){
    requireOk(positive(id)&&ref(evidence)&&this.#db.prepare(
      "UPDATE jobs SET phase='absent',proof=? WHERE lease=? AND instance=? AND phase='bound'")
      .run(evidence,lease,id).changes===1,"expected verified absence");
  }
  // Feed only FINAL itemized charges, rounded up to cents. A partial posting
  // cannot prove finality. A real overrun is recorded AND freezes admissions.
  settle(lease,id,cents,statement){
    requireOk(positive(id)&&positive(cents)&&ref(statement)&&this.#db.prepare(
      "UPDATE jobs SET phase='settled',final=?,statement=? WHERE lease=? AND instance=? AND phase='absent'")
      .run(cents,statement,lease,id).changes===1,"expected final statement after absence");
  }
  close(){this.#db.close()}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  try{
    const {approval,quote}=JSON.parse(readFileSync(process.argv[2],"utf8"));
    console.log(JSON.stringify({mode:"estimate-only",...plan(approval,quote)},null,2));
  }catch(e){console.error("Estimate rejected",e instanceof SyntaxError?"invalid JSON":e.message);process.exitCode=2}
}
