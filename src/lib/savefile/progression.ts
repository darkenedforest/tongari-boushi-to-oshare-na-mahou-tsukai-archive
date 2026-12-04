/** Player progression shown by the retail wizard license and Shop Info cards. */
import {
  HEADER_PLAYER_MASK,
  PLAYER_RECORD_BASE,
  PLAYER_RECORD_COUNT,
  PLAYER_RECORD_SIZE,
  PR_EQUIPPED,
  PR_VARS,
  WIZARD_RANK_NAMES,
} from './regions';

export const WIZARD_LICENSE_RANKS: readonly string[] = WIZARD_RANK_NAMES;
export const MEISTER_RANK_NAMES: readonly string[] = [
  'Apprentice Meister', 'One-Star Meister', 'Two-Star Meister', 'Three-Star Meister',
  'Four-Star Meister', 'Royal Meister',
];
export const DESIGNER_RANK_NAMES: readonly string[] = [
  'Fashion Apprentice', 'One-Star Style Leader', 'Two-Star Style Leader',
  'Three-Star Style Leader', 'Four-Star Style Leader', 'Five-Star Style Leader',
];
export const LICENSE_TITLE_NAMES: readonly string[] = [
  'Apprentice Magus', '1-Star Magus', '2-Star Magus', '3-Star Magus', '4-Star Magus', 'Grand Magus',
];
export const WAND_NAMES: readonly string[] = [
  'Star Staff', 'Ring Wand', 'Pretty Cane', 'Crystal Cane', 'Magical Parasol', 'Magic Hand',
  'Skull Staff', 'Sunflower Cane', 'Wooden Cane', 'Poseidon Staff', 'Thunder Cane', "Gentleman's Cane",
];
const FIRST_TITLE = 5750;
const FIRST_WAND = 0xea60;
const LAST_WAND = 0xeb97;
const WAND_FLAGS = PR_VARS + 0x11f;
const EQUIP_SIZE = 5;
export const MEISTER_LEVEL_MAX = 50;
const TOWN_SCRIPT_VARIABLES = 0x1cad0;
const MEISTER_LEVELS = TOWN_SCRIPT_VARIABLES + 0x16a;
const DESIGNER_RANKS = TOWN_SCRIPT_VARIABLES + 0x318;
const OUTFIT_TABLE = 0x117b;
const OUTFIT_SIZE = 0x1f;
const OUTFIT_COUNT = 12;
const AWARDED_MEISTER_RANK = 0x1fd8 + 0x225;

/** Overlay 91 selects cell remainder-1 from makeprofile.lzs (NCER member 15).
 * Cell zero draws one star, and the final cell draws ten. */
export function wizardLicense(level: number): { badgeTier: number; stars: number } {
  if (!Number.isInteger(level) || level < 0 || level > 255) {
    throw new RangeError('Invalid wizard level byte.');
  }
  return {
    badgeTier: Math.min(5, Math.floor(level / 10)),
    stars: level >= 50 ? 10 : level % 10,
  };
}

/** Native Shop Info getters at 0x0201A220 and 0x0201A23C. Both read the
 * same town-array byte through 0x0201A1F0. The ceremony has a separate record. */
export function meisterLicense(level: number): { rank: number; stars: number } {
  return { rank: Math.min(5, Math.floor(level / 10)), stars: level % 10 };
}

function playerRecord(slot: Uint8Array, playerIndex: number): number {
  if (!Number.isInteger(playerIndex) || playerIndex < 0 || playerIndex >= PLAYER_RECORD_COUNT) {
    throw new RangeError('Unknown player slot.');
  }
  const record = PLAYER_RECORD_BASE + playerIndex * PLAYER_RECORD_SIZE;
  if (slot.length < record + PLAYER_RECORD_SIZE || !(slot[HEADER_PLAYER_MASK] & (1 << playerIndex))) {
    throw new RangeError('This player has no saved character.');
  }
  return record;
}

function licenseEquipment(slot: Uint8Array, record: number) {
  const titleAt = record + PR_EQUIPPED + 7 * EQUIP_SIZE;
  const title = (slot[titleAt] | slot[titleAt + 1] << 8) - FIRST_TITLE;
  const flags = slot[record + WAND_FLAGS];
  const wandAt = record + PR_EQUIPPED + ((flags & 0x40) ? 6 : 8) * EQUIP_SIZE;
  const wandToken = slot[wandAt] | slot[wandAt + 1] << 8;
  const encoded = LAST_WAND - wandToken;
  const hasWand = wandToken >= FIRST_WAND && wandToken <= LAST_WAND;
  return {
    titleAt, wandAt, wandToken,
    licenseTitleIndex: title >= 0 && title < LICENSE_TITLE_NAMES.length ? title : null,
    wandType: hasWand ? encoded % WAND_NAMES.length : null,
    wandVisible: hasWand && !(flags & 0x20),
  };
}

export function readPlayerProgress(slot: Uint8Array, playerIndex: number) {
  const record = playerRecord(slot, playerIndex);
  const meisterLevel = slot[MEISTER_LEVELS + playerIndex];
  const { rank, stars } = meisterLicense(meisterLevel);
  const { licenseTitleIndex, wandType, wandVisible } = licenseEquipment(slot, record);
  return {
    meisterLevel, meisterRank: rank, meisterStars: stars,
    licenseTitleIndex, wandType, wandVisible,
    designerRank: slot[DESIGNER_RANKS + playerIndex],
    awardedMeisterRank: slot[record + AWARDED_MEISTER_RANK],
  };
}

export type ProgressEdit =
  | { kind: 'meister_level'; playerIndex: number; value: number }
  | { kind: 'designer_rank'; playerIndex: number; value: number }
  | { kind: 'license_title'; playerIndex: number; value: number }
  | { kind: 'license_wand'; playerIndex: number; value: number };

/** Accepts a single slot body. The shared writer owns bank selection and checksum repair. */
export function applyProgressEdit(slot: Uint8Array, edit: ProgressEdit): void {
  const record = playerRecord(slot, edit.playerIndex);
  if (edit.kind === 'license_title' || edit.kind === 'license_wand') {
    const equip = licenseEquipment(slot, record);
    let offset: number, token: number;
    if (edit.kind === 'license_title') {
      if (equip.licenseTitleIndex === null) throw new RangeError('This player has no recognized title equipped.');
      if (!Number.isInteger(edit.value) || edit.value < 0 || edit.value >= LICENSE_TITLE_NAMES.length) {
        throw new RangeError('Unknown license title.');
      }
      offset = equip.titleAt;
      token = FIRST_TITLE + edit.value;
    } else {
      if (equip.wandType === null) throw new RangeError('This player has no recognized wand equipped.');
      if (!Number.isInteger(edit.value) || edit.value < 0 || edit.value >= WAND_NAMES.length) {
        throw new RangeError('Unknown wand.');
      }
      // The type is the remainder of (0xEB97 - token) / 12. Keep the quotient.
      offset = equip.wandAt;
      token = equip.wandToken + equip.wandType - edit.value;
    }
    slot[offset] = token & 0xff;
    slot[offset + 1] = token >>> 8;
    return;
  }
  if (edit.kind === 'designer_rank') {
    if (!Number.isInteger(edit.value) || edit.value < 0 || edit.value >= DESIGNER_RANK_NAMES.length) {
      throw new RangeError('Designer rank must be between 0 and 5.');
    }
    // ARM9 0x0201A3DC also updates the twelve outfit rank stamps.
    slot[DESIGNER_RANKS + edit.playerIndex] = edit.value;
    for (let i = 0; i < OUTFIT_COUNT; i++) {
      slot[record + OUTFIT_TABLE + i * OUTFIT_SIZE] = edit.value;
    }
    return;
  }
  if (edit.kind !== 'meister_level' || !Number.isInteger(edit.value) ||
      edit.value < 0 || edit.value > MEISTER_LEVEL_MAX) {
    throw new RangeError('Meister level must be between 0 and 50.');
  }
  slot[MEISTER_LEVELS + edit.playerIndex] = edit.value;
}
