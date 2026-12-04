import { readResidents } from './residents';
import metadata from '../../data/room_placement_rules.json';
import { OBJECT_LISTS_BASE, OBJECT_LIST_SIZE } from './regions';

export const ROOM_AREAS = [22, 23, 24, 25] as const;
export const NPC_HOUSE_AREAS = [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36] as const;
export type PlayerRoom = typeof ROOM_AREAS[number];
export type RoomArea = PlayerRoom | typeof NPC_HOUSE_AREAS[number];
export const ROOM_MIN = 1;
export const ROOM_MAX = 8;
export const ROOM_CAPACITY = 32;
const STRIDE = 9;
const TORSO = 3886;
const OUTFITS_BASE = 0x10082;
const OUTFIT_BYTES = 31;
const OUTFIT_SLOTS = 4;
const WALL_BASE = 4410;
const FLOOR_BASE = 4590;
export const ROOM_WALLPAPER_IDS: readonly number[] = Object.freeze(Array.from({ length: 87 }, (_, i) => WALL_BASE + i));
export const ROOM_FLOORING_IDS: readonly number[] = Object.freeze(Array.from({ length: 88 }, (_, i) => FLOOR_BASE + i));

export function roomForPlayer(index: number): PlayerRoom {
  if (!Number.isInteger(index) || index < 0 || index >= ROOM_AREAS.length) throw new Error('Unknown player room.');
  return ROOM_AREAS[index];
}

// Category 26 is the native furniture catalog.
export const ROOM_FURNITURE_IDS: readonly number[] = Object.freeze(
  Array.from({ length: 908 }, (_, i) => 3030 + i),
);
const furniture = new Set(ROOM_FURNITURE_IDS);
const rules = new Map<number, number>();
for (const { first, rules: digits } of metadata.categories) {
  for (let i = 0; i < digits.length; i++) rules.set(first + i, parseInt(digits[i], 16));
}

export interface RoomCell {
  x: number;
  y: number;
}
export interface RoomPlacement extends RoomCell {
  index: number;
  storedValue: number;
  direction: number;
  layer: number;
  cells: RoomCell[];
  footprintKnown: boolean;
  supportsItems: boolean;
  mannequin: { slot: number; area: number } | null;
}
export interface RoomLayout {
  area: RoomArea;
  playerIndex: number | null;
  residentId: number | null;
  enrolled: boolean;
  wallpaper: number | null;
  flooring: number | null;
  records: Uint8Array;
  placements: Array<RoomPlacement | null>;
  mannequinClothes: number[][];
}
interface RoomPosition extends RoomCell {
  direction: number;
}
export type RoomChange =
  | ({ action: 'place'; storedValue: number } & RoomPosition)
  | ({ action: 'move'; index: number } & RoomPosition)
  | { action: 'remove'; index: number }
  | { action: 'wallpaper'; storedValue: number }
  | { action: 'flooring'; storedValue: number };
export interface RoomEdit {
  kind: 'room_layout';
  area: RoomArea;
  change: RoomChange;
  expected?: { at: number; bytes: number[]; residentId: number | null };
}

function isArea(area: number): area is RoomArea {
  return Number.isInteger(area) && area >= 22 && area <= 36;
}
function offset(area: RoomArea): number {
  if (!isArea(area)) throw new Error('Select a home.');
  return OBJECT_LISTS_BASE + (area - 17) * OBJECT_LIST_SIZE;
}
function supports(storedValue: number): boolean {
  const flags = rules.get(storedValue);
  const type = (flags ?? 0) & 3;
  return type === 1 || type === 2;
}
const domino = [[1, 0], [0, -1], [-1, 0], [0, 1]] as const;

/** Retail ov138 0x0218BC0C: (x,y) is the anchor, not a top-left origin. */
export function roomFootprint(storedValue: number, x: number, y: number, direction: number): RoomCell[] {
  const shape = (rules.get(storedValue) ?? 0) >>> 2;
  if (shape === 3) return [{ x, y }, { x: x + 1, y }, { x: x + 1, y: y - 1 }, { x, y: y - 1 }];
  if (shape === 2 && Number.isInteger(direction) && direction >= 0 && direction < 4) {
    const [dx, dy] = domino[direction];
    return [{ x, y }, { x: x + dx, y: y + dy }];
  }
  return [{ x, y }];
}

export function readRoom(slot: Uint8Array, area: RoomArea): RoomLayout {
  const start = offset(area);
  if (slot.length < start + OBJECT_LIST_SIZE) throw new Error('Incomplete room save data.');
  const records = slot.slice(start, start + OBJECT_LIST_SIZE);
  const finish = STRIDE * ROOM_CAPACITY;
  const wall = records[finish] | records[finish + 1] << 8;
  const floor = records[finish + 2] | records[finish + 3] << 8;
  const playerIndex = area <= 25 ? area - 22 : null;
  const owners = playerIndex === null
    ? readResidents(slot).filter(resident => resident.editable && resident.houseMap === area)
    : [];
  const residentId = owners.length === 1 ? owners[0].npcId : null;
  const outfits = OUTFITS_BASE + (playerIndex ?? 0) * OUTFIT_SLOTS * OUTFIT_BYTES;
  if (playerIndex !== null && slot.length < outfits + OUTFIT_SLOTS * OUTFIT_BYTES) throw new Error('Incomplete room outfit data.');
  const mannequinClothes = Array.from({ length: playerIndex === null ? 0 : OUTFIT_SLOTS }, (_, i) => {
    const at = outfits + OUTFIT_BYTES * i + 1;
    return Array.from({ length: 6 }, (_, k) => slot[at + k*5] | slot[at + k*5 + 1] << 8)
      .filter(id => id > 0 && id < 0xfffe);
  });
  const placements = Array.from({ length: ROOM_CAPACITY }, (_, index) => {
    const i = index * STRIDE;
    const id = records[i] | records[i+1] << 8;
    if (!id || id >= 0xfffe) return null;
    const x = records[i+5], y = records[i+6], direction = records[i+7];
    return {
      index, storedValue: id, x, y, direction,
      layer: records[i+2] & 1,
      cells: roomFootprint(id, x, y, direction),
      footprintKnown: rules.has(id) && direction < 4,
      supportsItems: supports(id),
      mannequin: id === TORSO ? {
        slot: (records[i+2] >>> 4) & 3,
        area: ((records[i+2] >>> 6) | records[i+3] << 2) & 0x3ff,
      } : null,
    };
  });
  return {
    area, playerIndex, residentId,
    enrolled: playerIndex === null ? residentId !== null : !!(slot[6] & (1 << playerIndex)),
    wallpaper: ROOM_WALLPAPER_IDS[wall] ?? null, flooring: ROOM_FLOORING_IDS[floor] ?? null,
    records, placements, mannequinClothes,
  };
}

function overlap(a: readonly RoomCell[], b: readonly RoomCell[]): boolean {
  return a.some(p => b.some(q => p.x === q.x && p.y === q.y));
}
function occupant(layout: RoomLayout, i: number): RoomPlacement {
  if (!Number.isInteger(i) || i < 0 || i >= ROOM_CAPACITY || !layout.placements[i]) {
    throw new Error('Select an occupied room slot.');
  }
  return layout.placements[i]!;
}

function commitChange(layout: RoomLayout, change: RoomChange, dest: Uint8Array): void {
  if (!layout.enrolled) throw new Error('This home has no confirmed occupant.');
  if (change.action === 'wallpaper' || change.action === 'flooring') {
    const wall = change.action === 'wallpaper';
    const choices = wall ? ROOM_WALLPAPER_IDS : ROOM_FLOORING_IDS;
    if (!choices.includes(change.storedValue)) throw new Error('Select a valid room finish.');
    const offset = STRIDE * ROOM_CAPACITY + (wall ? 0 : 2);
    const index = change.storedValue - (wall ? WALL_BASE : FLOOR_BASE);
    dest[offset] = index & 255;
    dest[offset + 1] = index >>> 8;
    return;
  }
  const piece = change.action === 'place' ? null : occupant(layout, change.index);
  if (piece && !piece.footprintKnown) throw new Error('This object has an unrecognized room placement record.');
  const other = layout.placements.filter((p): p is RoomPlacement => !!p && p !== piece);
  const supported = piece && !piece.layer && piece.supportsItems
    ? other.filter(other => other.layer === 1 && overlap(other.cells, piece.cells)) : [];
  if (change.action === 'remove') {
    const mannequin = piece!.mannequin;
    if (mannequin && ((mannequin.area !== 0 && mannequin.area !== layout.area) ||
        !layout.mannequinClothes[mannequin.slot] || layout.mannequinClothes[mannequin.slot].length)) {
      throw new Error('Undress this Torso in the game before removing it.');
    }
    if (supported.length) throw new Error('Move the items on top before removing this furniture.');
    dest.set([255,255,255,255,255,0,0,0,0], piece!.index * STRIDE);
    return;
  }
  if (change.action !== 'move' && change.action !== 'place') throw new Error('Unknown room action.');
  const id = change.action === 'place' ? change.storedValue : piece!.storedValue;
  if (change.action === 'place' && !furniture.has(id)) throw new Error('Select a placeable furniture item.');
  if (!rules.has(id)) throw new Error('This item has an unknown placement rule.');
  const { x, y, direction } = change;
  if (![x,y,direction].every(Number.isInteger) || direction < 0 || direction > 3) {
    throw new Error('Select a grid cell and one of the four directions.');
  }
  const cells = roomFootprint(id, x, y, direction);
  if (cells.some(c => c.x < ROOM_MIN || c.x > ROOM_MAX || c.y < ROOM_MIN || c.y > ROOM_MAX)) {
    throw new Error('The entire piece must fit inside the room.');
  }
  if (piece && x === piece.x && y === piece.y && direction === piece.direction) return;
  if (supported.some(c => !overlap(cells, c.cells))) {
    throw new Error('Move the items on top before moving this furniture.');
  }
  // A legacy/unrecognized record must not be covered by a new placement.
  if (other.some(o => !o.footprintKnown && cells.some(c =>
    Math.abs(c.x-o.x) <= 1 && Math.abs(c.y-o.y) <= 1))) {
    throw new Error('An item with an unknown footprint occupies this part of the room.');
  }
  const hits = other.filter(o => overlap(cells, o.cells));
  const floor = hits.filter(o => !o.layer);
  if (hits.some(o => o.layer && !supported.includes(o))) throw new Error('This space is occupied.');
  const layer = floor.length ? 1 : 0;
  if (layer && (cells.length !== 1 || floor.length !== 1 || !floor[0].supportsItems)) {
    throw new Error('This furniture needs clear floor space.');
  }

  const index = piece?.index ?? layout.placements.findIndex(p => p === null);
  if (index < 0) throw new Error('The room already contains 32 objects.');
  const i = index * STRIDE;
  if (!piece) {
    let flags = 0;
    if (id === TORSO) {
      if (layout.playerIndex === null) throw new Error('Torso outfit storage is available in player rooms.');
      const reserved = new Set(other.flatMap(p => p.mannequin ? [p.mannequin.slot] : []));
      const slot = layout.mannequinClothes.findIndex((clothes, i) => !reserved.has(i) && clothes.length === 0);
      if (slot < 0) throw new Error('This room has no free mannequin outfit slot.');
      flags = slot << 4;
    }
    dest.set([id & 255,id >>> 8,flags,0,0,0,0,0,0], i);
  }
  // Item-token payload and record+8 carry independent game state.
  dest[i+2] = (dest[i+2] & 0xfe) | layer;
  dest[i+5] = x;
  dest[i+6] = y;
  dest[i+7] = direction;
}

/** Check a UI edit before it is queued. It is checked again at export. */
export function editRoom(layout: RoomLayout, change: RoomChange): RoomEdit {
  commitChange(layout, change, new Uint8Array(layout.records));
  let at: number;
  let length = STRIDE;
  if (change.action === 'wallpaper' || change.action === 'flooring') {
    at = ROOM_CAPACITY * STRIDE + (change.action === 'flooring' ? 2 : 0);
    length = 2;
  } else {
    const index = change.action === 'place' ? layout.placements.findIndex(p => p === null) : change.index;
    at = index * STRIDE;
  }
  return {
    kind: 'room_layout', area: layout.area, change: { ...change },
    expected: { at, bytes: [...layout.records.subarray(at, at + length)], residentId: layout.residentId },
  };
}

/** Apply one action to the active shared world. No player/bag records are touched. */
export function applyRoomEdit(slot: Uint8Array, edit: RoomEdit): void {
  const room = readRoom(slot, edit.area);
  const expected = edit.expected;
  if (expected && (expected.residentId !== room.residentId ||
      expected.bytes.some((b, i) => room.records[expected.at + i] !== b))) {
    throw new Error('The selected room or item changed. Select it again.');
  }
  commitChange(room, edit.change, slot.subarray(offset(edit.area), offset(edit.area) + OBJECT_LIST_SIZE));
}
