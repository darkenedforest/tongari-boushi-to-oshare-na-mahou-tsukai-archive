/** The field grid and four-direction soil tests are documented in garden-verification.md. */
import geometry from '../../data/outdoor_geometry.json';
import { OUTDOOR_GRID_BASE, OUTDOOR_GRID_CELLS } from './regions';

export const OUTDOOR_WIDTH = 80;
export const OUTDOOR_HEIGHT = 96;
export const OUTDOOR_TILE = { unavailable: 0, empty: 1, plant: 2, occupied: 3 } as const;
const LAYOUT_OFFSET = OUTDOOR_GRID_BASE + 5 * OUTDOOR_GRID_CELLS;
const soilBytes = Uint8Array.from(geometry.soilRows.join('').match(/../g)!, pair => parseInt(pair, 16));
const supportedStructures = new Set<number>(geometry.structures);

export interface OutdoorPosition { x: number; z: number }
export interface OutdoorPlant extends OutdoorPosition {
  id: number;
  /** All three native per-instance bytes, little-endian. */
  attributes: number;
  movable: boolean;
}
export interface OutdoorMove {
  kind: 'outdoor_move';
  from: OutdoorPosition;
  to: OutdoorPosition;
  expectedId: number;
  expectedAttributes: number;
}
export interface OutdoorField {
  layout: number;
  width: number;
  height: number;
  tiles: Uint8Array;
  plants: OutdoorPlant[];
}

function fieldIndex(position: OutdoorPosition): number {
  const { x, z } = position;
  if (!Number.isInteger(x) || !Number.isInteger(z) || x < 0 || z < 0 || x >= OUTDOOR_WIDTH || z >= OUTDOOR_HEIGHT) {
    throw new Error('Choose a tile inside the outdoor map.');
  }
  return z * OUTDOOR_WIDTH + x;
}

function movableSpecies(id: number): boolean {
  return id === 324 || id === 334 || (id >= 400 && id <= 415);
}

function isPlant(id: number): boolean {
  return (id >= 300 && id <= 339) || (id >= 400 && id <= 453) || (id >= 505 && id <= 523);
}

function structureChunks(slot: Uint8Array): Uint8Array {
  // A new building can extend beyond its anchor. Protect its entire 16×16 map block
  // and neighboring blocks when its type/location was absent from all verified towns.
  const blocked = new Uint8Array(30);
  for (let i = 0; i < OUTDOOR_GRID_CELLS; i++) {
    const o = OUTDOOR_GRID_BASE + 5 * i;
    const id = slot[o] | slot[o + 1] << 8;
    if (id < 30 || id > 91 || supportedStructures.has(i * 128 + id)) continue;
    const bx = Math.floor((i % OUTDOOR_WIDTH) / 16);
    const bz = Math.floor(i / (OUTDOOR_WIDTH * 16));
    for (let z = Math.max(0, bz - 1); z <= Math.min(5, bz + 1); z++) {
      blocked.fill(1, z * 5 + Math.max(0, bx - 1), z * 5 + Math.min(4, bx + 1) + 1);
    }
  }
  return blocked;
}

export function readOutdoor(slot: Uint8Array): OutdoorField {
  if (slot.length < LAYOUT_OFFSET + 2) throw new Error('The outdoor map is incomplete.');
  const layout = slot[LAYOUT_OFFSET] | slot[LAYOUT_OFFSET + 1] << 8;
  const blocked = structureChunks(slot);
  const tiles = new Uint8Array(OUTDOOR_GRID_CELLS);
  const plants: OutdoorPlant[] = [];
  for (let i = 0; i < OUTDOOR_GRID_CELLS; i++) {
    const x = i % OUTDOOR_WIDTH;
    const z = Math.floor(i / OUTDOOR_WIDTH);
    const o = OUTDOOR_GRID_BASE + 5 * i;
    const id = slot[o] | slot[o + 1] << 8;
    const attributes = slot[o + 2] | slot[o + 3] << 8 | slot[o + 4] << 16;
    const legal = layout === 0 && !blocked[Math.floor(z / 16) * 5 + Math.floor(x / 16)]
      && Boolean(soilBytes[i >> 3] & 1 << (i % 8));
    const movable = legal && movableSpecies(id);
    if (isPlant(id)) plants.push({ x, z, id, attributes, movable });
    if (movable) tiles[i] = OUTDOOR_TILE.plant;
    else if (id || attributes) tiles[i] = OUTDOOR_TILE.occupied;
    else if (legal) tiles[i] = OUTDOOR_TILE.empty;
  }
  return { layout, width: OUTDOOR_WIDTH, height: OUTDOOR_HEIGHT, tiles, plants };
}

export function moveOutdoorPlant(slot: Uint8Array, edit: OutdoorMove): void {
  const source = fieldIndex(edit.from);
  const target = fieldIndex(edit.to);
  const field = readOutdoor(slot);
  if (field.layout !== 0) throw new Error('This outdoor layout is read-only.');
  const plant = field.plants.find(p => p.x === edit.from.x && p.z === edit.from.z);
  if (!plant?.movable || plant.id !== edit.expectedId || plant.attributes !== edit.expectedAttributes) {
    throw new Error('Choose the current plant on a movable tile.');
  }
  if (field.tiles[target] !== OUTDOOR_TILE.empty) throw new Error('Choose an empty tile on verified planting ground.');
  const from = OUTDOOR_GRID_BASE + source * 5;
  const to = OUTDOOR_GRID_BASE + target * 5;
  slot.copyWithin(to, from, from + 5);
  slot.fill(0, from, from + 5);
}
