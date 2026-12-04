// Bundle with esbuild --platform=node --format=esm; an optional input save
// and new output path provide a disposable in-game validation copy.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { applyProgressEdit, readPlayerProgress, wizardLicense } from '../src/lib/savefile/progression';
import { applyEdits } from '../src/lib/savefile/editor';
import { currentSlotBytes, resolveBanks, PLAYER_BASE, PLAYER_SIZE } from '../src/lib/savefile/banks';

const slot = new Uint8Array(0x3ff00);
slot[6] = 15;
for (let i = PLAYER_BASE; i < PLAYER_BASE + 4 * PLAYER_SIZE; ++i) slot[i] = (17*i + 3) & 255;
for (let target = 0; target < 4; ++target) {
  for (let level = 0; level <= 50; ++level) {
    const copy = slot.slice();
    applyProgressEdit(copy, {kind:'meister_level', playerIndex:target, value:level});
    const details = readPlayerProgress(copy, target);
    assert.equal(details.meisterLevel, level);
    assert.equal(details.meisterStars, level % 10);
    assert.equal(details.meisterRank, Math.min(5, Math.floor(level/10)));
    const expected = slot.slice();
    expected[0x1cc3a + target] = level;
    assert.deepEqual(copy, expected);
  }
  for (let rank = 0; rank <= 5; ++rank) {
    const copy = slot.slice();
    applyProgressEdit(copy, {kind:'designer_rank', playerIndex:target, value:rank});
    assert.equal(readPlayerProgress(copy,target).designerRank, rank);
    const expected = slot.slice();
    expected[0x1cde8+target] = rank;
    for (let i = 0; i < 12; ++i) expected[PLAYER_BASE + PLAYER_SIZE*target + 0x117b + 31*i] = rank;
    assert.deepEqual(copy, expected);
  }
}
for (const [kind,value] of [['meister_level', 51], ['designer_rank', 6], ['meister_level',-1], ['designer_rank',1.5]]) {
  const copy = slot.slice();
  assert.throws(()=>applyProgressEdit(copy, {kind, value, playerIndex:1}), RangeError);
  assert.deepEqual(copy,slot);
}
const equipped = slot.slice(), equipPlayer = 1;
const equip = PLAYER_BASE + equipPlayer * PLAYER_SIZE + 0x1112;
const flag = PLAYER_BASE + equipPlayer * PLAYER_SIZE + 0x20f7;
const word = (bytes, off, value) => { bytes[off] = value & 255; bytes[off+1] = value >>> 8; };
word(equipped, equip+7*5, 5750);
for (let index = 0; index < 6; ++index) {
  const copy = equipped.slice(), expected = equipped.slice();
  applyProgressEdit(copy,{kind:'license_title',playerIndex:equipPlayer,value:index});
  word(expected,equip+7*5,5750+index);
  assert.deepEqual(copy,expected);
  assert.equal(readPlayerProgress(copy,equipPlayer).licenseTitleIndex,index);
}
for (const inHand of [false,true]) for (const hidden of [false,true]) {
  equipped[flag] = (inHand ? 0x40 : 0) | (hidden ? 0x20 : 0) | 0x10;
  const at = equip + (inHand ? 6 : 8)*5;
  for (let grade = 0; grade < 26; grade++) for (let type = 0; type < 12; type++) {
    word(equipped,at,0xeb97-grade*12);
    const copy=equipped.slice(), expected=equipped.slice();
    applyProgressEdit(copy,{kind:'license_wand',playerIndex:equipPlayer,value:type});
    word(expected,at,0xeb97-grade*12-type);
    assert.deepEqual(copy,expected);
    assert.equal(readPlayerProgress(copy,equipPlayer).wandType,type);
    assert.equal(readPlayerProgress(copy,equipPlayer).wandVisible,!hidden);
  }
}
word(equipped,equip+6*5,0xffff);
assert.throws(()=>applyProgressEdit(equipped,{kind:'license_wand',playerIndex:equipPlayer,value:0}));
const missing = slot.slice(); missing[6] = 1;
assert.throws(()=>applyProgressEdit(missing,{kind:'meister_level',playerIndex:2,value:1}),RangeError);
assert.deepEqual(wizardLicense(1), {badgeTier:0,stars:1});
assert.deepEqual(wizardLicense(10), {badgeTier:1,stars:0});
assert.deepEqual(wizardLicense(49), {badgeTier:4,stars:9});
assert.deepEqual(wizardLicense(50), {badgeTier:5,stars:10});
assert.deepEqual(wizardLicense(255), {badgeTier:5,stars:10});

if (process.argv[2]) {
  const source = fs.readFileSync(process.argv[2]);
  const banks = resolveBanks(source), before = currentSlotBytes(source,banks), playerIndex = banks.lastPlayer;
  const initial = readPlayerProgress(before,playerIndex);
  const edits = [
    {kind:'wizard_level',playerIndex,value:31},
    {kind:'wizard_rank',playerIndex,value:18},
    {kind:'meister_level',playerIndex,value:37},
    {kind:'designer_rank',playerIndex,value:4},
  ];
  if (initial.licenseTitleIndex !== null) edits.push({kind:'license_title',playerIndex,value:1});
  if (initial.wandType !== null) edits.push({kind:'license_wand',playerIndex,value:6});
  const result = applyEdits(source,edits).payload;
  const reloaded = currentSlotBytes(result), updated = readPlayerProgress(reloaded,playerIndex);
  assert.equal(updated.meisterLevel,37);
  assert.equal(updated.designerRank,4);
  assert.equal(updated.awardedMeisterRank,initial.awardedMeisterRank);
  if (initial.licenseTitleIndex !== null) assert.equal(updated.licenseTitleIndex,1);
  if (initial.wandType !== null) assert.equal(updated.wandType,6);
  assert.deepEqual(resolveBanks(result),banks);
  if (process.argv[3]) fs.writeFileSync(process.argv[3],result,{flag:'wx'});
}
console.log('All progression field, rank, star and preservation checks passed.');
