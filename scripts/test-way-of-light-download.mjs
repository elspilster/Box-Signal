// Local mock: no Stripe requests or real payments.
import {pathToFileURL} from 'node:url';
import {mkdtemp, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const {createDownloadServer}=await import(pathToFileURL(process.argv[2]));
const tmp=await mkdtemp(join(tmpdir(),'way-of-light-test-'));
const id='cs_test_0123456789abcdefghij';
const album='plink_albumMock12345',digital='plink_digitalMock12345';
const names={album:'The-Way-of-Light-5-Tracks.zip',digital:'Box-Signal-Image-Pack-01.zip'};
for(const [name,content] of Object.entries({album:'ALBUM_FIXTURE',digital:'DIGITAL_FIXTURE',doodle:'DOODLE_FIXTURE'}))await writeFile(join(tmp,name),content);
const original={id,livemode:false,payment_link:album,mode:'payment',status:'complete',payment_status:'paid',currency:'gbp',amount_total:499,payment_intent:{latest_charge:{paid:true,amount_refunded:0,disputed:false}}};
let reply=structuredClone(original);
const server=createDownloadServer({stripeKey:'rk_test_dummy',zip:join(tmp,'doodle'),digitalSignals:{link:digital,filename:names.digital,amount:199,zip:join(tmp,'digital')},wayOfLight:{link:album,filename:names.album,amount:499,zip:join(tmp,'album')},request:async()=>new Response(JSON.stringify(reply),{status:200})});
try{
 await new Promise((resolve,reject)=>server.listen(0,'127.0.0.1',resolve).once('error',reject));
 const base='http://127.0.0.1:'+server.address().port+'/shop/doodle-download';
 let r=await fetch(base);assert.equal(r.status,400);
 async function verify(status,body){let r=await fetch(base+'?session_id='+id);assert.equal(r.status,status);if(body)assert.equal(await r.text(),body);else await r.text();return r}
 await verify(200,'ALBUM_FIXTURE');
 reply={...original,amount_total:400};await verify(403);
 reply={...original,payment_status:'unpaid'};await verify(409);
 reply={...original,payment_link:'plink_unknown'};await verify(404);
 reply={...original,payment_intent:{latest_charge:{paid:true,amount_refunded:10,disputed:false}}};await verify(403);
 reply={...original,amount_total:199,payment_link:digital};await verify(200,'DIGITAL_FIXTURE');
 reply={...original,amount_total:400,payment_link:'plink_1UmanlImvv9x3m6eDWNMEXSD'};await verify(200,'DOODLE_FIXTURE');
 console.log('Mock: verified album, existing downloads, unpaid, refunded, wrong amount and unknown link.');
}finally{await new Promise(resolve=>server.close(resolve));await rm(tmp,{recursive:true,force:true});}
