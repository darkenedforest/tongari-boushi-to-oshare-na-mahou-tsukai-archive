// Native arrival copies these taste values from NpcDataVlg.lzs (record +4).
// Retail Rev 1 and English v2.81 agree across the entire 1,120-byte subset.
// SHA-256 5f469811d15cebc3cf4172921c22e05ba0a75715974f6631f721467c3c15b8d6
// All 140 records have the same four range bytes, 0x0f, at +8.
const TASTES = [
  [56, 24, 88, 32],
  [56, 80, 48, 32],
  [80, 32, 64, 16],
  [56, 24, 80, 40],
  [72, 40, 88, 56],
  [96, 32, 56, 80],
  [56, 88, 72, 32],
  [64, 80, 48, 56],
  [56, 40, 88, 72],
  [56, 72, 48, 88],
  [56, 40, 72, 24],
] as const;

const TASTE_INDEX = [
  0, 1, 2, 3, 4, 5, 6, 7, 5, 2, 8, 1, 4, 8,
  1, 9, 5, 7, 1, 7, 3, 0, 4, 1, 4, 10, 2, 0,
  6, 1, 4, 6, 10, 9, 4, 7, 0, 4, 3, 4, 2, 0,
  4, 0, 4, 6, 10, 8, 4, 3, 9, 7, 5, 1, 9, 10,
  8, 7, 4, 10, 2, 4, 3, 0, 1, 7, 10, 9, 6, 5,
  2, 0, 5, 10, 9, 5, 4, 10, 4, 1, 4, 1, 4, 6,
  3, 8, 3, 10, 9, 2, 4, 8, 1, 3, 4, 10, 5, 4,
  7, 10, 4, 10, 7, 4, 6, 5, 3, 7, 10, 5, 2, 9,
  0, 1, 8, 2, 8, 4, 9, 0, 9, 2, 9, 0, 8, 4,
  5, 6, 5, 5, 7, 10, 2, 0, 4, 9, 4, 7, 3, 10,
] as const;

export function residentTastes(npcId: number): readonly number[] {
  return TASTES[TASTE_INDEX[npcId - 1000]];
}
