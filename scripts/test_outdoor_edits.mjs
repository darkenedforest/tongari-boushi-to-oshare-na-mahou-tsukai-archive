import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { readOutdoor, moveOutdoorPlant, OUTDOOR_TILE } from '../src/lib/savefile/outdoor';
import { currentSlotBytes } from '../src/lib/savefile/banks';
import { applyEdits } from '../src/lib/savefile/editor';

const index = ({ x, z }) => z * 80 + x;
const offset = p => 0x4ac + 5 * index(p);
const entry = (source, target, id, attributes) => ({
  kind: 'outdoor_move', from: source, to: target, expectedId: id, expectedAttributes: attributes,
});
const bush = { x: 45, z: 69 }, flower = { x: 50, z: 25 }, soil = { x: 48, z: 69 };
const edit = entry(bush, soil, 324, 0xb01382);
function reject(slot, change) {
  const before = slot.slice();
  assert.throws(() => moveOutdoorPlant(slot, change));
  assert.deepEqual(slot, before);
}

const slot = new Uint8Array(0x3ff00);
slot.set([0x44, 1, 0x82, 0x13, 0xb0], offset(bush));
const original = slot.slice();
const field = readOutdoor(slot);
assert.equal(field.layout, 0);
assert.equal(field.tiles.length, 7680);
assert.equal(field.plants[0].id, 324);
assert.equal(field.plants[0].attributes, 0xb01382);
assert.equal(field.tiles[index(bush)], OUTDOOR_TILE.plant);
assert.equal(field.tiles[index(soil)], OUTDOOR_TILE.empty);
for (const bad of [
  { x: 0, z: 0 }, { x: 72, z: 38 }, { x: 52, z: 77 }, bush,
  { x: -1, z: 0 }, { x: 80, z: 0 }, { x: 0, z: 96 }, { x: NaN, z: 0 }, { x: 45.5, z: 69 },
]) reject(slot, { ...edit, to: bad });
reject(slot, { ...edit, expectedId: 334 });
reject(slot, { ...edit, expectedAttributes: 0xb01383 });
reject(slot, { ...edit, from: { x: 69, z: 45 } });
moveOutdoorPlant(slot, edit);
assert.deepEqual([...slot.slice(offset(soil), offset(soil) + 5)], [68, 1, 130, 19, 176]);
reject(slot, edit);
moveOutdoorPlant(slot, entry(soil, bush, 324, 0xb01382));
assert.deepEqual(slot, original);
const south = { x: 79, z: 95 };
moveOutdoorPlant(slot, { ...edit, to: south });
assert.equal(offset(south) + 5, 0x9aac);
moveOutdoorPlant(slot, entry(south, bush, 324, 0xb01382));
assert.deepEqual(slot, original);

for (const token of [[0, 0, 1, 0, 0], [2, 0, 0, 0, 0], [0x93, 1, 3, 0, 0]]) {
  const occupied = slot.slice();
  occupied.set(token, offset(soil));
  reject(occupied, edit);
}
const other = slot.slice();
other[0x9aac] = 1;
assert.equal(readOutdoor(other).plants[0].movable, false);
reject(other, edit);
const unexpected = slot.slice();
unexpected.set([31, 0], offset({ x: 49, z: 69 }));
reject(unexpected, edit);
const mandrake = slot.slice();
mandrake.set([0x53, 1], offset(bush));
assert.equal(readOutdoor(mandrake).plants[0].movable, false);
reject(mandrake, entry(bush, soil, 339, 0xb01382));
assert.throws(() => readOutdoor(new Uint8Array(500)));

if (process.argv[2]) {
  const raw = new Uint8Array(fs.readFileSync(process.argv[2]));
  for (const [origin, id, attrs] of [[bush, 324, 0], [flower, 410, 2]]) {
    const move = entry(origin, soil, id, attrs);
    assert.throws(() => applyEdits(raw, [move, move]));
    const bytes = applyEdits(raw, [move]).payload;
    const expectedHash = id === 324
      ? '7dee14797c63e872a5b6bb458a65d5d5a9e19867d5020ca7f1bed2c229e06778'
      : '30009895ecf931a68cb451905d1ce1db6120757f4bf26f5e34034db72abb4028';
    assert.equal(createHash('sha256').update(bytes).digest('hex'), expectedHash);
    const loaded = currentSlotBytes(bytes);
    assert.deepEqual(readOutdoor(loaded).plants.find(p => p.x === soil.x && p.z === soil.z),
      { ...soil, id, attributes: attrs, movable: true });
    assert.deepEqual(applyEdits(bytes, [entry(soil, origin, id, attrs)]).payload, raw);
  }
}
console.log('Outdoor geometry, tile occupancy, complete plant records, inverse edits and invalid moves passed.');
