// Optional args: private DSV/SAV fixture and a new output path for emulator QA.
// Bundle with esbuild --bundle --platform=node --format=esm.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  readShopBoard,
  makeShopTransfer,
  applyShopTransfer,
  isShopFood,
  canSellOnCounter,
} from '../src/lib/savefile/shopTransfers';
import { resolveBanks, currentSlotBytes, physicalBank, PLAYER_BASE } from '../src/lib/savefile/banks';
import { applyEdits } from '../src/lib/savefile/editor';
const source = (b, kind, index) =>
  b.sources.find((s) => s.origin.kind === kind && s.origin.index === index);
const world = new Uint8Array(0x3ff00);
world[6] = 15;
const nfood = Array.from({ length: 6000 }, (_, i) => i).filter(isShopFood);
assert.equal(nfood.length, 115);
assert.ok(canSellOnCounter([136, 3, 0, 0, 0])); // Ruby
assert.ok(canSellOnCounter([198, 21, 248, 248, 8])); // prepared Mince Cutlet
assert.ok(!canSellOnCounter([1, 0, 0, 0, 0])); // rejected by the native selling flag
assert.ok(!canSellOnCounter([0x06, 0x16, 0, 0, 0])); // special food excluded by the shop
assert.ok(!canSellOnCounter([0xb6, 0x03, 0, 0, 2])); // restricted quality on a saleable base item
assert.ok(canSellOnCounter([0xb6, 0x03, 0, 0, 0]));
for (let player = 0; player < 4; player++)
  for (let set = 0; set < 2; set++) {
    const ledger = 0x1149c + 0x438 * player + 168 + 264 * set;
    const packed = 0x1149c + 0x438 * player + 96 + 35 * set;
    const floor = 0x9ab0 + 292 * ((set ? 39 : 28) + player);
    world.fill(255, packed, packed + 35);
    for (let i = 0; i < 22; i++) {
      world[ledger + 12 * i + 9] = i < 15 ? 255 : i - 15;
      world[ledger + 12 * i + 10] = i < 15 ? 0 : 2;
    }
    for (let i = 0; i < 32; i++) world.fill(255, floor + 9 * i, floor + 9 * i + 5);
    // Two items for sale, distinct raw instances, pre-existing revenue and units sold.
    world.set([198, 21, 251, 248, 8, 3, 3, 0, 91], floor);
    world.set([136, 3, 3, 0, 0, 4, 3, 1, 17], floor + 9);
    world.set([9, 0, 0, 0, 3, 0, 2, 0, 35, 0, 4, 90], ledger);
    world.set([49, 0, 0, 0, 30, 0, 7, 0, 11, 1, 4, 121], ledger + 12);
    // A supported surface with unoccupied space.
    world.set([0x00, 0x0c, 0, 0, 0, 6, 6, 0, 0], floor + 18);
    world.set([198, 21, 248, 248, 8], packed);
    world.set([188, 0, 0, 0, 6, 0, 2, 0, 7, 0, 6, 144], ledger + 15 * 12);
    world.set([113, 0, 0, 0, 0, 0, 0, 0, 0, 5, 2, 0], ledger + 20 * 12); // unsettled empty slot
  }
for (let player = 0; player < 4; player++)
  for (let set = 0; set < 2; set++) {
    const b = world.slice(),
      read = () => readShopBoard(b, player, set),
      before = read();
    const card = 0x1149c + player * 0x438,
      ledger = card + 168 + set * 264,
      floor = 0x9ab0 + 292 * ((set ? 39 : 28) + player),
      packed = card + 96 + set * 35;
    assert.equal(before.displays.length, 2);
    assert.equal(before.menu.filter(Boolean).length, 1);
    assert.equal(before.sources.filter((s) => s.label === 'recipe').length, 110);
    assert.equal(before.sources.filter((s) => s.label === 'recipe' || s.label === 'product').length, 1773);
    const act = (kind, id, target, copy) => {
      const current = read();
      const s = source(current, kind, id);
      assert.ok(s);
      const edit = makeShopTransfer(b, current, s, target, copy);
      applyShopTransfer(b, edit);
      return edit;
    };
    const old = b.slice();
    const swap = act('listing', 0, { kind: 'display', index: 1 }, false);
    const exp = old.slice();
    exp[floor + 5] = 4;
    exp[floor + 9 + 5] = 3;
    assert.deepEqual(b, exp);
    assert.throws(() => applyShopTransfer(b, swap), /changed/);
    assert.throws(() => act('listing', 1, { kind: 'menu', index: 2 }, true), /prepared dish/);
    const beforeStock = read().menu[0].quantity;
    act('listing', 0, { kind: 'menu', index: 0 }, true);
    assert.equal(read().menu[0].quantity, beforeStock + 35);
    assert.throws(() => act('recipe', 5496, { kind: 'menu', index: 0 }, true), /same item/);
    assert.equal(read().menu[0].price, 600);
    assert.throws(() => act('listing', 0, { kind: 'menu', index: 5 }, true), /sales/);
    const dish = source(read(), 'listing', 15);
    const origFoodRow = b.slice(ledger + 15 * 12, ledger + 16 * 12);
    act('listing', 15, { kind: 'menu', index: 3 }, false);
    assert.equal(read().menu[0], null);
    assert.deepEqual(read().menu[3].token, dish.token);
    const movedRow = b.slice(ledger + 18 * 12, ledger + 19 * 12);
    movedRow[9] = 0;
    assert.deepEqual(movedRow, origFoodRow);
    assert.deepEqual(Array.from(b.subarray(packed, packed + 5)), [255, 255, 255, 255, 255]);
    act('listing', 0, { kind: 'menu', index: 0 }, true);
    assert.deepEqual(read().menu[0].token, [198, 21, 248, 248, 8]);
    assert.equal(read().menu[0].quantity, 35);
    const terms = [read().menu[0].quantity, read().menu[3].quantity];
    act('listing', 15, { kind: 'menu', index: 3 }, false);
    assert.deepEqual([read().menu[0].quantity, read().menu[3].quantity], terms.reverse());
    act('recipe', 5496, { kind: 'menu', index: 1 }, true);
    assert.deepEqual(read().menu[1].token, [120, 21, 0, 0, 0]);
    assert.equal(read().menu[1].price, 100);
    const current = read();
    const pad = current.openCounters[0];
    assert.ok(pad);
    const beforeObjects = b.slice(floor, floor + 292);
    const beforeLedger = b.slice(ledger, ledger + 264);
    act('listing', 0, { kind: 'countertop', x: pad.x, y: pad.y }, true);
    const updated = read();
    assert.equal(updated.displays.length, 3);
    const added = updated.displays.find((l) => l.slotIndex === 2);
    assert.deepEqual(added.token, [198, 21, 251, 248, 8]);
    assert.deepEqual([added.price, added.quantity, added.x, added.y], [300, 35, pad.x, pad.y]);
    for (let i = 0; i < 32; i++)
      if (i !== added.object)
        assert.deepEqual(
          b.slice(floor + 9 * i, floor + 9 * (i + 1)),
          beforeObjects.slice(9 * i, 9 * (i + 1)),
        );
    assert.deepEqual(b.slice(ledger, ledger + 24), beforeLedger.slice(0, 24));
    assert.throws(() => act('listing', 0, { kind: 'countertop', x: pad.x, y: pad.y }, true), /open space/);
    const occupied = new Set([...Array(292).keys()].map((i) => i + floor));
    for (let i = 0; i < 264; i++) occupied.add(ledger + i);
    for (let i = 0; i < 35; i++) occupied.add(packed + i);
    assert.ok(b.every((v, i) => occupied.has(i) || v === world[i]));
  }
if (process.argv[2]) {
  const original = new Uint8Array(fs.readFileSync(process.argv[2]));
  const banks = resolveBanks(original);
  let buffer = original;
  const links = [];
  function apply(origin, target, copy) {
    const logical = currentSlotBytes(buffer),
      shop = readShopBoard(logical, 0, 0),
      item = source(shop, origin.kind, origin.index);
    assert.ok(item);
    const operation = makeShopTransfer(logical, shop, item, target, copy);
    links.push(operation);
    buffer = applyEdits(buffer, [operation]).payload;
  }
  const shop = readShopBoard(currentSlotBytes(buffer), 0, 0);
  assert.ok(shop.displays.length > 1 && shop.menu[0] && shop.openCounters.length);
  apply(
    { kind: 'listing', index: shop.displays[0].slotIndex },
    { kind: 'display', index: shop.displays[1].slotIndex },
    false,
  );
  apply({ kind: 'listing', index: 15 }, { kind: 'menu', index: 3 }, false);
  apply({ kind: 'recipe', index: 5496 }, { kind: 'menu', index: 0 }, true);
  const pad = shop.openCounters[0];
  apply(
    { kind: 'listing', index: shop.displays[0].slotIndex },
    { kind: 'countertop', x: pad.x, y: pad.y },
    true,
  );
  assert.deepEqual(applyEdits(original, links).payload, buffer);
  assert.deepEqual(resolveBanks(buffer), banks);
  assert.deepEqual(
    physicalBank(buffer, banks.world === 'A' ? 'B' : 'A'),
    physicalBank(original, banks.world === 'A' ? 'B' : 'A'),
  );
  assert.deepEqual(
    physicalBank(buffer, banks.world).subarray(PLAYER_BASE),
    physicalBank(original, banks.world).subarray(PLAYER_BASE),
  );
  if (process.argv[3]) fs.writeFileSync(process.argv[3], buffer, { flag: 'wx' });
}
console.log('Shop counter and menu transfers passed.');
