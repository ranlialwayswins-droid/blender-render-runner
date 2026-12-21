// Server-only adapter. Expose no HTTP endpoints; create one instance for one approved pilot.
const MAX_BYTES = 8192;
const validKey = (key) => typeof key === "string" && /^[a-zA-Z0-9_-]{8,100}$/.test(key);
const obj = (value) => value && typeof value === "object" && !Array.isArray(value);
async function parse(stream) {
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8", {fatal:true});
  let size = 0, text = "";
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_BYTES) throw new Error("lease record too large");
      text += decoder.decode(value,{stream:true});
    }
    text += decoder.decode();
    return JSON.parse(text);
  } finally { await reader.cancel().catch(()=>{}); reader.releaseLock(); }
}
export function singlePilotLedger(sdk, leaseKey) {
  if (!validKey(leaseKey)) throw new Error("invalid lease key");
  const pathname = `pilot-leases/${leaseKey}.json`;
  function validate(record, key) {
    if (key !== leaseKey || !obj(record) || record.leaseKey !== leaseKey
        || !Number.isSafeInteger(record.revision) || record.revision < 1) {
      throw new Error("lease record or key mismatch");
    }
  }
  async function get(key) {
    if (key !== leaseKey) throw new Error("lease key mismatch");
    const result = await sdk.get(pathname,{
      access:"private",useCache:false,abortSignal:AbortSignal.timeout(10000)
    });
    if (result === null) return null;
    if (result?.statusCode !== 200 || !result.stream || !result.blob?.etag) {
      throw new Error("unverified lease read");
    }
    const item = await parse(result.stream);
    validate(item,key);
    return {item,etag:result.blob.etag};
  }
  function put(item, opts = {}) {
    const body = JSON.stringify(item);
    if (Buffer.byteLength(body) > MAX_BYTES) throw new Error("lease record too large");
    return sdk.put(pathname,body,{
      access:"private",addRandomSuffix:false,contentType:"application/json",
      abortSignal:AbortSignal.timeout(10000),...opts
    });
  }
  return {
    async create(key, initial) {
      validate(initial,key);
      if(initial.revision !== 1 || initial.phase !== "approved") throw new Error("bad initial lease");
      // Deliberately no overwrite, and do not interpret errors as success.
      await put(initial);
      return true;
    },
    async read(key) { return (await get(key))?.item ?? null; },
    async compareAndSwap(key, revision, next) {
      validate(next,key);
      if (!Number.isSafeInteger(revision) || next.revision !== revision + 1) throw new Error("bad revision");
      const old = await get(key);
      if (!old || old.item.revision !== revision) return false;
      try { await put(next,{allowOverwrite:true,ifMatch:old.etag}); return true; }
      catch (error) {
        if (error instanceof sdk.BlobPreconditionFailedError) return false;
        throw error;
      }
    }
  };
}
