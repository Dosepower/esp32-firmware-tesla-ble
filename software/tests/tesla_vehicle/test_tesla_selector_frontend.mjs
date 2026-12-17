// Tesla extension profile selector: only recognized/configured Tesla WARP profiles.
// Production entrypoint + real Fahrzeuge (Ev) component, synthetic-only API boundary.
// All MACs/VINs are synthetic: Tesla/VW public IEEE OUI prefixes with sequential
// synthetic device bytes, 11:22:33:44:55:* and the documented 5YJ3E1EA7KF00000x VINs.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const require=createRequire(new URL('../../web/package.json',import.meta.url));
const {build}=require('esbuild');
const root=new URL('../../',import.meta.url);
const f={values:{},listeners:{},calls:[],modals:[],show:async()=>true,call:async()=>{}};
const mock=`const f=globalThis.fixture;
export const get=t=>f.values[t]; export const call=async(t,p)=>{f.calls.push({topic:t,payload:structuredClone(p)});await f.call(t,p);};
export const save=(t,p)=>call(t+'_update',p); export const __=k=>k==='ev.content.add_ev_message'?(()=>k):k;
export const addApiEventListener=(t,c,o)=>{const l=(f.listeners[t]??=[]);l.push(c);o?.signal?.addEventListener?.('abort',()=>{const i=l.indexOf(c);if(i>=0)l.splice(i,1);});};export const render_allowed=()=>true;export const is_central_management_enabled=()=>false;
export const format_timespan_ms=ms=>String(ms);export const toLocaleFixed=(n,d)=>Number(n).toFixed(d);export const postReboot=()=>{};export const download=async()=>{throw Error('Unexpected read');};
export const async_modal_ref={current:{show:async o=>{f.modals.push(o);return f.show();}}};
export class ConfigComponent{constructor(t,e,u,x){this.state={...structuredClone(f.values[t]??{}),...x};this.dirty=false;addApiEventListener(t,()=>this.setState(structuredClone(f.values[t])));}setState(v){Object.assign(this.state,v);}isDirty(){return this.dirty;}setDirty=(v)=>{this.dirty=v;};set(){return()=>{};}toggle(){return()=>{};}}
export const Button='Button',Alert='Alert',Bluetooth='Bluetooth',BatteryCharging='BatteryCharging',FormRow='FormRow',FormSeparator='FormSeparator',InputNumber='InputNumber',InputSelect='InputSelect',InputText='InputText',NavbarItem='NavbarItem',Switch='Switch',Table='Table',InputFloat='InputFloat',InputTextPatterned='InputTextPatterned',StatusSection='StatusSection',DiscoveryResultItem='DiscoveryResultItem',DiscoveryResultGroup='DiscoveryResultGroup',Plus='Plus',ConfigForm='ConfigForm',PageHeader='PageHeader';
export const SubPage=Object.assign(()=>{},{Status:'Status',Config:'Config'});export const get_charge_manager_auth_info=async()=>[];
export const auth_info={peek:()=>[]}; export const timestamp_sec_to_date=()=>null;`;
const tree=process.env.TESLA_WEB_SOURCE_TREE??'src_tfpp';
assert(['src','src_tfpp'].includes(tree));
const compiled=await build({stdin:{contents:`export * from "./web/${tree}/modules/tesla_vehicle/main.tsx";export {Ev} from "./web/${tree}/modules/ev/main.tsx";`,resolveDir:fileURLToPath(root),loader:'tsx'},metafile:true,bundle:true,write:false,platform:'node',format:'cjs',plugins:[{name:'boundary',setup(b){
 b.onResolve({filter:/^(\.\.\/\.\.\/ts\/|react-bootstrap$|react-feather$|\.\.\/(users|charge_manager)\/main$)/},a=>({path:a.path,namespace:'boundary'}));
 b.onLoad({filter:/.*/,namespace:'boundary'},()=>({contents:mock,loader:'js'}));
}}]});
assert(Object.keys(compiled.metafile.inputs).some(p=>p.endsWith(`web/${tree}/modules/tesla_vehicle/guided_vehicle.tsx`)),'Production entrypoint must resolve the final guided component');
const module={exports:{}};
vm.runInNewContext(compiled.outputFiles[0].text,{module,exports:module.exports,fixture:f,structuredClone,setTimeout,clearTimeout,AbortController,Date,performance});
const {TeslaVehicle,Ev}=module.exports;
const event=t=>{for(const cb of [...(f.listeners[t]??[])])cb();};
const walk=n=>!n||typeof n!=='object'?[]:[n,...[n.props?.children].flat(Infinity).flatMap(walk)];
const select=page=>walk(page.render({},page.state)).find(n=>n.type==='InputSelect'&&n.props.onValue===page.selectProfile);
const options=page=>JSON.parse(JSON.stringify(select(page).props.items));
const texts=page=>walk(page.render({},page.state)).flatMap(n=>[n.props?.children].flat(Infinity)).filter(c=>typeof c==='string');

// Synthetic identities (OUI = public IEEE vendor prefix, device bytes synthetic).
const TESLA_A='0C:29:8F:00:00:01', TESLA_B='DC:44:27:00:00:02', VW_ID3='00:7D:FA:00:00:03', VW_ID4='11:22:33:44:55:04', OTHER='11:22:33:44:55:00';
const VIN1='5YJ3E1EA7KF000001', VIN2='5YJ3E1EA7KF000002';
const ev=(name,mac)=>({name,mac,capacity:60,charging_efficiency:0.9,user_id:0});
const entry=(ev_index,ev_mac,vin,extra={})=>({ev_index,ev_mac,enable:false,vin,ble_address:'',ble_address_type:0,discovery_revision:0,poll_interval:300,wake_once:false,...extra});
function setup(evs,{entries=[],guidance=[],profiles=true,config=true}={}){
 f.listeners={};f.calls=[];f.modals=[];f.show=async()=>true;f.call=async()=>{};
 f.values={'bluetooth/config':{enable:true},'bluetooth/state':{supported:true,phase:'active',restart_required:false,persistence_error:false},
  'ev/state':{active_ev_index:-1,mac:'',soc:null},
  'tesla_vehicle/state':{profile_ev_index:-1,running:false,key_presence:'unknown',key_present:false,paired:false,last_error:''},
  'tesla_vehicle/guidance':{generation:'7',revision:0,request:'',ready:false,profiles:guidance},
  'tesla_vehicle/discovery':{status:'idle',busy:false,targets:[],revision:1}};
 if(config)f.values['ev/config']={evs};
 if(profiles)f.values['tesla_vehicle/profiles']={entries};
 return new TeslaVehicle();
}
// TESLA_SELECTOR_SCENARIO=<name> runs one scenario (used for the per-scenario RED matrix).
const only=process.env.TESLA_SELECTOR_SCENARIO;const results=[];
async function scenario(name,fn){if(only&&only!==name)return;await fn();results.push(name);console.log('TESLA_SELECTOR_PASS '+tree+' '+name);}

// 1. Mixed VW ID.3/ID.4 + Tesla: VW never offered; default is the Tesla at original ev_index 2.
await scenario('mixed-default',async()=>{
 const evs=[ev('VW ID.3',VW_ID3),ev('VW ID.4',VW_ID4),ev('Tesla',TESLA_A)];
 const page=setup(evs);const before=JSON.stringify(f.values);
 assert.deepEqual(options(page),[['-1','tesla_vehicle.content.select_vehicle'],['2','Tesla']],'Only the recognized Tesla profile, keyed by original ev_index');
 assert.equal(page.state.edit_index,2,'Default selects the first eligible Tesla, not WARP index 0');
 assert.equal(select(page).props.value,'2');
 assert.equal(page.profile().ev_index,2);assert.equal(page.profile().ev_mac,TESLA_A,'Profile binds the exact MAC of the original index');
 // Global Fahrzeuge list is the unchanged complete WARP registry.
 const fahrzeuge=new Ev();const table=walk(fahrzeuge.render({},fahrzeuge.state)).find(n=>n.type==='Table');
 assert.deepEqual(JSON.parse(JSON.stringify(table.props.rows.map(r=>r.columnValues.slice(0,2)))),evs.map(e=>[e.name,e.mac]),'Fahrzeuge list keeps every profile in original order');
 assert.equal(JSON.stringify(f.values),before,'Selection never mutates EV/Tesla configuration');
 assert.equal(f.calls.length,0,'No save/radio/API action on construct or render');assert.equal(f.modals.length,0);
 page.componentWillUnmount();
});
// 2. Two Teslas around a VW: indices stay original; selection binds MAC/key namespace of that index.
await scenario('multi-tesla-stable-index',async()=>{
 const page=setup([ev('Tesla A',TESLA_A),ev('VW ID.3',VW_ID3),ev('Tesla B',TESLA_B)],{entries:[entry(2,TESLA_B,VIN2)]});
 assert.deepEqual(options(page).map(o=>o[0]),['-1','0','2'],'Filtered list is never renumbered');
 assert.equal(page.state.edit_index,0);
 page.selectProfile('2');assert.equal(page.state.edit_index,2);assert.equal(page.profile().vin,VIN2);assert.equal(page.profile().ev_mac,TESLA_B);
 page.selectProfile('1');assert.equal(page.state.edit_index,2,'A stale/forged non-Tesla option value is ignored');
 // Explicit search uses the selected original index and its exact MAC.
 await page.search();
 const scan=f.calls.find(c=>c.topic==='tesla_vehicle/scan');
 assert.deepEqual(scan?.payload,{vin:VIN2,ev_index:2,ev_mac:TESLA_B},'Scan scope = original ev_index + MAC');
 assert.equal(f.calls.filter(c=>c.topic.endsWith('_update')).length,0,'Search never saves');
 page.componentWillUnmount();
});
// 3. No Tesla at all: safe empty selector, no setup/actions, zero API calls.
await scenario('no-tesla-safe-empty',async()=>{
 const page=setup([ev('VW ID.3',VW_ID3),ev('VW ID.4',VW_ID4)]);
 assert.deepEqual(options(page),[['-1','tesla_vehicle.content.select_vehicle']]);
 assert.equal(page.state.edit_index,-1);
 const nodes=walk(page.render({},page.state));
 assert(texts(page).includes('tesla_vehicle.content.no_tesla_profile'),'Explains why nothing is selectable');
 assert(!nodes.some(n=>n.type==='Button'),'No search/pair/settings/details actions without an eligible profile');
 assert(!nodes.some(n=>n.type==='InputText'),'No VIN editing without an eligible profile');
 assert.equal(page.searchAllowed(),false);
 page.setProfile({vin:VIN1});assert.equal(page.state.entries.length,0,'No draft entry for a non-Tesla profile');
 assert.equal(f.calls.length,0);page.componentWillUnmount();
});
// 4. Saved Tesla with an unknown OUI stays reachable (explicit configured fallback, not a guess).
await scenario('saved-unknown-oui-fallback',async()=>{
 const page=setup([ev('Tesla alt OBC',OTHER),ev('VW ID.4',VW_ID4)],{entries:[entry(0,OTHER,VIN1,{enable:true,ble_address:'02:03:04:05:06:07',discovery_revision:4})]});
 assert.deepEqual(options(page).map(o=>o[0]),['-1','0'],'Saved Tesla configuration bound to this exact MAC remains selectable');
 assert.equal(page.state.edit_index,0);page.componentWillUnmount();
 // Same with VIN only (adoption not yet done).
 const p2=setup([ev('Tesla alt OBC',OTHER)],{entries:[entry(0,OTHER,VIN1)]});assert.deepEqual(options(p2).map(o=>o[0]),['-1','0']);p2.componentWillUnmount();
 // A saved entry whose MAC no longer matches, or without valid VIN/assignment, is not identity evidence.
 const p3=setup([ev('VW ID.4',VW_ID4),ev('VW ID.3',VW_ID3)],{entries:[entry(0,OTHER,VIN1),entry(1,VW_ID3,'')]});
 assert.deepEqual(options(p3).map(o=>o[0]),['-1']);p3.componentWillUnmount();
 // Retained key/cleanup evidence keeps the profile reachable for Entkoppeln/cleanup, even after a MAC change.
 for(const key_presence of ['present','cleanup']){
  const p4=setup([ev('VW ID.4',VW_ID4),ev('VW ID.3',VW_ID3)],{entries:[entry(0,OTHER,VIN1)],guidance:[{ev_index:0,ev_mac:OTHER,namespace_clean:false,paired:false,key_presence,binding_fresh:false,binding_persisted:false}]});
  assert.deepEqual(options(p4).map(o=>o[0]),['-1','0'],'Credential at index 0 must not become unreachable: '+key_presence);p4.componentWillUnmount();
 }
 // Unknown/absent key evidence alone never makes a non-Tesla selectable.
 const p5=setup([ev('VW ID.4',VW_ID4)],{guidance:[{ev_index:0,ev_mac:VW_ID4,namespace_clean:true,paired:false,key_presence:'absent',binding_fresh:false,binding_persisted:false},{ev_index:0,ev_mac:VW_ID4,namespace_clean:false,paired:false,key_presence:'unknown',binding_fresh:false,binding_persisted:false}]});
 assert.deepEqual(options(p5).map(o=>o[0]),['-1']);p5.componentWillUnmount();
 // Wildcard MACs cannot be Tesla profiles (backend requires an exact MAC).
 const p6=setup([ev('Wildcard',`0C:29:8F:xx:xx:xx`),ev('lower',TESLA_B.toLowerCase())]);
 assert.deepEqual(options(p6).map(o=>o[0]),['-1','1']);p6.componentWillUnmount();
 assert.equal(f.calls.length,0);
});
// 5. Current selection stays while eligible; deletion/reorder reset without retargeting.
await scenario('selection-removal-reorder',async()=>{
 const page=setup([ev('VW ID.3',VW_ID3),ev('Tesla A',TESLA_A),ev('Tesla B',TESLA_B)]);
 assert.equal(page.state.edit_index,1,'Default must be Tesla A (index 1), not the VW at index 0');page.selectProfile('2');
 const revision=page.revision;
 f.values['ev/config']={evs:[...f.values['ev/config'].evs,ev('VW ID.4',VW_ID4)]};event('ev/config');
 assert.equal(page.state.edit_index,2,'Unrelated config change keeps an eligible explicit selection');
 // Delete Tesla B (index 2): the selected slot now holds the VW ID.4.
 f.values['ev/config']={evs:[ev('VW ID.3',VW_ID3),ev('Tesla A',TESLA_A),ev('VW ID.4',VW_ID4)]};event('ev/config');
 assert.equal(page.state.edit_index,-1,'Deleted explicit selection falls back to none, never to another vehicle');
 assert(page.revision>revision,'Pending consents of the old selection are invalidated');
 assert.deepEqual(options(page).map(o=>o[0]),['-1','1']);
 page.selectProfile('1');
 // Reorder: Tesla A moves from 1 to 0; slot 1 identity changes -> reset.
 f.values['ev/config']={evs:[ev('Tesla A',TESLA_A),ev('VW ID.3',VW_ID3),ev('VW ID.4',VW_ID4)]};event('ev/config');
 assert.equal(page.state.edit_index,-1,'Changed MAC at the selected index is a different vehicle');
 assert.deepEqual(options(page).map(o=>o[0]),['-1','0']);
 // Shrinking out of range.
 page.selectProfile('0');f.values['ev/config']={evs:[]};event('ev/config');
 assert.equal(page.state.edit_index,-1);assert.deepEqual(options(page),[['-1','tesla_vehicle.content.select_vehicle']]);
 assert.equal(f.calls.length,0,'Config updates never trigger API/radio/save');page.componentWillUnmount();
 // Without an explicit user choice the default follows the first eligible Tesla.
 const auto=setup([ev('VW ID.3',VW_ID3),ev('Tesla A',TESLA_A)]);assert.equal(auto.state.edit_index,1);
 f.values['ev/config']={evs:[ev('Tesla A',TESLA_A),ev('VW ID.3',VW_ID3)]};event('ev/config');
 assert.equal(auto.state.edit_index,0,'Untouched default re-resolves to the first eligible Tesla after reorder');
 auto.componentWillUnmount();
});
// 6. Asynchronous initial load: no default before ev/config + Tesla profiles are known.
await scenario('async-initial-load',async()=>{
 const page=setup([],{profiles:false,config:false});
 assert.equal(page.state.edit_index,-1);
 assert(!walk(page.render({},page.state)).some(n=>n.type==='InputSelect'),'No selector before Tesla config is loaded');
 f.values['ev/config']={evs:[ev('VW ID.3',VW_ID3),ev('Tesla alt OBC',OTHER),ev('Tesla A',TESLA_A)]};event('ev/config');
 assert.equal(page.state.edit_index,-1,'No default while saved Tesla profiles are unknown');
 f.values['tesla_vehicle/profiles']={entries:[entry(1,OTHER,VIN1)]};event('tesla_vehicle/profiles');
 assert.equal(page.state.edit_index,1,'Default uses the complete evidence: first eligible = saved unknown-OUI Tesla');
 assert.deepEqual(options(page).map(o=>o[0]),['-1','1','2']);
 page.selectProfile('-1');
 f.values['tesla_vehicle/guidance']={generation:'8',revision:1,request:'',ready:false,profiles:[]};event('tesla_vehicle/guidance');
 assert.equal(page.state.edit_index,-1,'Late data never overrides an explicit choice');
 assert.equal(f.calls.length,0);page.componentWillUnmount();
 // ev/config arriving after the Tesla profiles.
 const late=setup([],{config:false});assert.equal(late.state.edit_index,-1);
 f.values['ev/config']={evs:[ev('VW ID.4',VW_ID4),ev('Tesla B',TESLA_B)]};event('ev/config');
 assert.equal(late.state.edit_index,1);late.componentWillUnmount();
});
// 7. Stale async guard: a confirmation resolving after the selected Tesla was removed issues no scan.
await scenario('stale-async-guard',async()=>{
 const page=setup([ev('VW ID.3',VW_ID3),ev('Tesla A',TESLA_A)],{entries:[entry(1,TESLA_A,VIN1)]});
 assert.equal(page.state.edit_index,1,'Default must be the Tesla (index 1), not the VW at index 0');
 let release;f.show=()=>new Promise(r=>{release=r;});
 const pending=page.search();
 assert.equal(typeof release,'function','Search confirmation must be requested for the selected Tesla');
 f.values['ev/config']={evs:[ev('VW ID.3',VW_ID3)]};event('ev/config');
 release(true);await pending;
 assert.equal(f.calls.filter(c=>c.topic==='tesla_vehicle/scan').length,0,'Stale confirmation must not scan for a removed profile');
 assert.equal(page.state.edit_index,-1);page.componentWillUnmount();
});

// 8. The Tesla OUI list is exactly the firmware's EVCCVendor::Tesla rows (no drift, no additions).
await scenario('oui-matches-firmware',async()=>{
 const cpp=readFileSync(new URL('../../src/modules/iso15118/common.cpp',import.meta.url),'utf8');
 const rows=[...cpp.matchAll(/\{\{0x([0-9A-F]{2}), 0x([0-9A-F]{2}), 0x([0-9A-F]{2})\}, EVCCVendor::(\w+)\}/gi)].map(m=>[(m[1]+m[2]+m[3]).toUpperCase(),m[4]]);
 assert(rows.length>=20,'Parsed the firmware OUI table');
 const firmwareTesla=rows.filter(r=>r[1]==='Tesla').map(r=>r[0]).sort();
 // Behavior through the mounted component: one WARP profile per firmware OUI row
 // (synthetic device bytes); exactly the EVCCVendor::Tesla rows are offered.
 const macOf=oui=>`${oui.slice(0,2)}:${oui.slice(2,4)}:${oui.slice(4)}:00:00:01`;
 const page=setup(rows.map(([oui,vendor])=>ev(vendor,macOf(oui))));
 assert.deepEqual(options(page).slice(1).map(o=>rows[Number(o[0])][0]).sort(),firmwareTesla,'Selector offers exactly the firmware Tesla OUI profiles');
 assert(options(page).slice(1).every(o=>o[1]==='Tesla'),'No other vendor (VW, Bosch, ...) is offered');
 page.componentWillUnmount();
 const helper=await build({entryPoints:[fileURLToPath(new URL(`../../web/${tree}/modules/tesla_vehicle/profile_eligibility.ts`,import.meta.url))],bundle:true,write:false,platform:'node',format:'cjs'});
 const m={exports:{}};vm.runInNewContext(helper.outputFiles[0].text,{module:m,exports:m.exports});
 assert.deepEqual([...m.exports.TESLA_EVCC_OUIS].sort(),firmwareTesla,'Web Tesla OUIs must equal firmware EVCCVendor::Tesla rows');
 for(const [oui,vendor] of rows) assert.equal(m.exports.hasTeslaOui(`${oui.slice(0,2)}:${oui.slice(2,4)}:${oui.slice(4)}:00:00:01`),vendor==='Tesla',oui+' '+vendor);
});
assert.equal(results.length,only?1:8,'Every requested scenario ran');
console.log('TESLA_SELECTOR_FRONTEND_PASS '+tree+' '+results.length+' scenarios');
