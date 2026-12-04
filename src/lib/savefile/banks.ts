// Retail ARM9 0x0209BA1C..0x0209BAF2 resolves the header, world and four players independently.
import type { SlotLabel } from './types';

export const RAW_SIZE = 0x80000;
export const HEADER_LEN = 0x14;
export const WORLD_LEN = 0x1cddc;
export const PLAYER_BASE = HEADER_LEN + WORLD_LEN;
export const PLAYER_SIZE = 0x22f8;
export const PLAYER_COUNT = 4;
const SLOT_LEN = 0x3ff00;
export const TITLE = 'とんがり　２．５';
export const FORMAT = 0x0161;
const BANK_BASE = { A: 0x100, B: 0x40000 };

export function readWord(bytes: Uint8Array, offset: number): number {
  return bytes[offset] | (bytes[offset + 1] << 8);
}

export function inetCsum16(data: Uint8Array): number {
  let sum = 0;
  for (let i = 0; i < data.length; i += 2) sum += data[i] | ((data[i + 1] ?? 0) << 8);
  while (sum >= 0x10000) sum = (sum & 0xffff) + Math.floor(sum / 0x10000);
  return ~sum & 0xffff;
}

export function physicalBank(payload: Uint8Array, bank: SlotLabel): Uint8Array {
  return payload.subarray(BANK_BASE[bank], bank === 'A' ? BANK_BASE.B : RAW_SIZE);
}

export interface SaveBanks {
  header: SlotLabel;
  world: SlotLabel;
  players: SlotLabel[];
  lastPlayer: number;
  recovered: boolean;
}

function decodeBanks(selector: number, recovered: boolean): SaveBanks {
  const bank = (bit: number): SlotLabel => selector & (1 << bit) ? 'B' : 'A';
  return {
    header: bank(0), world: bank(1),
    players: Array.from({ length: PLAYER_COUNT }, (_, i) => bank(i + 2)),
    lastPlayer: selector >>> 6, recovered,
  };
}

function validRecord(bytes: Uint8Array): boolean {
  return readWord(bytes, 0) === inetCsum16(bytes.subarray(2));
}

function worldAndHeaderValid(payload: Uint8Array, banks: SaveBanks): boolean {
  const header = physicalBank(payload, banks.header).subarray(0, HEADER_LEN);
  const world = physicalBank(payload, banks.world).subarray(HEADER_LEN, PLAYER_BASE);
  return readWord(header, 2) === FORMAT && validRecord(header) && validRecord(world);
}

export function playerBytes(slot: Uint8Array, index: number): Uint8Array {
  if (!Number.isInteger(index) || index < 0 || index >= PLAYER_COUNT) throw new Error('Unknown player slot.');
  const start = PLAYER_BASE + PLAYER_SIZE * index;
  return slot.subarray(start, start + PLAYER_SIZE);
}

export function requirePlayer(slot: Uint8Array, index: number): void {
  const record = playerBytes(slot, index);
  if (!(slot[6] & (1 << index))) throw new Error(`Player ${index + 1} is empty.`);
  if (!validRecord(record)) throw new Error(`Player ${index + 1} failed its save checksum.`);
}

export function resolveBanks(payload: Uint8Array): SaveBanks {
  if (payload.length !== RAW_SIZE || new TextDecoder('utf-16le').decode(payload.subarray(0, 16)) !== TITLE) {
    throw new Error('Choose a 512 KiB save from Tongari Boushi to Oshare na Mahou Tsukai.');
  }
  const selector = payload[0x10];
  if (selector !== payload[0x11]) throw new Error('The two save selectors disagree. This save may be incomplete.');
  const requested = decodeBanks(selector, false);
  let recover = !worldAndHeaderValid(payload, requested);
  if (!recover) {
    const i = requested.lastPlayer;
    if (physicalBank(payload, requested.header)[6] & (1 << i)) {
      const bank = requested.players[i];
      const backup = bank === 'A' ? 'B' : 'A';
      recover = !validRecord(playerBytes(physicalBank(payload, bank), i)) &&
                validRecord(playerBytes(physicalBank(payload, backup), i));
    }
  }
  if (!recover) return requested;
  // On an integrity failure the game flips these three bits together,
  // then re-reads the header and world. Other players keep their own flags.
  const backup = decodeBanks(selector ^ (3 | (4 << requested.lastPlayer)), true);
  if (worldAndHeaderValid(payload, backup)) return backup;
  throw new Error('The game could not recover a valid world and header from either bank.');
}

export function currentSlotBytes(payload: Uint8Array, banks = resolveBanks(payload)): Uint8Array {
  const slot = new Uint8Array(physicalBank(payload, banks.world).subarray(0, SLOT_LEN));
  slot.set(physicalBank(payload, banks.header).subarray(0, HEADER_LEN));
  banks.players.forEach((bank, i) => playerBytes(slot, i).set(playerBytes(physicalBank(payload, bank), i)));
  return slot;
}

export function commitSlot(original: Uint8Array, banks: SaveBanks, before: Uint8Array, after: Uint8Array): Uint8Array {
  const output = new Uint8Array(original);
  function saveRegion(bank: SlotLabel, start: number, length: number, player?: number): void {
    const region = after.subarray(start, start + length);
    if (!region.some((value, i) => value !== before[start + i])) return;
    if (player !== undefined) requirePlayer(before, player);
    const checksum = inetCsum16(region.subarray(2));
    region[0] = checksum & 0xff;
    region[1] = checksum >>> 8;
    physicalBank(output, bank).set(region, start);
  }
  saveRegion(banks.header, 0, HEADER_LEN);
  saveRegion(banks.world, HEADER_LEN, WORLD_LEN);
  banks.players.forEach((bank, i) => saveRegion(bank, PLAYER_BASE + i * PLAYER_SIZE, PLAYER_SIZE, i));
  return output;
}
