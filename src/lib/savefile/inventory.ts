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

export interface InventoryLocation {
  container: InventoryContainer;
  slotIndex: number;
}

export interface InventoryStack {
  storedValue: number;
  metadata: [number, number, number];
  quantity: number;
}

export type InventoryDragSource =
  | { kind: 'catalog'; storedValue: number }
  | { kind: 'slot'; playerIndex: number; location: InventoryLocation; stack: InventoryStack };

interface InventoryTransfer {
  kind: 'inventory_transfer';
  playerIndex?: number;
  source: InventoryDragSource;
  to: InventoryLocation;
  expectedTarget: InventoryStack | null;
}

type SlotEdit = InventoryWrite & (
  { kind: 'inventory_slot' } | { kind: 'storage_slot'; container: StorageContainer } | { kind: 'dustbox_slot'; playerIndex?: never }
);

export type InventoryEdit = SlotEdit | InventoryTransfer;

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

function addressOf(slot: Uint8Array, player: number, location: InventoryLocation): number {
  const start = containerStart(slot, player, location.container);
  if (!Number.isInteger(location.slotIndex) || location.slotIndex < 0 || location.slotIndex >= INVENTORY_CAPACITIES[location.container]) {
    throw new Error('Item slot is out of range.');
  }
  return start + location.slotIndex * RECORD_SIZE;
}

function stackAt(slot: Uint8Array, address: number): InventoryStack | null {
  if (emptyToken(slot, address)) return null;
  return {
    storedValue: slot[address] | (slot[address + 1] << 8),
    metadata: [slot[address + 2], slot[address + 3], slot[address + 4]],
    quantity: slot[address + 5],
  };
}

function sameToken(a: InventoryStack, b: InventoryStack): boolean {
  return a.storedValue === b.storedValue && a.metadata.every((v, i) => v === b.metadata[i]);
}

function sameStack(a: InventoryStack | null, b: InventoryStack | null): boolean {
  if (a === null || b === null) return a === b;
  return sameToken(a, b) && a.quantity === b.quantity;
}

// A transferred stack must pass the destination's admission rules even when
// it carries custom attributes. Same-slot repairs on old saves are more lenient.
function receiveLimit(stack: InventoryStack, container: InventoryContainer): number {
  if (!inventoryItemLimit(stack.storedValue, container)) return 0;
  return inventoryItemLimit(stack.storedValue, container, stack.metadata);
}

function storeStack(slot: Uint8Array, address: number, stack: InventoryStack | null): void {
  if (!stack) { clearRecord(slot, address); return; }
  slot.set([stack.storedValue & 255, stack.storedValue >>> 8, ...stack.metadata, stack.quantity], address);
}

interface DropResult {
  action: 'Add' | 'Move' | 'Merge' | 'Swap';
  targetAfter: InventoryStack;
  sourceAfter: InventoryStack | null;
}

function resolveDrop(
  slot: Uint8Array, player: number, source: InventoryDragSource, to: InventoryLocation, target: InventoryStack | null,
): DropResult | null {
  let item: InventoryStack;
  if (source.kind === 'catalog') {
    item = { storedValue: source.storedValue, metadata: [0, 0, 0], quantity: 1 };
  } else {
    const sameContainer = source.location.container === to.container;
    if (source.playerIndex !== player && !(sameContainer && to.container === 'dustbox')) return null;
    if (sameContainer && source.location.slotIndex === to.slotIndex) return null;
    const current = stackAt(slot, addressOf(slot, player, source.location));
    if (!current || !sameStack(current, source.stack) || current.quantity < 1 ||
        current.quantity > inventoryItemLimit(current.storedValue, source.location.container, current.metadata)) return null;
    item = current;
  }
  const limit = receiveLimit(item, to.container);
  if (!limit) return null;
  if (!target) {
    if (item.quantity > limit) return null;
    return { action: source.kind === 'catalog' ? 'Add' : 'Move', targetAfter: item, sourceAfter: null };
  }
  if (target.quantity < 1 || target.quantity > inventoryItemLimit(target.storedValue, to.container, target.metadata)) return null;
  if (sameToken(item, target)) {
    const moved = Math.min(item.quantity, limit - target.quantity);
    if (moved <= 0) return null;
    const left = item.quantity - moved;
    return {
      action: source.kind === 'catalog' ? 'Add' : 'Merge',
      targetAfter: { ...target, quantity: target.quantity + moved },
      sourceAfter: left ? { ...item, quantity: left } : null,
    };
  }
  if (source.kind !== 'slot' || item.quantity > limit || target.quantity > receiveLimit(target, source.location.container)) return null;
  return { action: 'Swap', targetAfter: item, sourceAfter: target };
}

export function planInventoryDrop(slot: Uint8Array, player: number, source: InventoryDragSource, to: InventoryLocation) {
  const target = stackAt(slot, addressOf(slot, player, to));
  const result = resolveDrop(slot, player, source, to, target);
  if (!result) return null;
  const sharedOnly = to.container === 'dustbox' && (source.kind === 'catalog' || source.location.container === 'dustbox');
  const edit: InventoryTransfer = {
    kind: 'inventory_transfer', ...(sharedOnly ? {} : { playerIndex: player }),
    source, to, expectedTarget: target,
  };
  let selectedAfter = to.slotIndex;
  if (to.container === 'raw' || to.container === 'materials' || to.container === 'goods') {
    const start = containerStart(slot, player, to.container);
    for (let i = 0; i < to.slotIndex; i++) {
      const wasSource = source.kind === 'slot' && source.location.container === to.container && source.location.slotIndex === i;
      if (wasSource ? !result.sourceAfter : emptyToken(slot, start + i * RECORD_SIZE)) selectedAfter--;
    }
  }
  return { action: result.action, edit, selectedAfter };
}

/** A container tab accepts the entire stack into a matching stack or a free
 * slot. If both are unavailable it may accept a partial merge. It never swaps
 * out an unseen item. */
export function firstInventoryTarget(slot: Uint8Array, player: number, source: InventoryDragSource, container: InventoryContainer): InventoryLocation | null {
  if (source.kind === 'slot' && source.location.container === container) return null;
  let empty: InventoryLocation | null = null;
  let partial: InventoryLocation | null = null;
  for (let i = 0; i < INVENTORY_CAPACITIES[container]; i++) {
    const location = { container, slotIndex: i };
    const target = stackAt(slot, addressOf(slot, player, location));
    const effect = resolveDrop(slot, player, source, location, target);
    if (!effect || effect.action === 'Swap') continue;
    if (!target) { empty ??= location; continue; }
    if (!effect.sourceAfter) return location;
    partial ??= location;
  }
  return empty ?? partial;
}

function applyInventoryTransfer(slot: Uint8Array, edit: InventoryTransfer): void {
  const player = inventoryPlayer(edit) ?? 0;
  const destination = addressOf(slot, player, edit.to);
  const current = stackAt(slot, destination);
  if (!sameStack(current, edit.expectedTarget)) throw new Error('The destination has changed. Choose it again.');
  const { source, to } = edit;
  const result = resolveDrop(slot, player, source, to, current);
  if (!result) throw new Error('This stack cannot be placed in that slot.');
  if (source.kind === 'slot') {
    storeStack(slot, addressOf(slot, player, source.location), result.sourceAfter);
    if (to.container === 'dustbox' && source.location.container !== 'dustbox' && result.action === 'Swap' && current) {
      recordAcquisition(slot, playerBase(slot, player), current.storedValue);
    }
  }
  storeStack(slot, destination, result.targetAfter);
  if (to.container !== 'dustbox' && (source.kind === 'catalog' || source.location.container === 'dustbox')) {
    recordAcquisition(slot, playerBase(slot, player), result.targetAfter.storedValue);
  }
}

export function inventoryPlayer(edit: InventoryEdit): number | null {
  if (edit.kind === 'dustbox_slot' || (edit.kind === 'inventory_transfer' && edit.to.container === 'dustbox' &&
      (edit.source.kind === 'catalog' || edit.source.location.container === 'dustbox'))) return null;
  return edit.playerIndex ?? 0;
}

export function applyInventoryEdit(slot: Uint8Array, edit: InventoryEdit): void {
  if (edit.kind === 'inventory_transfer') { applyInventoryTransfer(slot, edit); return; }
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
  function compact(player: number, container: InventoryContainer) {
    if (container !== 'raw' && container !== 'materials' && container !== 'goods') return;
    const start = containerStart(slot, player, container);
    if (compacted.has(start)) return;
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
  for (const edit of edits) {
    const player = inventoryPlayer(edit) ?? 0;
    if (edit.kind === 'storage_slot') compact(player, edit.container);
    if (edit.kind === 'inventory_transfer') {
      compact(player, edit.to.container);
      if (edit.source.kind === 'slot') compact(player, edit.source.location.container);
    }
  }
}
