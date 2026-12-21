import test from "node:test";import assert from "node:assert/strict";
import {bootstrap,bootstrapSha} from "./lib/direct-runtime.mjs";
import {directRequest} from "./lib/direct-launch.mjs";
const t=Date.now(),expiry=encodeURIComponent(new Date(t+2_000_000).toISOString());
const sas=(key,sp)=>"https://oaisdmntprmock.blob.core.windows.net/a-secure-container/"+key+"?sp="+sp+"&sr=b&se="+expiry+"&sig=fake-test-signature";
const lease={phase:"armed",armedAt:t,cleanupAt:t+1_680_000,label:"vast-pilot-"+"a".repeat(32),maxCents:100};
const quote={offerId:3434,diskGb:25,reserveCents:89};
const baseline={quote,lease,bootstrap,expectedSha:bootstrapSha,input:sas("input.zip","r"),output:sas("clip.mp4","w"),proof:sas("frame.png","w")};
test("worker gets only Library transfer object URLs and an exact bounded deadline",()=>{
 const r=directRequest(baseline,t);
 assert.equal(r.runtype,"args");
 assert.equal(r.args[0],"/usr/bin/python3");
 assert(!r.args.join(" ").includes("fake-test-signature"));
 assert.equal(Object.keys(r.env).length,4);
 assert(!JSON.stringify(r).includes("protection-bypass"));
 assert(r.image.startsWith("ghcr.io/ranlialwayswins-droid/blender-runtime-4-3-2@sha256:"));
});
for(const [label,v] of Object.entries({wrongScope:{output:sas("clip.mp4","rw")},wrongOrigin:{input:"https://other.example/input.zip"},
 sameObject:{output:baseline.proof},newCode:{bootstrap:"print(1)"},overBudget:{quote:{...quote,reserveCents:101}},
 expired:{lease:{...lease,armedAt:t-61_000}},late:{lease:{...lease,cleanupAt:t+1499000}}})){
 test("rejects "+label,()=>assert.throws(()=>directRequest({...baseline,...v},t)));
}
