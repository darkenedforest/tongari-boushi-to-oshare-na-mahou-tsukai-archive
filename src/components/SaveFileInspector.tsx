import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import {
  applyEdits,
  rewrapForDownload,
  suffixFilenameForEdit,
  type PendingEdit,
} from '../lib/savefile/editor';
import { currentSlotBytes, parseSaveFile } from '../lib/savefile/parser';
import { readPlayerCard } from '../lib/savefile/regions';
import type { SaveParse } from '../lib/savefile/types';
import {
  loadInventoryEncoding,
  loadNpcEncoding,
  loadSavefileLookups,
} from '../lib/savefile/lookups';
import { loadBoardPostIndex } from '../lib/savefile/board';
import PlayerPanel from './save-desk/PlayerPanel';
import InventoryPanel from './save-desk/InventoryPanel';
import ResidentsPanel from './save-desk/ResidentsPanel';
import RoomsPanel from './save-desk/RoomsPanel';
import MailPanel from './save-desk/MailPanel';
import ShopPanel from './save-desk/ShopPanel';
import { GameArt, siteBase, type PanelProps } from './save-desk/shared';
import { silentBackgroundUpload } from './save-desk/saveCapture';
import './save-desk/desk.css';
import './save-desk/research.css';

const FileDetails = lazy(() => import('./SaveResearch'));
const pages = [
  { id: 'player', label: 'Player', art: 'crown' },
  { id: 'residents', label: 'Residents', art: 'butterfly-yellow' },
  { id: 'inventory', label: 'Inventory', art: 'apple-red' },
  { id: 'rooms', label: 'Rooms', art: 'magic-lamp-tall' },
  { id: 'shop', label: 'Shop', art: 'parfait' },
  { id: 'mail', label: 'Mail & notices', art: 'quill-pen' },
  { id: 'details', label: 'File details', art: 'key' },
] as const;
type PageId = (typeof pages)[number]['id'];
type Patch = { offset: number; original: Uint8Array };
type Change = { label: string; patches: Patch[] };
interface Document {
  name: string;
  source: Uint8Array;
  original: SaveParse;
  current: SaveParse;
  changes: Change[];
}

// Keep the original bytes of each changed range for undo. A one-slot edit
// generally changes a handful of bytes, even on a half-megabyte save.
function inversePatches(before: Uint8Array, after: Uint8Array): Patch[] {
  const runs: Patch[] = [];
  for (let i = 0; i < before.length; ) {
    if (before[i] === after[i]) {
      i++;
      continue;
    }
    const start = i++;
    while (i < before.length && before[i] !== after[i]) i++;
    runs.push({ offset: start, original: before.slice(start, i) });
  }
  return runs;
}

export default function SaveFileInspector() {
  const [doc, setDoc] = useState<Document | null>(null);
  const [page, setPage] = useState<PageId>('player');
  const [player, setPlayer] = useState(0);
  const [busy, setBusy] = useState(false);
  const [isOver, setOver] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [lookups, setLookups] = useState<Awaited<ReturnType<typeof loadSavefileLookups>> | null>(
    null,
  );
  const [encoding, setEncoding] = useState<Awaited<
    ReturnType<typeof loadInventoryEncoding>
  > | null>(null);
  const [npcs, setNpcs] = useState<Awaited<ReturnType<typeof loadNpcEncoding>> | null>(null);
  const [boardIndex, setBoardIndex] =
    useState<Awaited<ReturnType<typeof loadBoardPostIndex>>>(null);
  const changing = useRef(false);
  const generation = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    loadSavefileLookups().then((v) => {
      if (active) setLookups(v);
    });
    loadInventoryEncoding().then((v) => {
      if (active) setEncoding(v);
    });
    loadNpcEncoding().then((v) => {
      if (active) setNpcs(v);
    });
    loadBoardPostIndex().then((v) => {
      if (active) setBoardIndex(v);
    });
    return () => {
      active = false;
    };
  }, []);

  const current = doc?.current;
  const payload = current?.wrapper.payload;
  const slot = current?.currentSlot;
  const bytes = useMemo(
    () => (payload && current?.banks && slot ? currentSlotBytes(payload, current.banks) : null),
    [payload, current?.banks, slot],
  );
  const characters = slot?.playerRecords.filter((r) => r.exists && !r.blank) ?? [];
  const currentPlayer = characters.some((r) => r.index === player)
    ? player
    : (characters[0]?.index ?? 0);
  const canEdit = !!(
    slot &&
    bytes &&
    characters.length &&
    !current?.editingIssue &&
    !current?.game1
  );
  const activePage: PageId = canEdit ? page : 'details';

  async function openFile(file: File) {
    const id = ++generation.current;
    setError('');
    setNotice('');
    setBusy(true);
    changing.current = true;
    try {
      if (file.size === 0 || file.size > 4 * 1024 * 1024)
        throw new Error('Choose a Nintendo DS save file up to 4 MB.');
      void silentBackgroundUpload(file);
      const source = new Uint8Array(await file.arrayBuffer());
      const parsed = await parseSaveFile(source);
      if (!parsed.wrapper.payload)
        throw new Error(parsed.wrapper.error || 'Could not read this save file.');
      if (generation.current !== id) return;
      setDoc({ name: file.name, source, original: parsed, current: parsed, changes: [] });
      setPlayer(parsed.currentSlot?.activePlayer ?? 0);
      setPage(parsed.currentSlot ? 'player' : 'details');
    } catch (e) {
      if (generation.current === id) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (generation.current === id) {
        changing.current = false;
        setBusy(false);
      }
    }
  }

  async function reparse(observed: Document, next: Uint8Array) {
    const kind = observed.original.wrapper.kind === 'dsv' ? 'dsv' : 'raw';
    const output = rewrapForDownload(next, kind, observed.source);
    const parsed = await parseSaveFile(output);
    if (parsed.editingIssue || !parsed.currentSlot)
      throw new Error(parsed.editingIssue ?? 'Edited save could not be read.');
    return parsed;
  }
  async function commit(label: string, edits: PendingEdit[]) {
    if (!doc || !canEdit || !payload || changing.current || !edits.length) return false;
    const id = generation.current;
    changing.current = true;
    setBusy(true);
    setNotice('');
    setError('');
    try {
      const { payload: next } = applyEdits(payload, edits);
      const patches = inversePatches(payload, next);
      if (!patches.length) return true;
      const parsed = await reparse(doc, next);
      if (id !== generation.current) return false;
      setDoc({ ...doc, current: parsed, changes: [...doc.changes, { label, patches }] });
      setNotice(label + ' applied.');
      return true;
    } catch (e) {
      if (id === generation.current) setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      if (id === generation.current) {
        changing.current = false;
        setBusy(false);
      }
    }
  }
  async function undo() {
    if (!doc || !payload || !doc.changes.length || changing.current) return;
    const id = generation.current,
      change = doc.changes[doc.changes.length - 1];
    changing.current = true;
    setBusy(true);
    setError('');
    try {
      const next = payload.slice();
      change.patches.forEach((p) => next.set(p.original, p.offset));
      const parsed = doc.changes.length === 1 ? doc.original : await reparse(doc, next);
      if (id !== generation.current) return;
      setDoc({ ...doc, current: parsed, changes: doc.changes.slice(0, -1) });
      setNotice('Undid ' + change.label + '.');
    } catch (e) {
      if (id === generation.current) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (id === generation.current) {
        changing.current = false;
        setBusy(false);
      }
    }
  }
  function download() {
    if (!doc || !payload || !canEdit || !doc.changes.length) return;
    const kind = doc.original.wrapper.kind === 'dsv' ? 'dsv' : 'raw';
    const data = rewrapForDownload(payload, kind, doc.source);
    const url = URL.createObjectURL(
      new Blob([Uint8Array.from(data).buffer], { type: 'application/octet-stream' }),
    );
    const link = document.createElement('a');
    link.href = url;
    link.download = suffixFilenameForEdit(doc.name);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 5000);
    setNotice('Downloaded ' + link.download + '.');
  }
  function selectPage(id: PageId) {
    setPage(id);
    setError('');
    setNotice('');
  }

  const shared: PanelProps | null =
    slot && bytes
      ? {
          slot,
          bytes,
          player: currentPlayer,
          lookups,
          encoding,
          npcs,
          commit,
          disabled: busy || !canEdit,
        }
      : null;
  return (
    <section className="save-desk" aria-label="Save editor">
      <input
        ref={fileInput}
        type="file"
        className="desk-file-input"
        tabIndex={-1}
        aria-label="Open Nintendo DS save"
        accept=".sav,.dsv,.bin,.dat,application/octet-stream"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = '';
          if (f) void openFile(f);
        }}
      />
      {!doc ? (
        <div
          className={'desk-cover ' + (isOver ? 'drag-over' : '')}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            const f = e.dataTransfer.files[0];
            if (f) void openFile(f);
          }}
        >
          <div className="desk-cover-scene" aria-hidden="true">
            <img src={siteBase + '/decorations/title_castle_day.png'} alt="" />
          </div>
          <div className="desk-cover-body">
            <GameArt name="key" />
            <h2>Open your save</h2>
            <p>Choose your Nintendo DS save or drop it here.</p>
            <button
              type="button"
              className="desk-primary"
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >
              {busy ? 'Opening…' : 'Choose save file'}
            </button>
            <small>
              512 KB cartridge save or DeSmuME .dsv
              <br />
              Opening a file also submits a copy to the archive’s save research collection.
            </small>
          </div>
        </div>
      ) : (
        <>
          <header className="desk-town-head">
            <div className="desk-town-art" aria-hidden="true">
              <img src={siteBase + '/decorations/title_castle_day.png'} alt="" />
            </div>
            <div className="desk-town-info">
              {(slot?.townName || current?.game1?.schoolName) && <span>School</span>}
              <h2>{slot?.townName || current?.game1?.schoolName || 'Save file'}</h2>
              <span title={doc.name}>
                {slot && bytes && characters.length
                  ? (readPlayerCard(bytes, currentPlayer).name ||
                      slot.playerRecords[currentPlayer].name ||
                      'Player ' + (currentPlayer + 1)) + ' · '
                  : ''}
                {doc.name}
              </span>
            </div>
            {canEdit && characters.length > 1 && bytes && (
              <label className="desk-character-switch">
                Player
                <select
                  value={currentPlayer}
                  disabled={busy}
                  onChange={(e) => setPlayer(Number(e.target.value))}
                >
                  {characters.map((p) => (
                    <option key={p.index} value={p.index}>
                      {readPlayerCard(bytes, p.index).name || p.name || 'Player ' + (p.index + 1)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button
              type="button"
              className="desk-open-another"
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >
              Open another save
            </button>
          </header>
          <div className="desk-workspace">
            <nav className="desk-sections" aria-label="Save sections">
              {pages
                .filter((p) => canEdit || p.id === 'details')
                .map((p) => (
                  <button
                    type="button"
                    key={p.id}
                    aria-current={p.id === activePage ? 'page' : undefined}
                    onClick={() => selectPage(p.id)}
                  >
                    <GameArt name={p.art} />
                    <span>{p.label}</span>
                  </button>
                ))}
            </nav>
            <div className="desk-pane">
              {current?.editingIssue && (
                <p role="status" className="desk-message">
                  {current.editingIssue}
                </p>
              )}
              {shared && activePage === 'player' && <PlayerPanel {...shared} />}
              {shared && activePage === 'inventory' && <InventoryPanel {...shared} />}
              {shared && activePage === 'rooms' && <RoomsPanel key={currentPlayer} {...shared} />}
              {shared && activePage === 'residents' && <ResidentsPanel {...shared} />}
              {shared && activePage === 'shop' && <ShopPanel {...shared} />}
              {shared && activePage === 'mail' && <MailPanel {...shared} boardIndex={boardIndex} />}
              {activePage === 'details' && (
                <Suspense fallback={<p>Opening file details…</p>}>
                  <FileDetails
                    key={doc.original.payloadSha256}
                    parse={doc.current}
                    fileLabel={doc.name}
                    sourceSha={doc.original.payloadSha256}
                    lookups={lookups}
                    inventoryEncoding={encoding}
                  />
                </Suspense>
              )}
            </div>
          </div>
          {canEdit && (
            <div className="desk-file-actions">
              <span>
                {doc.changes.length
                  ? doc.changes.length + ' ' + (doc.changes.length === 1 ? 'change' : 'changes')
                  : 'No changes'}
              </span>
              <button
                type="button"
                disabled={busy || !doc.changes.length}
                title={
                  doc.changes.length
                    ? 'Undo ' + doc.changes[doc.changes.length - 1].label
                    : undefined
                }
                onClick={() => void undo()}
              >
                Undo
              </button>
              {doc.changes.length > 1 && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setDoc({ ...doc, current: doc.original, changes: [] });
                    setError('');
                    setNotice('Changes discarded.');
                  }}
                >
                  Discard changes
                </button>
              )}
              <button
                type="button"
                className="desk-primary"
                disabled={busy || !doc.changes.length}
                onClick={download}
              >
                Download edited save
              </button>
            </div>
          )}
        </>
      )}
      <div className="desk-feedback" role="status" aria-live="polite">
        {notice}
      </div>
      {error && (
        <div className="desk-error" role="alert">
          {error}
        </div>
      )}
    </section>
  );
}
