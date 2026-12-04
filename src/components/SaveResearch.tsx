import { Component, useEffect, useState, type ReactNode } from 'react';
import { REGION_DESCRIPTORS } from '../lib/savefile/parser';
import type {
  Confidence,
  Game1Decode,
  SaveParse,
  SlotLabel,
  SlotParse,
} from '../lib/savefile/types';
import type { InventoryEncoding, SavefileLookups } from '../lib/savefile/lookups';

const NOTES_STORAGE_KEY_PREFIX = 'tongari-saveinspect-notes-';

interface SectionNote {
  regionId?: string;
  regionTitle?: string;
  body: string;
  parsedSnapshot?: string;
  createdAt?: string;
}

export type NotesByRegion = Record<string, SectionNote>;

function hex(n: number, width = 4): string {
  return '0x' + n.toString(16).padStart(width, '0');
}

// ---------------------------------------------------------------------------
export function loadNotes(sha: string): NotesByRegion {
  if (!sha || typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(NOTES_STORAGE_KEY_PREFIX + sha);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return Object.fromEntries(
        Object.entries(parsed).filter((pair): pair is [string, SectionNote] => {
          const note = pair[1];
          if (!note || typeof note !== 'object' || !('body' in note) || typeof note.body !== 'string') return false;
          return ['regionId', 'regionTitle', 'parsedSnapshot', 'createdAt'].every(
            key => !(key in note) || typeof Reflect.get(note, key) === 'string',
          );
        }),
      );
    }
  } catch {
    /* ignore */
  }
  return {};
}

export function saveNotes(sha: string, notes: NotesByRegion) {
  if (!sha || typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(NOTES_STORAGE_KEY_PREFIX + sha, JSON.stringify(notes));
  } catch {
    /* quota errors are non-fatal */
  }
}

function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const label =
    confidence === 'confirmed'
      ? 'Confirmed'
      : confidence === 'candidate'
        ? 'Candidate'
        : 'Disputed';
  return <span className={`conf-badge conf-${confidence}`}>{label}</span>;
}

interface SectionProps {
  regionId: string;
  title: string;
  range: string;
  confidence: Confidence;
  parsedSnapshot: string;
  notes: NotesByRegion;
  setNotes: (n: NotesByRegion) => void;
  fileLabel: string;
  payloadSha: string;
  children: React.ReactNode;
}

function Section({
  regionId,
  title,
  range,
  confidence,
  parsedSnapshot,
  notes,
  setNotes,
  fileLabel,
  payloadSha,
  children,
}: SectionProps) {
  const existing = notes[regionId];
  const [flagOpen, setFlagOpen] = useState(Boolean(existing));
  const [draft, setDraft] = useState(existing?.body ?? '');
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'error'>('idle');

  useEffect(() => {
    setDraft(existing?.body ?? '');
  }, [existing?.body]);

  function saveDraft() {
    const trimmed = draft.trim();
    if (!trimmed) {
      // Clearing the textarea removes the note.
      const next = { ...notes };
      delete next[regionId];
      setNotes(next);
      return;
    }
    const next: NotesByRegion = {
      ...notes,
      [regionId]: {
        regionId,
        regionTitle: title,
        body: trimmed,
        parsedSnapshot,
        createdAt: existing?.createdAt ?? new Date().toISOString(),
      },
    };
    setNotes(next);
  }

  async function copyBugReport() {
    const note = notes[regionId]?.body || draft.trim();
    const md = [
      `**Save file**: ${fileLabel} (SHA: ${payloadSha})`,
      `**Region**: ${title} — ${range}`,
      `**Issue**: ${note || '(write your note here)'}`,
      `**Parsed value**: ${parsedSnapshot || '(no value)'}`,
    ].join('\n');
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard) {
        await navigator.clipboard.writeText(md);
        setCopyState('copied');
        window.setTimeout(() => setCopyState('idle'), 1800);
        return;
      }
      throw new Error('clipboard unavailable');
    } catch {
      setCopyState('error');
      window.setTimeout(() => setCopyState('idle'), 2400);
    }
  }

  return (
    <section className={`region ${existing ? 'has-flag' : ''}`} id={`region-${regionId}`}>
      <header className="region-head">
        <div className="region-title-row">
          <h4 className="region-title">{title}</h4>
          <ConfidenceBadge confidence={confidence} />
          <button
            type="button"
            className="flag-btn"
            onClick={() => setFlagOpen((o) => !o)}
            aria-expanded={flagOpen}
          >
            {existing ? 'Edit flag' : 'Flag issue'}
          </button>
        </div>
        <div className="region-range">{range}</div>
      </header>
      <div className="region-body">{children}</div>
      {flagOpen && (
        <div className="flag-area">
          <label className="flag-label" htmlFor={`note-${regionId}`}>
            Note (e.g. &quot;Ritch shows 0 but I have 50,000 in-game&quot;)
          </label>
          <textarea
            id={`note-${regionId}`}
            className="flag-textarea"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={saveDraft}
            rows={3}
            placeholder="What's wrong with this region?"
          />
          <div className="flag-actions">
            <button type="button" className="flag-save" onClick={saveDraft}>
              {existing ? 'Update note' : 'Save note'}
            </button>
            <button
              type="button"
              className="flag-copy"
              onClick={copyBugReport}
              disabled={!draft.trim() && !existing}
            >
              {copyState === 'copied'
                ? 'Copied!'
                : copyState === 'error'
                  ? 'Copy failed'
                  : 'Copy as bug report'}
            </button>
            {existing && (
              <button
                type="button"
                className="flag-clear"
                onClick={() => {
                  setDraft('');
                  const next = { ...notes };
                  delete next[regionId];
                  setNotes(next);
                }}
              >
                Clear
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Slot renderer
// ---------------------------------------------------------------------------

interface Game1PanelProps {
  decode: Game1Decode;
  notes: NotesByRegion;
  setNotes: (n: NotesByRegion) => void;
  fileLabel: string;
  payloadSha: string;
}

function Game1Panel({ decode, notes, setNotes, fileLabel, payloadSha }: Game1PanelProps) {
  const labelArgs = { notes, setNotes, fileLabel, payloadSha };
  const enrolledPlayers = decode.players.filter((p) => p.enrolled);

  return (
    <div className="game1-panel">
      <Section
        regionId="game1-header"
        title="Game 1 detected — Magician's Quest / Enchanted Folk"
        range="file[0x00..0x80000], offsets from LaytonLoztew mqreader.js"
        confidence="confirmed"
        parsedSnapshot={`${enrolledPlayers.length} player(s) enrolled; school=${JSON.stringify(decode.schoolName)}`}
        {...labelArgs}
      >
        <p className="note-text" style={{ marginTop: 0 }}>
          The file magic at offset 0x00 matches Game 1 (<code>0x0DCEAB8906593DA2</code>). Every
          section below is a direct port of{' '}
          <a href="https://laytonloztew.neocities.org/mqreader" target="_blank" rel="noreferrer">
            LaytonLoztew&apos;s Magician&apos;s Quest Save File Reader
          </a>{' '}
          — offsets and decoding tables came verbatim from the JavaScript source. The Tongari Boushi
          (Game 3) inspector sections below this panel will be empty because Game 1 and Game 3 use
          different slot layouts.
        </p>
        <dl className="kv">
          <dt>School</dt>
          <dd>
            <strong>{decode.schoolName || <span className="muted">(empty)</span>}</strong>
            <span className="muted small"> (file 0x8FBC, 10 bytes)</span>
          </dd>
          <dt>Enrolment bitmap (file 0x1C)</dt>
          <dd>
            <code>0x{decode.enrolmentByte.toString(16).padStart(2, '0')}</code>
            <span className="muted small"> — bit n set ⇒ player n enrolled</span>
          </dd>
          <dt>Game date/time</dt>
          <dd>
            20{decode.date.year.toString().padStart(2, '0')}-
            {decode.date.month.toString().padStart(2, '0')}-
            {decode.date.day.toString().padStart(2, '0')}{' '}
            {decode.date.hour.toString().padStart(2, '0')}:
            {decode.date.minute.toString().padStart(2, '0')}
            <span className="muted small"> (file 0x2E8..0x2ED)</span>
          </dd>
        </dl>
      </Section>

      <Section
        regionId="game1-checksum"
        title="Game 1 file-level checksum (Konami custom sum)"
        range="file 0x20 (u16 BE), covers first 64 KiB"
        confidence="confirmed"
        parsedSnapshot={`stored=${decode.checksum.storedHex} computed=${decode.checksum.computedHex} → ${decode.checksum.ok ? 'PASS' : 'FAIL'}`}
        {...labelArgs}
      >
        <div className={`csum-row ${decode.checksum.ok ? 'pass' : 'fail'}`}>
          <span className="csum-status">{decode.checksum.ok ? 'PASS' : 'FAIL'}</span>
          <div className="csum-detail">
            <span>
              Stored: <code>{decode.checksum.storedHex}</code>
            </span>
            <span>
              Computed: <code>{decode.checksum.computedHex}</code>
            </span>
          </div>
        </div>
        <p className="note-text">
          Algorithm (NOT RFC1071): seed = 6825 (0x1AA9); for i in 0..32768, add u16 BE at file[i*2],
          treat the word at i==16 (= file 0x20, the stored slot itself) as zero, accumulate modulo
          65535, return <code>65535 - sum</code>. Source: mqreader.js <code>calcChecksum()</code>.
        </p>
      </Section>

      <Section
        regionId="game1-mysteries"
        title="Game 1 mysteries solved"
        range="file 0x8FA4..0x8FAA (52 bits)"
        confidence="confirmed"
        parsedSnapshot={`${decode.mysteries.filter((m) => m.set).length} / ${decode.mysteries.length} solved`}
        {...labelArgs}
      >
        {decode.mysteries.filter((m) => m.set).length === 0 ? (
          <p className="muted">No mysteries solved.</p>
        ) : (
          <ul className="game1-flag-list">
            {decode.mysteries
              .filter((m) => m.set)
              .map((m) => (
                <li key={m.index}>{m.name}</li>
              ))}
          </ul>
        )}
      </Section>

      <Section
        regionId="game1-classmates"
        title="Game 1 active classmate pool"
        range="file 0x64D8, 11 slots × 164 bytes"
        confidence="confirmed"
        parsedSnapshot={`${decode.classmates.filter((c) => c.classmateId > 0).length} / 11 slots occupied`}
        {...labelArgs}
      >
        <table className="data-table">
          <thead>
            <tr>
              <th>Slot</th>
              <th>Classmate ID</th>
              <th>Name</th>
              <th className="col-right">Friendship P1</th>
              <th className="col-right">Friendship P2</th>
            </tr>
          </thead>
          <tbody>
            {decode.classmates.map((c) => (
              <tr key={c.slotIndex} className={c.classmateId === 0 ? 'resident-vacant' : ''}>
                <td>{c.slotIndex + 1}</td>
                <td>
                  <code className="muted">{c.classmateId.toString().padStart(3, '0')}</code>
                </td>
                <td>
                  {c.classmateId > 0 ? (
                    <strong>{c.name}</strong>
                  ) : (
                    <span className="muted">(empty)</span>
                  )}
                </td>
                <td className="col-right">{c.classmateId > 0 ? c.friendshipP1 : '—'}</td>
                <td className="col-right">{c.classmateId > 0 ? c.friendshipP2 : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      {decode.players.map(
        (p) => p.enrolled && <Game1PlayerSection key={p.playerIndex} player={p} {...labelArgs} />,
      )}
    </div>
  );
}

interface Game1PlayerSectionProps {
  player: import('../lib/savefile/types').Game1Player;
  notes: NotesByRegion;
  setNotes: (n: NotesByRegion) => void;
  fileLabel: string;
  payloadSha: string;
}

function Game1PlayerSection({
  player,
  notes,
  setNotes,
  fileLabel,
  payloadSha,
}: Game1PlayerSectionProps) {
  const labelArgs = { notes, setNotes, fileLabel, payloadSha };
  const learnedSpells = player.magicSpells.filter((s) => s.set);
  const learnedIncants = player.incantations.filter((s) => s.set);
  const earnedTitles = player.titles.filter((t) => t.set);

  return (
    <Section
      regionId={`game1-player-${player.playerIndex}`}
      title={`Game 1 Player ${player.playerIndex + 1}: ${player.name || '(unnamed)'} — ${player.wizardLevelName}`}
      range={`file 0x${(0x9df8 + 0x17e4 * player.playerIndex).toString(16).toUpperCase()}+, stride 0x17E4`}
      confidence="confirmed"
      parsedSnapshot={`name=${JSON.stringify(player.name)} level=${player.wizardLevelName} stars=${player.stars} ritch=${player.ritch}`}
      {...labelArgs}
    >
      <dl className="kv">
        <dt>
          Player name <span className="muted small">(code+0x00, 20 bytes UTF-16 LE)</span>
        </dt>
        <dd>
          <strong className="player-name">
            {player.name || <span className="muted">(empty)</span>}
          </strong>
        </dd>
        <dt>
          Magician Level <span className="muted small">(code+0x41, u8)</span>
        </dt>
        <dd>
          {player.wizardLevelName} <code className="muted">({player.wizardLevel})</code>
        </dd>
        <dt>
          Stars <span className="muted small">(code+0x40, u8)</span>
        </dt>
        <dd>{player.stars}</dd>
        <dt>
          Gender <span className="muted small">(code+0x20D)</span>
        </dt>
        <dd>
          {player.gender === 0 ? 'Male' : player.gender === 1 ? 'Female' : `(${player.gender})`}
        </dd>
        <dt>
          Birthday <span className="muted small">(code+0x20E day, +0x20F month)</span>
        </dt>
        <dd>
          {player.birthdayMonth}/{player.birthdayDay}
        </dd>
        <dt>
          Ritch (carried) <span className="muted small">(code+0x208, u32 LE)</span>
        </dt>
        <dd>
          <strong>{player.ritch.toLocaleString()}</strong> Ritch
        </dd>
        <dt>
          Bank balance <span className="muted small">(code+0x1348, u32 LE)</span>
        </dt>
        <dd>
          <strong>{player.bankBalance.toLocaleString()}</strong> Ritch
        </dd>
      </dl>

      <h5 className="subsection-head">Inventory (15 slots + equipment)</h5>
      <p className="note-text" style={{ marginTop: 0 }}>
        Each slot is a u16 LE item ID. Item names from mqreader.js&apos;s embedded{' '}
        <code>items</code> dictionary aren&apos;t mirrored here yet — raw IDs only.
      </p>
      <table className="data-table">
        <thead>
          <tr>
            <th>Slot</th>
            <th className="col-right">Item ID</th>
          </tr>
        </thead>
        <tbody>
          {player.inventory.slots.map((id, i) => (
            <tr key={i}>
              <td>{i + 1}</td>
              <td className="col-right">
                {id === 0 ? (
                  <span className="muted">(empty)</span>
                ) : (
                  <code>0x{id.toString(16).padStart(4, '0')}</code>
                )}
              </td>
            </tr>
          ))}
          {(['shirt', 'pants', 'shoes', 'headwear', 'eyewear', 'wizardHat'] as const).map(
            (slot) => {
              const id = player.inventory.equipped[slot];
              return (
                <tr key={slot}>
                  <td>{slot}</td>
                  <td className="col-right">
                    {id === 0 ? (
                      <span className="muted">(empty)</span>
                    ) : (
                      <code>0x{id.toString(16).padStart(4, '0')}</code>
                    )}
                  </td>
                </tr>
              );
            },
          )}
        </tbody>
      </table>

      <h5 className="subsection-head">
        Magic learned ({learnedSpells.length} / {player.magicSpells.length})
      </h5>
      {learnedSpells.length === 0 ? (
        <p className="muted">No spells learned.</p>
      ) : (
        <ul className="game1-flag-list">
          {learnedSpells.map((s) => (
            <li key={s.name}>{s.name}</li>
          ))}
        </ul>
      )}

      <h5 className="subsection-head">
        Incantations learned ({learnedIncants.length} / {player.incantations.length})
      </h5>
      {learnedIncants.length === 0 ? (
        <p className="muted">No incantations learned.</p>
      ) : (
        <ul className="game1-flag-list">
          {learnedIncants.map((s) => (
            <li key={s.name}>{s.name}</li>
          ))}
        </ul>
      )}

      <h5 className="subsection-head">
        Titles earned ({earnedTitles.length} / {player.titles.length})
      </h5>
      {earnedTitles.length === 0 ? (
        <p className="muted">No titles earned.</p>
      ) : (
        <ul className="game1-flag-list">
          {earnedTitles.map((t) => (
            <li key={t.name}>{t.name}</li>
          ))}
        </ul>
      )}
    </Section>
  );
}

interface FileDetailsProps {
  parse: SaveParse;
  fileLabel: string;
  sourceSha: string;
  lookups: SavefileLookups | null;
  inventoryEncoding: InventoryEncoding | null;
}

function jsonText(value: unknown) {
  return (
    JSON.stringify(
      value,
      (_, v) => {
        if (v instanceof Uint8Array)
          return Array.from(v, (b) => b.toString(16).padStart(2, '0')).join(' ');
        if (v instanceof Map) return Object.fromEntries(v);
        return v;
      },
      2,
    ) ?? '—'
  );
}

function RegionValue({ value }: { value: unknown }) {
  if (value === null || typeof value !== 'object') return <span>{String(value ?? '—')}</span>;
  const rows = Array.isArray(value) ? value : null;
  if (
    rows &&
    rows.length &&
    rows.every((v) => typeof v === 'object' && v !== null && !Array.isArray(v))
  ) {
    const keys = Array.from(new Set(rows.flatMap((v) => Object.keys(v))));
    return (
      <div className="desk-table-scroll" tabIndex={0} aria-label="Scrollable records">
        <table>
          <thead>
            <tr>
              {keys.map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((v, i) => (
              <tr key={i}>
                {keys.map((k) => {
                  const item = v[k];
                  return (
                    <td key={k}>
                      {item !== null && typeof item === 'object' ? (
                        <details>
                          <summary>View</summary>
                          <pre>{jsonText(item)}</pre>
                        </details>
                      ) : (
                        String(item ?? '—')
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  if (!rows && !(value instanceof Map))
    return (
      <dl className="kv">
        {Object.entries(value).map(([k, v]) => (
          <div className="desk-kv-line" key={k}>
            <dt>{k}</dt>
            <dd>
              {typeof v === 'object' && v !== null ? (
                <details>
                  <summary>View</summary>
                  <pre>{jsonText(v)}</pre>
                </details>
              ) : (
                String(v ?? '—')
              )}
            </dd>
          </div>
        ))}
      </dl>
    );
  return <pre>{jsonText(value)}</pre>;
}

function DetailRegions({
  parse,
  fileLabel,
  sourceSha,
  lookups,
  inventoryEncoding,
}: FileDetailsProps) {
  const [slotLabel, setSlotLabel] = useState<SlotLabel>(parse.activeSlot ?? 'A');
  const [selected, setSelected] = useState('wrapper');
  const [notes, setLocalNotes] = useState<NotesByRegion>(() => loadNotes(sourceSha));
  const labelArgs = {
    fileLabel,
    payloadSha: sourceSha,
    notes,
    setNotes(next: NotesByRegion) {
      setLocalNotes(next);
      saveNotes(sourceSha, next);
    },
  };
  const slot = slotLabel === 'A' ? parse.slotA : parse.slotB;
  function itemName(stored: number) {
    const id = inventoryEncoding?.storedToIid[stored];
    return id === undefined ? '' : (lookups?.items[id] ?? '');
  }
  type Key = keyof typeof REGION_DESCRIPTORS;
  const regions: { id: Key; name: string; value: unknown }[] = [
    {
      id: 'wrapper',
      name: 'File',
      value: {
        Filename: fileLabel,
        Format: parse.wrapper.kind,
        Bytes: parse.wrapper.originalSize,
        'Original payload SHA-256': sourceSha,
        'Current file SHA-256': parse.fileSha256,
        'Current payload SHA-256': parse.payloadSha256,
        ...(parse.wrapper.footerHex ? { 'Emulator footer': parse.wrapper.footerHex } : {}),
      },
    },
    {
      id: 'preamble',
      name: 'Save selector',
      value: {
        Signature: parse.preamble?.titleMagic,
        Selector: parse.preamble?.saveGenCounter,
        'Selector copy': parse.preamble?.saveGenCounterMirror,
        'Selector status': parse.activeSlotReason,
      },
    },
  ];
  if (slot && !slot.uninitialised)
    regions.push(
      { id: 'checksum', name: 'Header checksum', value: slot.checksum },
      { id: 'bodyChecksum', name: 'World checksum', value: slot.bodyChecksum },
      { id: 'extra0Checksum', name: 'First player checksum', value: slot.extra0Checksum },
      {
        id: 'versionMagic',
        name: 'Header fields',
        value: {
          Format: hex(slot.formatVersionMagic),
          Subcode: hex(slot.formatVersionSubcode),
          'Player membership mask': hex(slot.activeFlag, 2),
          'Header byte 7': hex(slot.otherSlotByte, 2),
        },
      },
      { id: 'eventFlags', name: 'Event flags', value: slot.eventFlags },
      {
        id: 'profile',
        name: 'Names & dates',
        value: {
          Player: slot.playerName,
          School: slot.townName,
          Shop: slot.shopName,
          'Recorded game clock': slot.lastSaveTimestamp,
          'Character created': slot.characterCreateTimestamp,
        },
      },
      { id: 'playerRecords', name: 'Player records', value: slot.playerRecords },
      {
        id: 'inventoryBag',
        name: 'Bag records',
        value: slot.inventoryBag.map((v) => ({ ...v, name: itemName(v.storedValue) })),
      },
      {
        id: 'npcRecords',
        name: 'Classmate records',
        value: slot.npcRecords.map(({ affinity, ...v }) => ({
          ...v,
          dailyOutfitSelectionChancePercent: affinity,
          name: lookups?.npcs[v.index] ?? '',
          itemName: itemName(v.itemStored),
        })),
      },
      { id: 'shopLedger', name: 'Shop ledger', value: slot.shopLedger },
      { id: 'playerShop', name: 'Shop shelves', value: slot.playerShop },
      {
        id: 'customItems',
        name: 'Custom items',
        value: slot.customItems.map((v) => ({ ...v, itemName: itemName(v.itemStored) })),
      },
      {
        id: 'worldObjects',
        name: 'World objects',
        value: {
          'Occupied outdoor cells': slot.worldObjects.outdoorCellsUsed,
          'Outdoor items': Array.from(slot.worldObjects.outdoorCounts, ([storedValue, count]) => ({
            storedValue,
            name: itemName(storedValue),
            count,
          })),
          'Placed-object lists': slot.worldObjects.lists,
        },
      },
      { id: 'collectionBitmaps', name: 'Collection bitmaps', value: slot.collectionBitmaps },
      { id: 'board', name: 'Bulletin records', value: slot.boardRecords },
      { id: 'letters', name: 'Letter queues', value: slot.letterRecords },
    );
  const region = regions.find((v) => v.id === selected) ?? regions[0];
  const meta = REGION_DESCRIPTORS[region.id];
  const regionId =
    region.id === 'wrapper' || region.id === 'preamble' ? region.id : slotLabel + '-' + region.id;
  return (
    <div className="desk-records">
      <h2>File details</h2>
      {parse.game1 ? (
        <Game1Panel decode={parse.game1} {...labelArgs} />
      ) : (
        <>
          {parse.banks && <p>{parse.activeSlotReason}</p>}
          {parse.slotA && parse.slotB && (
            <div className="desk-switchers" aria-label="Physical save copies">
              {(['A', 'B'] as const).map((s) => (
                <button
                  type="button"
                  key={s}
                  aria-pressed={slotLabel === s}
                  onClick={() => setSlotLabel(s)}
                >
                  Copy {s}
                </button>
              ))}
            </div>
          )}
          {slot?.uninitialised && <p>Copy {slotLabel} has never been written.</p>}
        </>
      )}
      <label>
        Inspect region
        <select value={region.id} onChange={(e) => setSelected(e.target.value)}>
          {regions.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
              {notes[v.id] || notes[slotLabel + '-' + v.id] ? ' · flagged' : ''}
            </option>
          ))}
        </select>
      </label>
      <Section
        key={regionId}
        regionId={regionId}
        title={region.name}
        range={meta.range}
        confidence={meta.confidence}
        parsedSnapshot={jsonText(region.value).slice(0, 900)}
        {...labelArgs}
      >
        <RegionValue value={region.value} />
      </Section>
    </div>
  );
}

// Keep an unexpected diagnostic record from unmounting the document and its undo history.
class DetailsBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <section aria-label="File details">
        <h2>File details</h2>
        <p role="alert">These details could not be displayed. Your open save and pending edits are still available.</p>
        <button type="button" onClick={() => this.setState({ failed: false })}>Retry file details</button>
      </section>
    );
  }
}

export default function FileDetails(props: FileDetailsProps) {
  return <DetailsBoundary><DetailRegions {...props} /></DetailsBoundary>;
}
