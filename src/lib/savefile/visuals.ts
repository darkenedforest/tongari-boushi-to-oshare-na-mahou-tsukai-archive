import data from '../../../public/data/save_visuals.json';
import assets from '../../../public/data/version.json';

export type SaveIconKind = 'item' | 'npc' | 'character' | 'furniture' | 'surface' | 'preview' | 'star';
export interface SaveIconRegion {
  url: string;
  x: number;
  y: number;
  size: number;
  width: number;
  height: number;
}

const base = import.meta.env.BASE_URL.replace(/\/$/, '');
const variants = new Set(data.variantItems);
const merchandise: Readonly<Record<string, string>> = data.merchandise;
const furniture: Readonly<Record<string, string>> = data.furniture;
const surfaces: Readonly<Record<string, { file: string; width: number; height: number }>> = data.surfaces;
const characters: Readonly<Record<string, string>> = data.characters;

/** Items use the positional item-name ID (iid). Residents use the game speaker ID. */
export function saveIcon(
  kind: SaveIconKind,
  id: number | null | undefined,
  metadataByte4 = 0,
): SaveIconRegion | null {
  if (kind === 'star') {
    return id === 1 ? {
      url: base + '/images/save-editor/star.png?v=' + data.starRevision,
      x: 0, y: 0, size: 16, width: 16, height: 16,
    } : null;
  }
  if (kind === 'preview') {
    if (id == null || !Number.isInteger(id)) return null;
    if (surfaces[id]) return saveIcon('surface', id);
    if (variants.has(id) && ((metadataByte4 >> 1) & 7)) return saveIcon('item', id, metadataByte4);
    const ref = furniture[id] ?? merchandise[id];
    if (ref) return { url: base + '/images/3d/' + ref + '.png?v=' + assets.version, x: 0, y: 0, size: 192, width: 192, height: 192 };
    return saveIcon('item', id, metadataByte4);
  }
  if (kind === 'surface') {
    if (id == null || !Number.isInteger(id)) return null;
    const swatch = surfaces[id];
    if (!swatch) return null;
    const size = Math.min(swatch.width, swatch.height);
    return {
      url: base + '/3d-tex/' + swatch.file,
      x: (swatch.width - size) / 2, y: (swatch.height - size) / 2,
      size, width: swatch.width, height: swatch.height,
    };
  }
  if (kind === 'character' || kind === 'furniture') {
    if (id == null || !Number.isInteger(id)) return null;
    const ref = (kind === 'character' ? characters : furniture)[id];
    return ref ? { url: base + '/images/3d/' + ref + '.png?v=' + assets.version, x: 0, y: 0, size: 192, width: 192, height: 192 } : null;
  }

  let tile: number;
  const atlas = kind === 'item' ? data.itemAtlas : data.residentAtlas;
  if (kind === 'npc') {
    if (id === null) tile = 140;
    else if (id != null && Number.isInteger(id) && id >= 1000 && id <= 1139) tile = id - 1000;
    else return null;
  } else {
    if (id == null || !Number.isInteger(id) || id < 0 || id >= data.itemIcons.length) return null;
    tile = data.itemIcons[id];
    const variant = (metadataByte4 >> 1) & 7;
    if (variant && variants.has(id)) tile = (tile - 444) * 4 + 466 + variant;
  }
  if (tile < 0 || tile >= atlas.count) return null;
  const size = 32;
  const cols = atlas.width / size;
  return {
    url: base + '/' + atlas.file + '?v=' + atlas.revision,
    x: (tile % cols) * size, y: Math.floor(tile / cols) * size,
    size, width: atlas.width, height: atlas.height,
  };
}
