import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import {
  assetTitle, directPreviewUrl, previewType, readIndex, readPacked, readShard, sourceLabel,
  type AssetIndex, type CatalogShard, type OriginalAsset, type PackedAsset,
} from '../lib/originalAssets';
import './AssetGallery.css';

const ModelPreview = lazy(() => import('./ThreeViewer').then(m => ({default: m.OriginalModelPreview})));
const PAGE_SIZE = 48;
const collections = [
  {id: '2d', label: '2D graphics', file: 'original-2d.json'},
  {id: 'media', label: 'Models, textures and animations', file: 'original-media.json'},
  {id: 'audio', label: 'Audio', file: 'original-audio.json'},
  {id: 'wifi', label: 'Nintendo Wi-Fi setup', file: 'original-wifi.json'},
  {id: 'wifi-audio', label: 'Nintendo Wi-Fi setup audio', file: 'original-wifi-audio.json'},
];
interface Item { row: OriginalAsset; shard: CatalogShard }
interface Result { shard: CatalogShard; matches?: number[]; start?: number; count: number }
const words = (s: string) => s.replace(/[_-]/g, ' ');

function MediaPreview({item, tile = false}: {item: Item; tile?: boolean}) {
  const {row, shard} = item;
  const kind = previewType(row);
  const element = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(!tile);
  const [blobUrl, setBlobUrl] = useState('');
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const packed = row.preview;
  const direct = kind === 'audio' ? row.audio_path : row.animation_path || row.png_path;
  const canShow = kind === 'image' || (!tile && (kind === 'audio' || kind === 'video'));

  useEffect(() => {
    if (!tile || visible || !element.current) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) { setVisible(true); observer.disconnect(); }
    }, {rootMargin: '160px'});
    observer.observe(element.current);
    return () => observer.disconnect();
  }, [tile, visible]);

  useEffect(() => {
    if (!visible || !canShow || !packed) return;
    const abort = new AbortController();
    let url = '';
    readPacked(packed, shard.url, abort.signal).then(file => {
      if (!abort.signal.aborted) { url = URL.createObjectURL(file); setBlobUrl(url); }
    }).catch(() => { if (!abort.signal.aborted) setFailed(true); });
    return () => { abort.abort(); if (url) URL.revokeObjectURL(url); };
  }, [visible, packed, shard.url, retry, canShow]);

  const url = packed ? blobUrl : direct && visible ? directPreviewUrl(direct) : '';
  return <div ref={element} className={'asset-media' + (tile ? ' asset-thumbnail' : '')}>
    {failed ? <span>Preview unavailable{!tile && <button onClick={() => {
      setBlobUrl(''); setFailed(false); setRetry(retry + 1);
    }}>Retry</button>}</span>
    : !canShow ? <span className="asset-format">{kind === 'audio' ? 'Audio' : row.format || 'Native file'}</span>
    : !url ? <span role={tile ? undefined : 'status'}>Loading…</span>
    : kind === 'audio' ? <audio src={url} controls preload="metadata" onError={() => setFailed(true)} />
    : kind === 'video' ? <video src={url} controls preload="metadata" onError={() => setFailed(true)} />
    : <img src={url} alt={tile ? '' : assetTitle(row)} onError={() => setFailed(true)} />}
  </div>;
}

function Download({refData, fallbackName, shard, children}: {
  refData: PackedAsset; fallbackName: string; shard: CatalogShard; children: string
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);
  async function download() {
    const controller = new AbortController();
    abort.current = controller; setBusy(true); setError('');
    try {
      const file = await readPacked(refData, shard.url, controller.signal);
      if (refData.sha256) {
        const bytes = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
        const digest = Array.from(new Uint8Array(bytes), n => n.toString(16).padStart(2, '0')).join('');
        if (digest !== refData.sha256.toLowerCase()) throw new Error('The file checksum did not match.');
      }
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(file);
      const a = document.createElement('a');
      a.href = url; a.download = (refData.filename || fallbackName).replace(/[\\/:*?"<>|]/g, '_');
      document.body.append(a); a.click(); a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) { if (!controller.signal.aborted) setError(String(err)); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <span><button className="asset-action" disabled={busy} onClick={download}>
    {busy ? 'Preparing download…' : children}
  </button>{error && <span role="alert">{error}</span>}</span>;
}

function AssetDetail({item, base, close}: {item: Item; base: string; close: () => void}) {
  const {row, shard} = item;
  const dialog = useRef<HTMLDialogElement>(null);
  const [viewModel, setViewModel] = useState(false);
  const [modelFiles, setModelFiles] = useState<{url?: string; motion?: string} | null>(null);
  const [modelError, setModelError] = useState('');
  const [paletteIndex, setPaletteIndex] = useState(0);
  const palette = row.palette_variants?.[paletteIndex];
  const rendered = palette ? {...item, row: {...row, preview: palette.preview}} : item;
  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    el.showModal();
    return () => el.close();
  }, [modelFiles]);
  useEffect(() => {
    if (!viewModel || !(row.model || (row.model_id && row.animation))) return;
    const controller = new AbortController(); const blobs: string[] = [];
    async function load(ref?: PackedAsset) {
      if (!ref) return undefined;
      const blob = await readPacked(ref,shard.url,controller.signal);
      controller.signal.throwIfAborted();
      const url = URL.createObjectURL(blob); blobs.push(url); return url;
    }
    Promise.all([load(row.model),load(row.animation)]).then(([url,motion]) => {
      if (!controller.signal.aborted) setModelFiles({url,motion});
    }).catch(err => { if (!controller.signal.aborted) {setModelError(String(err));setViewModel(false);} });
    return () => {controller.abort(); blobs.forEach(url=>URL.revokeObjectURL(url));};
  }, [viewModel,row.model,row.animation,row.model_id,shard.url]);
  if (modelFiles) return <Suspense fallback={<p role="status">Opening model…</p>}>
    <ModelPreview {...modelFiles} modelId={row.model_id} base={base} clip={row.animation_clip} pose={row.pose}
      name={assetTitle(row)} category={row.category} onClose={() => {setViewModel(false);setModelFiles(null);}} />
  </Suspense>;
  const viewerLink = new URLSearchParams();
  if (row.model_id) viewerLink.set('model',row.model_id);
  if (row.animation_set) viewerLink.set('set',row.animation_set);
  if (row.animation_clip) viewerLink.set('clip',row.animation_clip);
  const frameCount = row.frame_count ?? row.frames;
  const name = assetTitle(row);
  return <dialog ref={dialog} aria-labelledby="original-asset-title" className="asset-dialog"
    onCancel={close} onClick={e => { if (e.target === e.currentTarget) close(); }}>
    <section>
      <div className="asset-detail-head"><div><h2 id="original-asset-title">{name}</h2>
        {row.label_jp && row.label_jp !== name && <p lang="ja">{row.label_jp}</p>}</div>
        <button autoFocus aria-label="Close" onClick={close}>×</button></div>
      {previewType(rendered.row) && <MediaPreview key={paletteIndex} item={rendered} />}
      {!!row.palette_variants?.length && row.palette_variants.length > 1 && <label className="asset-palette">Palette
        <select aria-label="Original palette" value={paletteIndex} onChange={e => setPaletteIndex(Number(e.target.value))}>
          {row.palette_variants.map((v,i) => <option key={i} value={i}>{v.label}</option>)}
        </select>
      </label>}
      {row.status_note && <p className="asset-note">{row.status_note}</p>}
      <dl>
        <dt>Source</dt><dd><a href={base+'/assets/?'+new URLSearchParams({collection:shard.collection,view:'all',source:row.source_container,q:row.source_container})}>
          <code>{row.source_container}</code></a>{row.member?.length ? ' ['+row.member.join(' / ')+']' : ''}</dd>
        <dt>Format</dt><dd>{row.format}</dd>
        <dt>Category</dt><dd>{words(row.category)}</dd>
        {row.width && row.height ? <><dt>Dimensions</dt><dd>{row.width} × {row.height}</dd></> : null}
        {row.bpp ? <><dt>Bit depth</dt><dd>{row.bpp} bpp</dd></> : null}
        {typeof frameCount === 'number' && <><dt>Frames</dt><dd>{frameCount}</dd></>}
        {typeof row.colors === 'number' && <><dt>Palette</dt><dd>{row.colors} colours</dd></>}
        {row.channels ? <><dt>Channels</dt><dd>{row.channels}</dd></> : null}
        {row.preview_duration_seconds != null && <><dt>Preview length</dt><dd>{Number(row.preview_duration_seconds.toFixed(2))} seconds</dd></>}
        {row.sample_rate ? <><dt>Sample rate</dt><dd>{row.sample_rate.toLocaleString()} Hz</dd></> : null}
        {palette?.palette && <><dt>Palette source</dt><dd><code>{palette.palette}</code>{palette.bank != null ? ' · bank '+palette.bank : ''}</dd></>}
        {row.model_index != null && <><dt>Model index</dt><dd>{row.model_index}</dd></>}
        {row.sequences != null && <><dt>Sequences</dt><dd>{row.sequences}</dd></>}
        {row.tiles != null && <><dt>Tiles</dt><dd>{row.tiles}</dd></>}
        {row.animation_set && <><dt>Animation set</dt><dd>{row.animation_set}{row.animation_clip ? ' · '+row.animation_clip : ''}</dd></>}
        {row.bindings?.length ? <><dt>Preview sources</dt><dd>{row.bindings.map((b,i) => <a key={i} className="asset-binding"
          href={base+'/assets/?'+new URLSearchParams({collection:shard.collection,view:'all',q:b,asset:b,source:b.split('#')[0]})}><code>{b}</code></a>)}</dd></> : null}
        {row.original && <><dt>Original size</dt><dd>{row.original.length.toLocaleString()} bytes</dd></>}
      </dl>
      {(row.item_names?.length ?? 0) > 1 && <details><summary>Items using this icon ({row.item_names!.length})</summary>
        <ul>{row.item_names!.map(name => <li key={name}>{name}</li>)}</ul>
      </details>}
      {!!row.aliases?.length && <details><summary>Other source locations ({row.aliases.length})</summary>
        <ul>{row.aliases.map((a,i) => <li key={i}><code>{typeof a === 'string' ? a : sourceLabel(a)}</code></li>)}</ul>
      </details>}
      <div className="asset-actions">
        {row.model_id && !row.animation ? <a className="asset-action" href={base+'/3d-models/?'+viewerLink}>{row.animation_set ? 'Play on model' : 'Open 3D viewer'}</a>
          : (row.model || (row.animation && row.model_id)) && <button className="asset-action" disabled={viewModel} onClick={() => {setModelError(''); setViewModel(true);}}>
            {viewModel ? 'Opening model…' : row.animation ? 'Play on model' : 'Open 3D viewer'}</button>}
        {row.original && <Download shard={shard} refData={row.original.sha256 || !row.sha256 ? row.original : {...row.original,sha256:row.sha256}} fallbackName={row.id+'.'+row.format.toLowerCase()}>Download original</Download>}
        {rendered.row.preview && <Download shard={shard} refData={rendered.row.preview} fallbackName={row.id+'.'+(rendered.row.preview.mime?.split('/')[1] || 'bin')}>Download preview</Download>}
        {!row.preview && (row.audio_path || row.animation_path || row.png_path) && <a className="asset-action"
          href={directPreviewUrl((row.audio_path || row.animation_path || row.png_path)!)} target="_blank" rel="noreferrer">Open preview file</a>}
        {row.timeline && <Download shard={shard} refData={row.timeline} fallbackName={row.id+'.json'}>Download frame data</Download>}
        {row.animation && <Download shard={shard} refData={row.animation} fallbackName={row.id+'.glb'}>Download animation GLB</Download>}
        {row.model && <Download shard={shard} refData={row.model} fallbackName={row.id+'.glb'}>Download GLB</Download>}
      </div>
      {modelError && <p role="alert">{modelError}</p>}
    </section>
  </dialog>;
}

export default function AssetGallery({base, stamp, modelsOnly = false}: {base: string; stamp: string; modelsOnly?: boolean}) {
  const [indexes, setIndexes] = useState<AssetIndex[]>([]);
  const [retry, setRetry] = useState(0);
  const [loadingIndex, setLoadingIndex] = useState(true);
  const [indexErrors, setIndexErrors] = useState<string[]>([]);
  const [collection, setCollection] = useState(modelsOnly ? 'media:model' : 'all');
  const [category, setCategory] = useState('');
  const [view, setView] = useState('preview');
  const [draft, setDraft] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [results, setResults] = useState<Result[]>([]);
  const [searching, setSearching] = useState(false);
  const [progress, setProgress] = useState('');
  const [rows, setRows] = useState<Item[]>([]);
  const [loadingRows, setLoadingRows] = useState(false);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<Item | null>(null);
  const requestedAsset = useRef<string | null>(null);
  const container = useRef<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    requestedAsset.current = params.get('asset');
    container.current = params.get('source');
    setCollection(modelsOnly ? 'media:model' : params.get('collection') || 'all'); setCategory(params.get('category') || '');
    setView(params.get('view') === 'all' ? '' : params.get('view') || 'preview'); setQuery(params.get('q') || ''); setDraft(params.get('q') || '');
  }, [modelsOnly]);
  useEffect(() => {
    const controller = new AbortController(); setLoadingIndex(true);
    const sources = modelsOnly ? collections.filter(c => c.id === 'media') : collections;
    Promise.allSettled(sources.map(c => readIndex(base+'/data/'+c.file+'?v='+encodeURIComponent(stamp),c.id,controller.signal)))
      .then(values => {
        if (controller.signal.aborted) return;
        const available: AssetIndex[] = [], failed: string[] = [];
        values.forEach((v,i) => v.status === 'fulfilled' ? available.push(v.value) : failed.push(sources[i].label));
        setIndexes(available); setIndexErrors(failed); setLoadingIndex(false);
      });
    return () => controller.abort();
  }, [base,stamp,retry,modelsOnly]);
  const shards = useMemo(() => indexes.flatMap(index => {
    if (modelsOnly) return index.shards.filter(s => !s.kind || s.kind === 'model');
    if (index.collection !== '2d') return index.shards;
    const rank = (s: CatalogShard) => s.kind === 'background' ? (s.category === 'Title and credits' ? 0 : 1)
      : s.kind === 'component' ? 3 : 2;
    return [...index.shards].sort((a,b) => rank(a)-rank(b));
  }), [indexes,modelsOnly]);
  const total = useMemo(() => shards.reduce((n,s) => n + s.count, 0), [shards]);
  const [family, subgroup] = collection.split(':');
  const categories = useMemo(() => {
    const found = new Map<string,string>();
    indexes.filter(i => family === 'all' || i.collection === family).forEach(i => i.categories.forEach(c => found.set(c.id,c.label)));
    return [...found].sort((a,b) => a[1].localeCompare(b[1]));
  }, [indexes,family]);

  useEffect(() => {
    const abort = new AbortController(); setError(''); setPage(1);
    const source = container.current;
    const relevant = shards.filter(shard => {
      if (family !== 'all' && shard.collection !== family) return false;
      if (subgroup && shard.kind && shard.kind !== subgroup) return false;
      if (category && shard.category && shard.category !== category) return false;
      if (view === 'preview' && shard.preview_count === 0) return false;
      if (view === 'native' && shard.preview_count === shard.count) return false;
      if (source && shard.source_first && source < shard.source_first) return false;
      if (source && shard.source_last && source > shard.source_last) return false;
      return true;
    });
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    const exactId = requestedAsset.current;
    const fastView = !view || relevant.every(s => s.preview_count != null && (s.previews_first ||
      s.preview_count === 0 || s.preview_count === s.count));
    if ((!category || relevant.every(s => s.category === category)) && fastView && !terms.length &&
        (!subgroup || relevant.every(s => s.kind === subgroup))) {
      setResults(relevant.map(shard => ({
        shard, start: view === 'native' ? shard.preview_count : 0,
        count: view === 'preview' ? shard.preview_count! : view === 'native' ? shard.count-shard.preview_count! : shard.count,
      })).filter(result => result.count)); setSearching(false);
      return () => abort.abort();
    }
    setResults([]); setRows([]); setSearching(true); setProgress('');
    async function search() {
      const found: Result[] = [];
      let firstPage = false;
      for (let n = 0; n < relevant.length; n += 3) {
        const batch = relevant.slice(n, n + 3);
        const searched = await Promise.all(batch.map(async shard => {
          const values = await readShard(shard, abort.signal);
          const matches: number[] = [];
          values.forEach((r,i) => {
            if (exactId && r.id !== exactId) return;
            if (source && r.source_container !== source) return;
            if (subgroup && (r.kind || shard.kind) !== subgroup || category && r.category !== category) return;
            const preview = Boolean(previewType(r) || r.model_id || r.model);
            if (view === 'preview' && !preview || view === 'native' && preview) return;
            if (terms.length) {
              const value = [r.label_en,r.label_jp,r.id,r.kind,r.format,r.category,sourceLabel(r),r.original?.filename, r.item_names?.join(' '), r.bindings?.join(' '),
              r.aliases?.map(a => typeof a === 'string' ? a : sourceLabel(a)).join(' ')].join(' ').toLowerCase();
              if (!terms.every(term => value.includes(term))) return;
            }
            matches.push(i);
          });
          return {shard, matches, count: matches.length};
        }));
        if (abort.signal.aborted) return;
        found.push(...searched.filter(result => result.count));
        if (!firstPage && found.length) { setResults([...found]); firstPage = true; }
        setProgress(Math.min(n + batch.length, relevant.length) + ' / ' + relevant.length);
      }
      if (!abort.signal.aborted) setResults(found);
    }
    search().catch(e => { if (!abort.signal.aborted) setError(String(e)); })
      .finally(() => { if (!abort.signal.aborted) setSearching(false); });
    return () => abort.abort();
  }, [shards,family,subgroup,category,view,query,retry]);

  const count = results.reduce((n,s) => n+s.count,0);
  const pages = Math.max(1,Math.ceil(count/PAGE_SIZE));
  useEffect(() => {
    const abort = new AbortController(); setRows([]); setLoadingRows(true);
    const from = (page-1)*PAGE_SIZE, to = from+PAGE_SIZE;
    async function readPage() {
      let baseIndex = 0; const items: Item[] = [];
      for (const result of results) {
        const lo = Math.max(0,from-baseIndex), hi = Math.min(result.count,to-baseIndex);
        if (lo < hi) {
          const values = await readShard(result.shard,abort.signal);
          for (let i=lo;i<hi;i++) items.push({row:values[result.matches?.[i] ?? (result.start ?? 0)+i],shard:result.shard});
        }
        baseIndex += result.count;
        if (baseIndex >= to) break;
      }
      if (!abort.signal.aborted) {
        setRows(items);
        const direct = requestedAsset.current && items.find(item => item.row.id === requestedAsset.current);
        if (direct) { setSelected(direct); requestedAsset.current = null; }
      }
    }
    readPage().catch(e => { if (!abort.signal.aborted) setError(String(e)); })
      .finally(() => { if (!abort.signal.aborted) setLoadingRows(false); });
    return () => abort.abort();
  }, [results,page]);

  function filters(next: {collection?: string; category?: string; view?: string; q?: string}) {
    const params = new URLSearchParams(location.search);
    params.delete('asset'); params.delete('source'); requestedAsset.current = null; container.current = null;
    Object.entries(next).forEach(([k,v]) => {
      if (k === 'view' && !v) params.set(k,'all');
      else if (!v || v === 'all' || (k === 'view' && v === 'preview')) params.delete(k);
      else params.set(k,v);
    });
    const url = new URL(location.href); url.search = params.toString(); history.replaceState(null,'',url);
    if (next.collection !== undefined) setCollection(next.collection);
    if (next.category !== undefined) setCategory(next.category);
    if (next.view !== undefined) setView(next.view);
    if (next.q !== undefined) setQuery(next.q);
  }

  return <div className="original-gallery">
    <form className="asset-controls" role="search" onSubmit={e => { e.preventDefault(); filters({q:draft.trim()}); }}>
      <label className="asset-search">Search the archive
        <span><input type="search" placeholder="Name, source path or format" value={draft} onChange={e => setDraft(e.target.value)} />
          <button className="asset-action" type="submit">Search</button></span>
      </label>
      {!modelsOnly && <label>Collection <select aria-label="Collection" value={collection} onChange={e => filters({collection:e.target.value,category:''})}>
        <option value="all">All collections</option>
        {collections.map(c => {
          const kinds=[...new Set(shards.filter(s => s.collection===c.id).map(s=>s.kind).filter((s):s is string=>!!s))];
          return <optgroup key={c.id} label={c.label}><option value={c.id}>{c.label}</option>
            {kinds.length > 1 && kinds.map(k=><option key={k} value={c.id+':'+k}>{words(k)}</option>)}</optgroup>;
        })}
      </select></label>}
      {categories.length > 1 && <label>Category <select aria-label="Category" value={category} onChange={e => filters({category:e.target.value})}>
        <option value="">All categories</option>{categories.map(([id,label]) => <option value={id} key={id}>{label}</option>)}
      </select></label>}
      <label>Show <select aria-label="Preview availability" value={view} onChange={e => filters({view:e.target.value})}>
        <option value="">All entries</option><option value="preview">With previews</option><option value="native">Source files only</option>
      </select></label>
    </form>
    {indexErrors.length > 0 && <p role="alert">Couldn’t load {indexErrors.join(', ')}. <button onClick={() => setRetry(retry+1)}>Retry</button></p>}
    {error && <p role="alert">{error} <button onClick={() => setRetry(retry+1)}>Retry</button></p>}
    <div className="asset-results" role="status">{loadingIndex ? 'Loading the archive…' : searching ? 'Searching the archive… ' + progress :
      count === 0 && !error ? 'No matching assets.' : count.toLocaleString()+' of '+total.toLocaleString()+' entries'}</div>
    {!loadingIndex && !searching && !error && !count && view === 'preview' && <button className="asset-action" onClick={() => filters({view:''})}>Include source files</button>}
    {loadingRows && !searching && count>0 && <p role="status">Loading page…</p>}
    <div className="asset-grid">{rows.map(x => <button key={x.shard.collection+'/'+x.row.id} className="asset-tile" onClick={() => setSelected(x)}>
      <MediaPreview item={x} tile />
      <span className="asset-label">{assetTitle(x.row)}</span>
      <span className="asset-sub" title={sourceLabel(x.row)}>{x.row.source_container.split('/').pop()} · {x.row.format}{x.row.member?.length ? ' · '+x.row.member.join(' / ') : ''}</span>
    </button>)}</div>
    {pages>1 && <nav className="asset-pagination" aria-label="Asset pages">
      <button disabled={page<=1} onClick={()=>setPage(page-1)}>← Previous</button>
      <label>Page <input key={page} type="number" aria-label="Page number" min="1" max={pages} defaultValue={page}
        onBlur={e=>setPage(Math.min(pages,Math.max(1,Math.trunc(Number(e.target.value))||1)))}
        onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur();}} /> of {pages.toLocaleString()}</label>
      <button disabled={page>=pages} onClick={()=>setPage(page+1)}>Next →</button>
    </nav>}
    {selected && <AssetDetail item={selected} base={base} close={()=>setSelected(null)} />}
  </div>;
}
