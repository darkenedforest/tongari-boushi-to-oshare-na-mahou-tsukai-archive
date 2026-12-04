import { applyShopTransfer, type ShopTransferEdit } from './shopTransfers';
// Cartridge editing runs entirely on local byte arrays.
import { applyInventoryEdit, finalizeInventoryEdits, inventoryPlayer, type InventoryEdit } from './inventory';
import { applyShopEdit, type ShopEdit } from './shop';
import { applyProgressEdit, type ProgressEdit } from './progression';
import { applyRoomEdit, type RoomEdit } from './rooms';
import { moveOutdoorPlant, type OutdoorMove } from './outdoor';
import { applyResidentEdit, type ResidentEdit } from './residents';
import { DSV_FOOTER_LEN, detectWrapper } from './parser';
import { RAW_SIZE, HEADER_LEN, PLAYER_BASE, PLAYER_SIZE, PLAYER_COUNT, currentSlotBytes, resolveBanks, commitSlot, physicalBank, readWord, requirePlayer } from './banks';
import { BOARD_BASE, BOARD_COUNT, BOARD_RECORD_SIZE, LETTERS_BASE, LETTERS_COUNT, TEXT_FIELD, TEXT_PLAIN_MAX } from './board';
import { BANK_MAX, WALLET_MAX, NPC_AFFINITY_MAX, NPC_AFFINITY_OFF, NPC_RECORD_BASE, NPC_RECORD_COUNT, NPC_RECORD_SIZE, CHAR_RECORD_BASE, CHAR_RECORD_SIZE, PR_BAG, PR_BANK, PR_WALLET, PR_WIZARD_LEVEL, PR_WIZARD_RANK, WIZARD_LEVEL_MAX, WIZARD_RANK_MAX } from './regions';

import {
  PLAYER_NAME_WIDTH, PLAYER_NAME_MAX_CHARS, SHOP_NAME_WIDTH, SHOP_NAME_MAX_CHARS,
  SCHOOL_NAME_WIDTH as TOWN_NAME_WIDTH, SCHOOL_NAME_MAX_CHARS as TOWN_NAME_MAX_CHARS, nameIssue,
} from './names';
export { PLAYER_NAME_WIDTH, PLAYER_NAME_MAX_CHARS, SHOP_NAME_WIDTH, SHOP_NAME_MAX_CHARS,
  TOWN_NAME_WIDTH, TOWN_NAME_MAX_CHARS };
export const PLAYER_NAME_OFFSET = CHAR_RECORD_BASE;
export const SHOP_NAME_OFFSET = CHAR_RECORD_BASE + PLAYER_NAME_WIDTH;
export const TOWN_NAME_OFFSET = 0x47e;
export const LETTER_TEXT_MAX_CHARS = TEXT_PLAIN_MAX;
export const INVENTORY_BAG_BASE = PLAYER_BASE + PR_BAG;
export const INVENTORY_BAG_COUNT = 15;
export const INVENTORY_BAG_STRIDE = 6;
export const INVENTORY_QUANTITY_MIN = 1;
export const INVENTORY_QUANTITY_MAX = 9;

export type PendingEdit =
  | InventoryEdit
  | ProgressEdit
  | ShopTransferEdit
  | ShopEdit
  | RoomEdit
  | OutdoorMove
  | ResidentEdit
  | { kind: 'ritch' | 'bank' | 'wizard_level' | 'wizard_rank'; value: number; playerIndex?: number }
  | { kind: 'player_name' | 'shop_name'; value: string; playerIndex?: number }
  | { kind: 'town_name'; value: string }
  | { kind: 'board'; records: Uint8Array[] }
  | { kind: 'letter'; recordOffset: number; text: string }
  | { kind: 'npc_affinity'; npcIndex: number; value: number };

export interface ApplyResult {
  payload: Uint8Array;
  slotAChecksumHex: string;
  slotBChecksumHex: string;
  slotABodyChecksumHex: string;
  slotBBodyChecksumHex: string;
  slotAExtra0ChecksumHex: string;
  slotBExtra0ChecksumHex: string;
}

function bounded(value: number, min: number, max: number, field: string): number {
  if (!Number.isInteger(value) || value < min || value > max) {
    throw new Error(`${field} must be a whole number from ${min} to ${max}.`);
  }
  return value;
}

export function playerRecordOffset(index: number): number {
  return PLAYER_BASE + bounded(index, 0, PLAYER_COUNT - 1, 'Player index') * PLAYER_SIZE;
}

function writeText(slot: Uint8Array, offset: number, width: number, text: string, limit: number): void {
  if (text.length > limit || /[\u0000\ud800-\udfff]/.test(text)) {
    throw new Error(`Enter up to ${limit} supported characters.`);
  }
  slot.fill(0, offset, offset + width);
  const view = new DataView(slot.buffer, slot.byteOffset, slot.byteLength);
  for (let i = 0; i < text.length; i++) view.setUint16(offset + i * 2, text.charCodeAt(i), true);
}

function applyOne(slot: Uint8Array, edit: PendingEdit): void {
  const view = new DataView(slot.buffer, slot.byteOffset, slot.byteLength);
  switch (edit.kind) {
    case 'ritch':
    case 'bank':
    case 'wizard_level':
    case 'wizard_rank': {
      const base = playerRecordOffset(edit.playerIndex ?? 0);
      if (edit.kind === 'ritch') view.setUint32(base + PR_WALLET, bounded(edit.value, 0, WALLET_MAX, 'Wallet'), true);
      if (edit.kind === 'bank') view.setUint32(base + PR_BANK, bounded(edit.value, 0, BANK_MAX, 'Bank balance'), true);
      if (edit.kind === 'wizard_level') slot[base + PR_WIZARD_LEVEL] = bounded(edit.value, 1, WIZARD_LEVEL_MAX, 'Wizard level');
      if (edit.kind === 'wizard_rank') slot[base + PR_WIZARD_RANK] = bounded(edit.value, 0, WIZARD_RANK_MAX, 'Wizard rank');
      break;
    }
    case 'player_name':
    case 'shop_name': {
      const player = edit.playerIndex ?? 0;
      const err = nameIssue(edit.kind === 'player_name' ? 'player' : 'shop', edit.value);
      if (err) throw new Error(err);
      // The names are separate fields in the same player's world character card.
      const off = CHAR_RECORD_SIZE * player;
      if (edit.kind === 'player_name') writeText(slot, PLAYER_NAME_OFFSET + off, PLAYER_NAME_WIDTH, edit.value, PLAYER_NAME_MAX_CHARS);
      else writeText(slot, SHOP_NAME_OFFSET + off, SHOP_NAME_WIDTH, edit.value, SHOP_NAME_MAX_CHARS);
      break;
    }
    case 'town_name': {
      const err = nameIssue('school', edit.value);
      if (err) throw new Error(err);
      writeText(slot, TOWN_NAME_OFFSET, TOWN_NAME_WIDTH, edit.value, TOWN_NAME_MAX_CHARS);
      break;
    }
    case 'license_title':
    case 'license_wand':
    case 'designer_rank':
    case 'meister_level':
      applyProgressEdit(slot, edit);
      break;
    case 'shop_transfer':
      applyShopTransfer(slot, edit);
      break;
    case 'shop_listing':
      applyShopEdit(slot, edit);
      break;
    case 'room_layout':
      applyRoomEdit(slot, edit);
      break;
    case 'outdoor_move':
      moveOutdoorPlant(slot, edit);
      break;
    case 'resident_swap':
    case 'resident_replace':
    case 'resident_friendship':
      applyResidentEdit(slot, edit);
      break;
    case 'npc_affinity':
      bounded(edit.npcIndex, 0, NPC_RECORD_COUNT - 1, 'Resident index');
      slot[NPC_RECORD_BASE + edit.npcIndex * NPC_RECORD_SIZE + NPC_AFFINITY_OFF] = bounded(edit.value, 0, NPC_AFFINITY_MAX, 'Affinity');
      break;
    case 'board':
      if (edit.records.length !== BOARD_COUNT || edit.records.some(rec => rec.length !== BOARD_RECORD_SIZE)) {
        throw new Error('Invalid bulletin board records.');
      }
      edit.records.forEach((rec, i) => slot.set(rec, BOARD_BASE + i * BOARD_RECORD_SIZE));
      break;
    case 'letter':
      bounded((edit.recordOffset - LETTERS_BASE) / BOARD_RECORD_SIZE, 0, LETTERS_COUNT - 1, 'Letter index');
      writeText(slot, edit.recordOffset, TEXT_FIELD, edit.text, LETTER_TEXT_MAX_CHARS);
      slot[edit.recordOffset + 0xa4] = 1;
      break;
    case 'inventory_slot':
    case 'storage_slot':
    case 'dustbox_slot':
    case 'inventory_transfer':
      applyInventoryEdit(slot, edit);
      break;
    default:
      throw new Error('Unknown save edit.');
  }
}

export function applyEdits(originalPayload: Uint8Array, edits: PendingEdit[]): ApplyResult {
  const banks = resolveBanks(originalPayload);
  const original = currentSlotBytes(originalPayload, banks);
  const slot = original.slice();
  const inventoryEdits: InventoryEdit[] = [];
  for (const edit of edits) {
    if (edit.kind === 'inventory_slot' || edit.kind === 'storage_slot' || edit.kind === 'dustbox_slot' || edit.kind === 'inventory_transfer') inventoryEdits.push(edit);
    if (edit.kind === 'inventory_transfer' && !('playerIndex' in edit) && inventoryPlayer(edit) !== null) requirePlayer(original, 0);
    if ('playerIndex' in edit || ['ritch', 'bank', 'wizard_level', 'wizard_rank', 'player_name', 'shop_name', 'inventory_slot', 'storage_slot'].includes(edit.kind)) {
      requirePlayer(original, ('playerIndex' in edit ? edit.playerIndex : undefined) ?? 0);
    }
    applyOne(slot, edit);
  }
  finalizeInventoryEdits(slot, inventoryEdits);
  // Each edited record is committed to the same bank that the game loaded.
  const payload = commitSlot(originalPayload, banks, original, slot);
  const checksum = (bank: 'A' | 'B', offset: number): string =>
    '0x' + readWord(physicalBank(payload, bank), offset).toString(16).padStart(4, '0');
  return {
    payload,
    slotAChecksumHex: checksum('A', 0), slotBChecksumHex: checksum('B', 0),
    slotABodyChecksumHex: checksum('A', HEADER_LEN), slotBBodyChecksumHex: checksum('B', HEADER_LEN),
    slotAExtra0ChecksumHex: checksum('A', PLAYER_BASE), slotBExtra0ChecksumHex: checksum('B', PLAYER_BASE),
  };
}

export function rewrapForDownload(
  payload: Uint8Array,
  wrapperKind: 'dsv' | 'raw',
  originalFile: Uint8Array,
): Uint8Array {
  if (payload.length !== RAW_SIZE || detectWrapper(originalFile).kind !== wrapperKind) {
    throw new Error('Save format does not match the original file.');
  }
  if (wrapperKind === 'raw') {
    return payload;
  }
  // DSV: append the original 122-byte footer verbatim. The footer stores
  // DeSmuME chip-id metadata — preserving it byte-for-byte is the safest
  // path; if the user reloads in DeSmuME with the original cart binding
  // the emulator accepts it.
  if (originalFile.length !== RAW_SIZE + DSV_FOOTER_LEN) {
    throw new Error(
      `Cannot re-wrap as .dsv: original file is ${originalFile.length} bytes, expected ${RAW_SIZE + DSV_FOOTER_LEN}.`,
    );
  }
  const out = new Uint8Array(RAW_SIZE + DSV_FOOTER_LEN);
  out.set(payload, 0);
  out.set(originalFile.subarray(RAW_SIZE), RAW_SIZE);
  return out;
}

// ---------------------------------------------------------------------------
// Filename helper
// ---------------------------------------------------------------------------

export function suffixFilenameForEdit(name: string): string {
  const dot = name.lastIndexOf('.');
  if (dot <= 0) return name + '_edited';
  return name.slice(0, dot) + '_edited' + name.slice(dot);
}
