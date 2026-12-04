import { CHAR_RECORD_BASE, CHAR_RECORD_SIZE, OBJECT_LISTS_BASE, OBJECT_LIST_SIZE } from './regions';

const GOODS = 15;
const COUNTER_ITEMS = 7;
const LISTING_COUNT = GOODS + COUNTER_ITEMS;
const MAX_PLAYERS = 4;
export const SHOP_MAX_PRICE = 999900;
export const SHOP_MAX_QUANTITY = 99;

export interface ShopListing {
  playerIndex: number;
  setIndex: number;
  slotIndex: number;
  itemStored: number;
  token: number[];
  counter: boolean;
  price: number;
  quantity: number;
}

interface ShopTarget {
  kind: 'shop_listing';
  playerIndex: number;
  setIndex: number;
  slotIndex: number;
  itemStored: number;
}

export type ShopEdit = ShopTarget & (
  | { action?: 'update'; price: number; quantity: number }
  | { action: 'remove_menu_item' }
);

function word(bytes: Uint8Array, offset: number): number {
  return bytes[offset] | (bytes[offset + 1] << 8);
}

function enrolled(bytes: Uint8Array, player: number): boolean {
  return Number.isInteger(player) && player >= 0 && player < MAX_PLAYERS &&
    (bytes[6] & (1 << player)) !== 0;
}

function listingOffset(player: number, set: number, index: number): number {
  return CHAR_RECORD_BASE + player * CHAR_RECORD_SIZE + 0xa8 + set * 0x108 + index * 12;
}

function listingAt(bytes: Uint8Array, player: number, set: number, index: number): ShopListing | null {
  const offset = listingOffset(player, set, index);
  if (offset + 12 > bytes.length) return null;
  const ref = bytes[offset + 9];
  const counter = (bytes[offset + 10] & 2) !== 0;
  let tokenOffset: number;
  if (index >= GOODS) {
    // The seven counter tokens live in the player's world card.
    if (!counter || ref !== index - GOODS) return null;
    tokenOffset = CHAR_RECORD_BASE + player * CHAR_RECORD_SIZE + 0x60 + set * 35 + ref * 5;
  } else {
    // Retail shop maps 88â€“91 and 283â€“286 resolve to these two groups of
    // four object lists. The listing points to one of 32 placed objects.
    if (counter || ref >= 32) return null;
    const objectList = (set === 0 ? 28 : 39) + player;
    tokenOffset = OBJECT_LISTS_BASE + objectList * OBJECT_LIST_SIZE + ref * 9;
  }
  if (tokenOffset + 5 > bytes.length) return null;
  const itemStored = word(bytes, tokenOffset);
  if (itemStored === 0 || itemStored === 0xffff) return null;
  return {
    playerIndex: player, setIndex: set, slotIndex: index, itemStored,
    token: Array.from(bytes.subarray(tokenOffset, tokenOffset + 5)), counter,
    price: word(bytes, offset + 4) * 100,
    quantity: bytes[offset + 8],
  };
}

export function readShopListings(bytes: Uint8Array, player: number): ShopListing[] {
  if (!enrolled(bytes, player)) return [];
  const result: ShopListing[] = [];
  for (let set = 0; set < 2; set++) {
    for (let index = 0; index < LISTING_COUNT; index++) {
      const listing = listingAt(bytes, player, set, index);
      if (listing) result.push(listing);
    }
  }
  return result;
}

export function applyShopEdit(bytes: Uint8Array, edit: ShopEdit): void {
  const { playerIndex, setIndex, slotIndex } = edit;
  if (!enrolled(bytes, playerIndex) || (setIndex !== 0 && setIndex !== 1) ||
      !Number.isInteger(slotIndex) || slotIndex < 0 || slotIndex >= LISTING_COUNT) {
    throw new Error('Choose a listing in an existing playerâ€™s shop.');
  }
  const listing = listingAt(bytes, playerIndex, setIndex, slotIndex);
  if (!listing || edit.itemStored !== listing.itemStored) {
    throw new Error('This item is no longer in that shop slot.');
  }
  const offset = listingOffset(playerIndex, setIndex, slotIndex);
  if (edit.action === 'remove_menu_item') {
    if (!listing.counter) throw new Error('Only a registered menu item can be removed here.');
    const token = CHAR_RECORD_BASE + playerIndex * CHAR_RECORD_SIZE + 0x60 + setIndex * 35 + (slotIndex - GOODS) * 5;
    bytes.fill(0xff, token, token + 5);
    bytes[offset + 4] = 0;
    bytes[offset + 5] = 0;
    bytes[offset + 8] = 0;
    return;
  }
  const { price, quantity } = edit;
  if (!Number.isInteger(price) || price < 0 || (price > SHOP_MAX_PRICE && price !== listing.price) || price % 100 !== 0) {
    throw new Error('Use a price from 0 to 999,900 Ritch in steps of 100.');
  }
  if (!Number.isInteger(quantity) || quantity < 0 || (quantity > SHOP_MAX_QUANTITY && quantity !== listing.quantity)) {
    throw new Error('Use a whole number from 0 to ' + SHOP_MAX_QUANTITY + '.');
  }
  const hundreds = price / 100;
  bytes[offset + 4] = hundreds & 255;
  bytes[offset + 5] = hundreds >>> 8;
  bytes[offset + 8] = quantity;
}
