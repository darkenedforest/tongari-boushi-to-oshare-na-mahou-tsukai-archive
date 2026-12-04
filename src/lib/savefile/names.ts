import { nameGlyphAdvance } from './nameGlyphs';

// DS Game 3 names occupy fixed UTF-16LE spans with a trailing zero code unit.
// Player and shop share a 0x438-byte world card: player is at +0, shop is at
// +0x16, and the first following non-name byte is +0x48 (ARM9 0x0201B9D8).
export const PLAYER_NAME_WIDTH = 0x16;
export const SHOP_NAME_WIDTH = 0x48 - PLAYER_NAME_WIDTH;
// School ends where the saved timestamp starts.
export const SCHOOL_NAME_WIDTH = 0x494 - 0x47e;

export const PLAYER_NAME_MAX_CHARS = PLAYER_NAME_WIDTH / 2 - 1;
export const SHOP_NAME_MAX_CHARS = SHOP_NAME_WIDTH / 2 - 1;
export const SCHOOL_NAME_MAX_CHARS = SCHOOL_NAME_WIDTH / 2 - 1;

export type GameName = 'player' | 'school' | 'shop';
const FIELD = {
  player: { label: 'Player name', units: PLAYER_NAME_MAX_CHARS, pixels: 60 },
  school: { label: 'School name', units: SCHOOL_NAME_MAX_CHARS, pixels: 60 },
  shop: { label: 'Shop name', units: SHOP_NAME_MAX_CHARS, pixels: 120 },
} as const;

/** Overlay 111 tests the UTF-16 buffer and the displayed width before insertion.
 * Give changed fields the same checks and preserve untouched legacy strings. */
export function nameIssue(kind: GameName, value: string): string | null {
  const field = FIELD[kind];
  if (value.length > field.units) return `${field.label} must fit in ${field.units} characters.`;
  let width = 0;
  for (const glyph of value) {
    const code = glyph.codePointAt(0)!;
    const advance = nameGlyphAdvance(code);
    if (code === 0x25bc) return `${field.label} must stay on one line.`;
    if (advance === null || code > 0xffff || code < 0x20) {
      return `${field.label} contains a character outside the game font (U+${code.toString(16).toUpperCase().padStart(4, '0')}).`;
    }
    width += advance;
  }
  return width > field.pixels
    ? `${field.label} is ${width} pixels wide. The game allows ${field.pixels}.`
    : null;
}
