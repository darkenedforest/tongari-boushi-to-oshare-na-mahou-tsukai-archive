import productRanges from '../../data/shop_product_rules.json';
import rulesData from '../../data/room_placement_rules.json';
import { readInventory, type InventoryContainer } from './inventory';
import { CHAR_RECORD_BASE, CHAR_RECORD_SIZE, OBJECT_LISTS_BASE, OBJECT_LIST_SIZE } from './regions';
import { roomFootprint } from './rooms';
import { readShopListings, type ShopListing } from './shop';

const GOODS = 15;
const MENU = 7;
const OBJECTS = 32;
const OBJECT_SIZE = 9;
const SOURCE_CONTAINERS = ['bag', 'chest', 'raw', 'materials', 'goods'] as const;
const rules = new Map<number, number>();
for (const c of rulesData.categories) {
  for (let i = 0; i < c.rules.length; i++) rules.set(c.first + i, parseInt(c.rules[i], 16));
}

// Distinct, non-sentinel output IDs in the original food recipe book
// ucc/mixed.ofs, member 0: 425 recipes, 115 distinct food objects.
export function isShopFood(id: number): boolean {
  return (
    (id >= 5496 && id <= 5580) ||
    (id >= 5597 && id <= 5621) ||
    (id >= 5638 && id <= 5640) ||
    id === 5644 ||
    id === 5645
  );
}

// ev1217 member 10 calls shop command 357. Overlay 159 rejects special objects
// and flagged variants, then tests bit 15 of the retail sale record's second
// halfword. These ranges also require a known one-cell bag item. The mask is
// expressed in the 24-bit attribute field, in the cartridge's byte order.
const counterRules = new Map<number, number>();
for (const [first, last, mask] of productRanges) {
  for (let id = first; id <= last; id++) counterRules.set(id, mask);
}
export function canSellOnCounter(token: readonly number[]): boolean {
  if (token.length !== 5 || !token.every((n) => Number.isInteger(n) && n >= 0 && n <= 255)) return false;
  const mask = counterRules.get(token[0] | (token[1] << 8));
  return mask !== undefined && !((token[2] | (token[3] << 8) | (token[4] << 16)) & mask);
}

export type ShopOrigin =
  | { kind: 'listing'; index: number }
  | { kind: 'inventory'; container: InventoryContainer; index: number }
  | { kind: 'recipe'; index: number }
  | { kind: 'product'; index: number };

export type ShopDestination =
  | { kind: 'display'; index: number }
  | { kind: 'countertop'; x: number; y: number }
  | { kind: 'menu'; index: number };

export interface ShopSource {
  origin: ShopOrigin;
  token: number[];
  price: number;
  quantity: number;
  label: 'listing' | 'copy' | 'recipe' | 'product';
  recipe: boolean;
}

const catalog: ShopSource[] = Array.from(counterRules.keys(), (id) => {
  const recipe = isShopFood(id);
  const kind = recipe ? 'recipe' : 'product';
  return {
    origin: { kind, index: id },
    token: [id & 255, id >>> 8, 0, 0, 0],
    quantity: 1,
    price: 100,
    label: kind,
    recipe,
  };
});

export interface ShopDisplay extends ShopListing {
  object: number;
  x: number;
  y: number;
  direction: number;
  layer: number;
}

export interface ShopBoard {
  player: number;
  set: number;
  displays: ShopDisplay[];
  menu: Array<ShopListing | null>;
  openCounters: Array<{ x: number; y: number; support: number }>;
  sources: ShopSource[];
  active: boolean;
  stamp: string;
}

export interface ShopTransferEdit {
  kind: 'shop_transfer';
  playerIndex: number;
  setIndex: number;
  source: ShopOrigin;
  destination: ShopDestination;
  copy: boolean;
  expected: string;
  expectedToken: number[];
  expectedQuantity: number;
}

const hex = (bytes: Uint8Array) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
const word = (bytes: Uint8Array, at: number) => bytes[at] | (bytes[at + 1] << 8);
const card = (player: number) => CHAR_RECORD_BASE + player * CHAR_RECORD_SIZE;
const records = (player: number, set: number) => card(player) + 0xa8 + set * 0x108;
const menus = (player: number, set: number) => card(player) + 0x60 + set * 35;
const objects = (player: number, set: number) =>
  OBJECT_LISTS_BASE + ((set === 0 ? 28 : 39) + player) * OBJECT_LIST_SIZE;
const coordinates = (x: number, y: number) => x + ',' + y;
const equalToken = (a: number[], b: number[]) => a.length === b.length && a.every((v, i) => v === b[i]);

function validMenuRow(bytes: Uint8Array, player: number, set: number, index: number): boolean {
  const at = records(player, set) + (GOODS + index) * 12;
  return (bytes[at + 10] & 2) !== 0 && bytes[at + 9] === index;
}

function freeDisplay(bytes: Uint8Array, board: ShopBoard): number {
  for (let i = 0; i < GOODS; i++) {
    const at = records(board.player, board.set) + 12 * i;
    if (bytes[at + 9] === 255 && !(bytes[at + 10] & ~4) && bytes.subarray(at, at + 9).every((v) => v === 0))
      return i;
  }
  return -1;
}

function freeObject(bytes: Uint8Array, board: ShopBoard): number {
  const base = objects(board.player, board.set);
  const ledger = records(board.player, board.set);
  const linked = new Set(Array.from({ length: GOODS }, (_, i) => bytes[ledger + i * 12 + 9]));
  for (let i = 0; i < OBJECTS; i++) {
    if (linked.has(i)) continue;
    const at = base + i * OBJECT_SIZE;
    if (bytes.subarray(at, at + 5).every((v) => v === 255)) return i;
  }
  return -1;
}

export function readShopBoard(bytes: Uint8Array, player: number, set: number): ShopBoard {
  if (!Number.isInteger(player) || player < 0 || player > 3 || (set !== 0 && set !== 1))
    throw new Error('Choose one of this player’s shops.');
  const board: ShopBoard = {
    player,
    set,
    displays: [],
    menu: Array(MENU).fill(null),
    openCounters: [],
    sources: [],
    active: false,
    stamp: '',
  };
  const base = objects(player, set),
    ledger = records(player, set),
    packed = menus(player, set);
  if (!(bytes[6] & (1 << player)) || bytes.length < ledger + 264 || bytes.length < base + OBJECT_LIST_SIZE)
    return board;
  const saleObjects = new Set<number>();
  const entries = readShopListings(bytes, player).filter((l) => l.setIndex === set);
  for (const l of entries) {
    if (l.counter) board.menu[l.slotIndex - GOODS] = l;
    else {
      const ref = bytes[ledger + l.slotIndex * 12 + 9];
      const o = base + ref * OBJECT_SIZE;
      saleObjects.add(ref);
      board.displays.push({
        ...l,
        object: ref,
        x: bytes[o + 5],
        y: bytes[o + 6],
        direction: bytes[o + 7],
        layer: bytes[o + 2] & 1,
      });
    }
    board.sources.push({
      origin: { kind: 'listing', index: l.slotIndex },
      token: l.token,
      price: l.price,
      quantity: l.quantity,
      label: 'listing',
      recipe: l.counter || isShopFood(l.itemStored),
    });
  }
  board.displays.sort((a, b) => a.y - b.y || a.x - b.x || a.slotIndex - b.slotIndex);
  const supports = new Map<string, { x: number; y: number; support: number }>();
  const blocked = new Set<string>();
  let unknownShape = false;
  for (let i = 0; i < OBJECTS; i++) {
    const at = base + i * OBJECT_SIZE,
      id = word(bytes, at);
    if (!id || id >= 0xfffe) continue;
    const rule = rules.get(id),
      x = bytes[at + 5],
      y = bytes[at + 6],
      dir = bytes[at + 7],
      layer = bytes[at + 2] & 1;
    if (rule === undefined || dir > 3) {
      unknownShape = true;
      continue;
    }
    const cells = roomFootprint(id, x, y, dir);
    const type = rule & 3;
    for (const p of cells) {
      const key = coordinates(p.x, p.y);
      if (!layer && !saleObjects.has(i) && (type === 1 || type === 2)) {
        if (supports.has(key)) blocked.add(key);
        supports.set(key, { x: p.x, y: p.y, support: id });
      } else blocked.add(key);
    }
  }
  // A new shop has a retail-initialized fixed slot array plus real shop
  // furniture. A blank future shop should not gain invisible listings.
  board.active =
    entries.length > 0 || (set === 0 && supports.size > 0 && validMenuRow(bytes, player, set, 0));
  if (!board.active) return board;
  if (!unknownShape)
    board.openCounters = [...supports.entries()]
      .filter(([key, p]) => !blocked.has(key) && p.x >= 1 && p.x <= 8 && p.y >= 1 && p.y <= 8)
      .map(([, p]) => p)
      .sort((a, b) => a.y - b.y || a.x - b.x);
  for (const container of SOURCE_CONTAINERS) {
    for (const item of readInventory(bytes, player, container)) {
      const id = item.storedValue;
      if (!id || !item.quantity) continue;
      const token = [id & 255, id >>> 8, ...item.metadata];
      if (!canSellOnCounter(token)) continue;
      board.sources.push({
        origin: { kind: 'inventory', container, index: item.slotIndex },
        token,
        quantity: 1,
        price: 100,
        label: 'copy',
        recipe: isShopFood(id),
      });
    }
  }
  board.sources.push(...catalog);
  board.stamp =
    hex(bytes.subarray(base, base + OBJECT_LIST_SIZE)) +
    hex(bytes.subarray(ledger, ledger + 264)) +
    hex(bytes.subarray(packed, packed + 35));
  return board;
}

function sourceAt(board: ShopBoard, origin: ShopOrigin): ShopSource | undefined {
  return board.sources.find(
    (s) =>
      s.origin.kind === origin.kind &&
      s.origin.index === origin.index &&
      (s.origin.kind !== 'inventory' ||
        (origin.kind === 'inventory' && s.origin.container === origin.container)),
  );
}

function portable(token: number[]): boolean {
  const id = token[0] | (token[1] << 8);
  // Single-cell merchandise, excluding supporting furniture and mannequins.
  return rules.get(id) === 0 && canSellOnCounter(token);
}

function footprintKey(l: ShopDisplay): string {
  return roomFootprint(l.itemStored, 0, 0, l.direction)
    .map((p) => coordinates(p.x, p.y))
    .sort()
    .join(';');
}

function restockProblem(source: ShopSource, existing: ShopListing): string | null {
  const fromDisplay = source.origin.kind === 'listing' && source.origin.index < GOODS;
  if (
    !source.token.every((v, i) => {
      const sourceByte = i === 2 && fromDisplay ? v & 0xfc : v;
      const destByte = i === 2 && !existing.counter ? existing.token[i] & 0xfc : existing.token[i];
      return sourceByte === destByte;
    })
  )
    return 'Choose an empty space or restock the same item and variation.';
  if (!source.quantity || source.quantity + existing.quantity > 99)
    return 'The stock must total between 1 and 99.';
  return null;
}

export function shopDropProblem(
  bytes: Uint8Array,
  board: ShopBoard,
  origin: ShopOrigin,
  target: ShopDestination,
  copy: boolean,
): string | null {
  const source = sourceAt(board, origin);
  if (!source || !board.active) return 'Choose a product from this shop or its storage.';
  if (copy && (source.price > 999900 || source.quantity > 99))
    return 'Adjust the listing’s price or stock before copying it.';
  if (!copy && origin.kind !== 'listing') return 'Storage items can be copied onto the counter.';
  const from = origin.kind === 'listing' ? origin.index : -1;
  if (target.kind === 'menu') {
    const i = target.index;
    if (!Number.isInteger(i) || i < 0 || i >= MENU || !validMenuRow(bytes, board.player, board.set, i))
      return 'This menu slot has not been initialized by the game.';
    if (!source.recipe) return 'Choose a prepared dish for the menu.';
    if (!copy && from < GOODS) return 'Choose Copy to put a displayed dish on the menu.';
    if (copy && board.menu[i]) return restockProblem(source, board.menu[i]!);
    if (from === GOODS + i) return 'Choose another menu slot.';
    const targetToken = menus(board.player, board.set) + i * 5;
    const raw = bytes.subarray(targetToken, targetToken + 5);
    if (!board.menu[i] && !raw.every((v) => v === 255) && !raw.every((v) => v === 0))
      return 'The game has reserved this menu slot.';
    if (!board.menu[i]) {
      const at = records(board.player, board.set) + (GOODS + i) * 12;
      if (word(bytes, at + 6) || bytes.subarray(at, at + 4).some((v) => v !== 0))
        return 'Collect this slot’s sales before using it.';
    }
    return null;
  }
  if (target.kind === 'display') {
    const a = board.displays.find((l) => l.slotIndex === from),
      b = board.displays.find((l) => l.slotIndex === target.index);
    if (copy && b) return restockProblem(source, b);
    if (!a || !b) return 'Choose a displayed product to move.';
    if (a.object === b.object && a.slotIndex !== b.slotIndex)
      return 'These listings reference the same placed object.';
    if (a === b) return 'Choose another display position.';
    if (
      a.layer !== b.layer ||
      !rules.has(a.itemStored) ||
      rules.get(a.itemStored) !== rules.get(b.itemStored) ||
      a.direction > 3 ||
      b.direction > 3 ||
      footprintKey(a) !== footprintKey(b)
    )
      return 'These products need different display spaces.';
    return null;
  }
  if (target.kind !== 'countertop' || !board.openCounters.some((p) => p.x === target.x && p.y === target.y))
    return 'Choose an open space on a shop counter.';
  if (!portable(source.token)) return 'This item needs a different display surface.';
  if (!copy && (from < 0 || from >= GOODS)) return 'Choose Copy to put a menu item on display.';
  if (copy && (freeDisplay(bytes, board) < 0 || freeObject(bytes, board) < 0))
    return 'The shop has no free display listing or object slot.';
  return null;
}

export function makeShopTransfer(
  bytes: Uint8Array,
  board: ShopBoard,
  source: ShopSource,
  destination: ShopDestination,
  copy: boolean,
): ShopTransferEdit {
  const issue = shopDropProblem(bytes, board, source.origin, destination, copy);
  if (issue) throw new Error(issue);
  return {
    kind: 'shop_transfer',
    playerIndex: board.player,
    setIndex: board.set,
    source: source.origin,
    destination,
    copy,
    expected: board.stamp,
    expectedToken: [...source.token],
    expectedQuantity: source.quantity,
  };
}

export function applyShopTransfer(bytes: Uint8Array, edit: ShopTransferEdit): void {
  const board = readShopBoard(bytes, edit.playerIndex, edit.setIndex);
  const source = sourceAt(board, edit.source);
  if (
    typeof edit.copy !== 'boolean' ||
    !source ||
    !board.stamp ||
    edit.expected !== board.stamp ||
    source.quantity !== edit.expectedQuantity ||
    !Array.isArray(edit.expectedToken) ||
    !equalToken(source.token, edit.expectedToken)
  )
    throw new Error('The shop changed. Select the product again.');
  const target = edit.destination;
  const issue = shopDropProblem(bytes, board, source.origin, target, edit.copy);
  if (issue) throw new Error(issue);
  const base = objects(board.player, board.set),
    ledger = records(board.player, board.set),
    packed = menus(board.player, board.set);
  const from = edit.source.kind === 'listing' ? edit.source.index : -1;
  const occupied =
    target.kind === 'menu'
      ? board.menu[target.index]
      : target.kind === 'display'
        ? board.displays.find((l) => l.slotIndex === target.index)
        : null;
  if (edit.copy && occupied) {
    bytes[ledger + occupied.slotIndex * 12 + 8] += source.quantity;
    return;
  }
  if (target.kind === 'menu') {
    const index = target.index,
      dest = ledger + (GOODS + index) * 12,
      tokenAt = packed + index * 5;
    if (edit.copy) {
      bytes.set(source.token, tokenAt);
      if (from >= 0 && from < GOODS) bytes[tokenAt + 2] &= 0xfc; // remove the two placement flags
      const price = source.price / 100;
      bytes[dest + 4] = price & 255;
      bytes[dest + 5] = price >>> 8;
      bytes[dest + 8] = source.quantity;
      bytes[dest + 10] |= 4; // retail registration marker
    } else {
      const src = ledger + from * 12,
        srcToken = packed + (from - GOODS) * 5;
      const destinationRecord = bytes.slice(dest, dest + 12),
        sourceRecord = bytes.slice(src, src + 12);
      // Slot references always equal their position in the seven-token array.
      sourceRecord[9] = index;
      destinationRecord[9] = from - GOODS;
      const old = bytes.slice(tokenAt, tokenAt + 5);
      bytes.set(source.token, tokenAt);
      if (board.menu[index]) bytes.set(old, srcToken);
      else bytes.fill(255, srcToken, srcToken + 5);
      bytes.set(sourceRecord, dest);
      bytes.set(destinationRecord, src);
    }
    return;
  }
  const original = board.displays.find((l) => l.slotIndex === from);
  if (target.kind === 'display') {
    const other = board.displays.find((l) => l.slotIndex === target.index)!;
    const at = base + original!.object * OBJECT_SIZE,
      to = base + other.object * OBJECT_SIZE;
    bytes[at + 5] = other.x;
    bytes[at + 6] = other.y;
    bytes[to + 5] = original!.x;
    bytes[to + 6] = original!.y;
    return;
  }
  if (!edit.copy) {
    const at = base + original!.object * OBJECT_SIZE;
    bytes[at + 2] |= 1;
    bytes[at + 5] = target.x;
    bytes[at + 6] = target.y;
    return;
  }
  const ref = freeObject(bytes, board),
    which = freeDisplay(bytes, board);
  const dest = ledger + which * 12,
    at = base + ref * OBJECT_SIZE;
  bytes.set(source.token, at);
  bytes[at + 2] |= 3;
  bytes[at + 5] = target.x;
  bytes[at + 6] = target.y;
  bytes[at + 7] = 0;
  bytes[at + 8] = 0;
  const price = source.price / 100;
  bytes[dest + 4] = price & 255;
  bytes[dest + 5] = price >>> 8;
  bytes[dest + 8] = source.quantity;
  bytes[dest + 9] = ref;
  bytes[dest + 10] |= 4;
}
