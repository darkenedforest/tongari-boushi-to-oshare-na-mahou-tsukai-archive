// Bundle with esbuild --platform=node --format=esm before running in Node.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { applyInventoryEdit, finalizeInventoryEdits, firstInventoryTarget, planInventoryDrop, readInventory } from '../src/lib/savefile/inventory';
import { PLAYER_RECORD_BASE as BASE, PLAYER_RECORD_SIZE as STRIDE } from '../src/lib/savefile/regions';
import { applyEdits, rewrapForDownload } from '../src/lib/savefile/editor';
import { currentSlotBytes, resolveBanks } from '../src/lib/savefile/banks';

const offsets = {bag:0xbc6,chest:0xc20,raw:0xcd4,materials:0xe3c,goods:0xfa4};
const capacity={bag:15,chest:30,raw:60,materials:60,goods:60,dustbox:30};
function address(player, container, slotIndex) {
  return (container==='dustbox' ? 0x10652 : BASE+player*STRIDE+offsets[container])+6*slotIndex;
}
function fixture() {
  const bytes=new Uint8Array(BASE+STRIDE*4);
  for(let p=0;p<4;p++) for(const [container,n] of Object.entries(capacity)) {
    for(let i=0;i<n;i++) bytes.set([255,255,255,255,255,0],address(p,container,i));
  }
  return bytes;
}
const loc=(container,slotIndex)=>({container,slotIndex});
function source(bytes,player,container,i) {
  const {slotIndex,...stack}=readInventory(bytes,player,container)[i];
  return {kind:'slot',playerIndex:player,location:loc(container,slotIndex),stack};
}
const catalog = storedValue => ({kind:'catalog',storedValue});
function put(bytes,player,container,index,token){
  bytes.set(token,address(player,container,index));
}
function token(bytes,player,container,index){
  const a=address(player,container,index);return [...bytes.slice(a,a+6)];
}
function transfer(bytes,player,src,to,action){
  const plan=planInventoryDrop(bytes,player,src,to);assert.equal(plan?.action,action);
  applyInventoryEdit(bytes,plan.edit);finalizeInventoryEdits(bytes,[plan.edit]);return plan;
}

const bytes=fixture(), empty=[255,255,255,255,255,0];
const cranberry=[0x5a,2,0,0,0,4], dish=[0xc6,0x15,0xf8,0xf8,8,3];
put(bytes,2,'bag',1,dish);
transfer(bytes,2,source(bytes,2,'bag',1),loc('chest',13),'Move');
assert.deepEqual(token(bytes,2,'bag',1),empty);
assert.deepEqual(token(bytes,2,'chest',13),dish);
assert.deepEqual(token(bytes,0,'chest',13),empty);
put(bytes,2,'bag',1,cranberry);
put(bytes,2,'chest',5,[...cranberry.slice(0,5),7]);
transfer(bytes,2,source(bytes,2,'bag',1),loc('chest',5),'Merge');
assert.deepEqual(token(bytes,2,'chest',5),[...cranberry.slice(0,5),9]);
assert.deepEqual(token(bytes,2,'bag',1),[...cranberry.slice(0,5),2]);
assert.equal(planInventoryDrop(bytes,2,catalog(602),loc('chest',5)),null);
assert.equal(planInventoryDrop(bytes,2,source(bytes,2,'bag',1),loc('bag',1)),null);
transfer(bytes,2,source(bytes,2,'chest',13),loc('bag',1),'Swap');
assert.deepEqual(token(bytes,2,'bag',1),dish);
assert.deepEqual(token(bytes,2,'chest',13),[...cranberry.slice(0,5),2]);
put(bytes,2,'bag',3,[0xc6,0x15,0x99,0xf8,8,1]);
transfer(bytes,2,source(bytes,2,'bag',1),loc('bag',3),'Swap');
assert.deepEqual(token(bytes,2,'bag',3),dish);
assert.deepEqual(token(bytes,2,'bag',1),[0xc6,0x15,0x99,0xf8,8,1]);
assert.equal(planInventoryDrop(bytes,2,catalog(5574),loc('bag',1)),null); // different native attributes
assert.equal(planInventoryDrop(bytes,2,catalog(602),loc('raw',0)),null); // wrong cabinet
assert.equal(planInventoryDrop(bytes,2,source(bytes,2,'chest',5),loc('goods',0)),null);
assert.equal(planInventoryDrop(bytes,1,source(bytes,2,'chest',5),loc('bag',0)),null);
put(bytes,2,'materials',0,cranberry);
put(bytes,2,'bag',7,[0x84,0x13,0,0,0,1]); // an insect, Goods only
assert.equal(planInventoryDrop(bytes,2,source(bytes,2,'materials',0),loc('bag',7)),null); // incompatible reverse swap
assert.equal(planInventoryDrop(bytes,2,catalog(1),loc('bag',0)),null); // buried field marker
transfer(bytes,2,catalog(602),loc('bag',0),'Add');
transfer(bytes,2,catalog(602),loc('bag',0),'Add');
assert.deepEqual(token(bytes,2,'bag',0),[...cranberry.slice(0,5),2]);
const staleSource=source(bytes,2,'bag',0);
const staleTarget=planInventoryDrop(bytes,2,staleSource,loc('chest',2));
put(bytes,2,'chest',2,dish);
const unchanged=bytes.slice();
assert.throws(()=>applyInventoryEdit(bytes,staleTarget.edit));
assert.deepEqual(bytes,unchanged);
const staleSlot=planInventoryDrop(bytes,2,staleSource,loc('chest',1));
put(bytes,2,'bag',0,[...cranberry.slice(0,5),1]); const unchanged2=bytes.slice();
assert.throws(()=>applyInventoryEdit(bytes,staleSlot.edit));assert.deepEqual(bytes,unchanged2);
for(let i=0;i<30;i++)put(bytes,2,'dustbox',i,[...cranberry.slice(0,5),9]);
assert.equal(firstInventoryTarget(bytes,2,catalog(602),'dustbox'),null);
put(bytes,2,'dustbox',5,[...cranberry.slice(0,5),6]);
put(bytes,2,'dustbox',1,empty);
assert.deepEqual(firstInventoryTarget(bytes,2,catalog(602),'dustbox'),loc('dustbox',5));
transfer(bytes,2,source(bytes,2,'dustbox',5),loc('dustbox',1),'Move');
assert.deepEqual(token(bytes,0,'dustbox',1),[...cranberry.slice(0,5),6]);
assert.equal(firstInventoryTarget(bytes,2,source(bytes,2,'dustbox',1),'dustbox'),null);
put(bytes,2,'goods',0,dish);
const inTab = transfer(bytes,2,source(bytes,2,'bag',3),loc('goods',34),'Move');
assert.equal(inTab.selectedAfter,1);
assert.deepEqual(token(bytes,2,'goods',1),dish);assert.deepEqual(token(bytes,2,'bag',3),empty);

// Moving within a dense stockroom may close a hole before the target.
const ordered=fixture();
put(ordered,0,'goods',0,dish);
put(ordered,0,'goods',1,[0x42,0x0d,0,0,0,1]);
const reorder=transfer(ordered,0,source(ordered,0,'goods',0),loc('goods',7),'Move');
assert.equal(reorder.selectedAfter,1);
assert.deepEqual(token(ordered,0,'goods',0),[0x42,0x0d,0,0,0,1]);
assert.deepEqual(token(ordered,0,'goods',1),dish);
assert.deepEqual(token(ordered,0,'goods',7),empty);

if(process.argv[2] || process.argv[3]){
  const original = new Uint8Array(fs.readFileSync(process.argv[2])), snapshot=original.slice();
  const slot = currentSlotBytes(original,resolveBanks(original)), player=slot[11];
  const bag=readInventory(slot,player,'bag'), chest=readInventory(slot,player,'chest');
  const srcIndex=bag.findIndex(r=>r.storedValue!==null && firstInventoryTarget(slot,player,source(slot,player,'bag',r.slotIndex),'chest')!==null);
  const dstIndex=chest.findIndex(r=>r.storedValue===null);
  assert.ok(srcIndex>=0 && dstIndex>=0);
  const input=source(slot,player,'bag',srcIndex);
  const plan=planInventoryDrop(slot,player,input,loc('chest',dstIndex));
  assert.equal(plan.action,'Move');
  const out=applyEdits(original,[plan.edit]).payload;
  const result=currentSlotBytes(out,resolveBanks(out));
  assert.deepEqual(token(result,player,'chest',dstIndex),token(slot,player,'bag',srcIndex));
  assert.deepEqual(token(result,player,'bag',srcIndex),empty);
  assert.deepEqual(original,snapshot);
  fs.writeFileSync(process.argv[3],rewrapForDownload(out,'raw',original),{flag:'wx'});
  console.log(JSON.stringify({player,srcIndex,dstIndex,bytes:token(result,player,'chest',dstIndex)}));
}
console.log('Inventory move, merge, swap, compact, stale-drop, export and container checks passed.');
