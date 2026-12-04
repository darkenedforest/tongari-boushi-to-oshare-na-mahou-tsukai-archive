// Bundle with esbuild --platform=node --format=esm. With an input save and an
// output path this also writes a disposable copy for the emulator load test.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { readInventory, inventoryCatalogValue, inventoryItemLimit, stockroomTab, applyInventoryEdit, finalizeInventoryEdits } from '../src/lib/savefile/inventory';
import { PLAYER_RECORD_BASE as BASE, PLAYER_RECORD_SIZE as STRIDE } from '../src/lib/savefile/regions';
import { resolveBanks, currentSlotBytes } from '../src/lib/savefile/banks';
import { applyEdits } from '../src/lib/savefile/editor';

const slot = new Uint8Array(BASE + STRIDE * 4);
const offsets = { bag: 0xbc6, chest: 0xc20, raw: 0xcd4, materials: 0xe3c, goods: 0xfa4 };
const capacities = {bag:15, chest:30, raw:60, materials:60, goods:60};
function edit(container, index, storedValue, quantity, playerIndex = 0) {
  if (container === 'dustbox') return {kind: 'dustbox_slot', slotIndex: index, storedValue, quantity};
  return {kind: container === 'bag' ? 'inventory_slot' : 'storage_slot', container, slotIndex: index, storedValue, quantity, playerIndex};
}
for (let player=0; player<4; player++) {
  for (const [container,count] of Object.entries(capacities)) {
    const start = BASE + player*STRIDE + offsets[container];
    for (let i=0;i<count;i++) slot.set([255,255,255,255,255,0], start+i*6);
    assert.equal(readInventory(slot,player,container).filter(x => x.storedValue===null).length,count);
  }
}
assert.equal(stockroomTab(602),'materials');
assert.equal(stockroomTab(950),'raw');
assert.equal(stockroomTab(3155),'goods');
for (const invalid of [0,1,30,320,329,0xffff,0xfffe,-1,3.5,10000]) assert.equal(inventoryItemLimit(invalid,'bag'),0);
assert.equal(inventoryItemLimit(602,'bag'),9);
assert.equal(inventoryItemLimit(602,'raw'),0);
assert.equal(inventoryItemLimit(4790,'bag'),1);
assert.equal(inventoryItemLimit(5574,'bag',[248,248,8]),9);
assert.equal(inventoryCatalogValue(60311),1460);
assert.equal(inventoryCatalogValue(60000),1471);
assert.equal(inventoryCatalogValue(60312),60312);
for (let i=0;i<30;i++) slot.set([255,255,255,255,255,0],0x10652+i*6);
const worldEdit=edit('dustbox',12,904,2);
applyInventoryEdit(slot,worldEdit);
finalizeInventoryEdits(slot,[worldEdit]);
assert.equal(readInventory(slot,0,'dustbox')[12].storedValue,904);
assert.equal(inventoryItemLimit(4790,'chest'),0);
assert.deepEqual(readInventory(slot,0,'dustbox'),readInventory(slot,3,'dustbox'));
const virgin=slot.slice();
applyInventoryEdit(slot,edit('bag',3,602,4,2));
assert.deepEqual(readInventory(slot,2,'bag')[3],{slotIndex:3,storedValue:602,metadata:[0,0,0],quantity:4});
assert.deepEqual(slot.subarray(0,BASE+2*STRIDE),virgin.subarray(0,BASE+2*STRIDE));
assert.deepEqual(slot.subarray(BASE+3*STRIDE),virgin.subarray(BASE+3*STRIDE));
assert.throws(()=>applyInventoryEdit(slot,edit('bag',1,602,10)));
assert.throws(()=>applyInventoryEdit(slot,edit('bag',1,4790,2)));
assert.throws(()=>applyInventoryEdit(slot,edit('bag',1,602,NaN)));
assert.throws(()=>applyInventoryEdit(slot,edit('bag',1,null,2)));
assert.throws(()=>applyInventoryEdit(slot,edit('bag',15,602,2)));
assert.throws(()=>applyInventoryEdit(slot,edit('goods',0,602,2)));
const idx=BASE+offsets.goods;
slot.set([0xc6,0x15,0xf8,0xf8,8,1],idx);
slot.set([0x0a,0x0d,3,2,1,1],idx+6);
slot.set([0x42,0x0d,5,6,16,1],idx+12);
applyInventoryEdit(slot,edit('goods',0,5574,5));
assert.deepEqual([...slot.subarray(idx,idx+6)], [0xc6,0x15,0xf8,0xf8,8,5]);
slot[idx + 59 * 6 + 5] = 0xff; // an unused legacy slot, unrelated to this edit
const batch=[edit('goods',0,null,0),edit('goods',2,3394,2)];
for (const action of batch) applyInventoryEdit(slot,action);
finalizeInventoryEdits(slot,batch);
assert.deepEqual([...slot.subarray(idx,idx+18)], [10,13,3,2,1,1,66,13,5,6,16,2,255,255,255,255,255,0]);
assert.equal(slot[idx + 59 * 6 + 5], 255);
const chestEdit=edit('chest',29,412,3,1);
applyInventoryEdit(slot,chestEdit);
finalizeInventoryEdits(slot,[chestEdit]);
assert.equal(readInventory(slot,1,'chest')[29].quantity,3);
if (process.argv[2] || process.argv[3]) {
  if (!process.argv[2] || !process.argv[3]) throw Error('Supply an input save and a fresh output path.');
  const input = new Uint8Array(fs.readFileSync(process.argv[2]));
  const current = currentSlotBytes(input,resolveBanks(input));
  const player=current[11];
  const cases=[['bag',602,4],['chest',3155,3],['raw',950,7],['materials',904,6],['goods',1523,2],['dustbox',904,2]];
  const changes=cases.map(([container,value,count])=>{
    const empty=readInventory(current,player,container).findIndex(x=>x.storedValue===null);
    assert.ok(empty>=0,container+' has no spare slot in the chosen fixture');
    return edit(container,empty,value,count,player);
  });
  const edited=applyEdits(input,changes).payload;
  const confirmed=currentSlotBytes(edited,resolveBanks(edited));
  for (const action of changes) {
    const found=readInventory(confirmed,player,action.kind === 'dustbox_slot' ? 'dustbox' : action.container).some(x=>x.storedValue===action.storedValue&&x.quantity===action.quantity);
    assert.ok(found,'Missing '+action.container+' edit');
  }
  fs.writeFileSync(process.argv[3],edited,{flag:'wx'});
  console.log(JSON.stringify(changes));
}
console.log('Inventory bounds, native stacks, item attributes, storage tabs and four player windows passed.');
