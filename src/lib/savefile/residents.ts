import {
  HEADER_PLAYER_MASK, PLAYER_RECORD_BASE, PLAYER_RECORD_SIZE, PR_VARS,
} from './regions';
import { residentTastes } from './resident-traits';

const BASE = 0x10708;
const STRIDE = 0x104;
const SLOT_COUNT = 13;
const ORDINARY_SLOTS = 12;
const FIRST_NPC = 1000;
const LAST_NPC = 1139;
const VISITED_BITS = 0x466;
const TOWN_DIARY = 0x1143c;
const TOWN_VARS = 0x1cad0;

export interface ResidentSlot {
  slotIndex: number;
  npcId: number | null;
  houseMap: number;
  friendship: number[];
  editable: boolean;
}

export type ResidentEdit =
  | { kind: 'resident_replace'; slotIndex: number; expectedId: number; npcId: number }
  | { kind: 'resident_swap'; slotIndex: number; expectedId: number; expectedHouseMap: number;
      otherSlotIndex: number; otherExpectedId: number; otherExpectedHouseMap: number }
  | { kind: 'resident_friendship'; slotIndex: number; expectedId: number; playerIndex: number; value: number };

function u16(bytes: Uint8Array, pos: number): number {
  return bytes[pos] | (bytes[pos + 1] << 8);
}

function write16(bytes: Uint8Array, pos: number, value: number) {
  bytes[pos] = value & 255;
  bytes[pos + 1] = value >>> 8;
}

function isClassmate(id: number) {
  return Number.isInteger(id) && id >= FIRST_NPC && id <= LAST_NPC;
}

export function readResidents(slot: Uint8Array): ResidentSlot[] {
  if (slot.length < BASE + SLOT_COUNT * STRIDE) return [];
  return Array.from({ length: SLOT_COUNT }, (_, slotIndex) => {
    const rec = BASE + STRIDE * slotIndex;
    const id = u16(slot, rec + 0xf2);
    const houseMap = u16(slot, rec + 0xfa);
    return {
      slotIndex, npcId: id === 0xffff ? null : id, houseMap,
      friendship: Array.from(slot.subarray(rec + 0xbc, rec + 0xc0)),
      // Native placement reserves the final record for a departing resident.
      // Map 19 is a temporary guest residence. Permanent houses are 26..36.
      editable: slotIndex < ORDINARY_SLOTS && isClassmate(id) && houseMap >= 26 && houseMap <= 36,
    };
  });
}

function markResidentVisit(slot: Uint8Array, id: number) {
  const i = id - FIRST_NPC;
  slot[VISITED_BITS + (i >>> 3)] |= 1 << (i & 7);
  // Native placement 0x0201b058 restarts the rotation when every ID has appeared.
  for (let j = 0; j <= LAST_NPC - FIRST_NPC; j++) {
    if (!(slot[VISITED_BITS + (j >>> 3)] & (1 << (j & 7)))) return;
  }
  slot.fill(0, VISITED_BITS, VISITED_BITS + 18);
}

// Recasting an occupied house preserves the existing resident's social role.
// Only the typed identity references consumed by the roster's native routines
// are updated. A number equal to the old ID in inventory, mail or sales is
// independent data. The resident's house and its placed objects stay in place.
function changeLiveReferences(slot: Uint8Array, oldId: number, newId: number) {
  const relink = (pos: number) => {
    if (u16(slot, pos) === oldId) write16(slot, pos, newId);
  };
  for (let i = 0; i < ORDINARY_SLOTS; i++) {
    const rec = BASE + i * STRIDE;
    if (!isClassmate(u16(slot, rec + 0xf2))) continue;
    relink(rec + 0x18); // Partner link.
    for (let j = 0; j < 7; j++) {
      const topic = rec + 0x20 + 12 * j;
      relink(topic);
      relink(topic + 2);
    }
    for (let j = 0; j < 4; j++) relink(rec + 0x74 + 10 * j + 4);
  }
  for (let i = 0; i < 8; i++) {
    relink(TOWN_DIARY + i * 10 + 6);
    relink(TOWN_DIARY + i * 10 + 8);
  }
  // Native placement/retirement references the current arrival and current
  // event partner. Other script variables have separate meanings.
  relink(TOWN_VARS + 0x292);
  relink(TOWN_VARS + 0x296);
  for (let i = 0; i < 4; i++) {
    if (!(slot[HEADER_PLAYER_MASK] & (1 << i))) continue;
    const vars = PLAYER_RECORD_BASE + PLAYER_RECORD_SIZE * i + PR_VARS;
    if (slot[vars + 0xd4]) relink(vars + 0x290);
    if (slot[vars + 0xda]) relink(vars + 0x292);
  }
}

export function applyResidentEdit(slot: Uint8Array, edit: ResidentEdit): void {
  if (slot.length < PLAYER_RECORD_BASE + 4 * PLAYER_RECORD_SIZE) {
    throw new Error('The town save is incomplete.');
  }
  const residents = readResidents(slot);
  if (!Number.isInteger(edit.slotIndex) || edit.slotIndex < 0 || edit.slotIndex >= ORDINARY_SLOTS) {
    throw new Error('Choose an occupied town house.');
  }
  const resident = residents[edit.slotIndex];
  if (!resident.editable || resident.npcId !== edit.expectedId) {
    throw new Error('This resident is no longer in the selected house.');
  }
  const rec = BASE + STRIDE * edit.slotIndex;
  if (edit.kind === 'resident_swap') {
    const other = residents[edit.otherSlotIndex];
    if (!Number.isInteger(edit.otherSlotIndex) || !other?.editable ||
        other.npcId !== edit.otherExpectedId || edit.expectedHouseMap !== resident.houseMap ||
        edit.otherExpectedHouseMap !== other.houseMap) {
      throw new Error('The occupants of these houses have changed. Choose both houses again.');
    }
    if (other.slotIndex === resident.slotIndex) return;
    for (const occupant of [resident, other]) {
      if (residents.filter(r => r.editable && (r.houseMap === occupant.houseMap ||
          r.npcId === occupant.npcId)).length !== 1) {
        throw new Error('The save has conflicting permanent-house assignments.');
      }
    }
    const dest = BASE + STRIDE * other.slotIndex;
    // Native placement (ov138, 0x0219ad5e) pairs the home with a group in
    // the low nibble. Standard homes 26..29 have group 15, homes 30..36
    // receive a unique group 0..7. Keep these paired as the occupants move.
    const group = slot[rec + 0xfc] & 15;
    write16(slot, rec + 0xfa, other.houseMap);
    write16(slot, dest + 0xfa, resident.houseMap);
    slot[rec + 0xfc] = (slot[rec + 0xfc] & 0xf0) | (slot[dest + 0xfc] & 15);
    slot[dest + 0xfc] = (slot[dest + 0xfc] & 0xf0) | group;
    return;
  }
  if (edit.kind === 'resident_friendship') {
    if (!Number.isInteger(edit.playerIndex) || edit.playerIndex < 0 || edit.playerIndex >= 4 ||
        !(slot[HEADER_PLAYER_MASK] & (1 << edit.playerIndex))) {
      throw new Error('Choose an enrolled player.');
    }
    if (!Number.isInteger(edit.value) || edit.value < 0 || edit.value > 255) {
      throw new Error('Friendship must be a whole number from 0 to 255.');
    }
    slot[rec + 0xbc + edit.playerIndex] = edit.value;
    return;
  }
  const id = edit.npcId;
  if (!isClassmate(id)) throw new Error('Choose a classmate from the town resident list.');
  if (id === edit.expectedId) return;
  if (residents.some(other => other.npcId === id)) {
    throw new Error('This classmate already occupies a resident or guest slot.');
  }
  changeLiveReferences(slot, edit.expectedId, id);
  write16(slot, rec + 0xf2, id);
  // The incoming classmate's base tastes are loaded at native arrival.
  slot.set(residentTastes(id), rec + 0x9c);
  slot.fill(0x0f, rec + 0xa0, rec + 0xa4);
  markResidentVisit(slot, id);
}
