import assert from 'node:assert/strict';
import fs from 'node:fs';
import { applyResidentEdit, readResidents } from '../src/lib/savefile/residents';
import { currentSlotBytes, resolveBanks } from '../src/lib/savefile/banks';
import { applyEdits } from '../src/lib/savefile/editor';

// Bundle using esbuild --platform=node and run with Node. The fixture is synthetic.
const base = 0x10708, size = 0x104;
const slot = new Uint8Array(0x3ff00);
const view = new DataView(slot.buffer);
const put = (off, n) => view.setUint16(off, n, true);
const get = off => view.getUint16(off, true);
slot[6] = 0b0101;
for (let i = 0; i < 13; i++) put(base + i * size + 0xf2, 0xffff);
for (const [i, id, room] of [[0, 1043, 29], [1, 1093, 36], [2, 1032, 19], [12, 1066, 33]]) {
  put(base + i * size + 0xf2, id); put(base + i * size + 0xfa, room);
}
const npc = base + size;
put(npc + 0x18, 1043);
put(npc + 0x20, 1043); put(npc + 0x22, 6004);
put(npc + 0x74 + 4, 1043);
put(0x1143c + 6, 1043);
put(0x1cad0 + 0x292, 1043);
put(0x1cad0 + 0x296, 1043);
const vars = 0x1cdf0 + 2 * 0x22f8 + 0x1fd8;
slot[vars + 0xda] = 1; put(vars + 0x292, 1043); put(vars + 0x290, 1043);
const otherItem = 0x9ab0;
put(otherItem, 1043);
const departedHistory = base + 12 * size + 0x18;
put(departedHistory, 1043);
slot[base + 0xbc] = 21;
const change = { kind: 'resident_replace', slotIndex: 0, expectedId: 1043, npcId: 1000 };
for (const bad of [{npcId:1093}, {npcId:1066}, {npcId:1140}, {npcId:1001.5}, {expectedId:1000}, {slotIndex:13}]) {
  const prior = slot.slice();
  assert.throws(() => applyResidentEdit(slot, {...change, ...bad}));
  assert.deepEqual(slot, prior);
}
assert.equal(readResidents(slot).length, 13);
assert.equal(readResidents(slot)[2].editable, false);
assert.equal(readResidents(slot)[12].editable, false);
applyResidentEdit(slot, change);
const res = readResidents(slot)[0];
assert.equal(res.npcId, 1000);
assert.equal(res.houseMap, 29);
assert.deepEqual(res.friendship, [21,0,0,0]);
for (const offset of [npc+0x18, npc+0x20, npc+0x78, 0x1143c+6, 0x1cad0+0x292, 0x1cad0+0x296, vars+0x292]) {
  assert.equal(get(offset), 1000);
}
assert.equal(get(npc+0x22),6004);
assert.equal(get(otherItem),1043);
assert.equal(get(departedHistory),1043);
assert.equal(get(vars+0x290),1043);
assert.equal(slot[0x466] & 1,1);
const friendship = { kind:'resident_friendship', slotIndex:0, expectedId:1000, playerIndex:2, value:183 };
applyResidentEdit(slot, friendship);
assert.deepEqual(readResidents(slot)[0].friendship,[21,0,183,0]);
for (const bad of [{value:256}, {value:-1}, {value:1.25}, {value:NaN}, {playerIndex:1}]) {
  const before = slot.slice();
  assert.throws(() => applyResidentEdit(slot,{...friendship,...bad}));
  assert.deepEqual(before,slot);
}
console.log('Resident identity, references, player friendship and validation passed.');

// An optional local retail .sav exercises the same bank selection and
// checksum writer as the browser. No save data is written to disk.
for (const filename of process.argv.slice(2)) {
  const bytes = new Uint8Array(fs.readFileSync(filename));
  const selected = resolveBanks(bytes);
  const original = currentSlotBytes(bytes, selected);
  const roster = readResidents(original);
  const house = roster.find(record => record.editable);
  assert.ok(house);
  const used = new Set(roster.map(record => record.npcId));
  const available = Array.from({ length: 140 }, (_, i) => i + 1000).filter(id => !used.has(id));
  for (const npcId of available) {
    const { payload } = applyEdits(bytes, [
      { kind: 'resident_replace', slotIndex: house.slotIndex, expectedId: house.npcId, npcId },
      { kind: 'resident_friendship', slotIndex: house.slotIndex, expectedId: npcId,
        playerIndex: selected.lastPlayer, value: 183 },
    ]);
    assert.deepEqual(resolveBanks(payload), selected);
    const updated = readResidents(currentSlotBytes(payload));
    assert.equal(updated[house.slotIndex].npcId, npcId);
    assert.equal(updated[house.slotIndex].houseMap, house.houseMap);
    assert.equal(updated[house.slotIndex].friendship[selected.lastPlayer], 183);
    assert.equal(updated.filter(record => record.npcId === npcId).length, 1);
    assert.deepEqual(currentSlotBytes(payload).slice(0x9ab0, 0xcbbc),
                     original.slice(0x9ab0, 0xcbbc));
  }
  console.log(`Verified ${available.length} available residents through export and reparse.`);
}
