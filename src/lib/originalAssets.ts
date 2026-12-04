export interface PackedAsset {
  url: string;
  offset: number;
  length: number;
  mime?: string;
  filename?: string;
  sha256?: string;
}

export interface NativeModelPose {
  status: 'native_motion' | 'native_shape' | 'transparent_material' | 'hidden_rest_pose';
  untextured?: boolean; clip?: string; time?: number; shape?: number;
  direction?: [number,number,number]; crop?: [number,number,number];
}

export interface OriginalAsset {
  id: string;
  kind?: string;
  category: string;
  source_container: string;
  member?: (number | string)[];
  format: string;
  label_en?: string;
  label_jp?: string;
  status: string;
  status_note?: string;
  sha256?: string;
  bindings?: string[];
  binding_method?: string;
  aliases?: (string | {source_container: string; member?: (number | string)[]})[];
  model_index?: number;
  animation_set?: string;
  animation_clip?: string;
  sequences?: number;
  tiles?: number;
  palette_colors?: number;
  palette_variants?: {label: string; preview: PackedAsset; palette?: string; bank?: number}[];
  width?: number;
  height?: number;
  bpp?: number;
  frames?: number;
  frame_count?: number;
  colors?: number;
  sample_rate?: number;
  channels?: number;
  duration_seconds?: number;
  preview?: PackedAsset;
  original?: PackedAsset;
  png_path?: string;
  animation_path?: string;
  audio_path?: string;
  model_id?: string;
  pose?: NativeModelPose;
  model?: PackedAsset;
  animation?: PackedAsset;
  timeline?: PackedAsset;
  item_names?: string[];
  preview_duration_seconds?: number;
}

export interface CatalogShard {
  url: string;
  count: number;
  source_first?: string;
  source_last?: string;
  formats?: string[];
  preview_count?: number;
  previews_first?: boolean;
  kind?: string;
  label?: string;
  collection: string;
  category?: string;
  records?: OriginalAsset[];
}

interface CatalogIndex {
  source: { revision: string; romSha256: string };
  previews_first?: boolean;
  records?: OriginalAsset[];
  categories?: (string | {id: string; label?: string; count?: number})[] | Record<string, number>;
  shards?: Omit<CatalogShard, 'collection'>[];
}

export function resourceUrl(path: string, sourceUrl: string): string {
  return new URL(path, new URL(sourceUrl, window.location.href)).href;
}

// Use the same public, CORS-enabled Cloud Storage endpoint as the ROM patcher.
export function mediaUrl(path: string, sourceUrl: string): string {
  const url = new URL(resourceUrl(path, sourceUrl));
  if (url.origin === 'https://storage.googleapis.com' && !url.pathname.startsWith('/download/storage/')) {
    const [, bucket, ...object] = url.pathname.split('/');
    if (bucket && object.length) {
      return 'https://storage.googleapis.com/download/storage/v1/b/' + encodeURIComponent(bucket) +
        '/o/' + encodeURIComponent(decodeURIComponent(object.join('/'))) + '?alt=media';
    }
  }
  return url.href;
}

// Direct previews belong to the archive, even when their metadata comes from a remote shard.
export function directPreviewUrl(path: string): string {
  const archive = new URL(import.meta.env.BASE_URL.replace(/\/?$/, '/'), window.location.origin);
  return mediaUrl(path, archive.href);
}

async function readJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error('HTTP ' + res.status + ' while loading the asset index.');
  if (!/\.gz(?:[?]|$)/i.test(decodeURIComponent(url))) return res.json();
  const bytes = new Uint8Array(await res.arrayBuffer());
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
    const decoded = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    return new Response(decoded).json();
  }
  return JSON.parse(new TextDecoder().decode(bytes));
}

export interface AssetIndex {
  collection: string;
  categories: {id: string; label: string}[];
  shards: CatalogShard[];
}

export async function readIndex(path: string, collection: string, signal: AbortSignal): Promise<AssetIndex> {
  const url = resourceUrl(path, window.location.href);
  const index = await readJson<CatalogIndex>(url, signal);
  let shards: CatalogShard[];
  if (index.shards) {
    shards = index.shards.map(shard => ({ previews_first: index.previews_first, ...shard, collection, url: resourceUrl(shard.url, url) }));
  } else if (index.records) {
    const hasPreview = (r: OriginalAsset) => Boolean(previewType(r) || r.model || r.model_id);
    const ready = index.records.filter(hasPreview);
    shards = [{url,collection,count:index.records.length,preview_count:ready.length,previews_first:true,
      records: [...ready,...index.records.filter(r => !hasPreview(r))]}];
  } else {
    throw new Error('Unrecognized asset index.');
  }
  const supplied = index.categories;
  const categories = Array.isArray(supplied) ? supplied : supplied ? Object.keys(supplied)
    : [...new Set((index.records ?? []).map(r => r.category))];
  return {collection, shards, categories: categories.map(c => typeof c === 'string'
    ? {id: c, label: c.replace(/_/g, ' ')} : {id: c.id, label: c.label || c.id})};
}

// Only the small set of recently viewed metadata shards stays resident.
const shardCache = new Map<string, OriginalAsset[]>();
export async function readShard(shard: CatalogShard, signal: AbortSignal): Promise<OriginalAsset[]> {
  if (shard.records) return shard.records;
  const cached = shardCache.get(shard.url);
  if (cached) {
    shardCache.delete(shard.url);
    shardCache.set(shard.url, cached);
    return cached;
  }
  const json = await readJson<OriginalAsset[] | {records: OriginalAsset[]}>(mediaUrl(shard.url, window.location.href), signal);
  const rows = Array.isArray(json) ? json : json.records;
  if (!rows || rows.length !== shard.count) throw new Error('Asset index size mismatch.');
  shardCache.set(shard.url, rows);
  if (shardCache.size > 4) shardCache.delete(shardCache.keys().next().value!);
  return rows;
}

const wholePacks = new Map<string, Blob>();
const firstReads = new Map<string, Promise<unknown>>();
const partialSupported = new Set<string>();
const PACK_LIMIT = 32 * 1024 * 1024;

function storeWhole(url: string, blob: Blob) {
  wholePacks.set(url, blob);
  let held = [...wholePacks.values()].reduce((sum, b) => sum + b.size, 0);
  for (const [key, value] of wholePacks) {
    if (held <= PACK_LIMIT) break;
    held -= value.size;
    wholePacks.delete(key);
  }
}

export async function readPacked(ref: PackedAsset, shardUrl: string, signal?: AbortSignal): Promise<Blob> {
  const url = mediaUrl(ref.url, shardUrl);
  const end = ref.offset + ref.length;
  if (!Number.isSafeInteger(ref.offset) || ref.offset < 0 ||
      !Number.isSafeInteger(ref.length) || ref.length < 0 || !Number.isSafeInteger(end)) {
    throw new Error('Invalid asset byte range.');
  }
  if (!ref.length) return new Blob([], {type: ref.mime});
  const slice = (whole: Blob) => {
    if (whole.size < end) throw new Error('The asset pack is incomplete.');
    return whole.slice(ref.offset, end, ref.mime);
  };
  async function request() {
    const res = await fetch(url, { headers: {Range: 'bytes=' + ref.offset + '-' + (end - 1)}, signal });
    if (res.status === 206) {
      const range = res.headers.get('content-range');
      if (range && !range.startsWith('bytes ' + ref.offset + '-' + (end - 1) + '/')) {
        throw new Error('The server returned a different byte range.');
      }
      const blob = await res.blob();
      if (blob.size !== ref.length) throw new Error('The asset download was incomplete.');
      partialSupported.add(url);
      return blob.slice(0, ref.length, ref.mime);
    }
    if (res.status !== 200) throw new Error('Asset request failed (HTTP ' + res.status + ').');
    if (Number(res.headers.get('content-length')) > PACK_LIMIT) throw new Error('This pack requires HTTP range support.');
    const whole = await res.blob();
    if (whole.size > PACK_LIMIT) throw new Error('This pack requires HTTP range support.');
    storeWhole(url, whole);
    return slice(whole);
  }
  // Probe a new pack once so a server returning 200 cannot send a full pack per tile.
  while (!partialSupported.has(url)) {
    const whole = wholePacks.get(url);
    if (whole) return slice(whole);
    const inFlight = firstReads.get(url);
    if (inFlight) {
      await inFlight.catch(() => {});
      signal?.throwIfAborted();
      continue;
    }
    const first = request();
    firstReads.set(url, first);
    try { return await first; } finally { firstReads.delete(url); }
  }
  return request();
}

export function previewType(row: OriginalAsset): string {
  if (row.preview?.mime) return row.preview.mime.split('/')[0];
  if (row.audio_path) return 'audio';
  if (row.png_path || row.animation_path) return 'image';
  return '';
}

export function sourceLabel(row: Pick<OriginalAsset, 'source_container' | 'member'>) {
  return row.source_container + (row.member?.length ? ' [' + row.member.join(' / ') + ']' : '');
}

export function assetTitle(row: OriginalAsset) {
  return row.label_en || row.label_jp || row.original?.filename ||
    (row.source_container.split('/').pop() || row.id) + (row.member?.length ? ' · ' + row.member.join('.') : '');
}
