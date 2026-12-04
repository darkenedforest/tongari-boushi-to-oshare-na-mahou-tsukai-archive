import art from '../../../public/data/save_room_art.json';

interface FurnitureRegion {
  url: string;
  width: number;
  height: number;
  x: number;
  y: number;
  atlasWidth: number;
  atlasHeight: number;
}
interface Page {
  width: number;
  height: number;
  file: string;
  revision: string;
}
interface Catalog {
  firstId: number;
  pages: Array<Page | null>;
  sprites: number[][][];
}
const catalog: Catalog = art;
const base = import.meta.env.BASE_URL.replace(/\/$/, '');

/** Complete, direction-specific drawing for one placement. X and Y are atlas pixels. */
export function roomFurnitureArt(storedValue: number, direction: number): FurnitureRegion | null {
  if (!Number.isInteger(storedValue) || !Number.isInteger(direction) || direction < 0 || direction > 3) return null;
  const frame = catalog.sprites[storedValue - catalog.firstId]?.[direction];
  if (!frame) return null;
  const [page, x, y, width, height] = frame;
  const atlas = catalog.pages[page];
  if (!atlas) return null;
  return {url: base + '/' + atlas.file + '?v=' + atlas.revision, x, y, width, height, atlasWidth: atlas.width, atlasHeight: atlas.height};
}
