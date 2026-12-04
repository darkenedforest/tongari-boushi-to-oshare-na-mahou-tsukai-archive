/** The DS player bag, bedroom chest, and shop stockroom all store a five-byte
 * item instance followed by a one-byte stack count. The three middle bytes
 * carry attributes such as a prepared meal's quality and appearance. */
import nativeRules from '../../data/inventory_rules.json';
import { PLAYER_RECORD_BASE, PLAYER_RECORD_COUNT, PLAYER_RECORD_SIZE, PR_BAG } from './regions';

export const INVENTORY_CAPACITIES = { bag: 15, chest: 30, dustbox: 30, raw: 60, materials: 60, goods: 60 } as const;
export type InventoryContainer = keyof typeof INVENTORY_CAPACITIES;
export type StorageContainer = Exclude<InventoryContainer, 'bag' | 'dustbox'>;
const OFFSETS = { bag: 0, chest: 0x5a, raw: 0x10e, materials: 0x276, goods: 0x3de };
const STOCKROOM_TABS = ['raw', 'materials', 'goods'] as const;
const RECORD_SIZE = 6;
const TOWN_DUSTBOX = 0x10652;

export interface InventoryRecord {
  slotIndex: number;
  storedValue: number | null;
  metadata: [number, number, number];
  quantity: number;
}

interface InventoryWrite {
  slotIndex: number;
  storedValue: number | null;
  quantity: number;
  playerIndex?: number;
}

export type InventoryEdit = InventoryWrite & (
  { kind: 'inventory_slot' } | { kind: 'storage_slot'; container: StorageContainer } | { kind: 'dustbox_slot'; playerIndex?: never }
);

/** Native wand grades are encoded in the stored ID. Keep that ID when
 * saving and use the base item number for its label and icon. */
export function inventoryCatalogValue(value: number): number {
  return value >= 60000 && value <= 60311 ? 1460 + (60311 - value) % 12 : value;
}

function ruleFor(value: number): number | null {
  if (!Number.isInteger(value) || value < 0 || value >= 0xfffe) return null;
  value = inventoryCatalogValue(value);
  const runs = nativeRules.rules;
  let low = 0;
  let high = runs.length - 1;
  while (low <= high) {
    const mid = (low + high) >>> 1;
    const [first, last, flags] = runs[mid];
    if (value < first) high = mid - 1;
    else if (value > last) low = mid + 1;
    else return flags;
  }
  return null;
}

/** Native storage group. A null result means this item has no stockroom tab. */
export function stockroomTab(value: number): StorageContainer | null {
  const flags = ruleFor(value);
  return flags === null ? null : STOCKROOM_TABS[flags & 3] ?? null;
}

/** Number of identical native instances allowed in this slot. When an existing
 * item is edited pass its metadata, including the cooked-item variation byte. */
export function inventoryItemLimit(value: number, container: InventoryContainer, metadata?: ArrayLike<number>): number {
  const flags = ruleFor(value);
  if (flags === null || !Object.hasOwn(INVENTORY_CAPACITIES, container)) return 0;
  if (container === 'bag' && !(flags & 4)) return 0;
  // Floor-only scenery and the growing-tree forms aren't new inventory items.
  // An existing unusual record can still have its verified quantity repaired.
  if (metadata === undefined && !(flags & 32)) return 0;
  if ((container === 'chest' || container === 'dustbox') && metadata === undefined && !(flags & 64)) return 0;
  // The shared bin turns this field token into its carried form when acquired.
  if (container === 'dustbox' && value === 660 && metadata === undefined) return 0;
  if (container !== 'bag' && container !== 'chest' && container !== 'dustbox' && STOCKROOM_TABS[flags & 3] !== container) return 0;
  if ((flags & 8) || ((flags & 16) && ((metadata?.[2] ?? 0) & 0x0e))) return 1;
  return 9;
}

function playerBase(slot: Uint8Array, playerIndex: number): number {
  if (!Number.isInteger(playerIndex) || playerIndex < 0 || playerIndex >= PLAYER_RECORD_COUNT) {
    throw new Error('Unknown player record.');
  }
  const base = PLAYER_RECORD_BASE + playerIndex * PLAYER_RECORD_SIZE;
  if (base + PLAYER_RECORD_SIZE > slot.length) throw new Error('Player record is truncated.');
  return base;
}

function containerStart(slot: Uint8Array, playerIndex: number, container: InventoryContainer): number {
  if (container === 'dustbox') {
    if (TOWN_DUSTBOX + INVENTORY_CAPACITIES.dustbox * RECORD_SIZE > slot.length) throw new Error('Town record is truncated.');
    return TOWN_DUSTBOX;
  }
  if (!Object.hasOwn(OFFSETS, container)) throw new Error('Unknown item container.');
  return playerBase(slot, playerIndex) + PR_BAG + OFFSETS[container];
}

function emptyToken(slot: Uint8Array, at: number): boolean {
  for (let i = 0; i < 5; i++) if (slot[at + i] !== 0xff) return false;
  return true;
}

function clearRecord(slot: Uint8Array, at: number): void {
  slot.fill(0xff, at, at + 5);
  slot[at + 5] = 0;
}

export function readInventory(slot: Uint8Array, playerIndex: number, container: InventoryContainer): InventoryRecord[] {
  const start = containerStart(slot, playerIndex, container);
  return Array.from({ length: INVENTORY_CAPACITIES[container] }, (_, slotIndex) => {
    const at = start + RECORD_SIZE * slotIndex;
    return {
      slotIndex, storedValue: emptyToken(slot, at) ? null : slot[at] | (slot[at + 1] << 8),
      metadata: [slot[at + 2], slot[at + 3], slot[at + 4]], quantity: slot[at + 5],
    };
  });
}

/** The game's ordinary acquisition sets this player's catalogue bit for 20
 * item categories. Discarding an item never reverses that discovery. */
function recordAcquisition(slot: Uint8Array, player: number, value: number): void {
  let bit = 0;
  for (const [first, count] of nativeRules.acquiredCategories) {
    const within = value - first;
    if (within >= 0 && within < count) {
      bit += within;
      slot[player + 0xa8 + (bit >>> 3)] |= 1 << (bit & 7);
      return;
    }
    bit += count;
  }
}

export function inventoryPlayer(edit: InventoryEdit): number | null {
  return edit.kind === 'dustbox_slot' ? null : edit.playerIndex ?? 0;
}

export function applyInventoryEdit(slot: Uint8Array, edit: InventoryEdit): void {
  if (edit.kind === 'storage_slot' && !['chest', 'raw', 'materials', 'goods'].includes(edit.container)) {
    throw new Error('Unknown personal storage container.');
  }
  const playerIndex = inventoryPlayer(edit);
  const container = edit.kind === 'storage_slot' ? edit.container : edit.kind === 'dustbox_slot' ? 'dustbox' : 'bag';
  const start = containerStart(slot, playerIndex ?? 0, container);
  if (!Number.isInteger(edit.slotIndex) || edit.slotIndex < 0 || edit.slotIndex >= INVENTORY_CAPACITIES[container]) {
    throw new Error('Item slot is out of range.');
  }
  const at = start + RECORD_SIZE * edit.slotIndex;
  if (edit.storedValue === null) {
    if (edit.quantity !== 0) throw new Error('An empty slot must have a zero quantity.');
    clearRecord(slot, at);
    return;
  }
  const same = !emptyToken(slot, at) && (slot[at] | (slot[at + 1] << 8)) === edit.storedValue;
  const limit = inventoryItemLimit(edit.storedValue, container, same ? slot.subarray(at + 2, at + 5) : undefined);
  if (!limit) throw new Error('This item cannot be placed in the selected container.');
  if (!Number.isInteger(edit.quantity) || edit.quantity < 1 || edit.quantity > limit) {
    throw new Error('Item quantity must be between 1 and ' + limit + '.');
  }
  if (!same) {
    slot[at] = edit.storedValue & 255;
    slot[at + 1] = edit.storedValue >>> 8;
    slot.fill(0, at + 2, at + 5);
    if (playerIndex !== null) recordAcquisition(slot, playerBase(slot, playerIndex), edit.storedValue);
  }
  slot[at + 5] = edit.quantity;
}

/** Compact only edited stockroom pages once all slot-indexed edits have been
 * applied. Existing instance data and the relative order of survivors remain
 * intact, including unknown item variants taken from a real save. */
export function finalizeInventoryEdits(slot: Uint8Array, edits: readonly InventoryEdit[]): void {
  const compacted = new Set<number>();
  for (const edit of edits) {
    if (edit.kind !== 'storage_slot' || edit.container === 'chest') continue;
    const container = edit.container;
    const start = containerStart(slot, inventoryPlayer(edit) ?? 0, container);
    if (compacted.has(start)) continue;
    compacted.add(start);
    const count = INVENTORY_CAPACITIES[container];
    let out = 0;
    for (let i = 0; i < count; i++) {
      const from = start + RECORD_SIZE * i;
      if (emptyToken(slot, from)) continue;
      const to = start + RECORD_SIZE * out++;
      if (from !== to) slot.copyWithin(to, from, from + RECORD_SIZE);
    }
    for (; out < count; out++) {
      const at = start + RECORD_SIZE * out;
      if (!emptyToken(slot, at)) clearRecord(slot, at);
    }
  }
}
