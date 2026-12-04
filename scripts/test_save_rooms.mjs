// Bundle with esbuild --platform=node --format=esm. Optional input: a disposable
// copy of a real Game 3 raw save. No personal save data is embedded in this test.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { applyRoomEdit, editRoom, readRoom, roomFootprint, roomForPlayer } from '../src/lib/savefile/rooms';
import { applyEdits } from '../src/lib/savefile/editor';
import { currentSlotBytes, physicalBank, resolveBanks, commitSlot, PLAYER_BASE } from '../src/lib/savefile/banks';

const start = 0xa064;
const fake = new Uint8Array(0x3ff00);
fake[6] = 15;
for (let player = 0; player < 4; player++) {
  for (let i = 0; i < 32; i++) {
    fake.fill(255, start + player * 0x124 + i * 9, start + player * 0x124 + i * 9 + 5);
  }
}
const perform = (slot, area, change) => applyRoomEdit(slot, editRoom(readRoom(slot, area), change));
const put = (id, x, y, dir = 0) => ({action: 'place', storedValue: id, x, y, direction: dir});
const move = (index, x, y, direction) => ({action: 'move', index, x, y, direction});
const baseline = new Uint8Array(fake);
assert.deepEqual([0,1,2,3].map(roomForPlayer), [22,23,24,25]);
assert.throws(() => roomForPlayer(4));
assert.deepEqual(roomFootprint(3032,4,5,2), [{x:4,y:5},{x:5,y:5},{x:5,y:4},{x:4,y:4}]);
assert.deepEqual(roomFootprint(3213,4,5,1), [{x:4,y:5},{x:4,y:4}]);
perform(fake,22,put(3032,4,5)); // Heater table, four tiles
perform(fake,22,put(3385,5,5)); // French cooking, on table
assert.equal(readRoom(fake,22).placements[1].layer,1);
assert.throws(() => perform(fake,22,put(3385,5,5)));
assert.throws(() => perform(fake,22,move(0,2,3,0)));
assert.throws(() => perform(fake,22,{action:'remove',index:0}));
perform(fake,22,move(1,2,2,3));
assert.equal(readRoom(fake,22).placements[1].layer,0);
fake[start+3] = 94; fake[start+4] = 51; fake[start+8] = 1;
perform(fake,22,move(0,2,5,1));
assert.equal(fake[start+3],94);assert.equal(fake[start+4],51);assert.equal(fake[start+8],1);
assert.throws(() => perform(fake,22,put(3213,1,1,2)));
assert.throws(() => perform(fake,22,put(3032,8,4)));
const mannequinTest = new Uint8Array(baseline);
for (let i = 0; i < 4; i++) {
  perform(mannequinTest,22,put(3886,1+i,4));
  assert.deepEqual(readRoom(mannequinTest,22).placements[i].mannequin,{slot:i,area:0});
}
assert.throws(() => perform(mannequinTest,22,put(3886,8,8)));
mannequinTest[0x10083] = 0x10; mannequinTest[0x10084] = 0x06;
assert.throws(() => perform(mannequinTest,22,{action:'remove',index:0}));
perform(mannequinTest,22,{action:'remove',index:1});
perform(mannequinTest,22,put(3886,8,8));
assert.equal(readRoom(mannequinTest,22).placements[1].mannequin.slot,1);
assert.throws(() => perform(fake,22,put(999999,4,4)));
assert.throws(() => perform(fake,22,move(0,4.5,3,0)));
assert.throws(() => perform(fake,22,move(0,4,3,7)));
perform(fake,22,{action:'remove',index:0});
assert.deepEqual([...fake.subarray(start,start+9)], [255,255,255,255,255,0,0,0,0]);
assert.deepEqual(fake.subarray(start+288,start+292), baseline.subarray(start+288,start+292));
for (const [area, id, action] of [[22,4417,'wallpaper'],[22,4610,'flooring'],[24,4496,'wallpaper'],[25,4677,'flooring']]) {
  perform(fake,area,{action,storedValue:id});
  assert.equal(readRoom(fake,area)[action],id);
}
assert.throws(() => perform(fake,22,{action:'wallpaper',storedValue:4591}));
assert.throws(() => perform(fake,22,{action:'flooring',storedValue:4410}));
fake[6] = 1;
assert.throws(() => perform(fake,23,put(3530,3,4)));
assert.deepEqual(fake.subarray(0,start).slice(7), baseline.subarray(0,start).slice(7));
assert.deepEqual(fake.subarray(start+4*0x124), baseline.subarray(start+4*0x124));
assert.throws(() => readRoom(new Uint8Array(12),22));
assert.throws(() => readRoom(fake,88));
assert.throws(() => perform(fake,26,put(3530,4,4)));
const house = new Uint8Array(fake);
function setResident(index,id,map) {
  const at = 0x10708 + 0x104*index;
  house[at+0xf2]=id&255; house[at+0xf3]=id>>>8;
  house[at+0xfa]=map&255; house[at+0xfb]=map>>>8;
}
setResident(0,1042,26);
assert.equal(readRoom(house,26).residentId,1042);
perform(house,26,put(3530,4,4));
assert.throws(() => perform(house,26,put(3886,5,5)));
setResident(1,1043,26);
assert.throws(() => perform(house,26,put(3530,3,3)));
const repeated = new Uint8Array(baseline);
const addOnce = editRoom(readRoom(repeated,22),put(3530,4,4));
applyRoomEdit(repeated,addOnce);
assert.throws(() => applyRoomEdit(repeated,addOnce));
const originallySelected = editRoom(readRoom(repeated,22),move(0,5,5,1));
perform(repeated,22,{action:'remove',index:0});
perform(repeated,22,put(3032,4,4));
assert.throws(() => applyRoomEdit(repeated,originallySelected));
const filled = new Uint8Array(baseline);
for (let i=0; i<32; i++) perform(filled,22,put(3530,1+i%8,1+Math.floor(i/8)));
assert.throws(() => perform(filled,22,put(3530,8,8)));
console.log('Room geometry, stacking, occupancy, ownership, removal and finish constraints passed.');

if (process.argv[2]) {
  const original = new Uint8Array(fs.readFileSync(process.argv[2]));
  const banks = resolveBanks(original);
  const old = currentSlotBytes(original,banks);
  const area = roomForPlayer(banks.lastPlayer);
  const room = readRoom(old,area);
  assert(room.enrolled);
  for (let i = 0; i < 4; i++) {
    const selected = roomForPlayer(i);
    const layout = readRoom(old,selected);
    if (!layout.enrolled) continue;
    const changes = [{action:'wallpaper',storedValue:4425+i},{action:'flooring',storedValue:4625+i}];
    const payload = applyEdits(original,changes.map(change => editRoom(layout,change))).payload;
    const after = currentSlotBytes(payload);
    const changed = readRoom(after,selected);
    assert.equal(changed.wallpaper,4425+i);
    assert.equal(changed.flooring,4625+i);
    assert.deepEqual(changed.placements,layout.placements);
    for (const other of [22,23,24,25].filter(x=>x!==selected)) {
      assert.deepEqual(readRoom(after,other).records,readRoom(old,other).records);
    }
    if (process.argv[3]) fs.writeFileSync(path.join(process.argv[3],`owner-${i}.sav`),payload);
  }
  for (let area = 26; area <= 36; area++) {
    const layout = readRoom(old,area);
    if (!layout.enrolled) continue;
    assert(layout.residentId >= 1000 && layout.residentId <= 1139);
    assert.throws(() => editRoom(layout,put(3886,4,4)));
    const changes = [{action:'wallpaper',storedValue:4440},{action:'flooring',storedValue:4633}];
    let target = null;
    for (const x of [4,5,3,6]) for (const y of [4,5,3,6]) {
      if (target) continue;
      try { editRoom(layout,put(3530,x,y)); target = [x,y]; } catch { /* occupied */ }
    }
    if (target) changes.push(put(3530,...target));
    const output = applyEdits(original,changes.map(change => editRoom(layout,change))).payload;
    const result = readRoom(currentSlotBytes(output),area);
    assert.equal(result.wallpaper,4440); assert.equal(result.flooring,4633);
    assert.equal(result.residentId,layout.residentId);
    if(target) assert(result.placements.some(p=>p?.storedValue===3530 && p.x===target[0] && p.y===target[1]));
    assert.deepEqual(physicalBank(output,banks.world==='A'?'B':'A'),physicalBank(original,banks.world==='A'?'B':'A'));
    if(process.argv[3] && area===26) {
      fs.writeFileSync(path.join(process.argv[3],'house.sav'),output);
      fs.writeFileSync(path.join(process.argv[3],'house-native.sav'),original);
    }
  }
  for (const [tag,changes] of Object.entries({
    wall:[{action:'wallpaper',storedValue:4434}],
    floor:[{action:'flooring',storedValue:4640}],
    original:[],
  })) {
    const draft = new Uint8Array(old);
    changes.forEach(change => perform(draft,area,change));
    const payload = applyEdits(original, changes.map(change => ({kind:'room_layout',area,change}))).payload;
    assert.deepEqual(payload,commitSlot(original,banks,old,draft));
    const again = resolveBanks(payload);
    assert.equal(again.world,banks.world);
    assert.deepEqual(physicalBank(payload,banks.world==='A'?'B':'A'),physicalBank(original,banks.world==='A'?'B':'A'));
    assert.deepEqual(physicalBank(payload,banks.world).subarray(PLAYER_BASE),physicalBank(original,banks.world).subarray(PLAYER_BASE));
    const saved = readRoom(currentSlotBytes(payload,again),area);
    assert.deepEqual(saved.placements,room.placements);
    for(const change of changes) assert.equal(saved[change.action],change.storedValue);
    if(process.argv[3]) fs.writeFileSync(path.join(process.argv[3],tag+'.sav'),payload);
    console.log(tag,area,again.world,saved.wallpaper,saved.flooring);
  }
}
