// Bundle with esbuild --platform=node --format=esm.
// An optional private save and output path exercise the real banked export.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { applyShopEdit, readShopListings } from '../src/lib/savefile/shop';
import { currentSlotBytes, physicalBank, resolveBanks, PLAYER_BASE } from '../src/lib/savefile/banks';
import { applyEdits } from '../src/lib/savefile/editor';

const bytes = new Uint8Array(0x3ff00);
bytes[6] = 15;
const word = (b, off, v) => { b[off] = v & 255; b[off+1] = v >>> 8; };
for (let player = 0; player < 4; player++) {
  const card = 0x1149c + player*0x438;
  for (let set = 0; set < 2; set++) {
    const start = card + 0xa8 + set*0x108;
    for (let i = 0; i < 22; i++) {
      bytes[start+i*12+9] = i < 15 ? 255 : i-15;
      bytes[start+i*12+10] = i < 15 ? 0 : 2;
    }
    // One genuine menu token and one placed item, with adjacent fields occupied.
    const token = card + 0x60 + set*35;
    bytes.fill(255,token,token+35);
    bytes.set([198,21,248,248,8],token);
    const food = start + 15*12;
    bytes.set([123,2,0,0,3,0,14,0,35,0,6,83],food);
    const display = 0x9ab0 + ((set ? 39 : 28)+player)*0x124 + 9*9;
    bytes.set([136,3,2,0,0,8,8,3,0],display);
    bytes.set([17,0,0,0,30,0,3,0,11,9,4,231],start);
    // Ignore an empty external object and an incorrectly flagged menu slot.
    bytes[start+12+9] = 2;
    bytes[start+16*12+10] = 1;
  }
}

for (let p = 0; p < 4; p++) {
  const copy = bytes.slice();
  const rows = readShopListings(copy,p);
  assert.deepEqual(rows.map(r => [r.setIndex,r.slotIndex,r.itemStored,r.price,r.quantity]),
    [[0,0,904,3000,11],[0,15,5574,300,35],[1,0,904,3000,11],[1,15,5574,300,35]]);
  for (const r of rows) {
    const e = {kind:'shop_listing',...r,price:700,quantity:7};
    const before = copy.slice();
    applyShopEdit(copy,e);
    const off = 0x1149c+p*0x438+0xa8+r.setIndex*0x108+r.slotIndex*12;
    const expected = before.slice();
    word(expected,off+4,7); expected[off+8]=7;
    assert.deepEqual(copy,expected);
    assert.throws(() => applyShopEdit(copy,{...e,price:701}));
    assert.throws(() => applyShopEdit(copy,{...e,price:1000000}));
    assert.throws(() => applyShopEdit(copy,{...e,quantity:100}));
    assert.throws(() => applyShopEdit(copy,{...e,quantity:NaN}));
    assert.throws(() => applyShopEdit(copy,{...e,itemStored:100}));
    assert.throws(() => applyShopEdit(copy,{...e,setIndex:2}));
    assert.throws(() => applyShopEdit(copy,{...e,slotIndex:22}));
    assert.deepEqual(copy,expected);
    if (r.counter) {
      applyShopEdit(copy,{...e,action:'remove_menu_item'});
      expected.fill(255,0x1149c+p*0x438+0x60+r.setIndex*35,0x1149c+p*0x438+0x65+r.setIndex*35);
      word(expected,off+4,0); expected[off+8]=0;
      assert.deepEqual(copy,expected);
      assert.throws(() => applyShopEdit(copy,e));
    } else {
      assert.throws(() => applyShopEdit(copy,{...e,action:'remove_menu_item'}));
    }
  }
}
assert.deepEqual(readShopListings(bytes,-1),[]);
const noPlayer = bytes.slice(); noPlayer[6]=0;
assert.deepEqual(readShopListings(noPlayer,0),[]);
assert.throws(() => applyShopEdit(noPlayer,{...readShopListings(bytes,0)[0],kind:'shop_listing',price:400,quantity:1}));

if (process.argv[2]) {
  const original = new Uint8Array(fs.readFileSync(process.argv[2]));
  const banks = resolveBanks(original);
  const listing = readShopListings(currentSlotBytes(original,banks),banks.lastPlayer)[0];
  assert.ok(listing,'Supply a registered shop with a listed item.');
  const {payload} = applyEdits(original,[{...listing,kind:'shop_listing',price:700,quantity:7}]);
  assert.deepEqual(resolveBanks(payload),banks);
  const updated = readShopListings(currentSlotBytes(payload),banks.lastPlayer)[0];
  assert.equal(updated.price,700); assert.equal(updated.quantity,7);
  assert.deepEqual(updated.token,listing.token);
  const other = banks.world === 'A' ? 'B' : 'A';
  assert.deepEqual(physicalBank(payload,other),physicalBank(original,other));
  assert.deepEqual(physicalBank(payload,banks.world).subarray(PLAYER_BASE),physicalBank(original,banks.world).subarray(PLAYER_BASE));
  if (process.argv[3]) fs.writeFileSync(process.argv[3],payload,{flag:'wx'});
}
console.log('Registered shop tests passed.');
