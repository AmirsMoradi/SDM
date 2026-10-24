// Exercise the actual Chromium and Firefox background scripts with stateful APIs.
const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm');
const fs=require('node:fs'), path=require('node:path');
const root=path.resolve(__dirname,'../../browser_extension');
function extension({firefox=false,nativeError=null,mode='ask',pauseFails=false,pauseIgnored=false,cancelFails=false,defer=false,session={}}={}) {
 const calls=[];let created,request,release;
 const event={addListener:()=>{}};
 const item={id:7,url:'https://files.example.test/file.zip',filename:'file.zip',state:'in_progress',paused:false};
 const send=async message=>{calls.push(['native',message]);if(defer)await new Promise(r=>release=r);if(nativeError)throw new Error(nativeError);return {ok:true};};
 const api={
  webRequest:{onBeforeSendHeaders:{addListener:fn=>request=fn}},cookies:{getAll:async()=>[{name:'session',value:'test'}]},
  runtime:{id:'extension',onInstalled:event,onMessage:event,getURL:s=>s,lastError:null},
  downloads:{search:async()=>item.erased?[]:[{...item}],
   pause:async()=>{calls.push(['pause']);if(pauseFails)throw new Error('Cannot pause');if(!pauseIgnored && item.state==='in_progress')item.paused=true;},
   resume:async()=>{calls.push(['resume']);item.paused=false;},
   cancel:async()=>{calls.push(['cancel']);if(cancelFails)throw new Error('Cannot cancel');if(item.state==='in_progress')item.state='interrupted';},
   erase:async()=>{calls.push(['erase']);item.erased=true;},removeFile:async()=>calls.push(['removeFile']),
   onCreated:{addListener:fn=>created=fn}},
  windows:{create:async()=>{calls.push(['popup']);return {id:42};},update:async()=>calls.push(['focus']),onRemoved:event},
  contextMenus:{onClicked:event},action:{onClicked:event},
  storage:{local:{get:async()=>({mode}),set:async()=>{}},session:{get:async key=>key===null?structuredClone(session):{[key]:session[key]&&structuredClone(session[key])},set:async data=>Object.assign(session,structuredClone(data))}}
 };
 if(firefox)api.runtime.sendNativeMessage=(_,message)=>send(message);
 else api.runtime.sendNativeMessage=(_,message,callback)=>{send(message).then(callback,error=>{api.runtime.lastError={message:error.message};callback(null);api.runtime.lastError=null;});};
 const context=vm.createContext({[firefox?'browser':'chrome']:api,navigator:{userAgent:'test',language:'fa'},URL,URLSearchParams,console});
 const directory=firefox?path.join(root,'firefox'):root;
 const load=file=>vm.runInContext(fs.readFileSync(path.join(directory,file),'utf8'),context);
 context.importScripts=load;
 if(firefox)load('handoff.js');load('background.js');
 return {calls,item,session,created:()=>created({...item}),request:x=>request(x),
  decide:(action='sdm')=>vm.runInContext(`decide(7,${JSON.stringify(action)})`,context),
  closed:()=>vm.runInContext('handoff.closed(42)',context),release:()=>release()};
}
const names=x=>x.calls.map(c=>c[0]);
const until=async condition=>{for(let i=0;i<30&&!condition();i++)await new Promise(r=>setImmediate(r));assert.ok(condition());};
for(const firefox of [false,true]){
 const label=firefox?'Firefox':'Chromium';const make=options=>extension({firefox,...options});
 test(`${label}: prompt only after confirmed pause`,async()=>{const x=make();await x.created();assert.deepEqual(names(x),['pause','popup']);assert.equal(x.item.paused,true);});
 test(`${label}: pause failure never sends to SDM`,async()=>{const x=make({pauseFails:true});await x.created();assert.deepEqual(names(x),['pause']);await x.decide();assert.ok(!names(x).includes('native'));});
 test(`${label}: a successful pause call without paused state is insufficient`,async()=>{const x=make({pauseIgnored:true});await x.created();assert.ok(!names(x).includes('popup'));await x.decide();assert.ok(!names(x).includes('native'));});
 test(`${label}: completed browser file is kept and never downloaded again`,async()=>{const x=make();x.item.state='complete';const result=await x.decide();assert.equal(result.browserComplete,true);assert.deepEqual(names(x),[]);});
 test(`${label}: native acceptance cancels browser and preserves cookies`,async()=>{const x=make();await x.decide();assert.deepEqual(names(x),['pause','native','cancel','erase']);assert.equal(x.calls[1][1].headers.Cookie,'session=test');});
 test(`${label}: simultaneous decisions send exactly one native request`,async()=>{const x=make({defer:true});await x.created();const first=x.decide();await until(()=>names(x).includes('native'));const second=x.decide();const close=x.closed();x.release();await Promise.all([first,second,close]);assert.equal(names(x).filter(n=>n==='native').length,1);assert.ok(!names(x).includes('resume'));});
 test(`${label}: missing host falls back once; retry cannot create a second download`,async()=>{const x=make({nativeError:'Specified native messaging host not found.'});assert.equal((await x.decide()).fallback,true);await x.decide();assert.equal(names(x).filter(n=>n==='native').length,1);assert.equal(names(x).filter(n=>n==='resume').length,1);});
 test(`${label}: lost acknowledgement leaves browser paused`,async()=>{const x=make({nativeError:'Native host has exited.'});await x.created();assert.equal((await x.decide()).pending,true);await x.closed();await x.decide('browser');assert.equal(x.item.paused,true);assert.ok(!names(x).includes('resume'));});
 test(`${label}: cancellation error cannot resume browser after SDM accepts`,async()=>{const x=make({cancelFails:true});await x.created();assert.ok((await x.decide()).warning);await x.closed();await x.decide('browser');assert.equal(x.item.paused,true);assert.ok(!names(x).includes('resume'));});
 test(`${label}: closing undecided prompt resumes once`,async()=>{const x=make();await x.created();await x.closed();await x.closed();assert.equal(names(x).filter(n=>n==='resume').length,1);assert.ok(!names(x).includes('native'));});
 test(`${label}: browser choice is final even if SDM message arrives later`,async()=>{const x=make();await x.created();await x.decide('browser');await x.decide();assert.ok(!names(x).includes('native'));});
 test(`${label}: worker restart retains in-flight ownership`,async()=>{const session={'sdm-handoff-7':{phase:'sending',windowId:42}};const x=make({session});assert.equal((await x.decide()).pending,true);await x.closed();assert.deepEqual(names(x),[]);});
 test(`${label}: authenticated and blob downloads are not intercepted`,async()=>{const x=make();x.request({url:x.item.url,method:'GET',requestHeaders:[{name:'Authorization',value:'secret'}]});await x.created();x.item.url='blob:https://example.test/id';await x.created();assert.deepEqual(names(x),[]);});
 // Double click / site firing the download twice: the repeat must not get its own prompt.
 const earlier=(phase,ageMs=0)=>({'sdm-handoff-3':{phase,url:'https://files.example.test/file.zip',at:Date.now()-ageMs,windowId:41}});
 test(`${label}: repeat of a link waiting in a prompt is cancelled and the prompt focused`,async()=>{const x=make({session:earlier('prompt')});await x.created();assert.deepEqual(names(x),['cancel','erase','focus']);assert.equal(x.session['sdm-handoff-7'].phase,'duplicate');});
 test(`${label}: repeat of a link just handed to SDM is cancelled`,async()=>{const x=make({session:earlier('sdm',5000)});await x.created();assert.deepEqual(names(x),['cancel','erase','focus']);});
 test(`${label}: repeat while SDM is still checking the link is cancelled`,async()=>{const x=make({session:earlier('sending')});await x.created();assert.ok(!names(x).includes('popup'));assert.ok(names(x).includes('cancel'));});
 test(`${label}: second click right after choosing the browser is cancelled`,async()=>{const x=make({session:earlier('browser',3000)});await x.created();assert.ok(!names(x).includes('popup'));});
 test(`${label}: downloading the same link again later asks normally`,async()=>{const x=make({session:earlier('sdm',3*60*1000)});await x.created();assert.deepEqual(names(x),['pause','popup']);});
 test(`${label}: a different link is not treated as a repeat`,async()=>{const session=earlier('prompt');session['sdm-handoff-3'].url='https://files.example.test/other.zip';const x=make({session});await x.created();assert.deepEqual(names(x),['pause','popup']);});
 test(`${label}: decisions on a cancelled repeat are ignored`,async()=>{const x=make({session:earlier('prompt')});await x.created();assert.equal((await x.decide()).ignored,true);await x.decide('browser');assert.ok(!names(x).includes('native')&&!names(x).includes('resume'));});
}
test('Chromium: automatic preference still pauses before handoff',async()=>{const x=extension({mode:'sdm'});await x.created();assert.deepEqual(names(x),['pause','pause','native','cancel','erase']);});
test('shared handoff source stays identical across browser packages',()=>assert.equal(fs.readFileSync(path.join(root,'handoff.js'),'utf8'),fs.readFileSync(path.join(root,'firefox/handoff.js'),'utf8')));
