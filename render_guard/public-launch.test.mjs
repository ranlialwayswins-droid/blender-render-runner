import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {makeVastRequest, IMAGE} from "./public-launch.mjs";
const now=Date.now();
const deadline=now+1200000;
const expiry=encodeURIComponent(new Date(deadline+60000).toISOString());
const sas=(host,path,sp)=>`https://${host}/storage/${path}?sp=${sp}&sr=b&se=${expiry}&sig=TEST-NOT-A-CREDENTIAL`;
const bootstrap="print('trusted dry-run')";const digest=createHash("sha256").update(bootstrap).digest("hex");
const verify="https://render-proof.example.com/confirm";
const valid={
 offerId:19,label:"vast-pilot-"+"c".repeat(32),diskGb:25,deadline, bootstrap,
 bootstrapSha:digest,expectedBootstrapSha:digest,
 readKit:sas("sdmntprfake.oaiusercontent.com","input-apollo.zip","r"),
 writeMovie:sas("oaisdmntprfake.blob.core.windows.net","output-movie.mp4","w"),
 proofUpload:sas("oaisdmntprfake.blob.core.windows.net","output-proof.png","w"),
 proofShaEndpoint:verify,proofEndpointExpected:verify,
 reportEndpoint:'https://render-status.example.com/final',reportEndpointExpected:'https://render-status.example.com/final',
 proofReceipt:'p'.repeat(32),reportReceipt:'r'.repeat(32)
};
test("Vast request pins image, command and singular approved transfer objects",()=>{
 const {offerId,payload}=makeVastRequest(valid,now);
 assert.equal(offerId,19);
 assert.equal(payload.image,IMAGE);
 assert.equal(payload.runtype,"args");
 assert.deepEqual(payload.args,["/usr/bin/python3","-I","-B","-c",bootstrap]);
 assert.equal(payload.env.APOLLO_INPUT,valid.readKit);
 assert.equal(payload.env.APOLLO_MOVIE,valid.writeMovie);
 for(const value of payload.args)assert(!value.includes("sig="));
 assert(!("image_login" in payload));
 assert(!("onstart" in payload));
});
for(const [label,patch] of Object.entries({
 widerUpload:{writeMovie:valid.writeMovie.replace("sp=w","sp=rw")},
 otherHost:{readKit:valid.readKit.replace("sdmntprfake.oaiusercontent.com","unverified.example")},
 unverifiedCode:{bootstrap:bootstrap+";print(1)"},
 otherReceipt:{proofShaEndpoint:"https://other.example.com"},
 expired:{deadline:now-1},
 excessive:{deadline:now+1800001},
 overwritten:{proofUpload:valid.writeMovie}
}))test("rejects "+label,()=>assert.throws(()=>makeVastRequest({...valid,...patch},now)));
