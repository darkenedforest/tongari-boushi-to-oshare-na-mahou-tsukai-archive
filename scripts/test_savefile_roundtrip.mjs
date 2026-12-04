// Bundle with esbuild --platform=node --format=esm before running in Node.
// Optional arguments: a local DS save and an output for the disposable game-load test.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { applyEdits, rewrapForDownload, suffixFilenameForEdit } from '../src/lib/savefile/editor';
import { parseSaveFile, detectWrapper } from '../src/lib/savefile/parser';
import { RAW_SIZE, HEADER_LEN, WORLD_LEN, PLAYER_BASE, PLAYER_SIZE, TITLE, physicalBank, playerBytes, currentSlotBytes, resolveBanks } from '../src/lib/savefile/banks';
import { PR_BAG, PR_BANK, PR_WALLET, PR_CREATION_DATE, PR_PLAYER_INDEX, CHAR_RECORD_BASE, CHAR_RECORD_SIZE, readPlayerCard } from '../src/lib/savefile/regions';
import { BOARD_BASE, BOARD_COUNT, BOARD_RECORD_SIZE, LETTERS_BASE, emptyRecord } from '../src/lib/savefile/board';

function checksum(bytes) {
  let sum = 0;
  for (let i = 2; i < bytes.length; i += 2) {
    sum += bytes[i] + 256 * (bytes[i + 1] || 0);
    sum = (sum & 65535) + (sum >>> 16);
  }
  return sum ^ 65535;
}
function fix(bytes) {
  const n = checksum(bytes);
  bytes[0] = n & 255;
  bytes[1] = n >>> 8;
}
function text(slot, pos, value) {
  slot.set(Buffer.from(value + '\0', 'utf16le'), pos);
}
function makeSave() {
  const file = Buffer.alloc(RAW_SIZE, 0xff);
  text(file, 0, TITLE); file[0x10] = file[0x11] = 0x86;
  for (const [b, bank] of ['A', 'B'].entries()) {
    const slot = physicalBank(file, bank);
    slot.fill(0, 0, PLAYER_BASE);
    slot[2] = 0x61; slot[3] = 1; slot[6] = 5; slot[11] = 2;
    text(slot, 0x47e, 'Town' + bank);
    slot.set([26,11,3,5,20,45,13,0],0x494);
    for (const i of [0, 2]) {
      const card = CHAR_RECORD_BASE + CHAR_RECORD_SIZE * i;
      text(slot, card, bank + 'p' + i);
      text(slot, card + 0x16, bank + 's' + i);
      const p = playerBytes(slot, i); p.fill(0); p[PR_PLAYER_INDEX] = i;
      const v = new DataView(p.buffer, p.byteOffset, p.byteLength);
      v.setUint32(PR_BANK, 500 + 100*b + i, true);
      v.setUint32(PR_WALLET, 100 + 100*b + i, true);
      p.set([25,0,8,4],PR_CREATION_DATE);
      p.set([0xc6, 0x15, 0xf8, 0xf8, 8, 1], PR_BAG);
      fix(p);
    }
    fix(slot.subarray(0, HEADER_LEN));
    fix(slot.subarray(HEADER_LEN, HEADER_LEN + WORLD_LEN));
  }
  return file;
}
function agreeExcept(before, after, ranges) {
  assert.equal(after.length, before.length);
  let p = 0;
  for (const [lo, hi] of ranges.sort((x, y) => x[0]-y[0])) {
    assert.deepEqual(Buffer.from(after.subarray(p, lo)), Buffer.from(before.subarray(p, lo)));
    p = hi;
  }
  assert.deepEqual(Buffer.from(after.subarray(p)), Buffer.from(before.subarray(p)));
}

const source = makeSave(), untouched = Buffer.from(source);
const read = await parseSaveFile(source);
assert.equal(read.editingIssue, null);
assert.deepEqual(read.banks, {header:'A', world:'B', players:['B','A','A','A'], lastPlayer:2, recovered:false});
assert.equal(read.currentSlot.activePlayer, 2);
assert.equal(read.currentSlot.ritch, 102);
assert.equal(read.currentSlot.playerRecords[0].wallet, 200);
assert.equal(read.currentSlot.playerName, 'Bp2');
assert.equal(read.currentSlot.townName, 'TownB');
assert.equal(read.currentSlot.lastSaveTimestamp.decoded,'2026-12-04 20:45:13');
assert.equal(read.currentSlot.characterCreateTimestamp.decoded,'2025-01-09');
assert.deepEqual(readPlayerCard(currentSlotBytes(source), 0), {name:'Bp0', shopName:'Bs0'});
assert.deepEqual(Buffer.from(applyEdits(source, []).payload), source);
const noOp = applyEdits(source,[{kind:'ritch',value:102,playerIndex:2}]);
assert.deepEqual(Buffer.from(noOp.payload),source);

const board = Array.from({length: BOARD_COUNT}, () => emptyRecord());
const edits = [
  {kind:'town_name',value:'Mori'}, {kind:'player_name',playerIndex:2,value:'Nao'},
  {kind:'shop_name',playerIndex:0,value:'Cafe'}, {kind:'ritch',playerIndex:2,value:12345},
  {kind:'bank',playerIndex:0,value:6789}, {kind:'wizard_rank',playerIndex:2,value:2},
  {kind:'wizard_level',playerIndex:2,value:18}, {kind:'npc_affinity',npcIndex:37,value:75},
  {kind:'board',records:board}, {kind:'letter',recordOffset:LETTERS_BASE,text:'Hello'},
  {kind:'inventory_slot',playerIndex:0,slotIndex:0,storedValue:0x15c6,quantity:2},
];
const output = applyEdits(source,edits).payload;
const updated = await parseSaveFile(output), u = updated.currentSlot;
assert.equal(updated.editingIssue,null);
assert.equal(u.townName,'Mori'); assert.equal(u.playerName,'Nao');
assert.equal(readPlayerCard(currentSlotBytes(output),0).shopName,'Cafe');
assert.equal(readPlayerCard(currentSlotBytes(output),2).shopName,'Bs2');
assert.equal(u.playerRecords[2].wizardLevel,18); assert.equal(u.playerRecords[2].rankIndex,2);
assert.equal(u.ritch,12345); assert.equal(u.playerRecords[0].bank,6789); assert.equal(u.npcRecords[37].affinity,75);
const item=playerBytes(currentSlotBytes(output),0).subarray(PR_BAG,PR_BAG+6);
assert.deepEqual(Array.from(item),[0xc6,0x15,0xf8,0xf8,8,2]);
assert.equal(u.letterRecords[0].text,'Hello'); assert.equal(u.boardRecords.length,BOARD_COUNT);
const p2=0x100 + PLAYER_BASE + PLAYER_SIZE*2, p0=0x40000+PLAYER_BASE;
agreeExcept(source,output,[[0x40000+HEADER_LEN,0x40000+PLAYER_BASE],[p2,p2+PLAYER_SIZE],[p0,p0+PLAYER_SIZE]]);
for (const v of [physicalBank(output,'B').subarray(HEADER_LEN,PLAYER_BASE),playerBytes(physicalBank(output,'A'),2),playerBytes(physicalBank(output,'B'),0)]) {
  assert.equal(v[0]+256*v[1],checksum(v));
}
assert.deepEqual(source,untouched);
assert.throws(()=>applyEdits(source,[edits[0],{kind:'ritch',playerIndex:1,value:100}]),/empty/);
assert.throws(()=>applyEdits(source,[{kind:'letter',recordOffset:0,text:'oops'}]),/Letter/);
assert.throws(()=>applyEdits(source,[{kind:'npc_affinity',npcIndex:0.5,value:1}]));
assert.throws(()=>applyEdits(source,[{kind:'town_name',value:'x'.repeat(11)}])); assert.deepEqual(source,untouched);

const dsv=new Uint8Array(RAW_SIZE+122);dsv.set(source);dsv.fill(0x5a,RAW_SIZE);
dsv.set(new TextEncoder().encode('|-DESMUME SAVE-|'),dsv.length-16);
assert.equal(detectWrapper(dsv).kind,'dsv');
const rewrapped=rewrapForDownload(output,'dsv',dsv);
assert.deepEqual(rewrapped.subarray(RAW_SIZE),dsv.subarray(RAW_SIZE));assert.equal((await parseSaveFile(rewrapped)).currentSlot.ritch,12345);
assert.equal(suffixFilenameForEdit('test.dsv'),'test_edited.dsv');
assert.throws(()=>rewrapForDownload(output,'dsv',source));
assert.equal(detectWrapper(dsv.subarray(0,dsv.length-1)).kind,'unknown');
const brokenMagic=Buffer.from(source);brokenMagic[0]^=1;
assert.equal((await parseSaveFile(brokenMagic)).currentSlot,null);assert.throws(()=>applyEdits(brokenMagic,edits));
const torn=Buffer.from(source);torn[17]^=1;
assert.equal((await parseSaveFile(torn)).currentSlot,null);assert.throws(()=>applyEdits(torn,edits));
const recovered=Buffer.from(source);physicalBank(recovered,'B')[HEADER_LEN+42]^=1;
const recovery=await parseSaveFile(recovered);
assert.equal(recovery.banks.recovered,true);assert.equal(recovery.banks.header,'B');assert.equal(recovery.banks.world,'A');
assert.equal(recovery.banks.players[2],'B');
const recoveredOut=applyEdits(recovered,[{kind:'ritch',playerIndex:2,value:42}]).payload;
assert.equal((await parseSaveFile(recoveredOut)).currentSlot.ritch,42);
agreeExcept(recovered,recoveredOut,[[0x40000+PLAYER_BASE+2*PLAYER_SIZE,0x40000+PLAYER_BASE+3*PLAYER_SIZE]]);
const badPlayer=Buffer.from(source);
playerBytes(physicalBank(badPlayer,'A'),2)[PR_WALLET]^=1;
const indirect=await parseSaveFile(badPlayer);
assert.deepEqual(indirect.banks,{header:'B', world:'A', players:['B','A','B','A'], lastPlayer:2,recovered:true});
const orphan=Buffer.from(source);
playerBytes(physicalBank(orphan,'B'),0)[PR_WALLET]^=1;
assert.equal((await parseSaveFile(orphan)).currentSlot.playerRecords[0].checksumOk,false);
assert.throws(()=>applyEdits(orphan,[{kind:'ritch',value:1,playerIndex:0}]),/checksum/);
assert.equal((await parseSaveFile(applyEdits(orphan,[{kind:'ritch',value:3,playerIndex:2}]).payload)).currentSlot.ritch,3);
const registration = {
  player_name: { offset: CHAR_RECORD_BASE + CHAR_RECORD_SIZE * 2, max: 10, width: 22 },
  town_name: { offset: 0x47e, max: 10, width: 22 },
  shop_name: { offset: CHAR_RECORD_BASE + CHAR_RECORD_SIZE * 2 + 0x16, max: 24, width: 50 },
};
for (const [kind, {offset,max,width}] of Object.entries(registration)) {
  const fixture = Buffer.from(source);
  const selected = resolveBanks(fixture).world;
  const physical = physicalBank(fixture,selected);
  physical[offset-1] = 0x5a;
  physical[offset+width] = 0xa5;
  fix(physical.subarray(HEADER_LEN,PLAYER_BASE));
  const edit = value => applyEdits(fixture,[{kind,value,playerIndex:2}]).payload;
  const wideCount = kind==='shop_name' ? 12 : 6;
  const mixed = kind==='shop_name' ? 'あ'.repeat(10)+'WWIIII' : 'あ'.repeat(5)+'WII';
  for (const name of ['I'.repeat(max),'A'.repeat(max),'あ'.repeat(wideCount),mixed]) {
    const result = edit(name), actual = currentSlotBytes(result);
    const expected = Buffer.alloc(width);
    Buffer.from(name,'utf16le').copy(expected);
    assert.deepEqual(Buffer.from(actual.subarray(offset,offset+width)),expected);
    assert.equal(actual[offset-1],0x5a);
    assert.equal(actual[offset+width],0xa5);
    assert.deepEqual(resolveBanks(result),resolveBanks(fixture));
    const parsed = await parseSaveFile(result);
    assert.equal(parsed.editingIssue,null);
    assert.equal(kind==='town_name'?parsed.currentSlot.townName:
      readPlayerCard(actual,2)[kind==='player_name'?'name':'shopName'],name);
    const domain = selected==='A' ? 0x100 : 0x40000;
    agreeExcept(fixture,result,[[domain+HEADER_LEN,domain+HEADER_LEN+2],[domain+offset,domain+offset+width]]);
  }
  for (const invalid of ['I'.repeat(max+1),'あ'.repeat(wideCount+1),mixed+'I','A\0B','▼','😀']) {
    assert.throws(()=>edit(invalid),Error);
  }
}
const oldImport = Buffer.from(source);
const loadedWorld = physicalBank(oldImport,resolveBanks(oldImport).world);
text(loadedWorld,0x47e,'界'.repeat(9)); // A storage-valid legacy string wider than the input area.
fix(loadedWorld.subarray(HEADER_LEN,PLAYER_BASE));
const onlyMoney=applyEdits(oldImport,[{kind:'ritch',playerIndex:2,value:42}]).payload;
assert.deepEqual(Buffer.from(currentSlotBytes(onlyMoney).subarray(0x47e,0x494)),Buffer.from(loadedWorld.subarray(0x47e,0x494)));

const erased=Buffer.from(source);erased[16]=erased[17]=0;physicalBank(erased,'B').fill(0xff);

const erasedOut=applyEdits(erased,[{kind:'town_name',value:'A'}]).payload;
assert(physicalBank(erasedOut,'B').every(v=>v===255));
console.log('Core checks passed for mixed generations, blank banks, integrity recovery, individual players, input immutability, transactional edits, and wrapper preservation.');

if (process.argv[2]) {
  const real = fs.readFileSync(process.argv[2]), old = Buffer.from(real), parsed=await parseSaveFile(real);
  assert.equal(parsed.editingIssue,null);assert(parsed.currentSlot);
  const empty=applyEdits(parsed.wrapper.payload,[]).payload;
  assert.deepEqual(Buffer.from(rewrapForDownload(empty,parsed.wrapper.kind,real)),old);
  const idx=parsed.currentSlot.activePlayer;
  const result=applyEdits(parsed.wrapper.payload,[{kind:'ritch',playerIndex:idx,value:54321},{kind:'town_name',value:'Aster'}]);
  const full=rewrapForDownload(result.payload,parsed.wrapper.kind,real);
  const again=await parseSaveFile(full);
  assert.equal(again.currentSlot.ritch,54321);assert.equal(again.currentSlot.townName,'Aster');
  assert.deepEqual(real,old);
  if (process.argv[3]) fs.writeFileSync(process.argv[3],full,{flag:'wx'});
  console.log('Real save verified:', JSON.stringify(parsed.banks), parsed.wrapper.kind);
}
