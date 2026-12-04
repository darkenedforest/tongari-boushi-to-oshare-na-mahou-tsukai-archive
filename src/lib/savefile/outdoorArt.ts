import data from '../../../public/data/save_garden_art.json';
import type { SaveIconRegion } from './visuals';

const base = import.meta.env.BASE_URL.replace(/\/$/, '');
const states: Readonly<Record<string, Readonly<Record<string, number>>>> = data.bindings;

/** Native outdoor model for this exact five-byte tile, pictured in standard daylight colors. */
export function gardenArt(storedId: number, attributes: number): SaveIconRegion | null {
  if (!Number.isInteger(storedId) || !Number.isInteger(attributes)) return null;
  const tile = states[storedId]?.[attributes];
  if (tile === undefined) return null;
  const size = data.cell;
  return {
    url: base + '/images/save-editor/garden.webp?v=' + data.revision,
    x: tile % data.columns * size,
    y: Math.floor(tile / data.columns) * size,
    size,
    width: data.width,
    height: data.height,
  };
}
