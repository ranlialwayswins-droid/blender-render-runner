import assert from 'node:assert/strict';
import {test} from 'node:test';
import {singlePilotLedger} from './blob-ledger.mjs';
class Conflict extends Error {}
const key='apollo-test-id', initial={leaseKey:key,revision:1,phase:'approved'};
function fake() {
 let body=null,etag=0;
 return {
  BlobPreconditionFailedError:Conflict,
  async get(path,o) { assert.equal(o.useCache,false); assert.equal(o.access,'private'); if(!body)return null; return{statusCode:200,stream:new Response(body).body,blob:{etag:String(etag)}}; },
  async put(path,value,o) { assert.equal(o.access,'private'); if((body&&!o.allowOverwrite)||(o.ifMatch&&o.ifMatch!==String(etag)))throw new Conflict();body=value; return{etag:String(++etag)}; }
 };
}
test('one roundtrip and concurrent contenders get exactly one write',async()=>{
 const l=singlePilotLedger(fake(),key); await l.create(key,initial);
 await assert.rejects(l.create(key,initial),Conflict);
 assert.deepEqual(await l.read(key),initial);
 const next={...initial,revision:2,phase:'armed'};
 assert.deepEqual((await Promise.all([l.compareAndSwap(key,1,next),l.compareAndSwap(key,1,next)])).sort(),[false,true]);
 assert.deepEqual(await l.read(key),next);
 assert.equal(await l.compareAndSwap(key,1,next),false);
 await assert.rejects(l.read('another-pilot'));
});
test('invalid record, wrong revisions, and unverified read fail closed',async()=>{
 const sdk=fake(), l=singlePilotLedger(sdk,key);
 await assert.rejects(l.create(key,{...initial,revision:2}));
 await l.create(key,initial);
 await assert.rejects(l.compareAndSwap(key,1,{...initial,revision:3}));
 sdk.get=async()=>({statusCode:304});
 await assert.rejects(l.read(key));
});
